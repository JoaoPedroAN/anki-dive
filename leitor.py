"""Lê os cartões do Anki em voz alta com as vozes naturais do Microsoft Edge.

Um Edge sem janela, com perfil próprio, fala por uma página servida só neste
computador. O texto lido vai para a Microsoft, que gera a voz; por isso a
leitura começa desligada. Fechar o pop-up fecha esse Edge.
"""
import json
import os
import queue
import re
import secrets
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import win32job

VOZES = ("Francisca", "Antônio", "Thalita")
RITMO = 1.1
PERFIL = Path.home() / ".freefall" / "edge-voz"
_PAGINA = """<!doctype html><meta charset="utf-8"><title>voz</title><script>
const avisa = o => fetch('aviso', {method: 'POST', body: JSON.stringify(o)});
let vez = 0;
function fala({id, partes, voz, ritmo, volume, depois}) {
  vez = id;
  if (!depois) speechSynthesis.cancel();
  const v = speechSynthesis.getVoices().find(x => x.lang === 'pt-BR' && x.name.includes(voz));
  if (!v) return avisa({id, erro: 'sem voz'});
  partes.forEach((p, i) => {
    const u = new SpeechSynthesisUtterance(p);
    u.voice = v; u.lang = 'pt-BR'; u.rate = ritmo; u.volume = volume;
    if (!i) u.onstart = () => avisa({id: vez, comecou: 1});
    if (i === partes.length - 1) u.onend = () => vez === id && avisa({id, acabou: 1});
    u.onerror = e => vez === id && avisa({id, erro: e.error});
    speechSynthesis.speak(u);
  });
}
function liga() {
  const ordens = new EventSource('ordens');
  ordens.onmessage = e => { const o = JSON.parse(e.data); o.partes ? fala(o) : (vez = 0, speechSynthesis.cancel()); };
}
const espera = setInterval(() => { if (speechSynthesis.getVoices().length) { clearInterval(espera); liga(); } }, 100);
</script>"""

# ------------------------------------------------------------ texto para fala
_UNIDADES = {
    "mg/kg": "miligramas por quilo", "mcg/kg": "microgramas por quilo", "mg/dl": "miligramas por decilitro",
    "g/dl": "gramas por decilitro", "meq/l": "miliequivalentes por litro", "mmol/l": "milimols por litro",
    "ml/kg": "mililitros por quilo", "ml/h": "mililitros por hora", "j/kg": "joules por quilo", "mmhg": "milímetros de mercúrio",
    "mg": "miligramas", "mcg": "microgramas", "µg": "microgramas", "kg": "quilos", "ml": "mililitros", "cm": "centímetros",
    "mm": "milímetros", "bpm": "batimentos por minuto", "irpm": "incursões por minuto", "h": "horas", "min": "minutos",
    "ui": "unidades",
}  # fmt: skip
_COM_NUMERO = re.compile(r"(?<=\d)\s*(" + "|".join(sorted(map(re.escape, _UNIDADES), key=len, reverse=True)) + r")(?![\w/])", re.I)
_SINAIS = (
    ("≥", " maior ou igual a "), (">=", " maior ou igual a "), ("≤", " menor ou igual a "), ("<=", " menor ou igual a "),
    (">", " maior que "), ("<", " menor que "), ("→", ", "), ("↑", " aumento de "), ("↓", " redução de "), ("±", " mais ou menos "),
    ("•", ", "), ("[...]", " lacuna "), ("[…]", " lacuna "), (" + ", " mais "), ("₂", "2"), ("₃", "3"),
)  # fmt: skip


def pronuncia(texto: str) -> str:
    """Troca símbolos e unidades pelo jeito de falar."""
    for sinal, fala in _SINAIS:
        texto = texto.replace(sinal, fala)
    texto = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " a ", texto)
    texto = _COM_NUMERO.sub(lambda m: " " + _UNIDADES[m[1].lower()], texto)
    return re.sub(r"[ \t]+(?=[,.;:?!])|(?<=[ \t])[ \t]+", "", texto).strip()


def partes(texto: str, limite: int = 220) -> list[str]:
    """Trechos de até `limite` letras, sem cortar palavra. As frases curtas vão juntas:
    cada trecho é um pedido à Microsoft, com quase 1,5 s de silêncio no meio."""
    feitas = []
    for frase in re.split(r"(?<=[.!?;:])\s+|\n+", texto):
        while len(frase) > limite:
            corte = max(frase.rfind(", ", 0, limite), frase.rfind(" ", 0, limite)) if " " in frase[:limite] else limite
            feitas.append(frase[: corte + 1].strip())
            frase = frase[corte + 1 :]
        if re.search(r"\w", frase):
            feitas.append(frase.strip())
    juntas = feitas[:1]
    for frase in feitas[1:]:
        if len(juntas[-1]) + len(frase) + 2 > limite:
            juntas.append(frase)
        else:
            juntas[-1] += (" " if juntas[-1][-1] in ".!?;:," else ". ") + frase
    return juntas


