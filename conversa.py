"""O que foi pedido e respondido nesta sessão, para a IA entender "agora o outro"
e cumprir combinados ("quando eu responder, mostre a resposta e dê a nota").

Fica só na memória deste programa e vai junto com cada pedido à assinatura em
uso. Some ao fechar o pop-up, depois de meia hora parado ou com "esquece tudo".
"""
import re
import time

VALE_S, ULTIMOS, COMBINADOS = 1800, 12, 12
_COMBINADO = re.compile(
    r"\b(?:sempre que|toda vez|cada vez|quando eu|quando voc[eê]|quando (?:o )?\w+(?:ar|er|ir)|se eu|a partir de agora|de agora em diante|daqui (?:pra|para) (?:a )?frente|"
    r"lembr[ae]|n[aã]o esque[cç]\w+|whenever|every time|when i|from now on|remember|if i)\b",
    re.I,
)
# "Quando eu vejo um paciente..." é conversa; "quando eu responder, dá a nota" não.
_ORDEM = re.compile(
    r"[\s,](?:mostr[ae]|mar(?:ca|que)|d[áêa]|cli(?:ca|que)|vir[ae]|pass[ae]|abr[ae]|fech[ae]|dig[ao]|diz|expli(?:ca|que)|corrij[ao]|corrige|avali[ae]|"
    r"l[êe]|leia|pergunt[ae]|apert[ae]|colo(?:ca|que)|fa(?:ça|z)|respond[ae]|escrev[ae]|us[ae]|chame|chama|show|click|press|open|say|grade|mark)\b",
    re.I,
)


def e_combinado(texto: str) -> bool:
    """A frase ensina uma regra para daqui em diante?"""
    m = _COMBINADO.search(texto)
    return bool(m and _ORDEM.search(texto, m.end()))


def _curto(texto: str, limite: int) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[: limite - 3] + "..."


class Conversa:
    def __init__(self):
        self.esquece()

    def esquece(self) -> None:
        self.trocas: list[tuple[str, str]] = []
        self.regras: list[str] = []
        self.ultima = time.monotonic()

    def _vence(self) -> None:
        if time.monotonic() - self.ultima > VALE_S:
            self.esquece()

    def combinados(self) -> list[str]:
        self._vence()
        return self.regras

    def anota(self, pedido: str, resposta: str) -> None:
        self._vence()
        pedido = _curto(pedido, 400)
        if e_combinado(pedido):
            self.regras = [*[r for r in self.regras if r != pedido], pedido][-COMBINADOS:]
        self.trocas = [*self.trocas, (pedido, _curto(resposta, 240))][-ULTIMOS:]
        self.ultima = time.monotonic()

    def texto(self) -> str:
        """O que a IA recebe antes do pedido novo; "" se não há nada."""
        self._vence()
        if not self.trocas:
            return ""
        partes = ["Earlier in this session (already handled: context only, do not redo any of it):"]
        partes += [f'- user: "{p}" -> you: "{r}"' for p, r in self.trocas]
        if self.regras:
            partes += ["Standing rules the user gave by voice, still valid:", *(f'- "{r}"' for r in self.regras)]
        return "\n".join(partes)


conversa = Conversa()
