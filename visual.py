"""As janelas do pop-up: como cada uma fica na tela, qual forma aparece, onde, e o que o mouse abre.

Não sabe o que o programa faz: recebe uma Cena (o que mostrar) e avisa dos cliques pelas ações que lhe deram. Quem decide
o que mostrar é rapido.py. Cada forma desenha a si mesma (barra.py, circulo.py, painel.py, tamanhos.py e ajustes.py), com
as peças de pintura.py e as cores de tema.py.
"""
import ctypes
import functools
import math
import time
import tkinter as tk
from ctypes import wintypes
from dataclasses import dataclass, replace

import pintura
import tema

_u32 = ctypes.WinDLL("user32")


class _Entrega(ctypes.Structure):  # UPDATELAYEREDWINDOWINFO
    _fields_ = [("tamanho", wintypes.DWORD), ("tela", wintypes.HDC), ("lugar", ctypes.POINTER(wintypes.POINT)), ("medida", ctypes.POINTER(wintypes.SIZE)),
                ("origem", wintypes.HDC), ("canto", ctypes.POINTER(wintypes.POINT)), ("chave", wintypes.COLORREF), ("mescla", ctypes.c_void_p),
                ("como", wintypes.DWORD), ("so", ctypes.POINTER(wintypes.RECT))]  # fmt: skip


for _f, _args, _volta in (
    (_u32.GetParent, [wintypes.HWND], wintypes.HWND),
    (_u32.GetWindowLongW, [wintypes.HWND, ctypes.c_int], ctypes.c_long),
    (_u32.SetWindowLongW, [wintypes.HWND, ctypes.c_int, ctypes.c_long], ctypes.c_long),
    (_u32.SetWindowDisplayAffinity, [wintypes.HWND, wintypes.DWORD], wintypes.BOOL),
    (_u32.SetWindowPos, [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT], wintypes.BOOL),
    (_u32.UpdateLayeredWindowIndirect, [wintypes.HWND, ctypes.POINTER(_Entrega)], wintypes.BOOL),
):  # fmt: skip
    _f.argtypes, _f.restype = _args, _volta

FORMAS = {"círculo": "Círculo", "regular": "Regular", "grande": "Grande", "anki": "Ao lado do Anki"}
# O que cada botão secundário faz, na ordem em que aparecem.
SECUNDARIOS = {"raio": "Modo rápido: tudo o que falar é pedido", "cadeado": "Permissão total: não pergunto nada", "engrenagem": "Configurações",
               "tema": "Usar o modo {}", "tamanho": "Mudar o tamanho", "fechar": "Fechar"}  # fmt: skip
alcas: list[int] = []  # as janelas do pop-up em que se clica
sombras: list[int] = []  # as que só têm a sombra de uma delas: o clique sempre passa
passando = False  # a IA está clicando: nenhuma janela pode ficar no caminho


# --------------------------------------------------------------- as janelas
def janela(w: tk.Misc) -> int:
    """A moldura que o Windows conhece por trás da janela do Tk."""
    return _u32.GetParent(w.winfo_id()) or w.winfo_id()


def prepara(h: int, sombra: bool = False) -> bool:
    """Nunca toma o foco, não entra no Alt+Tab e não sai nas capturas de tela, para a IA não ver nem clicar no pop-up.
    False se o Windows não deixar esconder."""
    (sombras if sombra else alcas).append(h)
    atravessa(h, sombra or passando)
    return bool(_u32.SetWindowDisplayAffinity(h, 0x11))


def atravessa(h: int, sim: bool) -> None:
    """Com `sim`, os cliques passam através da janela."""
    estilo = _u32.GetWindowLongW(h, -20) | 0x08000000 | 0x80 | 0x80000
    _u32.SetWindowLongW(h, -20, estilo | 0x20 if sim else estilo & ~0x20)


def atravessa_todas(sim: bool) -> None:
    global passando
    passando = sim
    for h in list(alcas):
        atravessa(h, sim)


def _leva(h: int, folha: pintura.Superficie, x: int, y: int, so: tuple = ()) -> None:
    """O Windows passa a mostrar a folha, com o canto em (x, y). Lugar, tamanho e desenho mudam juntos: nada pisca.
    `so`: apenas este pedaço dela mudou."""
    mescla = (ctypes.c_ubyte * 4)(0, 0, 255, 1)  # a transparência é a de cada ponto
    e = _Entrega(ctypes.sizeof(_Entrega), None, ctypes.pointer(wintypes.POINT(x, y)), ctypes.pointer(wintypes.SIZE(folha.largura, folha.altura)), folha.dc,
                 ctypes.pointer(wintypes.POINT(0, 0)), 0, ctypes.cast(mescla, ctypes.c_void_p), 2, ctypes.pointer(wintypes.RECT(*so)) if so else None)  # fmt: skip
    _u32.UpdateLayeredWindowIndirect(h, ctypes.byref(e))


