"""O círculo, com o balão da fala e a gaveta dos botões, que abrem ao lado dele."""
import math
from dataclasses import replace

import pintura
import tema
import visual
from barra import BARRAS, botoes, cor_da_nota, letras_da, vidro_da
from pintura import NORMAL, Fala, Folha, Quadro, arruma, encurta, mede

LARGURA, M = 500, 20  # do texto e da margem do balão
PASSO, GAVETA = 42, (6 * 42 + 8, 78)


def _fala(c) -> tuple[Fala, int]:
    recuo = 38 if c.nota else 0
    return arruma(c.nota, c.texto, c.fim, LARGURA - recuo, BARRAS["regular"].degraus), recuo


def tamanho_do_balao(c) -> tuple[int, int]:
    fala, recuo = _fala(c)
    return fala.larga + 4 + recuo + 2 * M, fala.alto + 2 * M - 6


def balao(c, bico: tuple = ()) -> Quadro:
    t, (fala, recuo) = tema.atual, _fala(c)
    f = Folha(*tamanho_do_balao(c), 13, t.balao_da_pergunta if c.estado == "pergunta" else vidro_da(c, t.balao), bico)
    f.fala("fala", M + recuo, M - 5, fala, letras_da(c)[0], cor_da_nota(c))
    if c.nota:
        f.cola(pintura.barrinhas(22, c.nota), M, M + 4 - round((28 - fala.px) * 0.65))  # no meio da primeira linha, também na letra menor
    return f.pronta()


def gaveta(c, mouse: str = "") -> Quadro:
    """Os botões secundários, quando a forma em uso não tem lugar para eles. A pergunta não a acende: já acendeu a fala."""
    c = replace(c, estado="ouvindo") if c.estado == "pergunta" else c
    f = Folha(*GAVETA, 12, vidro_da(c, tema.atual.balao))
    botoes(f, c, 4, 4, PASSO, 46, 20, mouse)
    nome = encurta(c.apoio, lambda s: mede(s, NORMAL, 14), GAVETA[0] - 12)
    f.escreve("apoio", (GAVETA[0] - mede(nome, NORMAL, 14)) // 2, 51, nome, NORMAL, 14, letras_da(c)[1])
    return f.pronta()


class Balao(visual.Camada):
    """A fala, ao lado do círculo. Aparece quando há o que ler e some depois. Um clique dispensa."""

    para = staticmethod(tamanho_do_balao)

    def __init__(self, mae, tela):
        super().__init__(mae)
        self.bind("<Button-1>", lambda e: tela.acoes["dispensar"]())

    def pinta(self, c, bico) -> Quadro:
        return balao(c, bico)


class Gaveta(visual.Camada):
    def __init__(self, mae, tela):
        super().__init__(mae, tela.acoes, tela.ao_passar)

    def pinta(self, c) -> Quadro:
        return gaveta(c, self.mouse)


class Circulo(visual.Camada):
    """Só o sinal. Um clique pausa e outro volta; segurar e puxar muda de lugar."""

    D, LADO = 56, 96
    tamanho = LADO, LADO

    def __init__(self, mae, tela):
        super().__init__(mae)
        self.pega = None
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

    def pinta(self, estado, modo, nivel, giro, mouse) -> Quadro:
        im = pintura.sinal(self.D, self.LADO, estado, modo, nivel, giro, mouse, solto=True)
        return Quadro(im, pintura.sombra_do_sinal(self.D, self.LADO, estado), 0, im.size)
