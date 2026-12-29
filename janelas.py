"""Age no Windows sem IA: teclas, texto, rolagem, janelas, abas, pastas e
cliques em botões que estão na tela. Quem entende a frase é comandos.py."""
import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from freefall.act.events import HeldState, OSEvent, plan_events
from freefall.act.windows import WindowsBackend
from freefall.commands import parse_line

import atalhos
import comandos
import juizo
from olho import Alvo, Olho, da_janela

NAVEGADORES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
# Como a pessoa chama o que o Windows conhece por outro nome.
APELIDOS = {
    "chrome.exe": "google chrome navegador", "msedge.exe": "microsoft edge navegador", "firefox.exe": "firefox navegador", "winword.exe": "word",
    "excel.exe": "excel planilha", "powerpnt.exe": "powerpoint", "explorer.exe": "explorador de arquivos", "windowsterminal.exe": "terminal",
    "code.exe": "vs code visual studio code", "applicationframehost.exe": "", "notepad.exe": "bloco de notas",
}  # fmt: skip
CRUAS = {"midia+proxima": (0xB0,), "midia+anterior": (0xB1,), "win+print": (0x5B, 0x2C)}  # fora da gramática do Freefall
_u32, _dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
_u32.GetForegroundWindow.restype = _u32.WindowFromPoint.restype = _u32.GetAncestor.restype = wintypes.HWND
_u32.WindowFromPoint.argtypes, _u32.GetAncestor.argtypes = [wintypes.POINT], [wintypes.HWND, wintypes.UINT]
for _f in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "BringWindowToTop", "GetWindowTextLengthW"):
    getattr(_u32, _f).argtypes = [wintypes.HWND]
_u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
_u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.GetWindowRect.argtypes = [wintypes.HWND, wintypes.LPRECT]
_u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
_u32.MonitorFromWindow.argtypes, _u32.MonitorFromWindow.restype = [wintypes.HWND, wintypes.DWORD], wintypes.HMONITOR
_u32.MonitorFromPoint.argtypes, _u32.MonitorFromPoint.restype = [wintypes.POINT, wintypes.DWORD], wintypes.HMONITOR
_u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, wintypes.LPVOID]
_u32.GetWindowPlacement.argtypes = _u32.SetWindowPlacement.argtypes = [wintypes.HWND, wintypes.LPVOID]
_u32.IsZoomed.argtypes, _u32.ShowWindowAsync.argtypes = [wintypes.HWND], [wintypes.HWND, ctypes.c_int]
_dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD]
olho = Olho()


# ------------------------------------------------------------ teclas e texto
def linha(comando: str) -> None:
    """Executa uma linha da gramática do Freefall: press ctrl+t, type "oi"."""
    maos = WindowsBackend()
    for evento in plan_events(parse_line(comando), None, HeldState()):
        maos.post(evento)


def aperta(teclas: str) -> None:
    """Uma ou mais combinações, separadas por espaço."""
    for combinacao in teclas.split(" "):
        if combinacao in CRUAS:
            for solta in (0, 2):
                for vk in CRUAS[combinacao][:: -1 if solta else 1]:
                    _u32.keybd_event(vk, 0, solta | 1, 0)
        else:
            linha(f"press {combinacao}")
        time.sleep(0.03)


def digita(texto: str) -> bool:
    """Escreve onde está o cursor. False se ele não está em um campo de texto."""
    alvo = olho.foco()
    if alvo is None or not alvo.texto or alvo.senha or alvo.programa in juizo.TERMINAIS:
        return False
    WindowsBackend().post(OSEvent("unicode", text=texto))
    return True


