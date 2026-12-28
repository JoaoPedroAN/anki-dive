"""Acerta comandos curtos que o reconhecedor de voz escreve errado.

O reconhecedor adivinha o idioma e se perde em palavras soltas: "clica em bom"
pode virar "click on bone". Quando só há alguns comandos possíveis, cada um é
comparado com o som e vale o mais parecido, se for parecido o bastante. Usa o
modelo de voz que já está aberto: nada sai daqui nem ocupa mais memória.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from freefall.audio import local_speech

# (perda máxima, folga mínima), medidas em 370 gravações: basta cumprir um dos pares.
# Perda: quanto o comando é menos provável que a transcrição livre. Folga: a
# vantagem dele sobre o melhor comando de outra ação.
LIMITES = ((5.5, 4.0), (9.0, 9.0))
CURTA_S = 3.5  # com as pausas do começo e do fim
frases = dict  # quem sabe os comandos possíveis agora: () -> {frase: ação}; ação vazia só concorre
duracao = 0.0  # segundos da última fala ouvida
_vez, _fila = threading.Lock(), ThreadPoolExecutor(1)


def _log(x):
    x = x - x.max(-1, keepdims=True)
    return x - np.log(np.exp(x).sum(-1, keepdims=True))


class Placar:
    """Dá uma nota a cada frase: o melhor encaixe dela no som (Viterbi)."""

    def __init__(self, asr):
        self.asr, self.som = asr, None
        self.vazio, self.n = asr._blank_idx, asr._vocab_size
        self.ids = {t.replace("▁", " "): i for i, t in asr._vocab.items()}
        tipo = next(e.type for e in asr._decoder_joint.get_inputs() if e.name == "targets")
        self.inteiro = np.int32 if "int32" in tipo else np.int64
        self.pecas: dict[str, list[int]] = {}
        codifica = asr._encode

        def guarda(*a, **k):
            saida, tamanhos = codifica(*a, **k)
            self.som = saida[0][: int(tamanhos[0])]
            return saida, tamanhos

        asr._encode = guarda  # aproveita o som já processado para a transcrição

    def _junta(self, alvos: list[int], e1, e2, som):
        """Probabilidades para cada instante do som e cada peça já dita."""
        t = self.inteiro
        o, e1, e2 = self.asr._decoder_joint.run(
            ["outputs", "output_states_1", "output_states_2"],
            {"encoder_outputs": som.T[None], "targets": np.array([alvos], t), "target_length": np.array([len(alvos)], t),
             "input_states_1": e1, "input_states_2": e2},
        )  # fmt: skip
        return o[0], e1, e2

    def livre(self) -> float:
        """A nota da transcrição sem lista, para comparar."""
        e1 = e2 = np.zeros((2, 1, 640), np.float32)
        peca, t, nota, seguidas = self.vazio, 0, 0.0, 0
        while t < len(self.som):
            o, n1, n2 = self._junta([peca], e1, e2, self.som[t : t + 1])
            pecas, saltos = _log(o[0, 0, : self.n]), _log(o[0, 0, self.n :])
            p, salto = int(pecas.argmax()), int(saltos.argmax())
            if p == self.vazio:
                salto = max(salto, 1)
            else:
                peca, e1, e2, seguidas = p, n1, n2, seguidas + 1
            nota += float(pecas[p] + saltos[salto])
            if salto or seguidas > 8:
                t, seguidas = t + max(salto, 1), 0
        return nota

    def divide(self, texto: str) -> list[int]:
        """As peças em que o modelo escreve o texto."""
        if texto not in self.pecas:
            p = list(" " + texto)
            while pares := [(self.ids[a + b], i) for i, (a, b) in enumerate(zip(p, p[1:])) if a + b in self.ids]:
                i = min(pares)[1]
                p[i : i + 2] = [p[i] + p[i + 1]]
            self.pecas[texto] = [self.ids[x] for x in p]
        return self.pecas[texto]

    def nota(self, texto: str) -> float:
        """A melhor nota do texto, com ou sem ponto final."""
        texto = texto[0].upper() + texto[1:]
        alvos = [*self.divide(texto), self.ids["."]]
        zero = np.zeros((2, 1, 640), np.float32)
        o = self._junta([self.vazio, *alvos], zero, zero, self.som)[0]
        pecas, saltos = o[..., : self.n], _log(o[..., self.n :])
        fim, u_fim = len(self.som), len(alvos)
        nada, diz = pecas[..., self.vazio].copy(), np.full((fim, u_fim + 1), -1e9)
        diz[:, :u_fim] = pecas[:, np.arange(u_fim), alvos]
        maior = pecas.max(-1)
        pecas -= maior[..., None]  # no lugar: são milhões de números por frase
        total = maior + np.log(np.exp(pecas, out=pecas).sum(-1))
        nada, diz = nada - total, diz - total
        m = np.full((fim + 5, u_fim + 1), -1e9)
        m[0, 0] = 0
        for t in range(fim):
            aqui = m[t]
            for u in range(u_fim):  # em ordem: uma peça pode não gastar tempo
                aqui[u + 1] = max(aqui[u + 1], aqui[u] + diz[t, u] + saltos[t, u, 0])
            anda, depois = aqui + saltos[t, :, 1:].T, m[t + 1 : t + 5]
            np.maximum(depois, anda + nada[t], out=depois)
            np.maximum(depois[:, 1:], (anda + diz[t])[:, :-1], out=depois[:, 1:])
        return float(m[fim:, u_fim - 1 :].max())

    def escolhe(self, opcoes: dict[str, str]) -> tuple[str, float, float]:
        """(frase, perda, folga). A folga é sobre a melhor frase de outra ação."""
        notas = sorted(((self.nota(f), f) for f in opcoes), reverse=True)
        melhor, frase = notas[0]
        outra = next((n for n, f in notas if opcoes[f] != opcoes[frase]), -1e9)
        return frase, self.livre() - melhor, melhor - outra


_placar = None


def acerta(texto: str, opcoes: dict[str, str]) -> str:
    """Chamada logo depois da transcrição: a frase da lista ou o próprio texto."""
    if not opcoes or not len(_placar.som):
        return texto
    inicio = time.perf_counter()
    frase, perda, folga = _placar.escolhe(opcoes)
    aceita = opcoes[frase] and any(perda <= p and folga >= f for p, f in LIMITES)
    if perda < 15:  # só o que chegou perto de um comando: conversa não vai para o registro
        print(f"ouvi {texto!r}; na lista {frase!r}: perda {perda:.1f}, folga {folga:.1f}, "
              f"{'aceito' if aceita else 'recusado'} em {1000 * (time.perf_counter() - inicio):.0f} ms")  # fmt: skip
    return frase if aceita else texto


def transcreve(modelo: str, pcm: bytes | None, rate: int = local_speech.RATE, idioma: str = "", resolve=lambda t: False) -> str:
    """O texto da fala. `resolve(texto)`: a transcrição livre já é um comando?"""
    global _placar, duracao
    with _vez:
        if _placar is None:
            local_speech._run(modelo, None)
            _placar = Placar(getattr(local_speech._model.asr, "asr", local_speech._model.asr))
        if pcm is None:
            return ""
        duracao = len(pcm) / 2 / rate
        opcoes = _fila.submit(frases) if duracao <= CURTA_S else None  # enquanto o modelo ouve
        texto = local_speech._run(modelo, pcm, rate, idioma)
        if opcoes is None or resolve(texto):
            return texto
        try:
            return acerta(texto, opcoes.result(1))
        except Exception as erro:  # isto é só um reforço: sem ele, vale a transcrição
            print(f"ouvido: {erro!r}")
            return texto
