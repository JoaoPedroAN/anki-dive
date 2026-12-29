"""O desenho do pop-up: cores, medidas, o sinal redondo e as janelas de cada tamanho.

Não sabe o que o programa faz: recebe uma Cena (o que mostrar) e avisa dos cliques
pelas ações que lhe deram. Quem decide o que mostrar é rapido.py.
"""
import ctypes
import functools
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from dataclasses import dataclass, replace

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
SECUNDARIOS = {"raio": "Modo rápido: tudo o que falar é pedido", "cadeado": "Permissão total: não pergunto nada", "engrenagem": "Configurações",
               "tamanho": "Mudar o tamanho", "fechar": "Fechar"}  # fmt: skip
alcas: list[int] = []  # todas as janelas do pop-up
passando = False  # a IA está clicando: nenhuma delas pode ficar no caminho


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
    alcas.append(h)
    atravessa(h, passando)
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
        self.attributes("-alpha", 0.99)  # antes de `prepara`: o Tk refaz o estilo da janela e apagaria o que ela põe
        self.escondida_da_ia = prepara(self.h)
        _do_windows(self.h, 33, 2)
        self.contorna(TRACO)

    def contorna(self, cor: str) -> None:
        """O fio de 1 ponto em volta, que o Windows desenha acompanhando os cantos."""
        if cor != self.borda:
            self.borda = cor
            r, g, b = (int(cor[i : i + 2], 16) for i in (1, 3, 5))
            _do_windows(self.h, 34, r | g << 8 | b << 16)

    def coloca(self, x: int, y: int, largura: int, altura: int) -> None:
        novo = (x, y, x + largura, y + altura)
        if novo != self.lugar:
            self.lugar = novo
            self.geometry(f"{largura}x{altura}+{x}+{y}")

    def aparecer(self, sim: bool) -> None:
        if sim != self.aparece:
            self.aparece = sim
            self.deiconify() if sim else self.withdraw()
            atravessa(self.h, passando)


def poe(w: tk.Misc, **como) -> None:
    """O pop-up se confere 20 vezes por segundo: só mexe no que mudou."""
    if getattr(w, "posto", None) != como:
        w.posto = como
        w.config(**como)


def foto(w: tk.Misc, desenho, *args) -> ImageTk.PhotoImage:
    """O desenho pronto para o Tk. Guarda os já usados, porque são sempre os mesmos."""
    guardadas = w._root().__dict__.setdefault("fotos", {})
    if (desenho, args) not in guardadas:
        if len(guardadas) > 150:
            guardadas.clear()  # quem está na tela continua com a sua, em `posto`
        guardadas[desenho, args] = ImageTk.PhotoImage(desenho(*args), master=w)
    return guardadas[desenho, args]


def prende(x: int, y: int, largura: int, altura: int, area: tuple) -> tuple[int, int]:
    """O lugar mais perto deste em que a janela cabe inteira na tela."""
    return max(area[0], min(x, area[2] - largura)), max(area[1], min(y, area[3] - altura))


def perto(de: tuple, largura: int, altura: int, area: tuple, ao_lado: bool = False, folga: int = 8) -> tuple[int, int]:
    """Onde abrir uma janela junto de outra sem cobri-la: acima, alinhada à direita (é
    onde ficam os botões), ou abaixo, se não couber. `ao_lado`: no lado com mais tela."""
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
        if modo in ("rápido", "total") and not mouse and estado not in ("pergunta", "erro"):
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
    """O texto em até `linhas` linhas, e se coube inteiro, sem encurtar nenhuma palavra."""
    feitas, resto = [], texto.split()
    largas = any(mede(p) > largura for p in resto)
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
    return feitas, not (resto or largas)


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
            self.insert("end", "\n" * bool(linhas) + "\n".join(final))
            self.tag_add("fim", f"{len(linhas) + 1}.0", "end")  # com a última quebra de linha: ela também conta na altura
        self.config(state="disabled")
        self.usada = -fonte["size"]
        self.larga = max([fonte.measure(li) for li in linhas] + [self.miuda.measure(li) for li in final], default=0)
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