# ------------------------------------------------------------------------ voz
def _acha_edge() -> str:
    for base in (os.environ.get("PROGRAMFILES(X86)", ""), os.environ.get("PROGRAMFILES", "")):
        exe = Path(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if exe.exists():
            return str(exe)
    return ""


class Voz:
    def __init__(self, ao_avisar=lambda texto: None):
        self.nome, self.ao_avisar = VOZES[0], ao_avisar
        self.ordens: queue.Queue = queue.Queue()
        self.edge = self.servidor = None
        self.id, self.pedida, self.fim = 0, 0.0, 0.0  # fim: quando parou de falar
        self.falando, self.volume = False, 1.0
        self.texto = ""  # o que está lendo, ou leu por último
        self.ordem = None  # o último pedido, enquanto ainda vale tentar de novo
        self.ja_falam = lambda: False  # a pessoa já está falando? então não falo por cima

    # -------------------------------------------------------- página e Edge
    def _serve(self) -> None:
        voz, base = self, f"/{secrets.token_urlsafe(24)}/"

        class Pagina(BaseHTTPRequestHandler):
            def responde(self, tipo: str, corpo: bytes = b"", codigo: int = 200) -> None:
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def do_GET(self) -> None:
                if self.path == base:
                    self.responde("text/html; charset=utf-8", _PAGINA.encode())
                elif self.path == base + "ordens":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    fila = voz.nova_fila()
                    while voz.ordens is fila:
                        try:
                            linha = f"data: {json.dumps(fila.get(timeout=15))}\n\n"
                        except queue.Empty:
                            linha = ":\n\n"
                        self.wfile.write(linha.encode())
                        self.wfile.flush()
                else:
                    self.responde("text/plain", codigo=404)

            def do_POST(self) -> None:
                if self.path != base + "aviso":
                    return self.responde("text/plain", codigo=404)
                voz.recebe(json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 2000))))
                self.responde("text/plain", codigo=204)

            def log_message(self, *a) -> None:
                pass

            def handle(self) -> None:
                try:
                    super().handle()
                except OSError:
                    pass  # o Edge fechou

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pagina)
        self.servidor.daemon_threads = True
        self.endereco = f"http://127.0.0.1:{self.servidor.server_port}{base}"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def nova_fila(self) -> queue.Queue:
        """Só a página mais nova recebe ordens, inclusive as que já esperavam."""
        velha, self.ordens = self.ordens, queue.Queue()
        while not velha.empty():
            self.ordens.put(velha.get())
        return self.ordens

    def abre(self) -> bool:
        if self.edge is not None and self.edge.poll() is None:
            return True
        if not (exe := _acha_edge()):
            self.ao_avisar("Para ler em voz alta preciso do Microsoft Edge instalado.")
            return False
        if self.servidor is None:
            self._serve()
        self.edge = subprocess.Popen(
            [exe, "--headless=new", "--no-first-run", "--disable-gpu", "--disable-extensions", "--disable-sync",
             "--autoplay-policy=no-user-gesture-required", f"--user-data-dir={PERFIL}", self.endereco],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        self.grupo = win32job.CreateJobObject(None, "")  # se o Freefall cair, o Windows fecha este Edge
        regras = win32job.QueryInformationJobObject(self.grupo, win32job.JobObjectExtendedLimitInformation)
        regras["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(self.grupo, win32job.JobObjectExtendedLimitInformation, regras)
        win32job.AssignProcessToJobObject(self.grupo, int(self.edge._handle))
        return True

    def fecha(self) -> None:
        self.para()
        if self.edge is not None:
            win32job.TerminateJobObject(self.grupo, 0)
            self.edge = None

    def parada_ha(self, segundos: float) -> bool:
        """Aberta, mas sem falar há tanto tempo?"""
        return self.edge is not None and not self.falando and time.monotonic() - self.fim > segundos

    # ---------------------------------------------------------------- fala
    def diz(self, texto: str, depois: bool = False) -> bool:
        """`depois`: espera acabar o que já está sendo dito, em vez de cortar."""
        frases = partes(pronuncia(texto))
        if not frases or not self.abre():
            return False
        depois = depois and self.falando
        if not depois or self.pedida:  # se já sai som, esta só espera a vez: não está atrasada
            self.pedida = time.monotonic()
        self.id, self.falando, self.texto = self.id + 1, True, f"{self.texto} {texto}" if depois else texto
        self.ordem = {"id": self.id, "partes": frases, "voz": self.nome, "ritmo": RITMO, "volume": self.volume, "depois": depois}
        self.ordens.put(self.ordem)
        threading.Timer(12, self._demorou, (self.id,)).start()
        return True

    def para(self) -> None:
        if self.falando:
            self._parou()
            self.ordens.put({})

    def _parou(self) -> None:
        self.falando, self.pedida, self.fim = False, 0.0, time.monotonic()

    def _demorou(self, id: int) -> None:
        if self.pedida and id == self.id:
            self.recebe({"id": id, "erro": "demorou"})

    def recebe(self, aviso: dict) -> None:
        if aviso.get("id") != self.id:
            return
        if "comecou" in aviso:
            if self.pedida:
                print(f"voz: começou em {time.monotonic() - self.pedida:.2f} s")
                self.pedida = 0.0
            if self.ja_falam():
                self.para()
        elif "acabou" in aviso:
            self._parou()
        elif self.falando:
            print(f"voz: {aviso.get('erro')}")
            if self.ordem and aviso.get("erro") == "synthesis-failed":
                self.ordens.put(self.ordem)  # com o Edge recém-aberto a primeira às vezes falha
                self.ordem = None
                return
            self.para()
            self.ao_avisar("A voz não respondeu. Ela precisa de internet.")

    def soando(self) -> bool:
        """Sai som agora? O fim chega um pouco antes de o som acabar."""
        return self.falando and not self.pedida or time.monotonic() < self.fim + 0.3

    def cobre(self, inicio: float) -> bool:
        """A própria voz soava desde `inicio`? Então o microfone pode ter
        ouvido o computador."""
        return self.falando or self.fim + 0.5 > inicio