def rola(sentido: int, quanto: int) -> None:
    """Gira a roda do mouse sobre a janela em uso, um dente de cada vez."""
    area, ponto = wintypes.RECT(), wintypes.POINT()
    _u32.GetWindowRect(_u32.GetForegroundWindow(), ctypes.byref(area))
    _u32.GetCursorPos(ctypes.byref(ponto))
    maos = WindowsBackend()
    if not (area.left <= ponto.x < area.right and area.top <= ponto.y < area.bottom):
        maos.post(OSEvent("mouse_move", x=(area.left + area.right) // 2, y=(area.top + area.bottom) // 2))
    for _ in range(quanto):
        maos.post(OSEvent("scroll", dy=-sentido))
        time.sleep(0.012)


# ------------------------------------------------------------------ janelas
def _titulo(h) -> str:
    texto = ctypes.create_unicode_buffer(400)
    _u32.GetWindowTextW(h, texto, 400)
    return texto.value


def lista() -> list[tuple[int, str, str]]:
    """(janela, título, programa) do que está aberto, da mais recente à mais antiga."""
    achadas, eu, pid, oculta = [], os.getpid(), wintypes.DWORD(), ctypes.c_int()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def ve(h, _):
        if not _u32.IsWindowVisible(h) or not _titulo(h) or _u32.GetWindowLongW(h, -20) & 0x80:
            return True
        _dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(oculta), 4)  # em outra área de trabalho, ou app suspenso
        _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if not oculta.value and pid.value != eu and _titulo(h) != "Program Manager":
            achadas.append((h, _titulo(h), da_janela(h)))
        return True

    _u32.EnumWindows(ve, 0)
    return achadas


def _palavras(texto: str) -> list[str]:
    return atalhos.limpa(texto).split()


def combina(nome: str, titulo: str, programa: str) -> int:
    """Quanto a janela combina com o nome falado: 0 não, 2 é o programa."""
    ditas = _palavras(nome)
    if not ditas:
        return 0
    do_programa = f"{programa.removesuffix('.exe')} {APELIDOS.get(programa, '')}".split()
    if all(p in do_programa for p in ditas) and ditas != ["google"]:  # "fecha o Google" é o site, não o Chrome
        return 2
    return int(all(p in _palavras(titulo) for p in ditas))


def acha(nome: str) -> int:
    """A janela mais recente com esse nome, ou a que está em uso se vazio. A
    área de trabalho não conta: fechá-la abre a tela de desligar o computador."""
    abertas = lista()
    if not nome:
        em_uso = _u32.GetForegroundWindow()
        return em_uso if any(h == em_uso for h, _, _ in abertas) else 0
    notas = [(combina(nome, t, p), -i, h) for i, (h, t, p) in enumerate(abertas)]
    nota, _, h = max(notas, default=(0, 0, 0))
    return h if nota else 0


def traz(h: int) -> bool:
    """Põe a janela na frente. O Windows só deixa quem recebeu a última tecla
    fazer isso, então este programa se liga por um instante à janela em uso."""
    k32 = ctypes.WinDLL("kernel32")
    _u32.ShowWindow(h, 9 if _u32.IsIconic(h) else 5)
    eu = k32.GetCurrentThreadId()
    outras = {_u32.GetWindowThreadProcessId(x, None) for x in (_u32.GetForegroundWindow(), h) if x} - {0, eu}
    ligadas = [o for o in outras if _u32.AttachThreadInput(eu, o, True)]
    try:
        _u32.BringWindowToTop(h)
        _u32.SetForegroundWindow(h)
        if _u32.GetForegroundWindow() != h:
            for ordem in (-1, -2):  # sobe por cima de todas e volta ao normal
                _u32.SetWindowPos(h, ordem, 0, 0, 0, 0, 0x43)
            _u32.SetForegroundWindow(h)
    finally:
        for o in ligadas:
            _u32.AttachThreadInput(eu, o, False)
    return _u32.GetForegroundWindow() == h


# ------------------------------------------- uma janela ao lado do painel
class _Lugar(ctypes.Structure):  # WINDOWPLACEMENT
    _fields_ = [("tamanho", wintypes.UINT), ("sinais", wintypes.UINT), ("mostra", wintypes.UINT), ("minimizada", wintypes.POINT),
                ("maximizada", wintypes.POINT), ("normal", wintypes.RECT)]  # fmt: skip


class _Monitor(ctypes.Structure):  # MONITORINFO
    _fields_ = [("tamanho", wintypes.DWORD), ("inteiro", wintypes.RECT), ("util", wintypes.RECT), ("sinais", wintypes.DWORD)]


def _lados(r: wintypes.RECT) -> tuple[int, int, int, int]:
    return r.left, r.top, r.right, r.bottom


def area_do_ponto(x: int = 0, y: int = 0) -> tuple[int, int, int, int]:
    """O mesmo que `area_util`, para a tela mais perto do ponto. (0, 0) é sempre a principal."""
    m = _Monitor(ctypes.sizeof(_Monitor))
    _u32.GetMonitorInfoW(_u32.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(m))
    return _lados(m.util)


def area_util(h: int = 0) -> tuple[int, int, int, int]:
    """A tela em que a janela está, sem a barra de tarefas: esquerda, topo, direita e base."""
    m = _Monitor(ctypes.sizeof(_Monitor))
    if not _u32.GetMonitorInfoW(_u32.MonitorFromWindow(h, 1), ctypes.byref(m)):  # 1: a tela principal, se não estiver em nenhuma
        _u32.GetMonitorInfoW(_u32.MonitorFromWindow(0, 1), ctypes.byref(m))  # a janela acabou de fechar
    return _lados(m.util)


def _onde(h: int) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    _u32.GetWindowRect(h, ctypes.byref(r))
    return _lados(r)


def _move(h: int, esquerda: int, topo: int, direita: int, base: int) -> None:
    _u32.SetWindowPos(h, None, esquerda, topo, direita - esquerda, base - topo, 0x4014)  # sem tomar o foco, sem mudar a ordem, sem esperar


class Encosto:
    """Deixa uma janela só na parte da tela que sobra ao lado do painel e, no fim, devolve como estava."""

    ESPERA_S = 0.6

    def __init__(self):
        self.h, self.antes, self.posta = 0, None, ()

    def encosta(self, h: int, ate: int) -> None:
        """A janela passa a ir da esquerda da tela até `ate`."""
        if self.h != h:
            self.devolve()
            self.antes = _Lugar(ctypes.sizeof(_Lugar))
            _u32.GetWindowPlacement(h, ctypes.byref(self.antes))
            self.h, self.maximizada, self.era = h, bool(_u32.IsZoomed(h)), _onde(h)
        if _u32.IsIconic(h) or _u32.IsZoomed(h):
            _u32.ShowWindowAsync(h, 9 if _u32.IsIconic(h) else 4)  # 4: volta ao tamanho normal sem tomar o foco
            self._espera(lambda: not (_u32.IsIconic(h) or _u32.IsZoomed(h)))
        # O Windows conta na janela uma borda invisível de 7 pontos: sem ela, sobrariam frestas.
        visivel, (e, t, d, b) = wintypes.RECT(), _onde(h)
        _dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(visivel), ctypes.sizeof(visivel))
        ve, vt, vd, vb = _lados(visivel) if visivel.right else (e, t, d, b)
        esquerda, topo, _, base = area_util(h)
        self.posta = (esquerda - (ve - e), topo - (vt - t), ate + d - vd, base + b - vb)
        _move(h, *self.posta)
        self._espera(lambda: _onde(h) == self.posta)
        self.posta = _onde(h)  # a janela pode ter um tamanho mínimo

    def devolve(self) -> None:
        """Se a pessoa já mexeu na janela, fica como ela deixou."""
        h, self.h = self.h, 0
        if not h or _onde(h) != self.posta or _u32.IsIconic(h):
            return
        if not self.maximizada:
            return _move(h, *self.era)
        em_uso = _u32.GetForegroundWindow()
        _u32.SetWindowPlacement(h, ctypes.byref(self.antes))
        if em_uso and em_uso != h and _u32.GetForegroundWindow() == h:
            traz(em_uso)  # maximizar traz para a frente

    def _espera(self, pronto) -> None:
        fim = time.monotonic() + self.ESPERA_S
        while not pronto() and time.monotonic() < fim:
            time.sleep(0.01)


