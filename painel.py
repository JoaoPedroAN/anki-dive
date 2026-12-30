"""Ao lado do Anki: a fala em letra para ler de longe, o que foi ouvido e as anteriores."""
from dataclasses import replace

import pintura
import tema
import visual
from barra import botoes, letras_da, pausar
from pintura import FORTE, NORMAL, Folha, Quadro, arruma, encurta, mede

M, PE = 22, 88  # a margem e a faixa de baixo, onde ficam os botões
# De 36 a 52 pontos, as falas comuns ocupam as mesmas linhas (medido ao lado do Anki): vale a maior.
DEGRAUS = ((52, 4), (44, 6), (38, 8), (32, 11), (26, 18))
PASSO = 44  # de um botão secundário ao outro


def desenha(c, largura: int, altura: int, mouse: str = "") -> Quadro:
    t, util, total = tema.atual, largura - 2 * M, c.modo == "total"
    calma = replace(c, estado="ouvindo") if c.estado == "pergunta" else c  # a pergunta acende só o cartão: a tela é grande demais
    texto, fraco, apagado, _ = letras_da(calma)
    f = Folha(largura, altura, 0, t.painel_total if total else t.painel)
    f.q.sinal = M - 10, 12, 88, 60, False
    vaga = largura - M - 158 - 12 - (M + 84)
    f.escreve("titulo", M + 84, 16 if c.apoio else 32, encurta(c.titulo, lambda s: mede(s, FORTE, 34), vaga), FORTE, 34, texto)
    f.escreve("apoio", M + 84, 61, encurta(c.apoio, lambda s: mede(s, NORMAL, 20), vaga), NORMAL, 20, fraco)
    pausar(f, calma, (largura - M - 158, 26, largura - M, 86), 24)
    base = altura - PE - 8  # onde acaba o lugar das falas
    y = _fala(f, c, 112, util) + 20
    y = _ouvi(f, c, y, base, util, fraco, apagado)
    _antes(f, c, y, base, util, fraco)
    f.cola(pintura.vidro(largura, PE, 0, t.pe_total if total else t.pe), 0, altura - PE)
    # Em uma tela pequena, com as palavras os dois botões cobririam os ícones.
    (a, b), v, y = (122, 204) if largura >= 650 else (52, 52), t.botao_no_vinho if total else t.botao, altura - 70
    f.botao("ouvir", (M, y, M + a, y + 52), "ouvir", "Ouvir" * (a > 52), 20, texto if c.ouvi or c.antes or c.nota else apagado, v)
    f.botao("sempre", (M + a + 8, y, M + a + 8 + b, y + 52), "ligado" if c.falar else "desligado", "Ouvir sempre" * (b > 52), 20, texto, v)
    botoes(f, calma, largura - M + 8 - 6 * PASSO, y, PASSO, 52, 22, mouse)
    return f.pronta()


def _fala(f: Folha, c, y: int, util: int) -> int:
    t = tema.atual
    if not (c.texto or c.nota):
        return y - 20
    pergunta, dentro, topo = c.estado == "pergunta", util - 52, 20 + (54 if c.nota else 0)
    fala = arruma("", c.texto, c.fim, dentro, DEGRAUS) if c.texto else None
    baixo = y + topo + (fala.alto if fala else 0) + 18
    f.peca("cartao", (M, y, M + util, baixo), 18, t.cartao_da_pergunta if pergunta else t.cartoes_no_vinho[c.nota] if c.modo == "total" else t.cartoes[c.nota])
    if c.nota:
        f.escreve("nota", M + 82, y + 12, c.nota, FORTE, 40, t.notas[c.nota][0])
        f.cola(pintura.barrinhas(36, c.nota), M + 26, y + 23)
    if fala:
        f.fala("fala", M + 26, y + topo - 4, fala, t.tinta if pergunta else letras_da(c)[1 if c.velha else 0])
    return baixo


def _ouvi(f: Folha, c, y: int, base: int, util: int, fraco: str, apagado: str) -> int:
    ouvi = arruma("", f"“{c.ouvi}”", "", util - 48, ((28, 3), (24, 5)), NORMAL) if c.ouvi else None
    if not ouvi or y + ouvi.alto > base:
        return y
    f.icone("mic", (M, y + 4, M + 36, y + 36), 24, apagado)
    f.fala("ouvi", M + 48, y, ouvi, fraco)
    return y + ouvi.alto + 20


def _antes(f: Folha, c, y: int, base: int, util: int, fraco: str) -> None:
    """As anteriores, da mais nova para a mais velha, até acabar o lugar."""
    for i, (nota, texto) in enumerate(c.antes):
        fala = arruma(nota, texto, "", util - 48, ((24, 3), (20, 5)), NORMAL)
        if y + 18 + fala.alto > base:
            break
        if i == 0:
            f.risco(M, y, util)
        y += 18
        if nota:
            f.cola(pintura.barrinhas(20, nota), M + 6, y + 7)
        f.fala(f"antes{i}", M + 48, y, fala, fraco)
        y += fala.alto


class PainelAnki(visual.Camada):
    """Encosta na borda da tela: não tem cantos, nem sombra, e não é puxado."""

    def __init__(self, mae, tela):
        super().__init__(mae, tela.acoes, tela.ao_passar)

    def pinta(self, c, largura, altura) -> Quadro:
        return desenha(c, largura, altura, self.mouse)