# ------------------------------------------------------------ peças das janelas
def rotulo(mae: tk.Misc, px: int = 0, familia: str = NORMAL, acao=None, **k) -> tk.Label:
    w = tk.Label(mae, bg=FUNDO, fg=k.pop("fg", FRACO), bd=0, padx=0, pady=0, cursor="hand2" if acao else "", **({"font": (familia, -px)} if px else {}), **k)
    if acao:
        w.bind("<Button-1>", lambda e: acao())
    return w


class Botoes(dict):
    """Os botões secundários, só com o ícone. Com o mouse em cima, `ao_passar` recebe o nome de cada um."""

    def __init__(self, mae: tk.Misc, px: int, acoes: dict, ao_passar):
        super().__init__()
        for nome in SECUNDARIOS:
            w = self[nome] = rotulo(mae, round(px * 0.72) if nome == "fechar" else px, ICONES, acoes[nome], text=ICONE[nome])
            w.bind("<Enter>", lambda e, nome=nome: ao_passar(nome))
            w.bind("<Leave>", lambda e: ao_passar(""))

    def coloca(self, x: int, y: int, largura: int, altura: int, **k) -> None:
        for i, w in enumerate(self.values()):
            w.place(x=x + i * largura, y=y, width=largura, height=altura, **k)

    def tira(self) -> None:
        for w in self.values():
            w.place_forget()

    def mostra(self, c: "Cena", fundo: str = FUNDO) -> None:
        ligado = {"raio": c.modo == "rápido" and (AMARELO, fundo), "cadeado": c.modo == "total" and (FUNDO, VERMELHO), "engrenagem": c.ajustes and (AZUL, RELEVO)}
        for nome, w in self.items():
            frente, atras = ligado.get(nome) or (FRACO, fundo)
            poe(w, fg=frente, bg=atras)


def fundo_da(c: Cena) -> str:
    """A pergunta acende a janela inteira, e a permissão total tem fundo próprio: não podem passar batido."""
    return AMARELO if c.estado == "pergunta" else VINHO if c.modo == "total" else FUNDO


def pausar(w: tk.Label, c: Cena, largura: int, altura: int, px: int, fundo: str) -> None:
    parado = c.estado == "pausado"
    cor, tinta = (FUNDO, TEXTO) if parado else (TEXTO, {AMARELO: FUNDO, VINHO: VINHO_RELEVO}.get(fundo, RELEVO))
    poe(w, image=foto(w, tecla, largura, altura, "voltar" if parado else "pausar", "Voltar" if parado else "Pausar", px, cor, tinta), bg=fundo)


@dataclass(frozen=True)
class Medidas:
    largura: int
    altura: int  # com uma linha; com mais, cresce para cima
    disco: int
    degraus: tuple  # as letras da fala: (tamanho, até quantas linhas)
    titulo: int
    apoio: int
    pausar: tuple  # largura, altura e letra
    icone: tuple  # largura do lugar e tamanho do desenho


BARRAS = {
    "regular": Medidas(700, 64, 46, ((28, 3), (24, 5), (20, 18)), 23, 17, (108, 42, 17), (30, 18)),
    "grande": Medidas(1050, 100, 72, ((46, 3), (38, 5), (30, 13)), 36, 26, (162, 62, 26), (48, 28)),
}