# O Edge escreve também quantas abas há e o nome do perfil.
_NAVEGADOR = re.compile(r"(?: e mais \d+ p[^-—]*)?(?: - [^-–—]*)? [-–—] Microsoft\W+Edge\b| [-–—] (?:Google Chrome|Mozilla Firefox|Brave|Opera)\b")


def _pagina(titulo: str) -> str:
    """ "sepse - Pesquisa Google - Google Chrome" -> "sepse - Pesquisa Google" """
    return _NAVEGADOR.split(titulo)[0]


def mostra_aba(nome: str) -> int:
    """Leva o navegador à aba com esse nome. Devolve a janela dele, ou 0."""
    navegadores = [(h, t) for h, t, programa in lista() if programa in NAVEGADORES]
    for h, titulo in navegadores:
        if combina(nome, _pagina(titulo), ""):
            return h  # já é a aba que está aparecendo
    for h, _ in navegadores:
        if olho.aba(h, lambda t: combina(nome, t, "") == 1):
            fim = time.monotonic() + 2
            while time.monotonic() < fim:
                if combina(nome, _pagina(_titulo(h)), ""):
                    return h
                time.sleep(0.03)
    return 0


def fecha_aba(nome: str) -> str:
    """Fecha só a aba com esse nome e volta à janela de antes."""
    antes, h = _u32.GetForegroundWindow(), mostra_aba(nome)
    if not h or not traz(h):
        return f'não achei a aba "{nome}"'
    aperta("ctrl+w")
    if antes and antes != h:
        time.sleep(0.15)
        traz(antes)
    return ""


