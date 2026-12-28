"""Pop-up do Freefall: abre já ouvindo e executa os pedidos falados.

Tecla única (padrão: Ctrl direito): pausa e retoma; quando há uma pergunta
de risco na tela, autoriza; quando o computador está lendo, cala. Pedidos
simples são feitos aqui mesmo (atalhos.py e anki.py); os outros, pelas
assinaturas da pessoa (motores.py). Não altera o código original do Freefall:
só troca partes dele na memória.
"""
import asyncio
import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import winsound
from ctypes import wintypes
from dataclasses import replace
from pathlib import Path

import freefall.cli as cli
import freefall.safety as safety
from freefall.act import interrupt_win as win
from freefall.audio import local_speech
from freefall.audio.utterance import is_stop
from freefall.audio.voice import VoicePipeline
from freefall.config import split_spec

import anki
import atalhos
import juizo
import leitor
import motores
import ouvido
import uso
from agentes import ligeiro

AQUI = Path(__file__).resolve().parent
VOZ = "parakeet:v3"
AJUSTES = AQUI / "ajustes.json"
ESPERA_AUTORIZACAO_S = 20
OCIOSA_S = 300  # o Edge da leitura ocupa memória: fecha se ficar sem uso
CHAMADA_S = 8  # depois de "Freefall" sozinho, o que vier é pedido
TOQUE_MAX_S = 0.7
TECLAS = {"ctrl direito": 0xA3, "insert": 0x2D, "pause": 0x13, "scroll lock": 0x91, "menu": 0x5D}
INJETADA = 0x10  # LLKHF_INJECTED: tecla criada por programa, não pela pessoa

cerebro = None  # Brain do pedido atual
pendente = ""  # pedido a repetir porque a assinatura falhou antes de agir
pausado = threading.Event()
perguntando = threading.Event()
autorizado = threading.Event()
trocou = threading.Event()  # a pessoa escolheu outra assinatura, modelo ou modo
real = False
chamada_ate = 0.0
avisos: queue.Queue = queue.Queue()  # (estado, texto) para o pop-up


def nome_tecla() -> str:
    arq = AQUI / "tecla.txt"
    nome = arq.read_text("utf-8-sig").strip().lower() if arq.exists() else ""
    return nome if nome in TECLAS else "ctrl direito"


# ------------------------------------------------------------------ travas
def pedido_atual() -> str:
    return getattr(cerebro, "task", None) or ""


def em_portugues(comando: str) -> str:
    verbo, _, resto = comando.partition(" ")
    nomes = {"press": "apertar", "click": "clicar em", "double": "clique duplo em", "type": "digitar", "drag": "arrastar"}
    return f"{nomes.get(verbo, verbo)} {resto}".strip()


async def confirma(cmd, verdict) -> bool:
    if cerebro.liberado is cmd and motores.generico(verdict):
        return True  # o Windows disse onde a ação cai, e não há risco
    autorizado.clear()  # toques de antes da pergunta não valem
    perguntando.set()
    avisos.put(("pergunta", cerebro.pergunta or em_portugues(safety.gate.describe_command(cmd))))
    try:
        await asyncio.to_thread(winsound.Beep, 600, 250)
        fim = time.monotonic() + ESPERA_AUTORIZACAO_S
        while time.monotonic() < fim and not cerebro.killswitch.stopped:
            if autorizado.is_set():
                return True
            await asyncio.sleep(0.03)
        avisos.put(("fala", f"Não fiz: faltou autorizar com {nome_tecla()}"))
        return False
    finally:
        perguntando.clear()
        avisos.put(("fazendo", pedido_atual()))


# ------------------------------------------------------------------- tecla
def tecla_tocada() -> None:
    if perguntando.is_set():
        autorizado.set()
    elif voz.falando:
        voz.para()
    else:
        alterna_pausa()


def alterna_pausa() -> None:
    if pausado.is_set():
        pausado.clear()
        avisos.put(("ouvindo", ""))
    else:
        pausado.set()
        voz.para()
        if cerebro is not None:
            cerebro.killswitch.trigger("pausado")
        avisos.put(("pausado", ""))


class Toque:
    """Um toque curto e sozinho na tecla. Ctrl+C e afins não contam."""

    def __init__(self, vk: int, ao_tocar):
        self.vk, self.ao_tocar, self.desde = vk, ao_tocar, None

    def evento(self, desce: bool, vk: int, flags: int, agora: float) -> None:
        if flags & INJETADA:
            return  # o agente nunca autoriza a si mesmo
        if vk != self.vk:
            self.desde = None
        elif desce:
            if self.desde is None:
                self.desde = agora
        else:
            if self.desde is not None and agora - self.desde <= TOQUE_MAX_S:
                self.ao_tocar()
            self.desde = None