class Barra(Janela):
    """O tamanho regular e o grande. Sem nada a dizer: estado, dica e botões. Com uma
    fala, ela ocupa o lugar de tudo, menos do sinal e do Pausar, que não saem do lugar."""

    def __init__(self, mae: tk.Misc, m: Medidas, acoes: dict, ao_passar):
        super().__init__(mae)
        self.m, self.cena, self.tamanho = m, None, (m.largura, m.altura)
        self.borda = (m.altura - m.pausar[1]) // 2
        self.direita = m.largura - self.borda - m.pausar[0] - round(m.altura * 0.14)
        self.sinal = rotulo(self)
        self.sinal.place(x=0, rely=1.0, anchor="sw", width=m.altura, height=m.altura)
        self.pausar = rotulo(self, acao=acoes["pausar"])
        self.pausar.place(relx=1.0, rely=1.0, x=-self.borda, y=-self.borda, anchor="se", width=m.pausar[0], height=m.pausar[1])
        self.titulo, self.apoio = rotulo(self, m.titulo, FORTE, anchor="w"), rotulo(self, m.apoio, anchor="w")
        self.motor = rotulo(self, round(m.apoio * 0.84), acao=acoes["engrenagem"], anchor="e")
        self.fontes = {w: tkfont.Font(root=mae, font=w["font"]) for w in (self.titulo, self.apoio, self.motor)}
        self.botoes = Botoes(self, m.icone[1], acoes, ao_passar)
        self.barras, self.dizer = rotulo(self), Dizer(self, m.degraus)
        self.soltos = (self, self.sinal, self.titulo, self.apoio, self.barras, self.dizer)  # por onde se arrasta

    def pulsa(self, estado: str, modo: str, nivel: int, giro: int) -> None:
        poe(self.sinal, image=foto(self, sinal, self.m.disco, self.m.altura, estado, modo, nivel, giro), bg=self["bg"])

    def mostra(self, c: Cena) -> None:
        if c == self.cena:
            return
        m, x, fundo = self.m, self.m.altura, fundo_da(c)
        cor = FUNDO if c.estado == "pergunta" else TEXTO
        self.cena = c
        poe(self, bg=fundo)
        self.contorna(VERMELHO if c.modo == "total" else TRACO)
        pausar(self.pausar, c, *m.pausar, fundo)
        altura = m.altura
        if c.texto or c.nota:
            for w in (self.titulo, self.apoio, self.motor):
                w.place_forget()
            self.botoes.tira()
            recuo = round(m.degraus[0][0] * 1.35) if c.nota else 0
            alto = self.dizer.poe(c.nota, c.texto, c.fim, self.direita - x - recuo, cor, fundo, NOTAS[c.nota][0] if c.nota else "")
            altura = max(m.altura, alto + round(m.altura * 0.3))
            y = (altura - alto) // 2 - round(self.dizer.usada * 0.06)  # sobe um pouco: o centro que se vê é o das letras, não o da linha
            self.dizer.place(x=x + recuo, y=y, width=self.direita - x - recuo, height=alto)
            if c.nota:
                lado = round(self.dizer.usada * 0.8)
                poe(self.barras, image=foto(self, barrinhas, lado, c.nota), bg=fundo)
                self.barras.place(x=x, y=y + round(self.dizer.usada * 0.3))
            else:
                self.barras.place_forget()
        else:
            self.dizer.place_forget()
            self.barras.place_forget()
            fim = self.direita - 5 * m.icone[0] - round(m.altura * 0.1)
            self.botoes.coloca(self.direita - 5 * m.icone[0], round(m.altura * 0.2), m.icone[0], round(m.altura * 0.6))
            self.botoes.mostra(c, fundo)
            nome = self.fontes[self.motor].measure(c.motor) if c.motor else 0
            cabe = self.fontes[self.titulo].measure(c.titulo) + round(m.altura * 0.2) + nome <= fim - x
            poe(self.titulo, text=encurta(c.titulo, self.fontes[self.titulo].measure, fim - x), fg=cor if c.estado != "pausado" else FRACO, bg=fundo)
            self.titulo.place(x=x, y=round(m.altura * 0.09))
            poe(self.motor, text=c.motor if cabe else "", fg=AMARELO if c.fast else APAGADO, bg=fundo)
            self.motor.place(x=fim, y=round(m.altura * 0.2), anchor="ne")
            poe(self.apoio, text=encurta(c.apoio, self.fontes[self.apoio].measure, fim - x, c.do_fim), fg=VERMELHO if c.modo == "total" and not c.do_fim else FRACO, bg=fundo)
            self.apoio.place(x=x, y=round(m.altura * 0.55))
        self.tamanho = m.largura, altura


