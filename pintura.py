"""O desenho do pop-up, sem janela nenhuma: o vidro, as peças, o sinal redondo e as letras, em uma imagem.

As janelas mostram estas imagens, e pranchas.py grava as mesmas em PNG para conferir com as telas de referência.
As formas são do PIL. As letras são do Windows (GDI): ficam tão nítidas quanto as de qualquer programa, e um símbolo
que falta na fonte (⇄, emoji) sai em outra, sozinho. As cores são sempre as de `tema.atual`.
"""
import ctypes
import functools
import math
import re
from ctypes import wintypes
from dataclasses import dataclass, field

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import tema

_gdi = ctypes.WinDLL("gdi32")
for _f, _args, _volta in (
    (_gdi.CreateCompatibleDC, [wintypes.HDC], wintypes.HDC),
    (_gdi.CreateDIBSection, [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.HANDLE, wintypes.DWORD], wintypes.HBITMAP),
    (_gdi.SelectObject, [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ),
    (_gdi.DeleteObject, [wintypes.HGDIOBJ], wintypes.BOOL),
    (_gdi.DeleteDC, [wintypes.HDC], wintypes.BOOL),
    (_gdi.CreateFontW, [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR], wintypes.HFONT),
    (_gdi.SetTextColor, [wintypes.HDC, wintypes.COLORREF], wintypes.COLORREF),
    (_gdi.SetBkMode, [wintypes.HDC, ctypes.c_int], ctypes.c_int),
    (_gdi.ExtTextOutW, [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.UINT, ctypes.c_void_p, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_void_p], wintypes.BOOL),
    (_gdi.GetTextExtentPoint32W, [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.SIZE)], wintypes.BOOL),
    (_gdi.GetGlyphIndicesW, [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.WORD), wintypes.DWORD], wintypes.DWORD),
):  # fmt: skip
    _f.argtypes, _f.restype = _args, _volta


class _Mapa(ctypes.Structure):  # BITMAPINFOHEADER
    _fields_ = [("tamanho", wintypes.DWORD), ("largura", wintypes.LONG), ("altura", wintypes.LONG), ("planos", wintypes.WORD), ("bits", wintypes.WORD),
                *((n, wintypes.DWORD) for n in ("compressao", "bytes", "x", "y", "cores", "importantes"))]  # fmt: skip


FORTE, FORTE_MIUDA, NORMAL, ICONES = "Segoe UI Variable Display Semib", "Segoe UI Variable Text Semibold", "Segoe UI Variable Text", "Segoe Fluent Icons"
# O sol e a lua mostram o modo para onde o clique leva. O cadeado aberto é o da permissão total: as travas estão soltas.
ICONE = {"raio": "\ue945", "cadeado": "\ue72e", "aberto": "\ue785", "engrenagem": "\ue713", "sol": "\ue706", "lua": "\ue708", "tamanho": "\ue740",
         "fechar": "\ue8bb", "ouvir": "\ue767", "mic": "\uec71", "pausar": "\uf8ae", "voltar": "\uf5b0"}  # fmt: skip
FORA = 18  # quanto a imagem passa do corpo, de cada lado: é onde ficam a sombra e o bico


