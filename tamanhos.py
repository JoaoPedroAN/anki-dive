"""A escolha do tamanho: um desenho e um nome para cada um. Também abre enquanto o programa carrega."""
import functools

from PIL import Image

import tema
import visual
from pintura import NORMAL, Folha, Quadro, alto, mancha, tinge

LINHA, TAMANHO = 46, (262, 4 * 46 + 12)


@functools.lru_cache(maxsize=16)
def _miniatura(qual: str, forma: str, escolhida: bool) -> Image.Image:
    """Uma tela pequena com o pop-up daquele tamanho."""
    t, im = tema.TEMAS[qual], Image.new("RGBA", (42, 26), (0, 0, 0, 0))
    fio, miolo, fundo = t.miniatura_escolhida if escolhida else t.miniatura
    tela = lambda **k: lambda l, e: l.rounded_rectangle((0, 0, 42 * e - 1, 26 * e - 1), 4 * e, **{n: round(v * (e if n == "width" else 1)) for n, v in k.items()})  # noqa: E731

    def dentro(l, e):
        if forma == "círculo":
            l.ellipse((31 * e, 15 * e, 37 * e, 21 * e), fill=255)
        else:
            caixa = {"regular": (13, 17, 29, 20.5), "grande": (7, 13, 35, 20.5), "anki": (27, 4, 38, 22)}[forma]
            l.rounded_rectangle([v * e for v in caixa], 1.5 * e, fill=255)

    for desenho, cor in ((tela(fill=255), fundo), (tela(outline=255, width=1.5), fio), (dentro, miolo)):
        if cor:
            im.alpha_composite(tinge(mancha(42, 26, desenho), cor))
    return im


def desenha(escolhida: str, mouse: str = "", bico: tuple = ()) -> Quadro:
    t = tema.atual
    f = Folha(*TAMANHO, 13, t.janela, bico)
    for i, (forma, nome) in enumerate(visual.FORMAS.items()):
        y, sim = 6 + LINHA * i, forma == escolhida
        f.q.zonas[forma] = 6, y, TAMANHO[0] - 6, y + LINHA
        if mouse == forma:
            f.peca(forma, (6, y + 2, TAMANHO[0] - 6, y + LINHA - 2), 8, t.realce)
        f.cola(_miniatura(t.nome, forma, sim), 18, y + 10)
        f.escreve(forma, 78, y + (LINHA - alto(NORMAL, 17)) // 2, nome, NORMAL, 17, t.texto if sim else t.fraco)
    return f.pronta()


class Tamanhos(visual.Camada):
    TAMANHO = TAMANHO

    def __init__(self, mae, tela):
        super().__init__(mae, {forma: lambda forma=forma: tela.acoes["forma"](forma) for forma in visual.FORMAS})

    def pinta(self, escolhida, bico) -> Quadro:
        return desenha(escolhida, self.mouse, bico)
