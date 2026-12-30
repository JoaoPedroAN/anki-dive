"""O tamanho regular e o grande: o desenho e a janela."""
from dataclasses import dataclass

import pintura
import tema
import visual
from pintura import FORTE, NORMAL, Folha, Quadro, alto, arruma, encurta, mede


@dataclass(frozen=True)
class Medidas:
    largura: int
    altura: int  # com uma linha; com mais, cresce para cima
    raio: int
    disco: int
    degraus: tuple  # as letras da fala: (tamanho, até quantas linhas)
    titulo: int
    apoio: int
    pausar: tuple  # largura, altura e letra
    icone: tuple  # largura do lugar e tamanho do desenho


BARRAS = {
    "regular": Medidas(700, 64, 12, 46, ((28, 3), (24, 5), (20, 18)), 23, 17, (108, 42, 17), (27, 17)),
    "grande": Medidas(1050, 100, 15, 72, ((46, 3), (38, 5), (30, 13)), 36, 26, (162, 62, 26), (44, 27)),
}


# ------------------------------------- peças que as outras formas também usam
def vidro_da(c, comum: tema.Vidro) -> tema.Vidro:
    """A pergunta acende a janela inteira, e a permissão total tem vidro próprio: não podem passar batido."""
    t = tema.atual
    return t.pergunta if c.estado == "pergunta" else t.total if c.modo == "total" else comum


def letras_da(c) -> tuple[str, str, str, str]:
    """As cores do texto, do apoio, do que é discreto e dos ícones."""
    t = tema.atual
    if c.estado == "pergunta":
        return (t.tinta,) * 4
    if c.modo == "total":
        return t.no_vinho, t.no_vinho_fraco, t.no_vinho_fraco, t.no_vinho_fraco
    return t.texto, t.fraco, t.apagado, t.icone


def pausar(f: Folha, c, caixa: tuple, px: int) -> None:
    t = tema.atual
    if c.estado == "pausado":
        f.botao("pausar", caixa, "voltar", "Voltar", px, t.no_voltar, t.voltar)
    else:
        f.botao("pausar", caixa, "pausar", "Pausar", px, letras_da(c)[0], t.botao_no_ambar if c.estado == "pergunta" else t.botao_no_vinho if c.modo == "total" else t.botao)


def botoes(f: Folha, c, x: int, y: int, passo: int, altura: int, px: int, mouse: str = "") -> None:
    """Os botões secundários, só com o ícone."""
    t = tema.atual
    texto, _, _, icone = letras_da(c)
    realce = t.realce_no_vinho if c.modo == "total" else t.realce
    ligados = {"raio": c.modo == "rápido" and (t.no_selo, t.quadro_do_raio), "cadeado": c.modo == "total" and (t.no_perigo, t.quadro_do_cadeado),
               "engrenagem": c.ajustes and (texto, realce), "tamanho": c.escolhendo and (texto, realce)}  # fmt: skip
    lado = min(altura, passo + 2)
    for i, nome in enumerate(visual.SECUNDARIOS):
        xi = x + i * passo
        f.q.zonas[nome] = xi, y, xi + passo, y + altura
        cor, atras = ligados.get(nome) or ((texto, realce) if mouse == nome else (icone, None))
        if atras:
            f.peca(nome, (xi + 1, y + (altura - lado) // 2, xi + passo - 1, y + (altura + lado) // 2), 6, atras)
        qual = {"tema": "sol" if t is tema.ESCURO else "lua", "cadeado": "aberto" if c.modo == "total" else "cadeado"}.get(nome, nome)
        f.icone(qual, f.q.zonas[nome], round(px * 0.8) if nome == "fechar" else px, cor)


def cor_da_nota(c) -> str:
    return tema.atual.notas[c.nota][0] if c.nota else ""


# ------------------------------------------------------------------ o desenho
def desenha(c, m: Medidas, mouse: str = "") -> Quadro:
    """Sem nada a dizer: estado, dica e botões. Com uma fala, ela ocupa o lugar de tudo, menos do sinal e do Pausar, que não
    saem do lugar. `mouse`: o botão que está embaixo dele."""
    t, x, altura = tema.atual, m.altura, m.altura
    borda = (m.altura - m.pausar[1]) // 2
    direita = m.largura - borda - m.pausar[0] - round(m.altura * 0.14)
    recuo, fala = round(m.degraus[0][0] * 1.35) if c.nota else 0, None
    if c.texto or c.nota:
        fala = arruma(c.nota, c.texto, c.fim, direita - x - recuo, m.degraus)
        altura = max(m.altura, fala.alto + round(m.altura * 0.3))
    f = Folha(m.largura, altura, m.raio, vidro_da(c, t.regular if m is BARRAS["regular"] else t.grandes.get(c.estado, t.regular)))
    f.q.sinal = 0, altura - m.altura, m.altura, m.disco, c.estado == "pergunta"
    pausar(f, c, (m.largura - borda - m.pausar[0], altura - borda - m.pausar[1], m.largura - borda, altura - borda), m.pausar[2])
    texto, fraco, apagado, _ = letras_da(c)
    if fala:
        y = (altura - fala.alto) // 2 - round(fala.px * 0.06)  # sobe um pouco: o centro que se vê é o das letras, não o da linha
        f.fala("fala", x + recuo, y, fala, texto, cor_da_nota(c))
        if c.nota:
            f.cola(pintura.barrinhas(round(fala.px * 0.8), c.nota), x, y + round(fala.px * 0.3))
        return f.pronta()
    passo, px = m.icone
    inicio = direita - len(visual.SECUNDARIOS) * passo
    botoes(f, c, inicio, round(m.altura * 0.2), passo, round(m.altura * 0.6), px, mouse)
    miuda, vaga = round(m.apoio * 0.84), inicio - round(m.altura * 0.08) - x
    titulo = encurta(c.titulo, lambda s: mede(s, FORTE, m.titulo), vaga)
    f.escreve("titulo", x, round(m.altura * 0.09), titulo, FORTE, m.titulo, texto)
    largo = mede(c.motor, NORMAL, miuda)
    if c.motor and mede(titulo, FORTE, m.titulo) + round(m.altura * 0.2) + largo <= vaga:
        ym = round(m.altura * 0.09) + alto(FORTE, m.titulo) - alto(NORMAL, miuda) - round(m.titulo * 0.12)
        f.escreve("motor", x + vaga - largo, ym, c.motor, NORMAL, miuda, t.ouro if c.fast else apagado)
        f.q.zonas["motor"] = x + vaga - largo, ym, x + vaga, ym + alto(NORMAL, miuda)
    f.escreve("apoio", x, round(m.altura * 0.55), encurta(c.apoio, lambda s: mede(s, NORMAL, m.apoio), vaga, c.do_fim), NORMAL, m.apoio, fraco)
    return f.pronta()


class Barra(visual.Camada):
    """Pode ser puxada por onde não há botão."""

    def __init__(self, mae, tela, m: Medidas):
        super().__init__(mae, tela.acoes, tela.ao_passar, tela.pegou)
        self.m = m
        self.bind("<B1-Motion>", tela.arrasta)
        self.bind("<ButtonRelease-1>", tela.solta)

    def pinta(self, c) -> Quadro:
        return desenha(c, self.m, self.mouse)