def janela(acao: str, nome: str) -> str:
    """Minimiza, maximiza, restaura ou fecha. Devolve o que impediu, ou ""."""
    if acao == "fechar a aba":
        return fecha_aba(nome)
    abertas = {h: (t, p) for h, t, p in lista()}
    if not (h := acha(nome)):
        return fecha_aba(nome) if acao == "fechar" and nome else f'não achei a janela "{nome}"'
    if acao == "fechar" and nome and abertas[h][1] in NAVEGADORES and combina(nome, *abertas[h]) == 1:
        return fecha_aba(nome)  # "fecha o YouTube" é a aba, não o navegador com todas as outras
    if acao == "fechar isto" and abertas[h][1] in NAVEGADORES:
        aperta("ctrl+w")  # sem dizer "janela", fecha só a aba: o resto do navegador fica
    elif acao.startswith("fechar"):
        _u32.PostMessageW(h, 0x10, 0, 0)  # como clicar no X: o programa ainda pergunta se quer salvar
    else:
        _u32.ShowWindow(h, {"minimizar": 6, "maximizar": 3, "restaurar": 9}[acao])
    return ""


def vai(nome: str, so_aba: bool = False) -> str:
    """Leva à janela ou à aba com esse nome. Devolve onde chegou, ou ""."""
    abertas = lista()
    if not so_aba:
        for h, titulo, programa in abertas:
            if combina(nome, titulo, programa) == 2:
                return titulo if traz(h) else ""
    if h := mostra_aba(nome):
        return f"aba {nome}" if traz(h) else ""
    if not so_aba and (h := acha(nome)):
        return _titulo(h) if traz(h) else ""
    return ""


