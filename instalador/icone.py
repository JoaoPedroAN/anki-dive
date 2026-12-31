"""Desenha o ícone do Ankidive (o anel verde do "ouvindo", com o microfone) com as cores de tema.py.
Uso: python instalador/icone.py PASTA  -> ankidive.ico e ankidive.png"""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tema  # noqa: E402

L = 1024


def cor(h: str) -> tuple:
    return tuple(int(h[i : i + 2], 16) for i in (1, 3, 5))


def degrade(de: str, ate: str) -> Image.Image:
    return Image.composite(Image.new("RGB", (L, L), cor(ate)), Image.new("RGB", (L, L), cor(de)), Image.linear_gradient("L").resize((L, L)))


def mascara(desenha) -> Image.Image:
    m = Image.new("L", (L, L))
    desenha(ImageDraw.Draw(m))
    return m


def icone(miudo: bool) -> Image.Image:
    """Nos tamanhos pequenos o anel e o microfone são mais grossos, para não virarem um borrão."""
    t = tema.ESCURO
    quadro = mascara(lambda d: d.rounded_rectangle((24, 24, L - 24, L - 24), 230, fill=255))
    im = degrade("#2b3340", "#0d1119")
    r, grosso = (372, 104) if miudo else (330, 58)
    anel = mascara(lambda d: d.ellipse((512 - r, 512 - r, 512 + r, 512 + r), outline=255, width=grosso))
    im.paste(Image.new("RGB", (L, L), cor(t.halo)), mask=anel.filter(ImageFilter.GaussianBlur(46)))
    im.paste(degrade(*t.anel), mask=anel)
    k = 1.25 if miudo else 1.0

    def mic(d):
        p = lambda x, y: (512 + x * k, 500 + y * k)  # noqa: E731
        g = round((40 if miudo else 30) * k)
        d.rounded_rectangle((*p(-58, -170), *p(58, 60)), 58 * k, fill=255)
        d.arc((*p(-112, -110), *p(112, 114)), 0, 180, fill=255, width=g)
        d.rectangle((512 - g / 2, p(0, 100)[1], 512 + g / 2, p(0, 172)[1]), fill=255)
        d.rounded_rectangle((*p(-70, 158), 512 + 70 * k, p(0, 158)[1] + g), g / 2, fill=255)

    im.paste(Image.new("RGB", (L, L), (240, 244, 250)), mask=mascara(mic))
    im.putalpha(ImageChops.multiply(quadro, Image.new("L", (L, L), 255)))
    return im


if __name__ == "__main__":
    pasta = Path(sys.argv[1])
    grande, pequeno = icone(False), icone(True)
    lados = (16, 20, 24, 32, 40, 48, 64, 128, 256)
    todos = [(pequeno if n <= 40 else grande).resize((n, n), Image.LANCZOS) for n in lados]
    todos[-1].save(pasta / "ankidive.ico", append_images=todos[:-1], sizes=[(n, n) for n in lados])
    grande.resize((256, 256), Image.LANCZOS).save(pasta / "ankidive.png")
