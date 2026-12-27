"""Pop-up do Freefall: abre já ouvindo e executa os pedidos falados.

Tecla única (padrão: Ctrl direito): pausa e retoma; quando há uma pergunta
de risco na tela, autoriza. Quem decide os passos são as assinaturas da pessoa
(motores.py). Não altera o código original do Freefall: só troca partes dele
na memória.
"""
import asyncio
import ctypes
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
from pathlib import Path

import freefall.cli as cli
import freefall.safety as safety
from freefall.act import interrupt_win as win
from freefall.audio import local_speech
from freefall.audio.voice import VoicePipeline

import juizo
import motores

AQUI = Path(__file__).resolve().parent
VOZ = "parakeet:v3"
ESPERA_AUTORIZACAO_S = 20
TOQUE_MAX_S = 0.7
TECLAS = {"ctrl direito": 0xA3, "insert": 0x2D, "pause": 0x13, "scroll lock": 0x91, "menu": 0x5D}
INJETADA = 0x10  # LLKHF_INJECTED: tecla criada por programa, não pela pessoa

cerebro = None  # Brain do pedido atual
pendente = ""  # pedido a repetir porque a assinatura falhou antes de agir
pausado = threading.Event()
perguntando = threading.Event()
autorizado = threading.Event()
trocou = threading.Event()  # a pessoa escolheu outra assinatura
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
    else:
        alterna_pausa()


def alterna_pausa() -> None:
    if pausado.is_set():
        pausado.clear()
        avisos.put(("ouvindo", ""))
    else:
        pausado.set()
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


# --------------------------------------------------------------------- voz
_voz_original = cli._voice_start


async def dirigida(self, texto: str, partial: bool = False):
    """É comigo? Decidido neste computador: conversa não é enviada a ninguém."""
    if partial:
        return 0.0, 0.0
    if not juizo.e_pedido(texto):
        avisos.put(("ignorado", texto))
        return 0.0, 0.0
    return 1.0, 0.0


async def voz_continua(args, cfg, decider, brain, out):
    """Ouve até chegar um pedido, uma pausa, uma troca ou Esc duas vezes."""
    global cerebro, pendente
    cerebro, brain._voice_task = brain, None
    # Enquanto só ouve, usar o mouse ou o teclado não interrompe nada.
    brain.interrupt = lambda *a, **k: None
    brain.aquece()
    texto, pendente = pendente, ""
    tarefa = None if texto else asyncio.create_task(_voz_original(args, cfg, decider, brain, out))
    try:
        if tarefa:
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


def troca_motor() -> None:
    """Clique no nome da assinatura: usa a próxima e lembra da escolha."""
    if rodizio is None or len(rodizio.ordem) < 2:
        return
    rodizio.passa()
    rodizio.falhas = 0
    motores.salva_ordem(rodizio.ordem[rodizio.i:] + rodizio.ordem[: rodizio.i])
    avisos.put(("motor", motores.nome(rodizio.atual)))
    avisos.put(("carregando", ""))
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
    avisos.put(("motor", motores.nome(rodizio.atual)))
    if rodizio.atual.startswith("chatgpt:"):  # adianta enquanto a voz carrega
        threading.Thread(target=lambda: tenta(motores.comando_chatgpt), daemon=True).start()
    local_speech._run(VOZ, None)
    if pausado.is_set():
        avisos.put(("pausado", ""))
    while True:
        if pausado.is_set():
            time.sleep(0.05)
            continue
        trocou.clear()
        motor, inicio, codigo = rodizio.atual, time.monotonic(), 0
        cerebro, registro.erro = None, ""
        avisos.put(("motor", motores.nome(motor)))
        if (erro := tenta(lambda: motores.prepara(motor))) is None:
            erro = tenta(lambda: cli.main(argumentos(motor, real)))
            codigo = 2 if isinstance(erro, BaseException) else erro
            erro = registro.erro
        registro.flush()
        if not erro:
            rodizio.deu_certo()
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
FUNDO, TEXTO, FRACO = "#1b1d23", "#f3f4f6", "#9ca3af"
VISUAL = {
    "carregando": ("#9ca3af", "Carregando..."),
    "ouvindo": ("#22c55e", "Ouvindo"),
    "fazendo": ("#3b82f6", "Fazendo"),
    "pergunta": ("#f59e0b", "Autoriza?"),
    "pausado": ("#9ca3af", "Pausado (sem microfone)"),
    "erro": ("#ef4444", "Problema"),
}
RESULTADO = {
    "done": "Feito", "unverified": "Feito, mas não consegui conferir", "asked": "Preciso de uma resposta sua",
    "stopped": "Parado", "error": "Não deu certo; tente de novo", "max_turns": "Parei: muitos passos",
    "timeout": "Parei: demorou demais", "stuck": "Parei: não consegui avançar",
    "ignorado": 'Achei que não era comigo. Comece com "Freefall"',
}  # fmt: skip