def _sem_moldura(w: tk.Toplevel) -> int:
    """Uma janela só com o que se desenha nela, ainda escondida."""
    w.withdraw()
    w.overrideredirect(True)
    w.attributes("-topmost", True)
    w.update_idletasks()
    return janela(w)


class Camada(tk.Toplevel):
    """Uma janela do pop-up, desenhada ponto a ponto: cantos lisos, e o clique só cai onde há desenho.

    Cada forma diz em `pinta` como é o Quadro dela. A sombra fica em outra janela, logo atrás, porque o clique nela tem de
    chegar ao programa que está embaixo."""

    tamanho = property(lambda self: self.quadro.tamanho)

    def __init__(self, mae: tk.Misc, acoes: dict | None = None, ao_passar=None, ao_pegar=None):
        """`acoes`: o que faz cada zona do Quadro. `ao_passar` recebe o nome da que está embaixo do mouse, ou "".
        `ao_pegar`: o que fazer com um clique fora delas."""
        super().__init__(mae)
        self.h = _sem_moldura(self)
        self.escondida_da_ia = prepara(self.h)
        self.acoes, self.ao_passar, self.ao_pegar = acoes or {}, ao_passar or (lambda nome: None), ao_pegar or (lambda e: None)
        self.aparece, self.mouse, self.lugar, self.nova = False, "", (0, 0, 0, 0), False
        self.vista = self.quadro = self.sinal = self.folha = self.atras = self.sombra = self.sem_sinal = None
        self.pedacos: dict[tuple, bytes] = {}  # o lugar do sinal, já com cada desenho dele
        if acoes is not None:
            self.bind("<Button-1>", self._aperta)
            self.bind("<Motion>", lambda e: self._passa(self._zona(e)))
            self.bind("<Leave>", lambda e: self._passa(""))

    # ------------------------------------------------------------- o mouse
    def _zona(self, e):
        x, y = e.x_root - self.lugar[0], e.y_root - self.lugar[1]
        return next((nome for nome, r in self.quadro.zonas.items() if dentro(x, y, r)), "")

    def _aperta(self, e) -> None:
        if zona := self._zona(e):
            self.clica(zona)
        else:
            self.ao_pegar(e)

    def _passa(self, zona) -> None:
        if zona != self.mouse:
            self.mouse = zona
            self.config(cursor="hand2" if zona else "")
            self.ao_passar(zona)

    def clica(self, zona) -> None:
        self.acoes[zona]()

    # ----------------------------------------------------------- o desenho
    def pinta(self, *vista) -> pintura.Quadro:
        raise NotImplementedError

    def mostra(self, *vista) -> None:
        """O pop-up se confere 20 vezes por segundo: só desenha de novo se mudou a cena, o botão embaixo do mouse ou o tema."""
        if (nova := (tema.atual.nome, self.mouse, *vista)) != self.vista:
            q = self.pinta(*vista)
            self.vista, self.quadro, self.nova, self.sinal = nova, q, True, None
            self.pedacos.clear()
            if q.sinal:
                x, y, lado = q.sinal[0] + q.fora, q.sinal[1] + q.fora, q.sinal[2]
                self.sem_sinal = q.im.crop((x, y, x + lado, y + lado))
            if self.mouse and self.mouse not in q.zonas:
                self._passa("")  # o botão saiu debaixo do mouse, e o Windows não avisa

    def pulsa(self, *sinal) -> None:
        """Enquanto a pessoa fala, só o sinal muda: troca-se o pedaço dele, e o resto da janela não é tocado."""
        if sinal == self.sinal:
            return
        self.sinal, fora = sinal, self.quadro.fora
        x, y, lado, d, vazado = self.quadro.sinal
        if sinal not in self.pedacos:
            pedaco = self.sem_sinal.copy()
            pedaco.alpha_composite(pintura.sinal(d, lado, *sinal, vazado=vazado))
            self.pedacos[sinal] = pintura.dados(pedaco)
        if not self.nova:
            self.folha.remenda(self.pedacos[sinal], x + fora, y + fora, lado)
            _leva(self.h, self.folha, self.lugar[0] - fora, self.lugar[1] - fora, (x + fora, y + fora, x + fora + lado, y + fora + lado))

    def coloca(self, x: int, y: int) -> None:
        """O corpo da janela em (x, y), com o desenho novo, se houver um."""
        q, lugar = self.quadro, (x, y, x + self.tamanho[0], y + self.tamanho[1])
        if not self.nova and lugar == self.lugar:
            return
        mudou, self.lugar = lugar[:2] != self.lugar[:2], lugar
        x, y = x - q.fora, y - q.fora  # o canto da imagem
        if self.nova:
            self.nova = False
            if self.folha and (self.folha.largura, self.folha.altura) != q.im.size:
                self.folha.solta()
                self.folha = None
            self.folha = self.folha or pintura.Superficie(*q.im.size)
            self.folha.poe(pintura.dados(q.im, opaca=q.sombra is None))
            if self.sinal:
                self.folha.remenda(self.pedacos[self.sinal], q.sinal[0] + q.fora, q.sinal[1] + q.fora, q.sinal[2])
            _leva(self.h, self.folha, x, y)
            if q.sombra and q.sombra is not self.sombra:
                self._sombreia(q.sombra, x, y)
                mudou = False
            q.im = q.sombra = None  # já estão na tela: não ocupam memória duas vezes
        elif mudou:
            _u32.SetWindowPos(self.h, None, x, y, 0, 0, 0x15)
        if mudou and self.atras:
            _u32.SetWindowPos(self.atras, None, x, y, 0, 0, 0x15)

    def _sombreia(self, im, x: int, y: int) -> None:
        if self.atras is None:
            self.atras = _sem_moldura(tk.Toplevel(self))
            prepara(self.atras, sombra=True)
            if self.aparece:
                self.na_tela(True)
        self.sombra, folha = im, pintura.Superficie(*im.size)
        folha.poe(pintura.dados(im))
        _leva(self.atras, folha, x, y)
        folha.solta()

    def aparecer(self, sim: bool) -> None:
        if sim != self.aparece:
            self.aparece = sim
            if not sim:
                self._passa("")  # some debaixo do mouse, e o Windows não avisa que ele saiu
            self.na_tela(sim)

    def na_tela(self, sim: bool) -> None:
        """Na frente de todas, com a sombra logo atrás e sem tomar o foco."""
        for h, depois_de in ((self.h, -1), (self.atras, self.h)):
            if h:
                _u32.SetWindowPos(h, depois_de, 0, 0, 0, 0, 0x53 if sim else 0x97)


