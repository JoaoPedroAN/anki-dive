"""O desenho do pop-up: cores, medidas, o sinal redondo e as janelas de cada tamanho.

Não sabe o que o programa faz: recebe uma Cena (o que mostrar) e avisa dos cliques
pelas ações que lhe deram. Quem decide o que mostrar é rapido.py.
"""
import ctypes
import functools
import math
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

_u32, _gdi, _dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("dwmapi")
for _f, _args, _volta in (
    (_u32.GetParent, [wintypes.HWND], wintypes.HWND),
    (_u32.GetDC, [wintypes.HWND], wintypes.HDC),
    (_u32.ReleaseDC, [wintypes.HWND, wintypes.HDC], ctypes.c_int),
    (_u32.GetWindowLongW, [wintypes.HWND, ctypes.c_int], ctypes.c_long),
    (_u32.SetWindowLongW, [wintypes.HWND, ctypes.c_int, ctypes.c_long], ctypes.c_long),
    (_u32.SetWindowDisplayAffinity, [wintypes.HWND, wintypes.DWORD], wintypes.BOOL),
    (_u32.ShowWindow, [wintypes.HWND, ctypes.c_int], wintypes.BOOL),
    (_u32.UpdateLayeredWindow, [wintypes.HWND, wintypes.HDC, *[ctypes.c_void_p] * 2, wintypes.HDC, ctypes.c_void_p, wintypes.COLORREF,
                                ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
    (_gdi.CreateCompatibleDC, [wintypes.HDC], wintypes.HDC),
    (_gdi.CreateDIBSection, [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.HANDLE, wintypes.DWORD], wintypes.HBITMAP),
    (_gdi.SelectObject, [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ),
    (_gdi.DeleteObject, [wintypes.HGDIOBJ], wintypes.BOOL),
    (_gdi.DeleteDC, [wintypes.HDC], wintypes.BOOL),
    (_dwm.DwmSetWindowAttribute, [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD], ctypes.c_long),
):  # fmt: skip
    _f.argtypes, _f.restype = _args, _volta


class _Mapa(ctypes.Structure):  # BITMAPINFOHEADER
    _fields_ = [("tamanho", wintypes.DWORD), ("largura", wintypes.LONG), ("altura", wintypes.LONG), ("planos", wintypes.WORD), ("bits", wintypes.WORD),
                *((n, wintypes.DWORD) for n in ("compressao", "bytes", "x", "y", "cores", "importantes"))]  # fmt: skip


# -------------------------------------------------------- cores, letras e ícones
FUNDO, RELEVO, TRACO = "#14161b", "#282c35", "#434853"
TEXTO, FRACO, APAGADO = "#f4f5f7", "#b9bdc6", "#8f949f"
VERDE, AZUL, AMARELO, VERMELHO = "#34d399", "#7cc0fb", "#fbbf24", "#ff786f"
CHEIO, PLACA, VINHO, VINHO_RELEVO = "#2563eb", "#d92d20", "#3a1418", "#5a262c"
# Cada nota tem cor, fundo e número de barrinhas: a cor nunca vai sozinha.
NOTAS = {"De novo": ("#ff9c92", "#3d1714", 1), "Difícil": ("#ffb764", "#3a2410", 2), "Bom": ("#6fe08f", "#10331f", 3), "Fácil": ("#86c5ff", "#122c47", 4)}
FORTE, FORTE_MIUDA, NORMAL, ICONES = "Segoe UI Variable Display Semib", "Segoe UI Variable Text Semibold", "Segoe UI Variable Text", "Segoe Fluent Icons"
ICONE = {"mic": "\uec71", "mudo": "\uf781", "pausar": "\uf8ae", "voltar": "\uf5b0", "raio": "\ue945", "cadeado": "\ue785", "engrenagem": "\ue713",
         "tamanho": "\ue740", "fechar": "\ue8bb", "ouvir": "\ue767"}  # fmt: skip
FORMAS = {"círculo": "Círculo", "regular": "Regular", "grande": "Grande", "anki": "Ao lado do Anki"}


@functools.lru_cache(maxsize=32)
def letra(px: int, icone: bool = False) -> ImageFont.FreeTypeFont:
    """Para o que é desenhado: a mesma família dos textos, ou a dos ícones."""
    fontes = "C:\\Windows\\Fonts\\"
    if icone:
        return ImageFont.truetype(fontes + "SegoeIcons.ttf", px)
    try:
        f = ImageFont.truetype(fontes + "SegUIVar.ttf", px)
        f.set_variation_by_name("Semibold Text")
        return f
    except OSError:
        return ImageFont.truetype(fontes + "seguisb.ttf", px)


# --------------------------------------------------------------- as janelas
def janela(w: tk.Misc) -> int:
    """A moldura que o Windows conhece por trás da janela do Tk."""
    return _u32.GetParent(w.winfo_id()) or w.winfo_id()


def prepara(h: int) -> bool:
    """Nunca toma o foco, não entra no Alt+Tab e não sai nas capturas de tela, para a IA
    não ver nem clicar no pop-up. False se o Windows não deixar esconder."""
    atravessa(h, False)
    return bool(_u32.SetWindowDisplayAffinity(h, 0x11))


def atravessa(h: int, sim: bool) -> None:
    """Com `sim`, os cliques passam através da janela."""
    estilo = _u32.GetWindowLongW(h, -20) | 0x08000000 | 0x80 | 0x80000
    _u32.SetWindowLongW(h, -20, estilo | 0x20 if sim else estilo & ~0x20)


def _do_windows(h: int, atributo: int, valor: int) -> None:
    _dwm.DwmSetWindowAttribute(h, atributo, ctypes.byref(ctypes.c_int(valor)), 4)


class Camada(tk.Toplevel):
    """Janela desenhada ponto a ponto, com transparência: é o que deixa o círculo redondo
    de verdade. O clique só cai onde há desenho."""

    def __init__(self, mae: tk.Misc):
        super().__init__(mae)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.update_idletasks()
        self.h, self.aparece = janela(self), False
        self.escondida_da_ia = prepara(self.h)

    def desenha(self, im: Image.Image, x: int, y: int) -> None:
        """Mostra a imagem (RGBA) com o canto de cima à esquerda em (x, y)."""
        largura, altura = im.size
        tela = _u32.GetDC(None)
        dc, pontos = _gdi.CreateCompatibleDC(tela), ctypes.c_void_p()
        mapa = _gdi.CreateDIBSection(dc, ctypes.byref(_Mapa(ctypes.sizeof(_Mapa), largura, -altura, 1, 32)), 0, ctypes.byref(pontos), None, 0)
        antes = _gdi.SelectObject(dc, mapa)
        dados = im.convert("RGBa").tobytes("raw", "BGRa")
        ctypes.memmove(pontos, dados, len(dados))
        mescla = (ctypes.c_ubyte * 4)(0, 0, 255, 1)
        _u32.UpdateLayeredWindow(self.h, tela, ctypes.byref(wintypes.POINT(x, y)), ctypes.byref(wintypes.SIZE(largura, altura)), dc,
                                 ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(mescla), 2)  # fmt: skip
        _gdi.SelectObject(dc, antes)
        _gdi.DeleteObject(mapa)
        _gdi.DeleteDC(dc)
        _u32.ReleaseDC(None, tela)

    def aparecer(self, sim: bool) -> None:
        if sim != self.aparece:
            self.aparece = sim
            _u32.ShowWindow(self.h, 4 if sim else 0)  # 4: sem tomar o foco


class Janela(tk.Toplevel):
    """Janela comum do Tk, sem moldura e com os cantos redondos do Windows 11."""

    def __init__(self, mae: tk.Misc):
        super().__init__(mae, bg=FUNDO)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.update_idletasks()
        self.h, self.aparece, self.lugar, self.borda = janela(self), False, (0, 0, 0, 0), ""
        self.escondida_da_ia = prepara(self.h)
        self.attributes("-alpha", 0.99)
        _do_windows(self.h, 33, 2)
        self.contorna(TRACO)

    def contorna(self, cor: str) -> None:
        """O fio de 1 ponto em volta, que o Windows desenha acompanhando os cantos."""
        if cor != self.borda:
            self.borda = cor
            r, g, b = (int(cor[i : i + 2], 16) for i in (1, 3, 5))
            _do_windows(self.h, 34, r | g << 8 | b << 16)

    def poe(self, x: int, y: int, largura: int, altura: int) -> None:
        novo = (x, y, x + largura, y + altura)
        if novo != self.lugar:
            self.lugar = novo
            self.geometry(f"{largura}x{altura}+{x}+{y}")

    def aparecer(self, sim: bool) -> None:
        if sim != self.aparece:
            self.aparece = sim
            self.deiconify() if sim else self.withdraw()


def prende(x: int, y: int, largura: int, altura: int, area: tuple) -> tuple[int, int]:
    """O lugar mais perto deste em que a janela cabe inteira na tela."""
    return max(area[0], min(x, area[2] - largura)), max(area[1], min(y, area[3] - altura))


def perto(de: tuple, largura: int, altura: int, area: tuple, ao_lado: bool = False, folga: int = 8) -> tuple[int, int]:
    """Onde abrir uma janela junto de outra sem cobri-la: acima ou, se não couber,
    abaixo. Com `ao_lado`, no lado em que houver mais tela."""
    x0, y0, x1, y1 = de
    if ao_lado:
        x = x0 - folga - largura if x0 - area[0] > area[2] - x1 else x1 + folga
        return prende(x, (y0 + y1 - altura) // 2, largura, altura, area)
    y = y0 - folga - altura
    return prende(x1 - largura if (x0 + x1) // 2 > (area[0] + area[2]) // 2 else x0, y if y >= area[1] else y1 + folga, largura, altura, area)


def junta(*lugares: tuple) -> tuple:
    return (*(min(r[i] for r in lugares) for i in (0, 1)), *(max(r[i] for r in lugares) for i in (2, 3)))


def dentro(x: int, y: int, r: tuple) -> bool:
    return r[0] <= x < r[2] and r[1] <= y < r[3]


# ------------------------------------------------------------- peças desenhadas
def suave(largura: int, altura: int, desenha, vezes: int = 4) -> Image.Image:
    """Desenha grande e reduz: bordas lisas. `desenha` recebe o lápis e a escala."""
    im = Image.new("RGBA", (largura * vezes, altura * vezes), (0, 0, 0, 0))
    desenha(ImageDraw.Draw(im), vezes)
    return im.resize((largura, altura), Image.Resampling.LANCZOS)


GIRO = 12  # quantos desenhos tem uma volta do giro


@functools.lru_cache(maxsize=96)
def sinal(d: int, lado: int, estado: str, modo: str = "", nivel: int = 0, giro: int = 0, mouse: bool = False, solto: bool = False) -> Image.Image:
    """O estado em um disco de `d` pontos, no meio de um quadro transparente. Cada estado
    tem forma própria, para ser visto de relance e por quem não distingue as cores:
    anel (ouvindo), disco cheio (voz entrando, com o volume de 1 a 8), giro (fazendo),
    losango (pergunta), placa (problema) e microfone cortado (pausado).

    `mouse`: mostra o que o clique faz. `solto`: com sombra, para ficar sobre outras janelas."""

    def desenha(l: ImageDraw.ImageDraw, k: int) -> None:
        c, u = lado * k / 2, d * k / 56

        def disco(r, cor, traco=None, grosso=0.0):
            l.ellipse((c - r * u, c - r * u, c + r * u, c + r * u), fill=cor, outline=traco, width=round(grosso * u))

        def icone(nome, px, cor, dx=0.0, dy=0.0):
            l.text((c + dx * u, c + dy * u), ICONE[nome], font=letra(round(px * u), True), fill=cor, anchor="mm")

        def sinal_(texto, px, cor):
            l.text((c, c), texto, font=letra(round(px * u)), fill=cor, anchor="mm")

        def poligono(r, lados, vira, cor):
            l.polygon([(c + r * u * math.cos(math.radians(vira + a * 360 / lados)), c + r * u * math.sin(math.radians(vira + a * 360 / lados))) for a in range(lados)], fill=cor)

        if modo == "total":
            disco(33, VERMELHO)
            disco(30, FUNDO)
        if mouse:
            disco(28, TEXTO)
            icone("voltar" if estado == "pausado" else "pausar", 26, FUNDO)
        elif estado == "pergunta":
            for r, cor in ((38, FUNDO), (34, AMARELO)):
                poligono(r, 4, 0, cor)
            sinal_("?", 36, FUNDO)
        elif estado == "erro":
            for r, cor in ((31, FUNDO), (28.5, PLACA)):
                poligono(r, 8, 22.5, cor)
            sinal_("!", 36, "white")
        elif estado == "fazendo":
            disco(28, CHEIO)
            disco(15.5, None, "#7ea6f5", 5.5)
            l.arc((c - 15.5 * u, c - 15.5 * u, c + 15.5 * u, c + 15.5 * u), giro * 360 / GIRO - 90, giro * 360 / GIRO + 35, "white", round(5.5 * u))
        elif estado == "ouvindo" and nivel:
            disco(28 + nivel * 1.25, VERDE + "55")
            disco(28, VERDE)
            icone("mic", 25, FUNDO)
        else:
            disco(28, FUNDO, None if modo == "total" else TRACO, 1.4)
            cor = VERDE if estado == "ouvindo" else APAGADO
            if estado == "carregando":
                disco(24, None, RELEVO, 4.5)
                l.arc((c - 24 * u, c - 24 * u, c + 24 * u, c + 24 * u), giro * 360 / GIRO - 90, giro * 360 / GIRO, cor, round(4.5 * u))
            else:
                disco(24, None, cor, 4.5 if estado == "ouvindo" else 3)
            icone("mudo" if estado == "pausado" else "mic", 24, TEXTO if estado == "ouvindo" else cor)
        if modo in ("rápido", "total") and not mouse:
            x = y = 20
            for r, cor in ((12.5, FUNDO), (10.5, TEXTO if modo == "rápido" else VERMELHO)):
                l.ellipse((c + (x - r) * u, c + (y - r) * u, c + (x + r) * u, c + (y + r) * u), fill=cor)
            icone("raio" if modo == "rápido" else "cadeado", 13, FUNDO, x, y)

    im = suave(lado, lado, desenha)
    if solto:
        sombra = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sombra.putalpha(im.getchannel("A").point(lambda a: a * 0.45).filter(ImageFilter.GaussianBlur(3.5)))
        im = Image.alpha_composite(Image.composite(sombra, Image.new("RGBA", im.size), sombra.getchannel("A").point(lambda a: 255)).transform(im.size, Image.Transform.AFFINE, (1, 0, 0, 0, 1, -2)), im)
    return im


@functools.lru_cache(maxsize=16)
def barrinhas(altura: int, nota: str) -> Image.Image:
    """A nota como sinal de celular: 1 barra é De novo, 4 é Fácil."""
    cor, _, n = NOTAS[nota]
    largura, passo = round(altura * 1.12), altura * 0.29

    def desenha(l, k):
        for i in range(4):
            x, alto = i * passo * k, altura * (0.34 + 0.22 * i) * k
            l.rounded_rectangle((x, altura * k - alto, x + passo * 0.72 * k, altura * k - 1), 0.05 * altura * k, fill=cor if i < n else TRACO)

    return suave(largura, altura, desenha)


@functools.lru_cache(maxsize=32)
def tecla(largura: int, altura: int, icone: str, texto: str, px: int, cor: str, fundo: str) -> Image.Image:
    """Um botão com ícone e palavra."""

    def desenha(l, k):
        l.rounded_rectangle((0, 0, largura * k - 1, altura * k - 1), 7 * k, fill=fundo)
        f, i = letra(px * k), letra(round(px * 1.05) * k, True)
        vao = px * 0.5 * k if icone and texto else 0
        li, lt = i.getlength(ICONE.get(icone, "")) if icone in ICONE else (px * k if icone else 0), f.getlength(texto)
        x, meio = (largura * k - li - vao - lt) / 2, altura * k / 2
        if icone in ICONE:
            l.text((x, meio), ICONE[icone], font=i, fill=cor, anchor="lm")
        elif icone:  # "ligado" ou "desligado": uma lâmpada
            r = px * 0.42 * k
            l.ellipse((x + px * k / 2 - r, meio - r, x + px * k / 2 + r, meio + r), fill=VERDE if icone == "ligado" else None, outline=VERDE if icone == "ligado" else cor, width=round(px * 0.13 * k))
        l.text((x + li + vao, meio - px * 0.06 * k), texto, font=f, fill=cor, anchor="lm")

    return suave(largura, altura, desenha)


# ---------------------------------------------------------------- os textos
def encurta(texto: str, mede, largura: int, do_fim: bool = False) -> str:
    """Uma linha só. Se não couber, reticências. `do_fim`: ficam as últimas palavras."""
    if mede(texto) <= largura:
        return texto
    while texto and mede(texto + "...") > largura:
        texto = texto[1:] if do_fim else texto[:-1]
    return "..." + texto.lstrip() if do_fim else texto.rstrip() + "..."


def quebra(texto: str, mede, largura: int, linhas: int) -> tuple[list[str], bool]:
    """O texto em até `linhas` linhas, e se coube inteiro."""
    feitas, resto = [], texto.split()
    while resto and len(feitas) < linhas:
        n = 1
        while n < len(resto) and mede(" ".join(resto[: n + 1])) <= largura:
            n += 1
        feitas.append(encurta(" ".join(resto[:n]), mede, largura))
        resto = resto[n:]
    if resto:
        feitas[-1] = encurta(f"{feitas[-1]} {resto[0]}", mede, largura)
        if not feitas[-1].endswith("..."):
            feitas[-1] += "..."
    return feitas, not resto


class Dizer(tk.Text):
    """Um texto para ler: em várias linhas, com a nota em cor e na maior letra em que cabe
    inteiro. `degraus`: (tamanho da letra em pontos da tela, até quantas linhas)."""

    def __init__(self, mae: tk.Misc, degraus: tuple, familia: str = FORTE, miuda: int = 0):
        super().__init__(mae, bd=0, highlightthickness=0, padx=0, pady=0, wrap="none", cursor="arrow", takefocus=0, state="disabled")
        self.bindtags((str(self), str(mae), str(self.winfo_toplevel())))  # sem seleção nem rolagem
        self.degraus = [(tkfont.Font(root=mae, family=familia, size=-px), linhas) for px, linhas in degraus]
        self.miuda = tkfont.Font(root=mae, family=NORMAL, size=-(miuda or round(degraus[0][0] * 0.68)))

    def poe(self, nota: str, texto: str, fim: str, largura: int, cor: str, fundo: str, cor_da_nota: str = "") -> int:
        """Escreve e devolve a altura que ocupa. O `fim` vai em letra menor, sem ser cortado."""
        inteiro = f"{nota}. {texto}".strip() if nota else texto
        for fonte, limite in self.degraus:
            linhas, coube = quebra(inteiro, fonte.measure, largura, limite)
            if coube:
                break
        final = quebra(fim, self.miuda.measure, largura, 3)[0] if fim else []
        self.config(state="normal", bg=fundo, fg=cor, font=fonte)
        self.delete("1.0", "end")
        self.insert("1.0", "\n".join(linhas))
        self.tag_config("nota", foreground=cor_da_nota or cor)
        self.tag_config("fim", font=self.miuda, foreground=cor)
        if nota:
            self.tag_add("nota", "1.0", f"1.{len(nota) + 1}")
        if final:
            self.insert("end", "\n" * bool(linhas) + "\n".join(final), "fim")
        self.config(state="disabled")
        self.usada = -fonte["size"]
        return len(linhas) * fonte.metrics("linespace") + len(final) * self.miuda.metrics("linespace")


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