class Popup:
    L, A = 470, 64

    def __init__(self, real: bool):
        self.tecla = nome_tecla()
        self.estado, self.recado, self.recado_fim, self.recado_ate = "carregando", "", "", 0.0
        self.raiz = r = tk.Tk()
        r.title("Freefall")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=FUNDO)
        x = (r.winfo_screenwidth() - self.L) // 2
        r.geometry(f"{self.L}x{self.A}+{x}+{r.winfo_screenheight() - self.A - 70}")
        self.ponto = tk.Label(r, text="●", bg=FUNDO, font=("Segoe UI", 16))
        self.ponto.place(x=12, y=14)
        self.titulo = tk.Label(r, bg=FUNDO, fg=TEXTO, font=("Segoe UI Semibold", 11), anchor="w")
        self.titulo.place(x=42, y=8, width=200)
        self.linha = tk.Label(r, bg=FUNDO, fg=FRACO, font=("Segoe UI", 9), anchor="w")
        self.linha.place(x=42, y=34, width=415)
        self.fonte = tkfont.Font(root=r, font=self.linha["font"])
        tk.Label(r, text="REAL" if real else "SIMULADO", bg=FUNDO, fg="#f87171" if real else "#4ade80",
                 font=("Segoe UI Semibold", 8)).place(x=342, y=11)  # fmt: skip
        # A assinatura em uso (é ela que recebe a tela). Um clique troca.
        self.motor = tk.Label(r, bg=FUNDO, fg="#93c5fd", font=("Segoe UI", 9), anchor="e", cursor="hand2")
        self.motor.place(x=234, y=9, width=100)
        self.motor.bind("<Button-1>", lambda e: troca_motor())
        self.botao(406, "⏯", alterna_pausa)
        self.botao(434, "✕", self.sair)
        for w in (r, self.ponto, self.titulo, self.linha):
            w.bind("<Button-1>", lambda e: setattr(self, "pega", (e.x_root - r.winfo_x(), e.y_root - r.winfo_y())))
            w.bind("<B1-Motion>", lambda e: r.geometry(f"+{e.x_root - self.pega[0]}+{e.y_root - self.pega[1]}"))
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

    def botao(self, x: int, texto: str, acao) -> None:
        b = tk.Label(self.raiz, text=texto, bg=FUNDO, fg=FRACO, font=("Segoe UI Symbol", 11), cursor="hand2")
        b.place(x=x, y=6, width=26)
        b.bind("<Button-1>", lambda e: acao())

    def atravessa(self, sim: bool) -> None:
        """Nunca toma o foco. Durante a tarefa, cliques passam através dele."""
        estilo = self.u32.GetWindowLongW(self.h, -20) | 0x08000000 | 0x80 | 0x80000
        self.u32.SetWindowLongW(self.h, -20, estilo | 0x20 if sim else estilo & ~0x20)
        self.raiz.attributes("-alpha", 0.99)

    def recebe(self, tipo: str, texto: str) -> None:
        if tipo == "motor":
            self.motor.config(text=f"{texto} ⇄")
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
        if largura(texto) > 410:
            while texto and largura(texto + "...") > 410:
                texto = texto[:-1]
            texto += "..."
        return texto + fim

    def mostra(self) -> None:
        cor, titulo = VISUAL[self.estado]
        if self.estado == "pergunta":
            linha = self.cabe(self.detalhe, f"   |   {self.tecla} = sim")
        elif self.recado and time.monotonic() < self.recado_ate:
            linha = self.cabe(self.recado, self.recado_fim)
        elif self.estado == "ouvindo":
            linha = f'Diga: "Abra a calculadora"   |   {self.tecla} pausa'
        elif self.estado == "pausado":
            linha = f"Toque {self.tecla} para voltar a ouvir"
        else:
            linha = self.cabe(self.detalhe)
        self.ponto.config(fg=cor)
        self.titulo.config(text=titulo)
        self.linha.config(text=linha)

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
        if cerebro is not None:
            cerebro.killswitch.trigger("fechado")  # solta teclas e botões presos
        self.raiz.withdraw()
        threading.Thread(target=motores.encerra, args=(cerebro,), daemon=True).start()
        self.raiz.after(1500, lambda: (sys.stdout.flush(), os._exit(0)))


def main() -> int:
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
    popup = Popup(real)
    if not popup.fora_da_captura:
        print("aviso: o pop-up aparece nas capturas de tela")
    threading.Thread(target=vigia_tecla, args=(TECLAS[popup.tecla],), daemon=True).start()
    threading.Thread(target=ciclo, args=(real, registro), daemon=True).start()
    popup.raiz.mainloop()
    return 0 if trava else 1


if __name__ == "__main__":
    raise SystemExit(main())