class Balao(Janela):
    """A fala, ao lado do círculo. Aparece quando há o que ler e some depois."""

    LARGURA, M = 500, 20  # do texto e da margem

    def __init__(self, mae: tk.Misc, acoes: dict):
        super().__init__(mae)
        self.cena, self.tamanho = None, (0, 0)
        self.barras, self.dizer = rotulo(self), Dizer(self, BARRAS["regular"].degraus)
        self.bind("<Button-1>", lambda e: acoes["dispensar"]())
        self.barras.bind("<Button-1>", lambda e: acoes["dispensar"]())

    def mostra(self, c: Cena) -> None:
        if c == self.cena:
            return
        self.cena, fundo, recuo = c, fundo_da(c), 38 if c.nota else 0
        poe(self, bg=fundo)
        self.contorna(VERMELHO if c.modo == "total" else TRACO)
        alto = self.dizer.poe(c.nota, c.texto, c.fim, self.LARGURA - recuo, FUNDO if c.estado == "pergunta" else TEXTO, fundo, NOTAS[c.nota][0] if c.nota else "")
        self.dizer.place(x=self.M + recuo, y=self.M - 5, width=self.dizer.larga + 4, height=alto)
        if c.nota:
            poe(self.barras, image=foto(self, barrinhas, 22, c.nota), bg=fundo)
            self.barras.place(x=self.M, y=self.M + 4)
        else:
            self.barras.place_forget()
        self.tamanho = self.dizer.larga + 4 + recuo + 2 * self.M, alto + 2 * self.M - 6


class Gaveta(Janela):
    """Os botões secundários, quando a forma em uso não tem lugar para eles."""

    LADO, TAMANHO = 46, (5 * 46 + 8, 78)

    def __init__(self, mae: tk.Misc, acoes: dict, ao_passar):
        super().__init__(mae)
        self.botoes, self.nome = Botoes(self, 20, acoes, ao_passar), rotulo(self, 14)
        self.botoes.coloca(4, 4, self.LADO, self.LADO)
        self.nome.place(x=6, y=52, width=self.TAMANHO[0] - 12)
        self.fonte = tkfont.Font(root=mae, font=self.nome["font"])

    def mostra(self, c: Cena) -> None:
        self.botoes.mostra(c)
        poe(self.nome, text=encurta(c.apoio, self.fonte.measure, self.TAMANHO[0] - 12))


@functools.lru_cache(maxsize=8)
def miniatura(forma: str, cor: str) -> Image.Image:
    """Uma tela pequena com o pop-up daquele tamanho."""

    def desenha(l, k):
        l.rounded_rectangle((0, 0, 42 * k - 1, 26 * k - 1), 4 * k, outline=cor, width=round(1.6 * k))
        if forma == "círculo":
            l.ellipse((31 * k, 15 * k, 37 * k, 21 * k), fill=cor)
        else:
            caixa = {"regular": (13, 17, 29, 20.5), "grande": (7, 13, 35, 20.5), "anki": (27, 4, 38, 22)}[forma]
            l.rounded_rectangle(tuple(v * k for v in caixa), 1.5 * k, fill=cor)

    return suave(42, 26, desenha)


class Tamanhos(Janela):
    """A escolha do tamanho: um desenho e um nome para cada um."""

    LINHA, TAMANHO = 46, (262, 4 * 46 + 12)

    def __init__(self, mae: tk.Misc, acoes: dict):
        super().__init__(mae)
        self.linhas = {}
        for i, (forma, nome) in enumerate(FORMAS.items()):
            w = self.linhas[forma] = rotulo(self, 17, acao=lambda forma=forma: acoes["forma"](forma), text=f"   {nome}", compound="left", anchor="w")
            w.place(x=6, y=6 + self.LINHA * i, width=self.TAMANHO[0] - 12, height=self.LINHA)
            w.bind("<Enter>", lambda e, w=w: w.config(bg=RELEVO))
            w.bind("<Leave>", lambda e, w=w: w.config(bg=FUNDO))

    def mostra(self, escolhida: str) -> None:
        for forma, w in self.linhas.items():
            cor = VERDE if forma == escolhida else FRACO
            poe(w, image=foto(self, miniatura, forma, cor), fg=TEXTO if forma == escolhida else FRACO, padx=10)