def vigia_tecla(vk: int) -> None:
    user32, kernel32 = win._api()
    toque = Toque(vk, tecla_tocada)

    def proc(n, wparam, lparam):
        if n >= 0:
            i = win.KBDLLHOOKSTRUCT.from_address(int(lparam))
            toque.evento(int(wparam) in (win.WM_KEYDOWN, win.WM_SYSKEYDOWN), int(i.vkCode), int(i.flags), time.monotonic())
        return user32.CallNextHookEx(None, n, wparam, lparam)

    gancho = win.HOOKPROC(proc)
    if not user32.SetWindowsHookExW(win.WH_KEYBOARD_LL, gancho, kernel32.GetModuleHandleW(None), 0):
        avisos.put(("erro", "a tecla não funcionou; use os botões"))
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        pass


# ------------------------------------------------------- comandos sem IA
tela_anki = anki.Anki()
voz = leitor.Voz(lambda texto: avisos.put(("fala", texto)))
lendo = threading.Event()  # ler cada cartão que aparecer
mexeu = threading.Event()  # o cartão deve ter mudado: olhar já
FEITO = {"mostrar": "resposta na tela", "desfazer": "desfeito", "errei": "De novo", "difícil": "Difícil", "bom": "Bom", "fácil": "Fácil"}


def situacao() -> tuple[str, bool]:
    """O que o Anki mostra ("pergunta", "resposta" ou "") e se está na frente."""
    return (tela_anki.lado(), anki.na_frente()) if anki.janela() else ("", False)


def frases_agora() -> dict[str, str]:
    """Os comandos do Anki possíveis neste momento, para o ouvido fino."""
    if not anki.na_frente() or voz.cobre(time.monotonic() - ouvido.duracao - 1):
        return {}  # sem Anki na frente, ou o microfone pode ter ouvido a leitura
    lado = tela_anki.lado()
    return atalhos.frases_do_anki(lado) if lado else {}


def para_a_ia(texto: str) -> bool:
    """Faz aqui mesmo o que der. True se o pedido é para a assinatura."""
    global chamada_ate
    agora, fazendo = time.monotonic(), bool(pedido_atual())
    chamado = juizo.CHAMADO.match(texto)
    resto = texto[chamado.end():] if chamado else texto  # fmt: skip
    if fazendo and is_stop(resto):
        cerebro.killswitch.trigger("você mandou parar")
        return False
    if voz.falando and is_stop(resto):
        voz.para()
        return False
    lado, frente = situacao()
    acao = atalhos.entende(texto, lado, frente, ligeiro.is_set())
    if acao and not (fazendo and acao[0] == "abrir"):
        chamada_ate = 0.0
        faz(*acao)
        return False
    if voz.cobre(agora - ouvido.duracao - 1):
        return False  # pode ser o próprio computador lendo
    if chamado and not re.search(r"\w", resto):
        chamada_ate = agora + CHAMADA_S
        avisos.put(("fala", "Pode falar."))
        return False
    # Quem estuda no Anki fala a resposta em voz alta: ali, nem o modo rápido
    # trata qualquer fala como pedido.
    solta = ligeiro.is_set() and len(texto.split()) > 1 and not (lado and frente)
    if chamado or agora < chamada_ate or solta or juizo.e_pedido(texto):
        chamada_ate = 0.0
        return True
    avisos.put(("ignorado", texto))
    return False


def faz(acao: str, alvo) -> None:
    if acao == "modo":
        muda_modo(alvo == "rápido")
    elif acao == "empresa":
        usa_empresa(alvo)
    elif acao == "modelo":
        usa_modelo(split_spec(rodizio.atual)[0], alvo)
    elif acao == "leitura":
        liga_leitura(alvo)
    elif acao == "ler":
        le(alvo)
    elif not real:
        avisos.put(("fala", f"Simulado, não fiz: {acao} {alvo[0] if acao == 'abrir' else alvo}"))
    elif acao == "anki":
        no_anki(alvo)
    elif acao == "abrir":
        atalhos.abre(alvo)
        avisos.put(("fala", f"Abrindo {alvo[0]}"))
    elif acao == "som":
        atalhos.som(alvo)
        avisos.put(("fala", {"mais": "Volume +10%", "menos": "Volume -10%"}.get(alvo, "Feito")))


