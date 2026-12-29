"""O palco das medições: o programa inteiro e de verdade, aberto pela mesma linha de
comando do atalho, com mãos, olhos e ouvidos de mentira.

Não liga o microfone, não fotografa a tela, não fala com nenhuma IA, não enxerga o
Anki da pessoa e não age no computador. mede.py roda isto em uma cópia do código, em
pasta temporária e em uma área de trabalho invisível.
"""
import contextlib
import ctypes
import importlib.abc
import importlib.util
import json
import os
import queue
import sys
import threading
import time
import winsound
from pathlib import Path
from types import SimpleNamespace as NS

SAIDA, PROVA = os.environ.get("FREEFALL_PALCO_SAIDA", ""), os.environ.get("FREEFALL_PALCO", "")
RATE, JANELA = 16_000, 512
CARTOES = {  # gravação -> resposta certa do cartão, inventada
    "nada - difteria (fa)": "Coqueluche",
    "nada - eletrocardiograma (fa)": "Eletrocardiograma",
    "nada - febre (mi)": "Febre alta, tosse seca e exantema",
}
COMANDOS = (
    ("pergunta", "mostrar", "mostrar - mostrar resposta (fa)"), ("resposta", "bom", "bom - clica em bom (f3)"),
    ("resposta", "difícil", "difícil - difícil (al)"), ("resposta", "errei", "errei - clica em errei (m4)"),
    ("resposta", "errei", "errei - clicar em errei (f3)"), ("resposta", "errei", "errei - de novo (f3)"),
)  # fmt: skip  (só as gravações que o reconhecedor sempre acerta: aqui se mede o tempo)
cena = NS(lado="", certa="Coqueluche", numero=1, anki=False, fotos=0, aperto=None, perguntas=[])


def anota(o_que: str, **dados) -> None:
    with open(SAIDA, "a", encoding="utf-8") as f:
        f.write(json.dumps({"o_que": o_que, "quando": time.time(), **dados}, ensure_ascii=False) + "\n")


def nunca(*a, **k):
    raise AssertionError(f"a medição tentou agir no computador: {a}")


# ------------------------------------------------------------ o que é de mentira
def _tela(m) -> None:
    """Uma tela inventada de 1920 x 1080. Copiar a de verdade levaria mais uns 20 ms por foto."""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (1920, 1080), "#e9ebee")
    d = ImageDraw.Draw(im)
    d.rectangle((300, 0, 1620, 1032), fill="white")
    for i in range(50):
        d.text((340, 10 + 20 * i), "Texto de exemplo em uma janela clara, como uma página do navegador. " * 2, fill="#333")
    pontos = im.convert("RGBA").tobytes("raw", "BGRA")

    class MSS:
        __enter__, __exit__ = lambda self: self, lambda self, *a: None

        def grab(self, regiao):
            cena.fotos += 1
            return NS(size=(1920, 1080), raw=bytearray(pontos))

    m.MSS = MSS


def _anki(m) -> None:
    def tecla(h, vk):
        cena.aperto(vk)

    m._tecla, m.janela = tecla, lambda: 1 if cena.lado or cena.anki else 0
    m.na_frente = m.em_uso = lambda: bool(cena.lado or cena.anki)
    m.Anki.botoes = lambda self: {"pergunta": {"mostrar": ""}, "resposta": {"errei": "1", "difícil": "2", "bom": "3", "fácil": "4"}}.get(cena.lado, {})
    m._u32.PostMessageW = nunca

    def chama(ferramenta, **a):
        if ferramenta == "gui_undo":
            cena.aperto("desfazer")
            return {"undone": True}
        html = "<div class='front'>Pergunta inventada para a medição?</div>"
        return {"cardInfo": {"cardId": cena.numero, "question": html, "answer": f"{html}<hr id=answer><div>{cena.certa}</div>"}, "answered_count": cena.numero}

    m.chama = chama


def _motores(m) -> None:
    async def pergunta(self, texto):
        cena.perguntas.append((time.perf_counter(), len(texto.encode())))
        return "NOTA: Difícil\nFRASE: Faltou uma parte da resposta."

    m.prepara, m.comando_chatgpt, m.ChatGPT.pergunta, m.ChatGPT.stream = lambda espec: None, lambda: ["codex.exe"], pergunta, nunca


def _janelas(m) -> None:
    m.WindowsBackend = m.abre_no_explorador = m.atalhos.abre = m.traz = nunca


def _microfone(m) -> None:
    m.Microfone.confere = lambda self: None


def _voz(m) -> None:
    m.Voz.abre = lambda self: False


def _maos(m) -> None:
    from freefall.act.quartz import DryRunBackend

    m.make_input_backend = lambda live: DryRunBackend()


def _mouse(m) -> None:
    m.UserInputMonitor = lambda *a, **k: NS(start=lambda: NS(error=None, idle_for=lambda: 9, stop=lambda: None))


