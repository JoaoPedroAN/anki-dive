"""O desenho da janela da engrenagem: o que vale para tudo e, embaixo, uma coluna para cada assinatura.

Recebe as Escolhas prontas e avisa em qual lugar a pessoa clicou. Quem as preenche e obedece é rapido.py."""
from dataclasses import dataclass

import tema
import visual
from pintura import FORTE_MIUDA, NORMAL, Folha, Quadro, encurta, mede

L, COLUNA, LINHA = 720, 234, 23
MODOS = {"cuidadoso": ("Cuidadoso", "só faço o que parecer pedido"), "rápido": ("Rápido", "tudo o que você falar é pedido"), "total": ("Permissão total", "não pergunto nada")}


@dataclass(frozen=True)
class Empresa:
    nome: str
    em_uso: bool = False
    consumo: str = ""
    reserva: str = ""  # "em uso agora", "1ª reserva", "desligada"...
    troca: bool = False  # um clique muda a reserva
    ligada: bool = False
    colunas: tuple = ((), ())  # os modelos de agora e os anteriores: (id, nome) de cada um
    modelo: str = ""  # o id do escolhido
    niveis: tuple = ()  # (chave, palavra) de quanto o modelo escolhido aceita pensar
    nivel: str = ""


@dataclass(frozen=True)
class Escolhas:
    tamanho: str
    modo: str
    falas: bool
    leitura: bool
    voz: str
    fast: bool
    empresas: tuple  # (chave, Empresa) de cada uma


def desenha(e: Escolhas, mouse="") -> Quadro:
    """As zonas são "fechar", "falas", "leitura", "voz", "fast", ("tamanho", forma), ("modo", modo), ("empresa", chave),
    ("reserva", chave), ("modelo", chave, id) e ("nivel", chave, nível)."""
    t, lista = tema.atual, 232  # onde começam os modelos
    pensa = lista + LINHA * max((len(c) for _, emp in e.empresas for c in emp.colunas), default=0) + 8
    f = Folha(L, pensa + 64, 14, t.janela)

    def escreve(nome, x, y, texto, cor, px=14, forte=False, largura=L):
        familia = FORTE_MIUDA if forte else NORMAL
        f.escreve(nome, x, y, encurta(texto, lambda s: mede(s, familia, px), largura), familia, px, cor)

    def zona(nome, caixa, raio, v=None):
        """Onde se clica. `v`: o fundo do que está escolhido; sem ele, só há fundo com o mouse em cima."""
        f.q.zonas[nome] = caixa
        if v or mouse == nome:
            f.peca(nome, caixa, raio, v or t.realce)

    def opcoes(y, qual, rotulo, nomes, escolhida, pilula, letra):
        escreve(rotulo, 16, y, rotulo, t.texto)
        x = 92
        for chave, texto in nomes.items():
            largo, sim = mede(texto, FORTE_MIUDA, 14), chave == escolhida
            zona((qual, chave), (x - 9, y - 2, x + largo + 9, y + 21), 6, pilula if sim else None)
            escreve((qual, chave), x, y, texto, letra if sim else t.texto, forte=sim)
            x += largo + 24
        return x

    def linha(nome, x, y, texto, cor, largura, px=14, forte=False):
        zona(nome, (x - 6, y - 3, x + largura, y + 22), 6)
        escreve(nome, x, y, texto, cor, px, forte, largura)

    sim = lambda v: "LIGADO" if v else "desligado"  # noqa: E731
    opcoes(14, "tamanho", "Tamanho", visual.FORMAS, e.tamanho, *t.pilulas["cuidadoso"])
    x = opcoes(42, "modo", "Modo", {m: nome for m, (nome, _) in MODOS.items()}, e.modo, *t.pilulas[e.modo])
    escreve("sobre", max(x + 6, 366), 42, MODOS[e.modo][1], t.texto)
    zona("fechar", (L - 44, 8, L - 10, 42), 6)
    f.icone("fechar", f.q.zonas["fechar"], 15, t.icone)
    linha("falas", 16, 70, f"Ouvir as minhas falas: {sim(e.falas)}", t.link if e.falas else t.texto, 330, forte=e.falas)
    linha("leitura", 16, 98, f"Ler os cartões do Anki: {sim(e.leitura)}", t.link if e.leitura else t.texto, 330, forte=e.leitura)
    linha("voz", 366, 70, f"Voz: {e.voz} ⇄  (Microsoft, online)", t.texto, 338)
    linha("fast", 366, 98, f"Fast do ChatGPT: {sim(e.fast)}  (gasta mais do plano)", t.ouro if e.fast else t.texto, 338, forte=e.fast)
    f.risco(16, 128, L - 32)
    escreve("modelos", 16, 208, "Modelos: os de cima são mais leves e gastam menos; os de baixo, mais fortes. À direita, as versões anteriores.", t.fraco, 13)
    escreve("pensa", 16, pensa, "Quanto pensa antes de agir: mais é mais lento e gasta mais do plano.", t.fraco, 13)
    for i, (chave, emp) in enumerate(e.empresas):
        x = 16 + COLUNA * i
        linha(("empresa", chave), x, 136, ("● " if emp.em_uso else "○ ") + emp.nome, t.texto if emp.em_uso else t.fraco, 214, 18, emp.em_uso)
        escreve(("consumo", chave), x, 164, emp.consumo, t.fraco, 13, largura=216)
        if emp.em_uso:
            v, letra = t.etiqueta
            f.peca(("reserva", chave), (x - 6, 183, x + mede(emp.reserva, NORMAL, 14) + 6, 205), 5, v)
        else:
            letra = t.link if emp.ligada else t.fraco
            zona(("reserva", chave), (x - 6, 183, x + 214, 205), 5)
        escreve(("reserva", chave), x, 184, emp.reserva + " ⇄" * emp.troca, letra)
        for n, coluna in enumerate(emp.colunas):
            for j, (id, nome) in enumerate(coluna):
                xm, ym, sou = x + 110 * n, lista + LINHA * j, id == emp.modelo
                zona(("modelo", chave, id), (xm - 6, ym - 2, xm + 102, ym + 21), 6, t.linha if sou else None)
                escreve(("modelo", chave, id), xm, ym, nome, t.fraco if n and not sou else t.texto, forte=sou, largura=98)
        if emp.niveis:
            f.peca(("canaleta", chave), (x - 4, pensa + 22, x + 222, pensa + 50), 8, t.canaleta)
            folga = (226 - sum(mede(palavra, FORTE_MIUDA, 13) for _, palavra in emp.niveis)) / len(emp.niveis)
            xb = x - 4
            for nivel, palavra in emp.niveis:  # cada lugar tem a largura da palavra dele: com cinco, sobra pouco em volta
                nome, xa, xb, sou = ("nivel", chave, nivel), xb, xb + mede(palavra, FORTE_MIUDA, 13) + folga, nivel == emp.nivel
                f.q.zonas[nome] = caixa = round(xa), pensa + 22, round(xb), pensa + 50
                if sou:
                    f.peca(nome, (caixa[0] + 1, pensa + 24, caixa[2] - 1, pensa + 48), 6, t.marcador)
                escreve(nome, round(xa + xb - mede(palavra, FORTE_MIUDA if sou else NORMAL, 13)) // 2, pensa + 26, palavra, t.texto if sou or mouse == nome else t.fraco, 13, sou)
    return f.pronta()


class Janela(visual.Camada):
    def __init__(self, mae, ao_clicar):
        super().__init__(mae, {})
        self.clica = ao_clicar

    def pinta(self, escolhas) -> Quadro:
        return desenha(escolhas, self.mouse)