def no_anki(o_que: str) -> None:
    inicio = time.monotonic()
    falta = anki.desfaz() if o_que == "desfazer" else tela_anki.aperta(o_que)
    texto = "Anki: " + (falta or FEITO[o_que])
    if not falta:
        mexeu.set()
        texto += '. Para voltar, diga "desfazer"' if o_que in anki.NOTAS else ""
    print(f"Anki {o_que}: {1000 * (time.monotonic() - inicio):.0f} ms, {texto}")
    avisos.put(("fala", texto))


# ---------------------------------------------------------- leitura em voz alta
def le(qual: str = "") -> None:
    """Lê o lado pedido, ou o que está na tela."""
    lado = tela_anki.lado()
    if qual == "resposta" and lado == "pergunta" and real:
        no_anki("mostrar")
        if lendo.is_set():
            return  # quem acompanha os cartões já vai ler
    marca, texto = anki.cartao((qual or lado) == "resposta")
    if not marca:
        avisos.put(("fala", "Não achei cartão para ler. O Anki precisa estar em uma revisão."))
    elif not voz.diz(texto):
        avisos.put(("fala", "Este cartão não tem texto para ler."))


def liga_leitura(sim: bool) -> None:
    if sim and not voz.abre():
        return
    (lendo.set if sim else lendo.clear)()
    if sim:
        mexeu.set()
    else:
        voz.fecha()
    guarda_ajustes()
    avisos.put(("fala", f"Leitura dos cartões ligada, com {voz.nome}" if sim else "Leitura dos cartões desligada"))


def troca_voz() -> None:
    """Próxima voz, com uma frase para experimentar."""
    voz.nome = leitor.VOZES[(leitor.VOZES.index(voz.nome) + 1) % len(leitor.VOZES)]
    guarda_ajustes()
    voz.diz(f"Oi, eu sou {voz.nome}. É com esta voz que eu leio os seus cartões.")


def acompanha() -> None:
    """Com a leitura ligada, lê cada cartão que aparece, por voz ou por clique."""
    visto: tuple = ()
    while True:
        pressa = mexeu.wait(0.5)
        mexeu.clear()
        if not lendo.is_set():
            visto = ()
            if voz.parada_ha(OCIOSA_S):
                voz.fecha()  # aberta só para ler um cartão ou dar uma amostra
        elif not pausado.is_set() and anki.na_frente():
            novo = tenta(lambda: novidade(visto, 20 if pressa else 1))
            visto = novo if isinstance(novo, tuple) else visto


def novidade(visto: tuple, vezes: int) -> tuple:
    """Lê o cartão se ele mudou. Depois de um comando, insiste até mudar."""
    for _ in range(vezes):
        lado = tela_anki.lado()
        marca, texto = anki.cartao(lado == "resposta") if lado else ((), "")
        if marca and marca != visto and firme(marca, visto):
            voz.diz(texto)
            return marca
        if not lado and visto:
            voz.para()  # acabou a revisão
            return ()
        if vezes > 1:
            time.sleep(0.05)
    return visto


def firme(marca: tuple, visto: tuple) -> bool:
    """Todo cartão começa pela pergunta. Ver a resposta de um cartão novo quer
    dizer, quase sempre, que os botões ainda são os do anterior: espera, para
    não ler a resposta antes da hora."""
    if marca[0] and marca[1:] != visto[1:]:
        for _ in range(8):
            time.sleep(0.05)
            if tela_anki.lado() != "resposta":
                return False
    return True


# ------------------------------------------------------------------ ajustes
def guarda_ajustes() -> None:
    AJUSTES.write_text(json.dumps({"voz": voz.nome, "ler": lendo.is_set()}, ensure_ascii=False), "utf-8")


def le_ajustes() -> None:
    try:
        a = json.loads(AJUSTES.read_text("utf-8"))
    except (OSError, ValueError):
        return
    if a.get("voz") in leitor.VOZES:
        voz.nome = a["voz"]
    if a.get("ler") and voz.abre():
        lendo.set()


def muda_modo(rapido: bool) -> None:
    (ligeiro.set if rapido else ligeiro.clear)()
    avisos.put(("fala", "Modo rápido: tudo o que você falar é pedido" if rapido else "Modo cuidadoso: só faço o que parecer pedido"))
    if rodizio is not None and not rodizio.atual.startswith("chatgpt:"):
        trocou.set()  # reabre o Claude ou o Antigravity já com as novas instruções