TROCAS = {
    "mss": _tela, "anki": _anki, "motores": _motores, "janelas": _janelas, "microfone": _microfone, "leitor": _voz,
    "freefall.act.interrupt": _mouse, "freefall.act.backend": _maos, "freefall.brain.loop": lambda m: setattr(m, "acting", contextlib.nullcontext),
    "freefall.capture.displays_win": lambda m: setattr(m, "cursor_position", lambda: (300.0, 300.0)),
    "uso": lambda m: setattr(m, "consulta", lambda *a: None),
}  # fmt: skip


class AoImportar(importlib.abc.MetaPathFinder):
    """Troca as partes de cada módulo na hora em que o programa o importa, e não antes:
    assim a ordem e o tempo da abertura são os de verdade."""

    def find_spec(self, nome, caminho, alvo=None):
        if nome not in TROCAS:
            return None
        troca = TROCAS.pop(nome)
        spec = importlib.util.find_spec(nome)
        if spec is None or spec.loader is None:
            return None
        original = spec.loader.exec_module

        def exec_module(m):
            original(m)
            troca(m)

        spec.loader.exec_module = exec_module
        return spec


def _sem_trava() -> None:
    """O pop-up que a pessoa estiver usando não impede a medição, e nem o contrário."""
    WinDLL = ctypes.WinDLL

    def abre(nome, *a, **k):
        d = WinDLL(nome, *a, **k)
        if nome == "kernel32":
            cria = d.CreateMutexW
            d.CreateMutexW = lambda s, dono, trava: cria(s, dono, f"{trava}-medida-{os.getpid()}")
        return d

    ctypes.WinDLL = abre


def arma() -> None:
    anota("python")
    winsound.Beep = lambda *a: None
    _sem_trava()
    sys.meta_path.insert(0, AoImportar())
    put, ouviu = queue.Queue.put, []

    def avisa(self, x, *a, **k):
        put(self, x, *a, **k)
        if isinstance(x, tuple) and x[:1] == ("ouvindo",) and not ouviu:
            ouviu.append(1)
            anota("ouvindo")
            threading.Thread(target=_roteiro, daemon=True).start()

    queue.Queue.put = avisa


# ------------------------------------------------------------------ as provas
def programa():
    return next(m for n in ("rapido", "__main__") if hasattr(m := sys.modules.get(n), "voz_continua"))


class Memoria(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("faltas", ctypes.c_ulong), *((n, ctypes.c_size_t) for n in ("pico", "uso", "a", "b", "c", "d", "privada", "pico_privada"))]


def memoria() -> dict:
    m, k = Memoria(ctypes.sizeof(Memoria)), ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.WinDLL("psapi").GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(m), m.cb)
    return {"uso_mb": m.uso / 1e6, "privada_mb": m.privada / 1e6, "modulos": len(sys.modules), "fios": threading.active_count()}


def _roteiro() -> None:
    try:
        ouvido = sys.modules["ouvido"]
        ouvido.carrega()
        anota("entende")
        if PROVA == "tudo":
            Provas().roda()
        anota("fim")
    except BaseException:
        import traceback

        anota("erro", texto=traceback.format_exc()[-1500:])
    os._exit(0)


