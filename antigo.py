"""PROVISÓRIO: o desenho antigo do círculo, do balão, da gaveta, do menu de tamanhos, do painel e das Configurações.

Fica só até essas janelas terem o desenho novo (circulo.py, painel.py, tamanhos.py e ajustes.py); aí este arquivo é apagado.
É o código que estava em visual.py, sem mudança no desenho. O que mudou foi a forma de chamar, igual à das janelas novas:
`mostra(...)` e depois `coloca(x, y)`. Aqui não há modo claro nem o botão de trocar.
"""
import ctypes
import functools
import math
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

import pintura
import visual
from pintura import encurta, quebra
from visual import FORMAS, janela, prepara

_u32, _gdi, _dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("dwmapi")
for _f, _args, _volta in (
    (_u32.GetDC, [wintypes.HWND], wintypes.HDC),
    (_u32.ReleaseDC, [wintypes.HWND, wintypes.HDC], ctypes.c_int),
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


def _do_windows(h: int, atributo: int, valor: int) -> None:
    _dwm.DwmSetWindowAttribute(h, atributo, ctypes.byref(ctypes.c_int(valor)), 4)


SEM_ZONAS = pintura.Quadro(None, None, 0, (0, 0))  # a Tela pergunta o que há em cada janela; nestas, cada peça cuida do próprio clique


class Camada(tk.Toplevel):
    """Janela desenhada ponto a ponto, com transparência: é o que deixa o círculo redondo
    de verdade. O clique só cai onde há desenho."""

    quadro = SEM_ZONAS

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
            self.na_tela(sim)

    def na_tela(self, sim: bool) -> None:
        _u32.ShowWindow(self.h, 4 if sim else 0)  # 4: sem tomar o foco


class Janela(tk.Toplevel):
    """Janela comum do Tk, sem moldura e com os cantos redondos do Windows 11."""

    quadro, ao_passar = SEM_ZONAS, staticmethod(lambda nome: None)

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

    def coloca(self, x: int, y: int, largura: int = 0, altura: int = 0) -> None:
        largura, altura = (largura, altura) if largura else self.tamanho
        novo = (x, y, x + largura, y + altura)
        if novo != self.lugar:
            self.lugar = novo
            self.geometry(f"{largura}x{altura}+{x}+{y}")

    def aparecer(self, sim: bool) -> None:
        if sim != self.aparece:
            self.aparece = sim
            if not sim:
                self.ao_passar("")  # some debaixo do mouse, e o Windows não avisa que ele saiu
            self.na_tela(sim)

    def na_tela(self, sim: bool) -> None:
        self.deiconify() if sim else self.withdraw()
        visual.atravessa(self.h, visual.passando)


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


def rotulo(mae: tk.Misc, px: int = 0, familia: str = NORMAL, acao=None, **k) -> tk.Label:
    w = tk.Label(mae, bg=FUNDO, fg=k.pop("fg", FRACO), bd=0, padx=0, pady=0, cursor="hand2" if acao else "", **({"font": (familia, -px)} if px else {}), **k)
    if acao:
        w.bind("<Button-1>", lambda e: acao())
    return w


class Botoes(dict):
    """Os botões secundários, só com o ícone. Com o mouse em cima, `ao_passar` recebe o nome de cada um."""

    def __init__(self, mae: tk.Misc, px: int, acoes: dict, ao_passar):
        super().__init__()
        for nome in ("raio", "cadeado", "engrenagem", "tamanho", "fechar"):
            w = self[nome] = rotulo(mae, round(px * 0.72) if nome == "fechar" else px, ICONES, acoes[nome], text=ICONE[nome])
            w.bind("<Enter>", lambda e, nome=nome: ao_passar(nome))
            w.bind("<Leave>", lambda e: ao_passar(""))

    def coloca(self, x: int, y: int, largura: int, altura: int, **k) -> None:
        for i, w in enumerate(self.values()):
            w.place(x=x + i * largura, y=y, width=largura, height=altura, **k)

    def tira(self) -> None:
        for w in self.values():
            w.place_forget()

    def mostra(self, c, fundo: str = FUNDO) -> None:
        ligado = {"raio": c.modo == "rápido" and (AMARELO, fundo), "cadeado": c.modo == "total" and (FUNDO, VERMELHO), "engrenagem": c.ajustes and (AZUL, RELEVO)}
        for nome, w in self.items():
            frente, atras = ligado.get(nome) or (FRACO, fundo)
            poe(w, fg=frente, bg=atras)


def fundo_da(c) -> str:
    """A pergunta acende a janela inteira, e a permissão total tem fundo próprio: não podem passar batido."""
    return AMARELO if c.estado == "pergunta" else VINHO if c.modo == "total" else FUNDO


def pausar(w: tk.Label, c, largura: int, altura: int, px: int, fundo: str) -> None:
    parado = c.estado == "pausado"
    cor, tinta = (FUNDO, TEXTO) if parado else (TEXTO, {AMARELO: FUNDO, VINHO: VINHO_RELEVO}.get(fundo, RELEVO))
    poe(w, image=foto(w, tecla, largura, altura, "voltar" if parado else "pausar", "Voltar" if parado else "Pausar", px, cor, tinta), bg=fundo)


class Balao(Janela):
    """A fala, ao lado do círculo. Aparece quando há o que ler e some depois."""

    LARGURA, M = 500, 20  # do texto e da margem

    def __init__(self, mae: tk.Misc, tela):
        super().__init__(mae)
        self.cena, self.tamanho = None, (0, 0)
        self.barras, self.dizer = rotulo(self), Dizer(self, ((28, 3), (24, 5), (20, 18)))
        self.bind("<Button-1>", lambda e: tela.acoes["dispensar"]())
        self.barras.bind("<Button-1>", lambda e: tela.acoes["dispensar"]())

    def mostra(self, c, bico: tuple) -> None:
        """`para` já desenhou. O biquinho é só do desenho novo."""

    def para(self, c) -> tuple[int, int]:
        if c != self.cena:
            self._escreve(c)
        return self.tamanho

    def _escreve(self, c) -> None:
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

    LADO, tamanho = 46, (5 * 46 + 8, 78)

    def __init__(self, mae: tk.Misc, tela):
        super().__init__(mae)
        self.ao_passar = tela.ao_passar
        self.botoes, self.nome = Botoes(self, 20, tela.acoes, tela.ao_passar), rotulo(self, 14)
        self.botoes.coloca(4, 4, self.LADO, self.LADO)
        self.nome.place(x=6, y=52, width=self.tamanho[0] - 12)
        self.fonte = tkfont.Font(root=mae, font=self.nome["font"])

    def mostra(self, c) -> None:
        self.botoes.mostra(c)
        poe(self.nome, text=encurta(c.apoio, self.fonte.measure, self.tamanho[0] - 12))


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
    tamanho = TAMANHO

    def __init__(self, mae: tk.Misc, tela):
        super().__init__(mae)
        self.linhas = {}
        for i, (forma, nome) in enumerate(FORMAS.items()):
            w = self.linhas[forma] = rotulo(self, 17, acao=lambda forma=forma: tela.acoes["forma"](forma), text=f"   {nome}", compound="left", anchor="w")
            w.place(x=6, y=6 + self.LINHA * i, width=self.TAMANHO[0] - 12, height=self.LINHA)
            w.bind("<Enter>", lambda e, w=w: w.config(bg=RELEVO))
            w.bind("<Leave>", lambda e, w=w: w.config(bg=FUNDO))

    def mostra(self, escolhida: str, bico: tuple) -> None:
        for forma, w in self.linhas.items():
            cor = VERDE if forma == escolhida else FRACO
            poe(w, image=foto(self, miniatura, forma, cor), fg=TEXTO if forma == escolhida else FRACO, padx=10)


class Circulo(Camada):
    """Só o sinal. Um clique pausa e outro volta; segurar e puxar muda de lugar."""

    D, LADO = 56, 96
    tamanho = LADO, LADO

    def __init__(self, mae: tk.Misc, tela):
        super().__init__(mae)
        self.vista, self.nova, self.pega, self.lugar = None, None, None, (0, 0, 0, 0)
        self.config(cursor="hand2")

        def desce(e):
            self.pega, self.andou = (e.x_root, e.y_root), False

        def anda(e):
            if self.pega and (self.andou or math.dist(self.pega, (e.x_root, e.y_root)) > 5):  # a mão treme no clique
                tela.move(e.x_root - self.pega[0], e.y_root - self.pega[1])
                self.pega, self.andou = (e.x_root, e.y_root), True

        def sobe(e):
            pega, self.pega = self.pega, None
            if pega:
                tela.largou() if self.andou else tela.acoes["pausar"]()

        for evento, faz in (("<Button-1>", desce), ("<B1-Motion>", anda), ("<ButtonRelease-1>", sobe)):
            self.bind(evento, faz)

    def mostra(self, estado: str, modo: str, nivel: int, giro: int, mouse: bool) -> None:
        self.nova = self.D, self.LADO, estado, modo, nivel, giro, mouse, True

    def coloca(self, x: int, y: int) -> None:
        self.lugar = x, y, x + self.LADO, y + self.LADO
        if (self.nova, x, y) != self.vista:
            self.vista = self.nova, x, y
            self.desenha(sinal(*self.nova), x, y)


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

    M = 22
    # De 36 a 52 pontos, as falas comuns ocupam as mesmas linhas (medido ao lado do Anki): vale a maior.
    DEGRAUS = ((52, 4), (44, 6), (38, 8), (32, 11), (26, 18))

    def __init__(self, mae: tk.Misc, tela):
        super().__init__(mae)
        m, self.cena, acoes, ao_passar = self.M, None, tela.acoes, tela.ao_passar
        self.ao_passar = ao_passar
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

    def mostra(self, c, largura: int, altura: int) -> None:
        if (c, largura, altura) == self.cena:
            return
        self.cena, self.tamanho = (c, largura, altura), (largura, altura)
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

    def _fala(self, c, y: int, util: int, fundo: str) -> int:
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

    def _ouvi(self, c, y: int, base: int, largura: int, fundo: str) -> int:
        alto = self.ouvi.poe("", f"“{c.ouvi}”", "", largura - 2 * self.M - 48, FRACO, fundo) if c.ouvi else 0
        if not alto or y + alto > base:
            self.orelha.place_forget()
            self.ouvi.place_forget()
            return y
        poe(self.orelha, fg=APAGADO, bg=fundo)
        self.orelha.place(x=self.M + 6, y=y + 7)
        self.ouvi.place(x=self.M + 48, y=y, width=largura - 2 * self.M - 48, height=alto)
        return y + alto + 20

    def _antes(self, c, y: int, base: int, largura: int, fundo: str) -> None:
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