# --------------------------------------------------------------------- voz
_voz_original = cli._voice_start


async def dirigida(self, texto: str, partial: bool = False):
    """É comigo? Decidido neste computador: conversa não é enviada a ninguém."""
    vai = False if partial else await asyncio.to_thread(tenta, lambda: para_a_ia(texto))
    if isinstance(vai, BaseException):
        avisos.put(("fala", "Não consegui fazer isso (veja ultimo.log)"))
    return (1.0 if vai is True else 0.0), 0.0


async def transcreve(self, pcm: bytes, rate: int) -> str:
    """No lugar da transcrição do Freefall: a mesma, mais o ouvido fino."""
    resolve = lambda t: atalhos.entende(t, "resposta", True, True) or atalhos.entende(t, "pergunta", True, True)  # noqa: E731
    return await asyncio.to_thread(ouvido.transcreve, self.name, pcm, rate, self.language_hint, resolve)


async def voz_continua(args, cfg, decider, brain, out):
    """Ouve até chegar um pedido, uma pausa, uma troca ou Esc duas vezes."""
    global cerebro, pendente
    cerebro, brain._voice_task = brain, None
    # Enquanto só ouve, usar o mouse ou o teclado não interrompe nada.
    brain.interrupt = lambda *a, **k: None
    brain.aquece()
    texto, pendente = pendente, ""
    # Sem transcrever a fala pela metade: aqui isso era descartado e só
    # atrasava a transcrição final.
    cfg = replace(cfg, partial_every_s=1e9)
    tarefa = asyncio.create_task(_voz_original(args, cfg, decider, brain, out))
    try:
        if texto:
            await asyncio.sleep(0)  # liga o microfone: "para" vale também aqui
        else:
            avisos.put(("ouvindo", ""))
            while not tarefa.done():
                if pausado.is_set() or trocou.is_set() or brain.killswitch.stopped:
                    tarefa.cancel()
                    await asyncio.gather(tarefa, return_exceptions=True)
                    return None
                await asyncio.wait({tarefa}, timeout=0.1)
            texto = tarefa.result()
        if texto:
            avisos.put(("fazendo", texto))
        return texto
    finally:
        del brain.interrupt
        if not texto:
            await brain.esfria()


def instala() -> None:
    motores.instala()
    motores.ao_falar = lambda texto: avisos.put(("fala", texto))
    safety.terminal_confirm = confirma
    cli._voice_start = voz_continua
    VoicePipeline._addressed = dirigida
    local_speech.LocalTranscription.transcribe = transcreve
    ouvido.frases = frases_agora


# -------------------------------------------------------------- assinaturas
class Rodizio:
    """Usa uma assinatura até ela falhar e então passa à próxima."""

    def __init__(self, ordem: list[str]):
        self.ordem, self.i, self.falhas = ordem, 0, 0

    @property
    def atual(self) -> str:
        return self.ordem[self.i]

    def deu_certo(self) -> None:
        self.falhas = 0

    def passa(self) -> None:
        self.i = (self.i + 1) % len(self.ordem)

    def falhou(self) -> bool:
        """Passa à próxima. True quando todas falharam em seguida."""
        self.passa()
        self.falhas += 1
        if self.falhas >= len(self.ordem):
            self.falhas = 0
            return True
        return False


rodizio = None


def nome_do_motor(espec: str) -> str:
    return f"{motores.nome(espec)} {motores.modelo(espec)}"


def usa_empresa(empresa: str) -> None:
    """Passa para esta assinatura e lembra da escolha."""
    if rodizio is None:
        return
    i = next((i for i, m in enumerate(rodizio.ordem) if split_spec(m)[0] == empresa), None)
    if i is None:
        avisos.put(("fala", f"{motores.NOMES[empresa]} não está instalado ou saiu do motor.txt"))
    elif i != rodizio.i:
        _usa([*rodizio.ordem[i:], *rodizio.ordem[:i]], 0)
    else:
        avisos.put(("fala", f"Já estou usando {nome_do_motor(rodizio.atual)}"))


def usa_modelo(empresa: str, nivel: int) -> None:
    """Escolhe um dos três modelos da empresa, do mais rápido ao mais forte."""
    if rodizio is None or empresa not in motores.MODELOS:
        return
    novo = f"{empresa}:{motores.MODELOS[empresa][nivel][1]}"
    _usa([novo if split_spec(m)[0] == empresa else m for m in rodizio.ordem], rodizio.i)