# ---------------------------------------------------------------- as letras
class Superficie:
    """Um pedaço de memória em que o Windows escreve e de onde ele leva uma janela em camadas para a tela."""

    def __init__(self, largura: int, altura: int):
        self.largura, self.altura, self.pontos = largura, altura, ctypes.c_void_p()
        self.dc = _gdi.CreateCompatibleDC(None)
        self.mapa = _gdi.CreateDIBSection(self.dc, ctypes.byref(_Mapa(ctypes.sizeof(_Mapa), largura, -altura, 1, 32)), 0, ctypes.byref(self.pontos), None, 0)
        self.antes = _gdi.SelectObject(self.dc, self.mapa)

    def poe(self, dados: bytes) -> None:
        ctypes.memmove(self.pontos, dados, len(dados))

    def remenda(self, dados: bytes, x: int, y: int, largura: int) -> None:
        """Troca só um pedaço, linha por linha."""
        passo, linha = self.largura * 4, largura * 4
        for i in range(len(dados) // linha):
            ctypes.memmove(self.pontos.value + (y + i) * passo + x * 4, dados[i * linha : (i + 1) * linha], linha)

    def solta(self) -> None:
        if self.dc:
            _gdi.SelectObject(self.dc, self.antes)
            _gdi.DeleteObject(self.mapa)
            _gdi.DeleteDC(self.dc)
            self.dc = None


@functools.lru_cache(maxsize=None)
def _regua() -> int:
    return _gdi.CreateCompatibleDC(None)


@functools.lru_cache(maxsize=None)
def _fonte(familia: str, px: int) -> int:
    """São sempre as mesmas, umas trinta: ficam prontas até o programa fechar. O 5 pede letra com ClearType."""
    return _gdi.CreateFontW(-px, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, familia)


_RARO = re.compile("[^\0-\u017f–—‘’“”•…]")


def _familia(texto: str, familia: str) -> str:
    """A letra das falas não pega de outra fonte um símbolo que não tem (⇌, Ⅱ, ℃): sairia uma caixinha. A miúda, quase igual, pega."""
    if familia != FORTE or not _RARO.search(texto):
        return familia
    n = len(texto.encode("utf-16-le")) // 2
    desenhos = (wintypes.WORD * n)()
    _gdi.SelectObject(_regua(), _fonte(FORTE, 28))
    _gdi.GetGlyphIndicesW(_regua(), texto, n, desenhos, 1)
    return FORTE_MIUDA if 0xFFFF in desenhos else FORTE


def _tamanho(texto: str, familia: str, px: int) -> wintypes.SIZE:
    tamanho = wintypes.SIZE()
    _gdi.SelectObject(_regua(), _fonte(_familia(texto, familia), px))
    _gdi.GetTextExtentPoint32W(_regua(), texto, len(texto.encode("utf-16-le")) // 2, ctypes.byref(tamanho))
    return tamanho


def mede(texto: str, familia: str, px: int) -> int:
    return _tamanho(texto, familia, px).cx


@functools.lru_cache(maxsize=None)
def alto(familia: str, px: int) -> int:
    """A altura de uma linha."""
    return _tamanho("x", familia, px).cy


def escreve(im: Image.Image, letras: list) -> None:
    """As letras por cima da imagem, sem retângulo atrás. Cada uma: (x, y, texto, família, tamanho, cor), com (x, y) no
    canto de cima. Só vale sobre a parte opaca, porque o Windows não sabe de transparência."""
    for x, y, texto, familia, px, cor in letras:
        n, r, g, b = len(texto.encode("utf-16-le")) // 2, *(int(cor[i : i + 2], 16) for i in (1, 3, 5))
        caixa = max(0, x - 2), max(0, y), min(im.width, x + mede(texto, familia, px) + 2), min(im.height, y + alto(familia, px))
        folha = Superficie(caixa[2] - caixa[0], caixa[3] - caixa[1])  # só o pedaço em que ela cai: o painel tem 740 mil pontos
        folha.poe(im.crop(caixa).convert("RGB").tobytes("raw", "BGRX"))
        _gdi.SelectObject(folha.dc, _fonte(_familia(texto, familia), px))
        _gdi.SetBkMode(folha.dc, 1)
        _gdi.SetTextColor(folha.dc, r | g << 8 | b << 16)
        _gdi.ExtTextOutW(folha.dc, x - caixa[0], y - caixa[1], 0, None, texto, n, None)
        _gdi.GdiFlush()
        im.paste(Image.frombuffer("RGB", (folha.largura, folha.altura), ctypes.string_at(folha.pontos, folha.largura * folha.altura * 4), "raw", "BGRX", 0, 1), caixa[:2])
        folha.solta()


def dados(im: Image.Image, opaca: bool = False) -> bytes:
    """A imagem do jeito que uma Superficie guarda."""
    return im.tobytes("raw", "BGRA") if opaca else im.convert("RGBa").tobytes("raw", "BGRa")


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


@dataclass(frozen=True)
class Fala:
    """Um texto para ler, já em linhas e na maior letra em que cabe inteiro."""

    linhas: list
    final: list  # em letra menor
    nota: str
    familia: str
    px: int
    miuda: int
    alto: int
    larga: int


@functools.lru_cache(maxsize=64)
def arruma(nota: str, texto: str, fim: str, largura: int, degraus: tuple, familia: str = FORTE) -> Fala:
    """`degraus`: (tamanho da letra, até quantas linhas). O `fim` vai em letra menor, sem ser cortado."""
    inteiro = f"{nota}. {texto}".strip() if nota else texto
    for px, limite in degraus:
        linhas, coube = quebra(inteiro, lambda s: mede(s, familia, px), largura, limite)
        if coube:
            break
    miuda = round(degraus[0][0] * 0.68)
    final = quebra(fim, lambda s: mede(s, NORMAL, miuda), largura, 3)[0] if fim else []
    larga = max([mede(li, familia, px) for li in linhas] + [mede(li, NORMAL, miuda) for li in final], default=0)
    return Fala(linhas, final, nota, familia, px, miuda, len(linhas) * alto(familia, px) + len(final) * alto(NORMAL, miuda), larga)


# ----------------------------------------------------------------- o vidro
def _grade(largura: int, altura: int, conta) -> Image.Image:
    """Uma máscara suave: `conta(x, y)`, de 0 a 1, é feita em poucos pontos e esticada."""
    n, m = (48 if largura > 1 else 1), (24 if altura > 1 else 1)
    dados = bytes(round(255 * min(1.0, max(0.0, conta(i / max(1, n - 1), j / max(1, m - 1))))) for j in range(m) for i in range(n))
    return Image.frombytes("L", (n, m), dados).resize((largura, altura), Image.Resampling.BICUBIC)


def mancha(largura: int, altura: int, desenha, k: int = 4) -> Image.Image:
    """Uma máscara desenhada grande e reduzida: bordas lisas. `desenha` recebe o lápis e a escala."""
    im = Image.new("L", (largura * k, altura * k), 0)
    desenha(ImageDraw.Draw(im), k)
    return im.reduce(k)


def tinge(mascara: Image.Image, de: str, ate: str = "", forca: float = 1.0) -> Image.Image:
    """A máscara com cor, que pode mudar de cima para baixo."""
    im = Image.new("RGB", mascara.size, de)
    if ate:
        cima, baixo = (mascara.getbbox() or (0, 0, 0, 1))[1::2]
        im.paste(ate, (0, 0), _grade(1, im.height, lambda _, y: (y * im.height - cima) / max(1, baixo - cima)).resize(im.size))
    im.putalpha(mascara if forca == 1.0 else mascara.point(lambda a: round(a * forca)))
    return im


@functools.lru_cache(maxsize=32)
def _quina(raio: int) -> Image.Image:
    return mancha(raio, raio, lambda l, k: l.ellipse((0, 0, 2 * raio * k - 1, 2 * raio * k - 1), fill=255), 8)


@functools.lru_cache(maxsize=4)
def _bico(lado: str) -> Image.Image:
    """A ponta que mostra de quem é a janela: 24 pontos de base e 10 de altura, com a pontinha redonda."""

    def desenha(l, k):
        l.polygon([v * k for v in (0, 11, 0, 10, 2.5, 10, 10.8, 0.9, 13.2, 0.9, 21.5, 10, 24, 10, 24, 11)], fill=255)
        l.ellipse([v * k for v in (10.5, 0.4, 13.5, 3.4)], fill=255)

    vira = {"baixo": Image.Transpose.ROTATE_180, "esquerda": Image.Transpose.ROTATE_90, "direita": Image.Transpose.ROTATE_270}
    im = mancha(24, 11, desenha, 8)
    return im.transpose(vira[lado]) if lado in vira else im


def forma(largura: int, altura: int, raio: int, fora: int = 0, bico: tuple = ()) -> Image.Image:
    """A silhueta: um retângulo de cantos redondos no meio de `fora` pontos vazios. `bico`: o lado de onde ele sai
    ("cima", "baixo", "esquerda" ou "direita") e a distância até o canto do corpo."""
    im = Image.new("L", (largura + 2 * fora, altura + 2 * fora), 0)
    im.paste(255, (fora, fora, fora + largura, fora + altura))
    if raio:
        q, vira = _quina(raio), Image.Transpose
        for x, y, canto in ((0, 0, q), (largura - raio, 0, q.transpose(vira.FLIP_LEFT_RIGHT)), (0, altura - raio, q.transpose(vira.FLIP_TOP_BOTTOM)),
                            (largura - raio, altura - raio, q.transpose(vira.ROTATE_180))):  # fmt: skip
            im.paste(canto, (fora + x, fora + y))
    if bico:
        lado, onde = bico
        x, y = {"cima": (onde - 12, -10), "baixo": (onde - 12, altura - 1), "esquerda": (-10, onde - 12), "direita": (largura - 1, onde - 12)}[lado]
        ponta, x, y = _bico(lado), x + fora, y + fora
        im.paste(ImageChops.lighter(ponta, im.crop((x, y, x + ponta.width, y + ponta.height))), (x, y))
    return im


def _luz(luz: tema.Luz):
    if luz.onde == "topo":
        return lambda x, y: luz.forca * max(0.0, 1 - math.hypot((x - luz.x) / luz.largo, y / luz.alto)) ** 1.3
    if luz.onde == "fim":
        return lambda x, y: luz.forca * (1 - (1 - x) / luz.largo - (1 - y) / luz.alto)
    return lambda x, y: luz.forca * (1 - x / luz.largo - y / luz.alto)


def vidro(largura: int, altura: int, raio: int, v: tema.Vidro, fora: int = 0, bico: tuple = ()) -> Image.Image:
    """Uma janela vazia, sem a sombra, ou uma peça (com `fora` em zero). Não mude a imagem que volta: copie."""
    return (_janela_pronta if largura * altura > 50_000 else _peca_pronta)(largura, altura, raio, v, fora, bico)


def _vidro(largura: int, altura: int, raio: int, v: tema.Vidro, fora: int, bico: tuple) -> Image.Image:
    silhueta = forma(largura, altura, raio, fora, bico)
    corpo = Image.new("RGB", silhueta.size, v.corpo)
    if v.ate:
        corpo.paste(v.ate, (fora, 0), _grade(largura, 1, lambda x, _: x).resize((largura, corpo.height)))
        corpo.paste(v.ate, (fora + largura, 0, corpo.width, corpo.height))
    for luz in v.luzes:
        corpo.paste(luz.cor, (fora, fora), _grade(largura, altura, _luz(luz)))
    cor, cima, baixo = v.borda
    if cima or baixo:
        fio = ImageChops.subtract(silhueta, silhueta.filter(ImageFilter.MinFilter(3)) if bico else forma(largura - 2, altura - 2, max(0, raio - 1), fora + 1))
        corpo.paste(cor, (0, 0), ImageChops.multiply(fio, _grade(*silhueta.size, lambda x, y: cima + (baixo - cima) * (x + y) / 2)))
    if v.fio:
        cor, forca, meio, metade = v.fio
        for y, quanto in ((0, 1.0), (1, 0.35)):
            corpo.paste(cor, (fora, fora + y), _grade(largura, 1, lambda x, _: forca * quanto * max(0.0, 1 - abs(x - meio) / metade) ** 1.2))
    corpo.putalpha(silhueta)
    return corpo


# As peças pequenas são sempre as mesmas. As janelas mudam de altura com o texto e ocupam até 1,5 MB cada: poucas ficam.
_peca_pronta, _janela_pronta = functools.lru_cache(maxsize=48)(_vidro), functools.lru_cache(maxsize=2)(_vidro)


@functools.lru_cache(maxsize=2)
def sombra(silhueta: tuple, sombras: tuple) -> Image.Image:
    """A sombra de uma janela. `silhueta`: o que `forma` recebe."""
    mascara = forma(*silhueta)
    im = Image.new("RGBA", mascara.size, (0, 0, 0, 0))
    for cor, forca, desce, borra in sombras:
        im.alpha_composite(tinge(ImageChops.offset(mascara, 0, desce).filter(ImageFilter.GaussianBlur(borra)), cor, forca=forca))
    return im


# ----------------------------------------------------------------- o sinal
GIRO = 12  # quantos desenhos tem uma volta do giro


@functools.lru_cache(maxsize=16)
def _letra(arquivo: str, px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype("C:\\Windows\\Fonts\\" + arquivo, px)


def _disco(c: float, u: float, r: float, x: float = 0.0, y: float = 0.0):
    return lambda l, k: l.ellipse([(c + (v + s * r) * u) * k for s in (-1, 1) for v in (x, y)], fill=255)


def _poligono(c: float, u: float, r: float, lados: int, vira: float, redondo: float):
    """De quinas redondas: o polígono menor, com um disco em cada ponta e um traço grosso entre elas."""

    def desenha(l, k):
        ponta = [(c + (r - redondo * 1.4) * u * f(math.radians(vira + a * 360 / lados))) * k for a in range(lados) for f in (math.cos, math.sin)]
        l.polygon(ponta, fill=255)
        l.line([*ponta, *ponta[:2]], fill=255, width=round(2 * redondo * u * k))
        for x, y in zip(ponta[::2], ponta[1::2]):
            l.ellipse([x - redondo * u * k, y - redondo * u * k, x + redondo * u * k, y + redondo * u * k], fill=255)

    return desenha


@functools.lru_cache(maxsize=96)
def _sinal(qual: str, d: int, lado: int, estado: str, modo: str, nivel: int, giro: int, mouse: bool, solto: bool, vazado: bool) -> Image.Image:
    t, im = tema.TEMAS[qual], Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    u, c = d / 56, lado / 2
    disco, poligono = functools.partial(_disco, c, u), functools.partial(_poligono, c, u)

    def cola(desenha, de, ate="", forca=1.0, borra=0.0):
        m = mancha(lado, lado, desenha)
        im.alpha_composite(tinge(m.filter(ImageFilter.GaussianBlur(borra)) if borra else m, de, ate, forca))

    def fura(desenha):
        """Tira o que está embaixo: a peça que vem por cima fica solta, seja qual for a cor do fundo."""
        im.putalpha(ImageChops.subtract(im.getchannel("A"), mancha(lado, lado, desenha)))

    def corpo():
        im.alpha_composite(vidro(d, d, d // 2, t.disco), ((lado - d) // 2, (lado - d) // 2))

    def aro(r, grosso):
        return lambda l, k: l.ellipse([(c + s * r * u) * k for s in (-1, -1, 1, 1)], outline=255, width=max(1, round(grosso * u * k)))

    def arco(r, grosso, comeco, volta):
        """Um pedaço de aro que nasce apagado e acende até a ponta, que é redonda."""

        def desenha(l, k):
            for i in range(30):
                de = comeco + volta * i / 30 - 90
                l.arc([(c + s * r * u) * k for s in (-1, -1, 1, 1)], de, de + volta / 30 + 1, fill=round(255 * (i + 1) / 30), width=round(grosso * u * k))
            x, y = (c + (r - grosso / 2) * u * f(math.radians(comeco + volta - 90)) for f in (math.cos, math.sin))
            l.ellipse([(v + s * grosso * u / 2) * k for s in (-1, 1) for v in (x, y)], fill=255)

        return desenha

    def microfone(vezes=1.0, cortado=False):
        def desenha(l, k):
            p = lambda *v: [(c + a * u * vezes) * k for a in v]  # noqa: E731
            g = round(1.75 * u * vezes * k)
            l.rounded_rectangle(p(-4.5, -12.4, 4.5, 4.4), 4.5 * u * vezes * k, fill=255)
            l.arc(p(-8.7, -8.8, 8.7, 8.6), 5, 175, fill=255, width=g)
            l.line(p(0, 7.6, 0, 12.6), fill=255, width=g)
            if cortado:
                l.line(p(-4.8, 12.4, 4.8, 12.4), fill=255, width=g)
                l.line(p(-11.6, -12.2, 11.6, 12.2), fill=0, width=round(5.4 * u * vezes * k))
                l.line(p(-10.6, -11.2, 10.6, 11.2), fill=255, width=g)

        return desenha

    def pausa(l, k):
        for x in (-8.2, 2.5):
            l.rounded_rectangle([(c + v * u) * k for v in (x, -9.6, x + 5.7, 9.6)], 1.5 * u * k, fill=255)

    def toca(l, k):
        l.polygon([(c + v * u) * k for v in (-6, -9.5, 10, 0, -6, 9.5)], fill=255)

    def palavra(texto, px, arquivo="seguisb.ttf", x=0.0):
        return lambda l, k: l.text(((c + x * u) * k, (c + x * u) * k), texto, font=_letra(arquivo, round(px * u * k)), fill=255, anchor="mm")

    calmo = estado not in ("pergunta", "erro")
    if mouse:
        corpo()
        cola(toca if estado == "pausado" else pausa, t.microfone)
    elif estado == "pergunta" and vazado:
        cola(poligono(31, 4, 0, 4), t.tinta)
        fura(poligono(28.4, 4, 0, 3))
        cola(palavra("?", 26), t.tinta)
    elif estado == "pergunta":
        cola(poligono(36, 4, 0, 6), t.ambar[0], forca=0.55, borra=4 * u)
        if t.fio_do_ambar:
            cola(poligono(37.2, 4, 0, 6.6), t.fio_do_ambar)
        cola(poligono(36, 4, 0, 6), *t.ambar)
        cola(palavra("?", 33), t.tinta)
    elif estado == "erro":
        cola(poligono(30.5, 8, 22.5, 2), t.placa)
        cola(palavra("!", 36), "#ffffff")
    elif estado == "ouvindo" and nivel:
        cola(disco(30 + nivel * 0.8), t.halo, forca=0.26)
        cola(aro(30 + nivel * 0.8, 1.2), t.halo, forca=0.5)
        cola(disco(28), *t.voz)
        cola(microfone(), t.na_voz)
    elif estado == "ouvindo":
        if solto:
            cola(disco(33.5), t.halo, forca=0.18)
            corpo()
        cola(aro(28, 9), t.halo, forca=0.30, borra=3.4 * u)
        cola(aro(33.5, 1.2), t.halo, forca=0.35)
        cola(aro(28, 3.9), *t.anel)
        cola(microfone(), t.microfone)
    elif estado in ("fazendo", "carregando"):
        if solto:
            corpo()
        # Quem não distingue o azul do cinza vê o microfone: ele só existe enquanto carrega.
        (r, grosso), (cor, trilho) = ((23.5, 4.2) if estado == "carregando" else (17.5, 4.6)) if solto else (26, 6.4), t.giro if estado == "fazendo" else t.espera
        cola(aro(r, grosso), trilho)
        cola(arco(r, grosso, giro * 360 / GIRO, 235), cor)
        if estado == "carregando":
            cola(microfone(0.8), t.mudo)
    else:  # pausado
        if solto:
            corpo()
        cola(microfone(1.0 if solto else 1.15, cortado=True), t.mudo)
    if modo == "total" and calmo:
        cola(aro(33.5, 1.6), t.aro_do_perigo)
    if modo in ("rápido", "total") and calmo and not mouse:
        cor, traco, desenho = (t.selo, t.no_selo, "raio") if modo == "rápido" else (t.perigo, t.no_perigo, "aberto")
        fura(disco(13.3, 19, 19))
        cola(disco(11.5, 19, 19), cor)
        cola(palavra(ICONE[desenho], 14.5, "SegoeIcons.ttf", 19), traco)
    return im


def sinal(d: int, lado: int, estado: str, modo: str = "", nivel: int = 0, giro: int = 0, mouse: bool = False, solto: bool = False, vazado: bool = False) -> Image.Image:
    """O estado, num disco de `d` pontos no meio de um quadro transparente. Cada estado tem forma própria, para ser visto de
    relance e por quem não distingue as cores: anel (ouvindo), disco cheio (voz entrando, com o volume de 1 a 8), giro
    (fazendo), losango (pergunta), placa (problema) e microfone cortado (pausado). Não mude a imagem que volta.

    `mouse`: mostra o que o clique faz. `solto`: é o círculo, com vidro embaixo. `vazado`: na barra da pergunta, que já é âmbar."""
    return _sinal(tema.atual.nome, d, lado, estado, modo, nivel, giro, mouse, solto, vazado)


@functools.lru_cache(maxsize=8)
def _sombra_do_sinal(qual: str, d: int, lado: int, estado: str) -> Image.Image:
    c, u = lado / 2, d / 56
    mascara = mancha(lado, lado, {"pergunta": _poligono(c, u, 36, 4, 0, 6), "erro": _poligono(c, u, 30.5, 8, 22.5, 2)}.get(estado, _disco(c, u, 28)))
    im = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    for cor, forca, desce, borra in tema.TEMAS[qual].disco.sombras:
        im.alpha_composite(tinge(ImageChops.offset(mascara, 0, desce).filter(ImageFilter.GaussianBlur(borra)), cor, forca=forca))
    return im


def sombra_do_sinal(d: int, lado: int, estado: str) -> Image.Image:
    """A do círculo solto."""
    return _sombra_do_sinal(tema.atual.nome, d, lado, estado)


@functools.lru_cache(maxsize=32)
def _barrinhas(qual: str, altura: int, nota: str) -> Image.Image:
    t, passo = tema.TEMAS[qual], altura * 0.29
    im, (cor, n) = Image.new("RGBA", (round(altura * 1.12), altura), (0, 0, 0, 0)), t.notas[nota]
    for acesas in (False, True):

        def desenha(l, k, acesas=acesas):
            for i in range(4):
                if (i < n) == acesas:
                    x, topo = i * passo * k, altura * (0.66 - 0.22 * i) * k
                    l.rounded_rectangle((x, topo, x + passo * 0.68 * k, altura * k - 1), passo * 0.34 * k, fill=255)

        im.alpha_composite(tinge(mancha(im.width, altura, desenha), cor if acesas else t.barra_vazia))
    return im


def barrinhas(altura: int, nota: str) -> Image.Image:
    """A nota como sinal de celular: 1 barra é De novo, 4 é Fácil."""
    return _barrinhas(tema.atual.nome, altura, nota)


# ------------------------------------------------------- uma janela desenhada
@dataclass
class Quadro:
    """Uma janela pronta para mostrar. As medidas são em pontos, a partir do canto de cima do corpo."""

    im: Image.Image | None  # RGBA: o corpo no meio de `fora` pontos vazios
    sombra: Image.Image | None  # do mesmo tamanho; None se a janela não tem
    fora: int
    tamanho: tuple[int, int]  # do corpo
    zonas: dict = field(default_factory=dict)  # o que se clica -> (x0, y0, x1, y1)
    textos: dict = field(default_factory=dict)  # nome -> o que ficou escrito
    cores: dict = field(default_factory=dict)  # nome -> a cor da letra
    vidros: dict = field(default_factory=dict)  # "corpo", "cartao" ou o nome do botão -> o Vidro usado
    sinal: tuple = ()  # onde ele é mostrado: x, y e lado do quadro, tamanho do disco e se é vazado
    usada: int = 0  # o tamanho da letra da fala

    def lido(self, nome: str = "fala") -> str:
        """Um texto de várias linhas, inteiro."""
        return " ".join(t for n, t in self.textos.items() if isinstance(n, str) and n.partition(".")[0] == nome and t)


class Folha:
    """Onde uma janela é montada: primeiro as peças, e no fim todas as letras de uma vez."""

    def __init__(self, largura: int, altura: int, raio: int, v: tema.Vidro, bico: tuple = ()):
        fora = FORA if raio else 0  # sem cantos redondos, ela encosta nas bordas da tela: não há onde pôr sombra
        if raio:
            im, atras = vidro(largura, altura, raio, v, fora, bico).copy(), sombra((largura, altura, raio, fora, bico), v.sombras)
        else:
            im, atras = Image.new("RGBA", (largura, altura), v.corpo), None  # grande demais para guardar pronta
            im.paste(v.borda[0], (0, 0, 1, altura), Image.new("L", (1, altura), round(255 * v.borda[1])))
        self.q, self.letras = Quadro(im, atras, fora, (largura, altura), vidros={"corpo": v}), []

    def cola(self, im: Image.Image, x: int, y: int) -> None:
        self.q.im.alpha_composite(im, (x + self.q.fora, y + self.q.fora))

    def peca(self, nome, caixa: tuple, raio: int, v: tema.Vidro) -> None:
        """Um retângulo de cantos redondos, com a sombra dele se tiver uma."""
        (x0, y0, x1, y1), self.q.vidros[nome] = caixa, v
        if v.sombras:
            self.cola(sombra((x1 - x0, y1 - y0, raio, FORA, ()), v.sombras), x0 - FORA, y0 - FORA)
        self.cola(vidro(x1 - x0, y1 - y0, raio, v), x0, y0)

    def risco(self, x: int, y: int, largura: int) -> None:
        self.cola(Image.new("RGBA", (largura, 1), tema.atual.risco), x, y)

    def escreve(self, nome, x: int, y: int, texto: str, familia: str, px: int, cor: str) -> None:
        self.q.textos[nome], self.q.cores[nome] = texto, cor
        if texto:
            self.letras.append((x + self.q.fora, y + self.q.fora, texto, familia, px, cor))

    def fala(self, nome: str, x: int, y: int, f: Fala, cor: str, cor_da_nota: str = "") -> None:
        for i, li in enumerate(f.linhas):
            dx = 0
            if f.nota and cor_da_nota and i == 0:
                self.escreve(f"{nome}.nota", x, y, f"{f.nota}.", f.familia, f.px, cor_da_nota)
                dx, li = mede(f"{f.nota}. ", f.familia, f.px), li[len(f.nota) + 2 :]
            self.escreve(f"{nome}.{i}", x + dx, y, li, f.familia, f.px, cor)
            y += alto(f.familia, f.px)
        for i, li in enumerate(f.final):
            self.escreve(f"{nome}.fim{i}", x, y, li, NORMAL, f.miuda, cor)
            y += alto(NORMAL, f.miuda)
        if nome == "fala":
            self.q.usada = f.px

    def icone(self, qual: str, caixa: tuple, px: int, cor: str) -> None:
        x0, y0, x1, y1 = caixa
        self.letras.append((self.q.fora + (x0 + x1 - mede(ICONE[qual], ICONES, px)) // 2, self.q.fora + (y0 + y1 - alto(ICONES, px)) // 2, ICONE[qual], ICONES, px, cor))

    def botao(self, nome: str, caixa: tuple, icone: str, texto: str, px: int, cor: str, v: tema.Vidro) -> None:
        """Um botão com ícone e palavra. O ícone pode ser "ligado" ou "desligado": uma lâmpada."""
        x0, y0, x1, y1 = caixa
        self.q.zonas[nome], self.q.textos[nome], self.q.cores[nome] = caixa, texto, cor
        self.peca(nome, caixa, round((y1 - y0) * 0.22), v)
        do_icone, vao = round(px * 1.05), round(px * 0.5) if texto else 0
        li = mede(ICONE[icone], ICONES, do_icone) if icone in ICONE else px
        x = x0 + (x1 - x0 - li - vao - mede(texto, FORTE_MIUDA, px)) // 2
        if icone in ICONE:
            self.icone(icone, (x, y0, x + li, y1), do_icone, cor)
        else:
            aceso = icone == "ligado"
            lampada = mancha(px, px, lambda l, k: l.ellipse((k, k, (px - 1) * k, (px - 1) * k), fill=255 * aceso, outline=255, width=round(px * 0.13 * k)))
            self.cola(tinge(lampada, tema.atual.anel[1] if aceso else cor), x, (y0 + y1 - px) // 2)
        if texto:
            self.letras.append((self.q.fora + x + li + vao, self.q.fora + (y0 + y1 - alto(FORTE_MIUDA, px)) // 2 - round(px * 0.04), texto, FORTE_MIUDA, px, cor))

    def pronta(self) -> Quadro:
        escreve(self.q.im, self.letras)
        return self.q