# ------------------------------------------------------------------ medidas
def prende(x: int, y: int, largura: int, altura: int, area: tuple) -> tuple[int, int]:
    """O lugar mais perto deste em que a janela cabe inteira na tela."""
    return max(area[0], min(x, area[2] - largura)), max(area[1], min(y, area[3] - altura))


def perto(de: tuple, largura: int, altura: int, area: tuple, ao_lado: bool = False, folga: int = 8) -> tuple[int, int]:
    """Onde abrir uma janela junto de outra sem cobri-la: acima, alinhada à direita (é onde ficam os botões), ou abaixo, se
    não couber. `ao_lado`: no lado com mais tela."""
    x0, y0, x1, y1 = de
    if ao_lado:
        x = x0 - folga - largura if x0 - area[0] > area[2] - x1 else x1 + folga
        return prende(x, (y0 + y1 - altura) // 2, largura, altura, area)
    y = y0 - folga - altura
    return prende(x1 - largura, y if y >= area[1] else y1 + folga, largura, altura, area)


def junta(*lugares: tuple) -> tuple:
    return (*(min(r[i] for r in lugares) for i in (0, 1)), *(max(r[i] for r in lugares) for i in (2, 3)))


def dentro(x: int, y: int, r: tuple) -> bool:
    return r[0] <= x < r[2] and r[1] <= y < r[3]


LARGURA_DO_PAINEL = 720


def largura_do_painel(area: tuple) -> int:
    """O que sobra do Anki, que precisa de 1200 pontos para o cartão não mudar."""
    return min(LARGURA_DO_PAINEL, max(440, area[2] - area[0] - 1200))


@dataclass(frozen=True)
class Cena:
    """O que o pop-up tem a mostrar agora, seja qual for o tamanho."""

    estado: str  # carregando, ouvindo, fazendo, pergunta, pausado ou erro
    titulo: str
    modo: str = "cuidadoso"
    nota: str = ""  # a do cartão, se a fala trouxe uma
    texto: str = ""  # o que há para ler
    fim: str = ""  # em letra menor e nunca cortado: a tecla que autoriza, o que fazer
    apoio: str = ""  # uma linha discreta: dica, o que está sendo ouvido ou feito
    do_fim: bool = False  # do apoio, o que importa são as últimas palavras
    motor: str = ""
    fast: bool = False
    ajustes: bool = False  # a janela de ajustes está aberta
    falar: bool = False  # as falas saem em voz alta
    ouvi: str = ""  # daqui para baixo, só o painel do Anki usa
    antes: tuple = ()  # (nota, texto) das falas anteriores, da mais nova para a mais velha
    velha: bool = False  # o texto já foi mostrado há algum tempo
    escolhendo: bool = False  # a escolha do tamanho está aberta (quem preenche é a Tela)


# ------------------------------------------------------------------- a tela
class Tela:
    """Todas as janelas do pop-up: qual forma aparece, onde, e o que o mouse abre."""

    PARADO_S, SAIU_S = 0.15, 0.5  # quanto o mouse fica em cima antes de abrir a gaveta, e fora antes de fechar
    DESISTIU_S = 4  # o mesmo, para a escolha do tamanho

    def __init__(self, raiz: tk.Tk, acoes: dict, area, lugares: dict):
        """`area(x, y)`: a parte útil da tela em que está o ponto. `lugares`: para onde a pessoa arrastou cada
        forma (do círculo, o centro; das barras, a esquerda e a base)."""
        self.raiz, self.area, self.lugares = raiz, area, lugares
        self.acoes = {**acoes, "motor": acoes["engrenagem"], "tamanho": self.escolhe, "forma": lambda forma, muda=acoes["forma"]: (self.escolhe(False), muda(forma))}
        self.prontas: dict[str, Camada] = {}
        self.forma, self.dica, self.entrou, self.saiu, self.escolhendo, self.pega = "", "", None, -9.0, False, None

    def ao_passar(self, nome: str) -> None:
        self.dica = nome if nome in SECUNDARIOS else ""

    def pronta(self, qual: str) -> Camada:
        """A janela, criada na primeira vez em que é usada. Só aí o arquivo dela é importado: a primeira tela não espera pelas outras."""
        if qual not in self.prontas:
            if qual in ("círculo", "balão", "gaveta"):
                import circulo

                faz = {"círculo": circulo.Circulo, "balão": circulo.Balao, "gaveta": circulo.Gaveta}[qual]
            elif qual == "tamanhos":
                from tamanhos import Tamanhos as faz
            elif qual == "anki":
                from painel import PainelAnki as faz
            else:
                import barra

                faz = functools.partial(barra.Barra, m=barra.BARRAS[qual])
            self.prontas[qual] = faz(self.raiz, self)
        return self.prontas[qual]

    # ------------------------------------------------------- mudar de lugar
    def pegou(self, e) -> None:
        self.pega = e.x_root, e.y_root

    def arrasta(self, e) -> None:
        if self.pega:
            self.move(e.x_root - self.pega[0], e.y_root - self.pega[1])
            self.pega = e.x_root, e.y_root

    def solta(self, e) -> None:
        if self.pega:
            self.pega = None
            self.largou()

    def move(self, dx: int, dy: int) -> None:
        if self.forma not in self.lugares:
            self._fixa()
        x, y = self.lugares[self.forma]
        self.lugares[self.forma] = x + dx, y + dy

    def largou(self) -> None:
        if self.forma in self.lugares:
            self._fixa()
            self.acoes["guardar"]()

    def _fixa(self) -> None:
        """O lugar passa a ser onde a forma aparece: puxada além da borda, ela não fica devendo o que passou."""
        (l, a), (_, x, y) = self.prontas[self.forma].tamanho, self._canto(self.forma)
        self.lugares[self.forma] = (x + l // 2, y + a // 2) if self.forma == "círculo" else (x, y + a)

    def _canto(self, forma: str) -> tuple[tuple, int, int]:
        """A tela em que a forma está e o canto de cima dela, com tudo para dentro. De fábrica, acima dos botões do Anki."""
        l, a = self.prontas[forma].tamanho
        if forma in self.lugares:
            x, y = self.lugares[forma]
            x, y = (x - l // 2, y - a // 2) if forma == "círculo" else (x, y - a)
            area = self.area(x + l // 2, y + a // 2)
        else:
            area = self.area(0, 0)
            x, y = (area[2] - 54 - l // 2, area[3] - 120 - a // 2) if forma == "círculo" else ((area[0] + area[2] - l) // 2, area[3] - 76 - a)
        return area, *prende(x, y, l, a, area)

    def escolhe(self, sim: bool | None = None) -> None:
        """Abre ou fecha a escolha do tamanho. Fecha sozinha se o mouse for embora."""
        self.escolhendo, self.saiu = not self.escolhendo if sim is None else sim, time.monotonic()

    # ---------------------------------------------------------------- mostrar
    def mostra(self, forma: str, c: Cena, nivel: float, agora: float, escolhido: str = "", area_do_anki: tuple = ()) -> None:
        """`forma`: a que aparece agora. `escolhido`: o tamanho que a pessoa quer (o do Anki só aparece com ele na frente)."""
        mouse = self.raiz.winfo_pointerxy()
        if self.escolhendo:
            c = replace(c, escolhendo=True)
        if self.dica:
            c = replace(c, apoio=SECUNDARIOS[self.dica].format("claro" if tema.atual is tema.ESCURO else "escuro"), do_fim=False)
        w, area = self.pronta(forma), area_do_anki
        giro = int(agora * pintura.GIRO) % pintura.GIRO if c.estado in ("carregando", "fazendo") else 0
        passo = math.ceil(nivel * 8) if c.estado == "ouvindo" else 0
        ha_fala, partes = bool(c.texto or c.nota), [w]
        if forma == "círculo":
            area, x, y = self._canto(forma)
            meio = x + w.LADO // 2, y + w.LADO // 2
            self.onde = meio[0] - 30, meio[1] - 30, meio[0] + 30, meio[1] + 30
            w.mostra(c.estado, c.modo, passo, giro, dentro(*mouse, self.onde))
            w.coloca(x, y)
            if ha_fala:
                partes.append(self._balao(c, meio, area))
                self.onde = junta(self.onde, partes[-1].lugar)
        else:
            if forma == "anki":
                largura = largura_do_painel(area)
                x, y, vista = area[2] - largura, area[1], (c, largura, area[3] - area[1])
            else:
                vista = (c,)
            w.mostra(*vista)
            w.pulsa(c.estado, c.modo, passo, giro)
            if forma != "anki":
                area, x, y = self._canto(forma)
            w.coloca(x, y)
            self.onde = w.lugar
        self.util = area
        if self._mouse_parado(mouse, agora) and (forma == "círculo" or ha_fala and forma != "anki"):
            g = self.pronta("gaveta")
            g.mostra(c if self.dica or not c.motor else replace(c, apoio=c.motor))
            g.coloca(*perto(self.onde, *g.tamanho, area))
            partes.append(g)
        self.escolhendo = self.escolhendo and agora - self.saiu < self.DESISTIU_S
        if self.escolhendo:
            partes.append(self._tamanhos(escolhido or forma, forma, partes, area))
        for outra in self.prontas.values():
            if outra not in partes:
                outra.aparecer(False)
        for parte in partes:
            parte.aparecer(True)
        self.forma = forma

    def _balao(self, c: Cena, meio: tuple, area: tuple) -> Camada:
        """A fala ao lado do círculo, com o bico apontado para o centro dele."""
        b = self.pronta("balão")
        largura, altura = b.para(c)
        x, y = perto(self.onde, largura, altura, area, ao_lado=True, folga=20)
        b.mostra(c, ("direita" if x < meio[0] else "esquerda", max(26, min(meio[1] - y, altura - 26))))
        b.coloca(x, y)
        return b

    def _tamanhos(self, escolhido: str, forma: str, partes: list, area: tuple) -> Camada:
        """A escolha do tamanho, com o bico no botão que a abriu, se ele estiver à vista."""
        t, dono, bico = self.pronta("tamanhos"), partes[-1], ()
        largura, altura = t.TAMANHO
        de = junta(self.onde, *(p.lugar for p in partes[1:])) if forma != "anki" else (area[2] - 40, area[3] - 80, area[2] - 20, area[3])
        x, y = perto(de, largura, altura, area, folga=12)
        if zona := dono.quadro.zonas.get("tamanho"):
            meio = dono.lugar[0] + (zona[0] + zona[2]) // 2
            x = max(area[0], min(x, meio - 30))
            bico = "baixo" if y < de[1] else "cima", max(26, min(meio - x, largura - 26))
        t.mostra(escolhido, bico)
        t.coloca(x, y)
        return t

    def _mouse_parado(self, mouse: tuple, agora: float) -> bool:
        """O mouse está sobre o pop-up de propósito, e não de passagem?"""
        extras = [j for q in ("gaveta", "tamanhos") if (j := self.prontas.get(q)) is not None and j.aparece]
        if dentro(*mouse, self.onde) or any(dentro(*mouse, j.lugar) for j in extras):
            self.entrou = self.entrou or agora
            self.saiu = agora
        elif agora - self.saiu > self.SAIU_S:
            self.entrou = None
        return self.entrou is not None and agora - self.entrou >= self.PARADO_S and self.pega is None

    def some(self) -> None:
        for w in self.prontas.values():
            w.aparecer(False)