# -------------------------------------------------- programas, sites e pastas
def abre_programa(programa: tuple[str, str]) -> str:
    """Traz a janela se ele já está aberto; se não, abre."""
    nome = _palavras(programa[0])
    for h, titulo, p in lista():
        if combina(programa[0], titulo, p) == 2 or p not in NAVEGADORES and _palavras(titulo)[-len(nome) :] == nome:
            traz(h)
            return programa[0]
    atalhos.abre(programa)
    return programa[0]


def abre_site(link: str) -> None:
    os.startfile(link)  # no navegador padrão


def abre_no_explorador(alvo: str) -> None:
    subprocess.Popen(["explorer.exe", alvo])


def abre_pasta(nome: str, alvo: str = "") -> str:
    """Abre uma pasta conhecida, ou procura uma com esse nome entre as da
    pessoa. Devolve o nome dela, ou ""."""
    if not alvo:
        casa, quer = Path.home(), _palavras(nome)
        bases = [casa / b for b in ("Documents", "Desktop", "Downloads", "OneDrive")]
        bases = [casa, *bases, *(p for b in bases[:2] if b.is_dir() for p in b.iterdir() if p.is_dir())]
        pastas = [p for b in bases if b.is_dir() for p in _pastas(b)]
        certas = [p for p in pastas if _palavras(p.name.replace("-", " ").replace("_", " ")) == quer]
        if not certas:
            return ""
        alvo, nome = str(certas[0]), certas[0].name
    abre_no_explorador(alvo)
    return nome


def _pastas(base: Path) -> list[Path]:
    try:
        return [p for p in base.iterdir() if not p.name.startswith((".", "$")) and p.is_dir()]
    except OSError:
        return []


# -------------------------------------------------- botões que estão na tela
def botao(nome: str, controles) -> object | None:
    """O único botão, link ou campo com esse nome. None se há dúvida."""
    ditas = _palavras(nome)
    for serve in (lambda p: p == ditas, lambda p: p[: len(ditas)] == ditas, lambda p: all(d in p for d in ditas)):
        certos = [c for c in controles if c.ativo and c.nome and serve(_palavras(c.nome))]
        if certos:
            lugares = {(c.meio[0] // 20, c.meio[1] // 20) for c in certos}
            return certos[0] if len(lugares) == 1 else None
    return None


def coberto(x: int, y: int) -> bool:
    """Há outra janela por cima deste ponto (como o pop-up)?"""
    return _u32.GetAncestor(_u32.WindowFromPoint(wintypes.POINT(x, y)), 2) != _u32.GetForegroundWindow()


def clica(nome: str, livre: bool = False) -> str:
    """Clica no botão com esse nome. Devolve o nome dele, ou "" se há dúvida ou
    se ele envia, apaga ou paga: aí quem cuida é a IA, que pergunta antes."""
    c = botao(nome, olho.controles())
    if c is None or not livre and juizo.perigosa(Alvo(c.nome, c.tipo)) or coberto(*c.meio):
        return ""
    maos, (x, y) = WindowsBackend(), c.meio
    for tipo in ("mouse_move", "mouse_down", "mouse_up"):
        maos.post(OSEvent(tipo, x=x, y=y, button="left"))
    return c.nome


# ------------------------------------------------------------ o "open" da IA
def abre(nome: str) -> str:
    """Programa, site, endereço, pasta ou janela pelo nome. Devolve o que abriu."""
    nome = nome.strip()
    if link := re.fullmatch(r"https?://\S+", nome) and nome or comandos.endereco(nome):
        abre_site(link)
        return link
    t = atalhos.limpa(nome)
    if t in comandos.PASTAS:
        return abre_pasta(nome, comandos.PASTAS[t])
    if achado := atalhos.programas.acha(t):
        return abre_programa(achado)
    if s := comandos.site(t):
        abre_site(s[1])
        return s[0]
    if re.match(r"[a-z]:[\\/]", nome, re.I) and os.path.isdir(nome):  # nunca um endereço de rede
        return abre_pasta(nome, nome)
    return vai(nome) or abre_pasta(nome)