def _usa(ordem: list[str], i: int) -> None:
    mudou = ordem[i] != rodizio.atual
    rodizio.ordem, rodizio.i, rodizio.falhas = ordem, i, 0
    motores.salva_ordem(ordem[i:] + ordem[:i])
    avisos.put(("motor", nome_do_motor(rodizio.atual)))
    if mudou:
        avisos.put(("fala", f"Agora uso {nome_do_motor(rodizio.atual)}"))
        trocou.set()


def porque(erro: str) -> str:
    for padrao, texto in (
        (r"limit|quota|429|exhaust", "chegou no limite do plano"),
        (r"sign\w*.?in|log\w*.?in|auth|401|403|credential", "precisa entrar na conta de novo"),
        (r"longer than|time.?out|timed out", "demorou demais"),
    ):
        if re.search(padrao, erro, re.I):
            return texto
    return "falhou"


def argumentos(motor: str, real: bool) -> list[str]:
    return [
        "run", "--voice", "--stt", VOZ, "--stt-language", "pt-BR",
        "--provider", motor, "--decider", "local", "--quiet",
        *(["--live", "--yes-live"] if real else ["--dry-run"]),
    ]  # fmt: skip


# ------------------------------------------------------------------- ciclo
def sobra() -> str:
    """O que a pessoa pediu no fim da tarefa e o modelo não chegou a ouvir. O
    que dá para fazer sem IA já é feito aqui."""
    if cerebro is None or cerebro.killswitch.stopped:
        return ""
    texto = " ".join(cerebro.novas_falas())
    if texto and (acao := atalhos.entende(texto, *situacao(), ligeiro.is_set())):
        faz(*acao)
        return ""
    return texto


class Registro:
    """Recebe o texto do Freefall: grava em ultimo.log e avisa o pop-up."""

    encoding = "utf-8"

    def __init__(self, arquivo):
        self.arquivo, self.resto, self.erro = arquivo, "", ""

    def write(self, s: str) -> int:
        self.arquivo.write(s)
        self.resto += s
        *linhas, self.resto = self.resto.split("\n")
        for linha in linhas:
            self.linha(linha)
        return len(s)

    def linha(self, linha: str) -> None:
        if m := re.search(r"\] result: (\w+)(.*)", linha):
            if m[1] == "error":
                self.erro = m[2]
            avisos.put(("resultado", "ignorado" if motores.agentes.IGNORADO in m[2] else m[1]))

    def flush(self) -> None:
        self.arquivo.flush()

    def isatty(self) -> bool:
        return False


def ciclo(real: bool, registro: Registro) -> None:
    global rodizio, cerebro, pendente
    avisos.put(("carregando", ""))
    ordem = motores.le_ordem()
    if not ordem:
        avisos.put(("erro", "não achei Codex, Claude nem Antigravity instalados"))
        return
    rodizio = Rodizio(ordem)
    avisos.put(("motor", nome_do_motor(rodizio.atual)))
    if rodizio.atual.startswith("chatgpt:"):  # adianta enquanto a voz carrega
        threading.Thread(target=lambda: tenta(motores.comando_chatgpt), daemon=True).start()
    ouvido.transcreve(VOZ, None)
    if pausado.is_set():
        avisos.put(("pausado", ""))
    while True:
        if pausado.is_set():
            time.sleep(0.05)
            continue
        trocou.clear()
        motor, inicio, codigo = rodizio.atual, time.monotonic(), 0
        cerebro, registro.erro = None, ""
        avisos.put(("motor", nome_do_motor(motor)))
        if (erro := tenta(lambda: motores.prepara(motor))) is None:
            erro = tenta(lambda: cli.main(argumentos(motor, real)))
            codigo = 2 if isinstance(erro, BaseException) else erro
            erro = registro.erro
        registro.flush()
        if not erro:
            rodizio.deu_certo()
            pendente = sobra()
            if codigo == 2 and time.monotonic() - inicio < 5:
                avisos.put(("erro", "microfone ou tela indisponível (veja ultimo.log)"))
                time.sleep(5)
            continue
        motivo = f"{motores.nome(motor)} {porque(str(erro))}"
        # Só repete sozinho se nada foi feito ainda.
        pendente = "" if cerebro is None or cerebro.confirmed else getattr(cerebro, "task", None) or ""
        if rodizio.falhou():
            pendente = ""
            avisos.put(("erro", f"{motivo}; tento de novo em 30 s"))
            trocou.wait(30)
        else:
            avisos.put(("fala", f"{motivo}. Agora uso: {motores.nome(rodizio.atual)}." + ("" if pendente else " Repita.")))