class Circulo(Camada):
    """Só o sinal. Um clique pausa e outro volta; segurar e puxar muda de lugar."""

    D, LADO = 56, 96
    tamanho = LADO, LADO

    def __init__(self, mae: tk.Misc, acoes: dict, ao_mover, ao_largar):
        super().__init__(mae)
        self.vista, self.pega = None, None
        self.config(cursor="hand2")

        def desce(e):
            self.pega, self.andou = (e.x_root, e.y_root), False

        def anda(e):
            if self.pega and (self.andou or math.dist(self.pega, (e.x_root, e.y_root)) > 5):  # a mão treme no clique
                ao_mover(e.x_root - self.pega[0], e.y_root - self.pega[1])
                self.pega, self.andou = (e.x_root, e.y_root), True

        def sobe(e):
            pega, self.pega = self.pega, None
            if pega:
                ao_largar() if self.andou else acoes["pausar"]()

        for evento, faz in (("<Button-1>", desce), ("<B1-Motion>", anda), ("<ButtonRelease-1>", sobe)):
            self.bind(evento, faz)

    def pulsa(self, estado: str, modo: str, nivel: int, giro: int, mouse: bool, x: int, y: int) -> None:
        vista = (self.D, self.LADO, estado, modo, nivel, giro, mouse, True), x, y
        if vista != self.vista:
            self.vista = vista
            self.desenha(sinal(*vista[0]), x - self.LADO // 2, y - self.LADO // 2)


class Cartao(tk.Frame):
    """Um retângulo de cantos redondos que muda de cor e de altura."""

    def __init__(self, mae: tk.Misc):
        super().__init__(mae)
        self.quinas = {q: rotulo(self) for q in ("nw", "ne", "sw", "se")}
        for q, w in self.quinas.items():
            w.place(relx=float("e" in q), rely=float("s" in q), anchor=q)

    def pinta(self, cor: str, fora: str) -> None:
        poe(self, bg=cor)
        for q, w in self.quinas.items():
            poe(w, image=foto(self, quina, q, cor, fora), bg=cor)


@functools.lru_cache(maxsize=32)
def quina(qual: str, cor: str, fora: str) -> Image.Image:
    r = 12

    def desenha(l, k):
        l.rectangle((0, 0, r * k, r * k), fill=fora)
        x, y = (0 if "w" in qual else -r) * k, (0 if "n" in qual else -r) * k
        l.ellipse((x, y, x + 2 * r * k - 1, y + 2 * r * k - 1), fill=cor)

    return suave(r, r, desenha)


class PainelAnki(Janela):
    """Ao lado do Anki: a fala em letra para ler de longe, o que foi ouvido e as anteriores."""

    LARGURA, M = 720, 22
    # De 36 a 52 pontos, as falas comuns ocupam as mesmas linhas (medido ao lado do Anki): vale a maior.
    DEGRAUS = ((52, 4), (44, 6), (38, 8), (32, 11), (26, 18))

    def __init__(self, mae: tk.Misc, acoes: dict, ao_passar):
        super().__init__(mae)
        m, self.cena = self.M, None
        self.sinal = rotulo(self)
        self.sinal.place(x=m - 10, y=12, width=88, height=88)
        self.titulo, self.apoio = rotulo(self, 34, FORTE, anchor="w"), rotulo(self, 20, anchor="w")
        self.titulo.place(x=m + 84, y=16)
        self.apoio.place(x=m + 84, y=61)
        self.fontes = {w: tkfont.Font(root=mae, font=w["font"]) for w in (self.titulo, self.apoio)}
        self.pausar = rotulo(self, acao=acoes["pausar"])
        self.pausar.place(relx=1.0, x=-m, y=26, anchor="ne", width=158, height=60)
        self.cartao = Cartao(self)
        self.nota, self.barras = rotulo(self.cartao, 40, FORTE, anchor="w"), rotulo(self.cartao)
        self.dizer = Dizer(self.cartao, self.DEGRAUS)
        self.orelha, self.ouvi = rotulo(self, 24, ICONES, text=ICONE["mic"]), Dizer(self, ((28, 3), (24, 5)), NORMAL)
        self.risco = tk.Frame(self, bg=TRACO)
        self.antes = [(rotulo(self), Dizer(self, ((24, 3), (20, 5)), NORMAL)) for _ in range(5)]
        self.ouvir, self.sempre = rotulo(self, acao=acoes["ouvir"]), rotulo(self, acao=acoes["sempre"])
        self.ouvir.place(x=m, rely=1.0, y=-18, anchor="sw", width=122, height=52)
        self.sempre.place(x=m + 130, rely=1.0, y=-18, anchor="sw", width=204, height=52)
        self.botoes = Botoes(self, 22, acoes, ao_passar)

    def pulsa(self, estado: str, modo: str, nivel: int, giro: int) -> None:
        poe(self.sinal, image=foto(self, sinal, 60, 88, estado, modo, nivel, giro), bg=self["bg"])

    def mostra(self, c: Cena, largura: int, altura: int) -> None:
        if (c, largura, altura) == self.cena:
            return
        self.cena = c, largura, altura
        m, util = self.M, largura - 2 * self.M
        fundo = VINHO if c.modo == "total" else FUNDO  # a pergunta acende só o cartão: a tela é grande demais para acender inteira
        poe(self, bg=fundo)
        self.contorna(VERMELHO if c.modo == "total" else TRACO)
        vaga = largura - m - 158 - 12 - (m + 84)
        poe(self.titulo, text=encurta(c.titulo, self.fontes[self.titulo].measure, vaga), fg=TEXTO if c.estado != "pausado" else FRACO, bg=fundo)
        poe(self.apoio, text=encurta(c.apoio, self.fontes[self.apoio].measure, vaga), fg=VERMELHO if c.modo == "total" else FRACO, bg=fundo)
        pausar(self.pausar, c, 158, 60, 24, fundo)
        self.titulo.place(y=16 if c.apoio else 32)
        base = altura - 18 - 52 - 16  # onde acaba o lugar das falas
        y = self._fala(c, 112, util, fundo) + 20
        y = self._ouvi(c, y, base, largura, fundo)
        self._antes(c, y, base, largura, fundo)
        relevo = VINHO_RELEVO if c.modo == "total" else RELEVO
        poe(self.ouvir, image=foto(self, tecla, 122, 52, "ouvir", "Ouvir", 20, TEXTO if c.ouvi or c.antes or c.nota else APAGADO, relevo), bg=fundo)
        poe(self.sempre, image=foto(self, tecla, 204, 52, "ligado" if c.falar else "desligado", "Ouvir sempre", 20, TEXTO, relevo), bg=fundo)
        self.botoes.coloca(largura - m - 5 * 48, altura - 18 - 52, 48, 52)
        self.botoes.mostra(c, fundo)

    def _fala(self, c: Cena, y: int, util: int, fundo: str) -> int:
        cor, tinta = NOTAS[c.nota][:2] if c.nota else ("", RELEVO)
        if c.estado == "pergunta":
            tinta = AMARELO
        if not (c.texto or c.nota):
            self.cartao.place_forget()
            return y - 20
        self.cartao.pinta(tinta, fundo)
        dentro_, topo = util - 52, 20
        if c.nota:
            poe(self.nota, text=c.nota, fg=cor, bg=tinta)
            self.nota.place(x=26 + 56, y=topo - 8)
            poe(self.barras, image=foto(self, barrinhas, 36, c.nota), bg=tinta)
            self.barras.place(x=26, y=topo + 3)
            topo += 54
        else:
            self.nota.place_forget()
            self.barras.place_forget()
        alto = self.dizer.poe("", c.texto, c.fim, dentro_, FUNDO if c.estado == "pergunta" else FRACO if c.velha else TEXTO, tinta) if c.texto else 0
        self.dizer.place(x=26, y=topo - 4, width=dentro_, height=max(1, alto))
        self.cartao.place(x=self.M, y=y, width=util, height=topo + alto + 18)
        return y + topo + alto + 18

    def _ouvi(self, c: Cena, y: int, base: int, largura: int, fundo: str) -> int:
        alto = self.ouvi.poe("", f"“{c.ouvi}”", "", largura - 2 * self.M - 48, FRACO, fundo) if c.ouvi else 0
        if not alto or y + alto > base:
            self.orelha.place_forget()
            self.ouvi.place_forget()
            return y
        poe(self.orelha, fg=APAGADO, bg=fundo)
        self.orelha.place(x=self.M + 6, y=y + 7)
        self.ouvi.place(x=self.M + 48, y=y, width=largura - 2 * self.M - 48, height=alto)
        return y + alto + 20

    def _antes(self, c: Cena, y: int, base: int, largura: int, fundo: str) -> None:
        """As anteriores, da mais nova para a mais velha, até acabar o lugar."""
        cabem, y0 = 0, y
        for (barras, dizer), (nota, texto) in zip(self.antes, c.antes):
            alto = dizer.poe(nota, texto, "", largura - 2 * self.M - 48, FRACO, fundo)
            if y + 18 + alto > base:
                break
            y += 18
            if nota:
                poe(barras, image=foto(self, barrinhas, 20, nota), bg=fundo)
                barras.place(x=self.M + 6, y=y + 7)
            else:
                barras.place_forget()
            dizer.place(x=self.M + 48, y=y, width=largura - 2 * self.M - 48, height=alto)
            y += alto
            cabem += 1
        for barras, dizer in self.antes[cabem:]:
            barras.place_forget()
            dizer.place_forget()
        poe(self.risco, bg=TRACO)
        self.risco.place(x=self.M + 48, y=y0, width=largura - 2 * self.M - 48, height=1) if cabem else self.risco.place_forget()


# ------------------------------------------------------------------- a tela
class Tela:
    """Todas as janelas do pop-up: qual forma aparece, onde, e o que o mouse abre."""

    PARADO_S, SAIU_S = 0.15, 0.5  # quanto o mouse fica em cima antes de abrir a gaveta, e fora antes de fechar
    DESISTIU_S = 4  # o mesmo, para a escolha do tamanho

    def __init__(self, raiz: tk.Tk, acoes: dict, area, lugares: dict):
        """`area(x, y)`: a parte útil da tela em que está o ponto. `lugares`: para onde a pessoa arrastou cada
        forma (do círculo, o centro; das barras, a esquerda e a base)."""
        self.raiz, self.area, self.lugares = raiz, area, lugares
        self.acoes = acoes = {**acoes, "tamanho": self.escolhe, "forma": lambda forma, muda=acoes["forma"]: (self.escolhe(False), muda(forma))}
        self.prontas: dict[str, tk.Toplevel] = {}
        self.forma, self.dica, self.entrou, self.saiu, self.escolhendo, self.pega = "", "", None, -9.0, False, None

    def _ao_passar(self, nome: str) -> None:
        self.dica = SECUNDARIOS.get(nome, "")

    def pronta(self, qual: str):
        """A janela, criada na primeira vez em que é usada."""
        if qual not in self.prontas:
            r, a = self.raiz, self.acoes
            if qual in BARRAS:
                w = Barra(r, BARRAS[qual], a, self._ao_passar)
                for solto in w.soltos:
                    solto.bind("<Button-1>", lambda e: setattr(self, "pega", (e.x_root, e.y_root)))
                    solto.bind("<B1-Motion>", self._arrasta)
                    solto.bind("<ButtonRelease-1>", lambda e: self._largou())
            else:
                w = {"círculo": lambda: Circulo(r, a, self._move, self._largou), "balão": lambda: Balao(r, a), "gaveta": lambda: Gaveta(r, a, self._ao_passar),
                     "tamanhos": lambda: Tamanhos(r, a), "anki": lambda: PainelAnki(r, a, self._ao_passar)}[qual]()  # fmt: skip
            self.prontas[qual] = w
        return self.prontas[qual]

    def _arrasta(self, e) -> None:
        if self.pega:
            self._move(e.x_root - self.pega[0], e.y_root - self.pega[1])
            self.pega = e.x_root, e.y_root

    def _move(self, dx: int, dy: int) -> None:
        if self.forma not in self.lugares:
            self._fixa()
        x, y = self.lugares[self.forma]
        self.lugares[self.forma] = x + dx, y + dy

    def _largou(self) -> None:
        self.pega = None
        if self.forma in self.lugares:
            self._fixa()
            self.acoes["guardar"]()

    def _fixa(self) -> None:
        """O lugar passa a ser onde a forma aparece: puxada além da borda, ela não fica devendo o que passou."""
        (l, a), (_, x, y) = self.prontas[self.forma].tamanho, self._canto(self.forma)
        self.lugares[self.forma] = (x + l // 2, y + a // 2) if self.forma == "círculo" else (x, y + a)

    def escolhe(self, sim: bool | None = None) -> None:
        """Abre ou fecha a escolha do tamanho. Fecha sozinha se o mouse for embora."""
        self.escolhendo, self.saiu = not self.escolhendo if sim is None else sim, time.monotonic()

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

    def mostra(self, forma: str, c: Cena, nivel: float, agora: float, escolhido: str = "", area_do_anki: tuple = ()) -> None:
        """`forma`: a que aparece agora. `escolhido`: o tamanho que a pessoa quer (o do Anki só aparece com ele na frente)."""
        mouse = self.raiz.winfo_pointerxy()
        if self.dica and not any(j.aparece and dentro(*mouse, j.lugar) for j in self.prontas.values() if isinstance(j, Janela)):
            self.dica = ""  # a janela sumiu debaixo do mouse
        if self.dica:
            c = replace(c, apoio=self.dica, do_fim=False)
        w = self.pronta(forma)
        giro = int(agora * GIRO) % GIRO if c.estado in ("carregando", "fazendo") else 0
        passo = math.ceil(nivel * 8) if c.estado == "ouvindo" else 0
        ha_fala, partes = bool(c.texto or c.nota), [w]
        if forma == "círculo":
            area, x, y = self._canto(forma)
            x, y = x + w.LADO // 2, y + w.LADO // 2
            onde = (x - 30, y - 30, x + 30, y + 30)
            w.pulsa(c.estado, c.modo, passo, giro, dentro(*mouse, onde), x, y)
            self.onde = onde
            if ha_fala:
                b = self.pronta("balão")
                b.mostra(c)
                b.coloca(*perto(onde, *b.tamanho, area, ao_lado=True, folga=12), *b.tamanho)
                partes.append(b)
                self.onde = junta(onde, b.lugar)
        elif forma == "anki":
            area = area_do_anki
            largura = largura_do_painel(area)
            w.mostra(c, largura, area[3] - area[1])
            w.pulsa(c.estado, c.modo, passo, giro)
            w.coloca(area[2] - largura, area[1], largura, area[3] - area[1])
            self.onde = w.lugar
        else:
            w.mostra(c)
            w.pulsa(c.estado, c.modo, passo, giro)
            area, x, y = self._canto(forma)
            w.coloca(x, y, *w.tamanho)
            self.onde = w.lugar
        self.util = area
        parado = self._mouse_parado(mouse, agora)
        if parado and (forma == "círculo" or ha_fala and forma != "anki"):
            g = self.pronta("gaveta")
            g.mostra(c if self.dica or not c.motor else replace(c, apoio=c.motor))
            g.coloca(*perto(self.onde, *g.TAMANHO, area), *g.TAMANHO)
            partes.append(g)
        self.escolhendo = self.escolhendo and agora - self.saiu < self.DESISTIU_S
        if self.escolhendo:
            t = self.pronta("tamanhos")
            t.mostra(escolhido or forma)
            t.coloca(*perto(junta(self.onde, *(p.lugar for p in partes[1:])) if forma != "anki" else (area[2] - 40, area[3] - 80, area[2] - 20, area[3]), *t.TAMANHO, area), *t.TAMANHO)
            partes.append(t)
        for outra in self.prontas.values():
            if outra not in partes:
                outra.aparecer(False)
        for parte in partes:
            parte.aparecer(True)
        self.forma = forma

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


def largura_do_painel(area: tuple) -> int:
    """O que sobra do Anki, que precisa de 1200 pontos para o cartão não mudar."""
    return min(PainelAnki.LARGURA, max(440, area[2] - area[0] - 1200))