class Provas:
    def __init__(self):
        import numpy as np

        self.np, self.p, self.mic = np, programa(), sys.modules["microfone"]
        self.pasta = Path(self.p.__file__).parent / "teste_audio"
        self.ruido = (np.random.default_rng(7).normal(0, 0.0012, RATE * 4)).astype(np.float32)  # sala silenciosa
        self.fila, self.trava, self.fim_da_fala = [], threading.Lock(), None
        self.p.real = True

    def le(self, nome: str):
        import wave

        with wave.open(str(self.pasta / f"{nome}.wav")) as w:
            onda = self.np.frombuffer(w.readframes(w.getnframes()), self.np.int16).astype(self.np.float32) / 32768
            if w.getframerate() != RATE:
                onde = self.np.arange(int(len(onda) * RATE / w.getframerate())) * w.getframerate() / RATE
                onda = self.np.interp(onde, self.np.arange(len(onda)), onda).astype(self.np.float32)
        return onda

    def toca(self) -> None:
        """O microfone de mentira: som da sala o tempo todo e, quando pedem, uma gravação por cima."""
        t0, i = time.perf_counter(), 0
        while True:
            time.sleep(max(0.0, t0 + (i + 1) * JANELA / RATE - time.perf_counter()))
            onda = self.ruido[(j := i * JANELA % (len(self.ruido) - JANELA)) : j + JANELA].copy()
            with self.trava:
                if self.fila:
                    som, k, ultima = self.fila[0]
                    pedaco = som[k : k + JANELA]
                    onda[: len(pedaco)] += pedaco
                    if k <= ultima < k + JANELA:
                        self.fim_da_fala = time.perf_counter()
                    self.fila[0] = (som, k + JANELA, ultima)
                    if k + JANELA >= len(som):
                        self.fila.pop(0)
            self.mic.mic._recebe(onda[:, None], JANELA, None, None)
            i += 1

    def diz(self, nome: str) -> None:
        som, self.fim_da_fala = self.le(nome), None
        forte = self.np.abs(som) > 0.05 * self.np.abs(som).max()
        with self.trava:
            self.fila.append((som, 0, int(self.np.nonzero(forte)[0][-1])))

    def espera(self, serve, ate: float) -> bool:
        fim = time.perf_counter() + ate
        while not serve() and time.perf_counter() < fim:
            time.sleep(0.002)
        return bool(serve())

    def roda(self) -> None:
        threading.Thread(target=self.toca, daemon=True).start()
        self.p.muda_modo("rápido")
        time.sleep(1.0)
        self.comandos()
        self.cartoes()
        self.parado()
        anota("memoria", **memoria())
        self.transcricao()

    def comandos(self) -> None:
        for lado, certo, nome in COMANDOS:
            feito = []
            cena.lado, cena.aperto = lado, lambda o: (feito.append((time.perf_counter(), o)), setattr(cena, "lado", "resposta" if lado == "pergunta" else "pergunta"))
            self.diz(nome)
            self.espera(lambda: feito, 5)  # noqa: B023
            quando, tecla = feito[0] if feito else (None, None)
            fez = {13: "mostrar", 0x31: "errei", 0x32: "difícil", 0x33: "bom", 0x34: "fácil"}.get(tecla, tecla)
            anota("comando", certo=fez == certo, demora=quando and quando - self.fim_da_fala)
            time.sleep(0.6)
        cena.lado = ""

    def cartoes(self) -> None:
        self.p.conversa.anota("quando eu responder, mostra a resposta e dá a nota", "Combinado.")
        for nome, certa in CARTOES.items():
            apertos, cena.certa, cena.lado, cena.numero = [], certa, "pergunta", cena.numero + 1
            cena.perguntas.clear()

            def aperta(o, apertos=apertos):
                apertos.append((time.perf_counter(), o))
                if cena.lado == "resposta":
                    cena.numero += 1
                cena.lado = "resposta" if cena.lado == "pergunta" else "pergunta"

            cena.aperto = aperta
            self.diz(nome)
            self.espera(lambda: len(apertos) >= 2, 9)  # noqa: B023
            fim, foi = self.fim_da_fala, len(apertos) >= 2
            anota("cartao", certo=foi, perguntou=cena.perguntas[0][0] - fim if cena.perguntas else None, bytes=sum(n for _, n in cena.perguntas),
                  idas=len(cena.perguntas), virou=apertos[0][0] - fim if foi else None, nota=apertos[1][0] - apertos[0][0] if foi else None)  # fmt: skip
            time.sleep(0.8)
        cena.lado = ""
        self.p.conversa.esquece()

    def parado(self) -> None:
        for nome, tamanho, pausado in (("ouvindo, regular", "regular", False), ("ouvindo, círculo", "círculo", False), ("ouvindo, painel", "anki", False), ("pausado", "regular", True)):
            if hasattr(self.p, "tamanho"):
                self.p.tamanho = tamanho
            cena.anki = tamanho == "anki"
            if pausado:
                self.p.pausa(True)
            time.sleep(1)
            fotos, t, c = cena.fotos, time.perf_counter(), time.process_time()
            time.sleep(3)
            dt = time.perf_counter() - t
            anota("parado", estado=nome, processador=100 * (time.process_time() - c) / dt, fotos_por_s=(cena.fotos - fotos) / dt)
        cena.anki = False

    def transcricao(self) -> None:
        ouvido, np = sys.modules["ouvido"], self.np
        pcm = lambda x: (np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()  # noqa: E731
        sons = {f.stem: self.le(f.stem) for f in sorted(self.pasta.glob("*.wav"))}
        textos, tempos = [], []
        for som in sons.values():
            t = time.perf_counter()
            textos.append(ouvido.transcreve(pcm(som)))
            tempos.append(time.perf_counter() - t)
        folga = np.zeros(RATE // 3, np.float32)
        longa = np.concatenate([x for som in list(sons.values())[:8] for x in (som, folga)])
        longos = []
        for _ in range(2):
            t = time.perf_counter()
            fim = ouvido.transcreve(pcm(longa))
            longos.append(time.perf_counter() - t)
        anota("transcricao", curtas=tempos, longa=longos, segundos_longa=len(longa) / RATE, palavras=sum(len(t.split()) for t in textos),
              palavras_longa=len(fim.split()), textos=textos)  # fmt: skip