def tenta(acao):
    """O resultado da ação ou, se falhar, o erro (que vai para o ultimo.log)."""
    try:
        return acao()
    except (Exception, SystemExit) as erro:
        print(f"Erro: {erro!r}")
        return erro


# ------------------------------------------------------------------ pop-up
FUNDO, TEXTO, FRACO, AZUL, RAIO = "#1b1d23", "#f3f4f6", "#9ca3af", "#93c5fd", "#facc15"
VISUAL = {
    "carregando": ("#9ca3af", "Carregando..."),
    "ouvindo": ("#22c55e", "Ouvindo"),
    "fazendo": ("#3b82f6", "Fazendo"),
    "pergunta": ("#f59e0b", "Autoriza?"),
    "pausado": ("#9ca3af", "Pausado"),
    "erro": ("#ef4444", "Problema"),
}
RESULTADO = {
    "done": "Feito", "unverified": "Feito, mas não consegui conferir", "asked": "Preciso de uma resposta sua",
    "stopped": "Parado", "error": "Não deu certo; tente de novo", "max_turns": "Parei: muitos passos",
    "timeout": "Parei: demorou demais", "stuck": "Parei: não consegui avançar",
    "ignorado": 'Achei que não era comigo. Comece com "Freefall" ou ligue o ⚡',
}  # fmt: skip


class Popup:
    L, A, P = 520, 64, 158  # largura, altura da barra e do painel

    def __init__(self, real: bool):
        self.tecla = nome_tecla()
        self.estado, self.recado, self.recado_fim, self.recado_ate = "carregando", "", "", 0.0
        self.aberto, self.usos = False, {}
        self.raiz = r = tk.Tk()
        r.title("Freefall")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=FUNDO)
        x = (r.winfo_screenwidth() - self.L) // 2
        r.geometry(f"{self.L}x{self.A}+{x}+{r.winfo_screenheight() - self.A - 70}")
        self.painel = tk.Frame(r, bg=FUNDO, width=self.L, height=self.P)
        self.barra = b = tk.Frame(r, bg=FUNDO, width=self.L, height=self.A)
        b.place(x=0, y=0)
        self.ponto = tk.Label(b, text="●", bg=FUNDO, font=("Segoe UI", 16))
        self.ponto.place(x=12, y=14)
        self.titulo = tk.Label(b, bg=FUNDO, fg=TEXTO, font=("Segoe UI Semibold", 11), anchor="w")
        self.titulo.place(x=42, y=8, width=190)
        self.linha = tk.Label(b, bg=FUNDO, fg=FRACO, font=("Segoe UI", 9), anchor="w")
        self.linha.place(x=42, y=34, width=465)
        self.fonte = tkfont.Font(root=r, font=self.linha["font"])
        # A assinatura em uso (é ela que recebe a tela). Um clique abre o painel.
        self.motor = tk.Label(b, bg=FUNDO, fg=AZUL, font=("Segoe UI", 9), anchor="e", cursor="hand2")
        self.motor.place(x=196, y=9, width=150)
        self.motor.bind("<Button-1>", lambda e: self.abre_painel())
        tk.Label(b, text="REAL" if real else "SIMULADO", bg=FUNDO, fg="#f87171" if real else "#4ade80",
                 font=("Segoe UI Semibold", 8)).place(x=352, y=11)  # fmt: skip
        self.raio = self.botao(414, "⚡", lambda: muda_modo(not ligeiro.is_set()))
        self.botao(450, "⏯", alterna_pausa)
        self.botao(484, "✕", self.sair)
        for w in (r, b, self.painel, self.ponto, self.titulo, self.linha):
            w.bind("<Button-1>", lambda e: setattr(self, "pega", (e.x_root - r.winfo_x(), e.y_root - r.winfo_y())))
            w.bind("<B1-Motion>", lambda e: r.geometry(f"+{e.x_root - self.pega[0]}+{e.y_root - self.pega[1]}"))
        self.monta_painel()
        r.update_idletasks()
        self.u32 = ctypes.WinDLL("user32")
        self.u32.GetParent.restype = wintypes.HWND
        self.u32.GetParent.argtypes = [wintypes.HWND]
        for f in ("GetWindowLongW", "SetWindowLongW", "SetWindowDisplayAffinity"):
            getattr(self.u32, f).argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long][: 3 if f[0] == "S" and "Long" in f else 2]
        self.h = self.u32.GetParent(r.winfo_id()) or r.winfo_id()
        # 0x11: invisível nas capturas, para o modelo não ver nem clicar no pop-up.
        self.fora_da_captura = bool(self.u32.SetWindowDisplayAffinity(self.h, 0x11))
        self.atravessa(False)
        self.mostra()
        r.after(50, self.atualiza)

    def botao(self, x: int, texto: str, acao) -> tk.Label:
        b = tk.Label(self.barra, text=texto, bg=FUNDO, fg=FRACO, font=("Segoe UI Symbol", 11), cursor="hand2")
        b.place(x=x, y=6, width=28)
        b.bind("<Button-1>", lambda e: acao())
        return b

    # ------------------------------------------------------------ painel
    def monta_painel(self) -> None:
        def rotulo(x, y, largura, texto="", acao=None, cor=FRACO):
            w = tk.Label(self.painel, text=texto, bg=FUNDO, fg=cor, font=("Segoe UI", 9), anchor="w", cursor="hand2" if acao else "")
            w.place(x=x, y=y, width=largura)
            if acao:
                w.bind("<Button-1>", lambda e: acao())
            return w

        rotulo(112, 8, 200, "mais rápido  →  mais forte")
        rotulo(312, 8, 200, "Já usado do seu plano")
        self.empresas, self.modelos, self.consumo = {}, {}, {}
        for i, (empresa, modelos) in enumerate(motores.MODELOS.items()):
            y = 32 + 24 * i
            self.empresas[empresa] = rotulo(14, y, 96, motores.NOMES[empresa], lambda e=empresa: usa_empresa(e))
            for n, (nome, id) in enumerate(modelos):
                self.modelos[f"{empresa}:{id}"] = rotulo(112 + 64 * n, y, 62, nome, lambda e=empresa, n=n: usa_modelo(e, n))
            self.consumo[empresa] = rotulo(312, y, 200)
        self.leitura = rotulo(14, 122, 260, acao=lambda: liga_leitura(not lendo.is_set()))
        self.voz = rotulo(278, 122, 234, acao=troca_voz)

    def abre_painel(self) -> None:
        """O painel aparece acima da barra, que não sai do lugar."""
        r, self.aberto = self.raiz, not self.aberto
        y = r.winfo_y() + (-self.P if self.aberto else self.P)
        r.geometry(f"{self.L}x{self.A + (self.P if self.aberto else 0)}+{r.winfo_x()}+{max(0, y)}")
        self.barra.place(y=self.P if self.aberto else 0)
        if self.aberto:
            self.painel.place(x=0, y=0)
            em_uso = [split_spec(m)[0] for m in rodizio.ordem] if rodizio else []
            for e in motores.MODELOS:
                self.usos[e] = self.usos.get(e, "consultando...") if e in em_uso else "não está em uso"
            uso.consulta(em_uso, lambda e, texto: avisos.put(("uso", (e, texto))))
        else:
            self.painel.place_forget()

    def mostra_painel(self) -> None:
        ordem = rodizio.ordem if rodizio else []
        atual = rodizio.atual if rodizio else ""
        for empresa, w in self.empresas.items():
            w.config(text=("● " if atual.startswith(empresa + ":") else "○ ") + motores.NOMES[empresa],
                     fg=TEXTO if atual.startswith(empresa + ":") else FRACO)  # fmt: skip
            self.consumo[empresa].config(text=self.usos.get(empresa, ""))
        for espec, w in self.modelos.items():
            w.config(fg=AZUL if espec in ordem else FRACO, font=("Segoe UI Semibold" if espec in ordem else "Segoe UI", 9))
        self.leitura.config(text=f"Ler cartões do Anki: {'LIGADO' if lendo.is_set() else 'desligado'}", fg=AZUL if lendo.is_set() else FRACO)
        self.voz.config(text=f"Voz: {voz.nome} ⇄  (Microsoft, online)")

    def atravessa(self, sim: bool) -> None:
        """Nunca toma o foco. Durante a tarefa, cliques passam através dele."""
        estilo = self.u32.GetWindowLongW(self.h, -20) | 0x08000000 | 0x80 | 0x80000
        self.u32.SetWindowLongW(self.h, -20, estilo | 0x20 if sim else estilo & ~0x20)
        self.raiz.attributes("-alpha", 0.99)

    def recebe(self, tipo: str, texto: str) -> None:
        if tipo == "motor":
            self.motor.config(text=f"{texto} ▴")
        elif tipo == "uso":
            self.usos[texto[0]] = texto[1]
        elif tipo == "ignorado":
            if self.estado == "ouvindo":
                self.recado, self.recado_fim = f'Ouvi "{texto}', '". Se for pedido, comece com "Freefall"'
                self.recado_ate = time.monotonic() + 4
        elif tipo in ("fala", "resultado"):
            if tipo == "resultado":
                if self.recado and time.monotonic() < self.recado_ate:
                    return  # a resposta falada vale mais que "Feito"
                texto = RESULTADO.get(texto, "Terminei")
            self.recado, self.recado_fim, self.recado_ate = texto, "", time.monotonic() + (12 if tipo == "fala" else 5)
        elif not (pausado.is_set() and tipo in ("ouvindo", "fazendo", "carregando")):
            self.estado, self.detalhe = tipo, texto
            self.atravessa(tipo == "fazendo")

    detalhe = ""

    def cabe(self, texto: str, fim: str = "") -> str:
        """Encurta o texto até caber na linha, sem cortar o fim (é nele que
        aparece a tecla que autoriza)."""
        largura = lambda t: self.fonte.measure(t + fim)  # noqa: E731
        if largura(texto) > 460:
            while texto and largura(texto + "...") > 460:
                texto = texto[:-1]
            texto += "..."
        return texto + fim

    def mostra(self) -> None:
        cor, titulo = VISUAL[self.estado]
        if self.estado == "pergunta":
            linha = self.cabe(self.detalhe, f"   |   {self.tecla} = sim")
        elif self.recado and time.monotonic() < self.recado_ate:
            linha = self.cabe(self.recado, self.recado_fim)
        elif self.estado == "ouvindo" and anki.na_frente():
            linha = f'Diga: "Mostrar resposta", "Errei", "Clica em bom"   |   {self.tecla} pausa'
        elif self.estado == "ouvindo":
            linha = f'Diga: "Abra a calculadora"   |   {self.tecla} pausa'
        elif self.estado == "pausado":
            linha = f"Microfone desligado. Toque {self.tecla} para voltar a ouvir"
        else:
            linha = self.cabe(self.detalhe)
        rapido = ligeiro.is_set()
        self.ponto.config(fg=cor)
        self.titulo.config(text=titulo + (" (rápido)" if rapido and self.estado == "ouvindo" else ""))
        self.linha.config(text=linha)
        self.raio.config(fg=RAIO if rapido else FRACO)
        if self.aberto:
            self.mostra_painel()

    def atualiza(self) -> None:
        try:
            while True:
                self.recebe(*avisos.get_nowait())
        except queue.Empty:
            pass
        self.mostra()
        self.raiz.after(50, self.atualiza)

    def sair(self) -> None:
        pausado.set()
        voz.fecha()
        if cerebro is not None:
            cerebro.killswitch.trigger("fechado")  # solta teclas e botões presos
        self.raiz.withdraw()
        threading.Thread(target=motores.encerra, args=(cerebro,), daemon=True).start()
        self.raiz.after(1500, lambda: (sys.stdout.flush(), os._exit(0)))


def main() -> int:
    global real
    real = "--real" in sys.argv
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = k32.CreateMutexW(None, False, "FreefallVozPopup")
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "O Freefall já está aberto. Feche o pop-up antes de abrir outro.", "Freefall", 0x40)
        return 1
    registro = Registro(open(AQUI / "ultimo.log", "w", encoding="utf-8", errors="replace"))
    sys.stdout = sys.stderr = registro
    os.chdir(AQUI)
    if "--pausado" in sys.argv:
        pausado.set()
    instala()
    atalhos.prepara()
    le_ajustes()
    popup = Popup(real)
    if not popup.fora_da_captura:
        print("aviso: o pop-up aparece nas capturas de tela")
    threading.Thread(target=vigia_tecla, args=(TECLAS[popup.tecla],), daemon=True).start()
    threading.Thread(target=ciclo, args=(real, registro), daemon=True).start()
    threading.Thread(target=acompanha, daemon=True).start()
    popup.raiz.mainloop()
    return 0 if trava else 1


if __name__ == "__main__":
    raise SystemExit(main())
