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


# "Avalie as minhas respostas e marque no Anki" também vale daqui em diante, sem dizer
# "quando eu responder". Resposta de cartão também fala em corrigir e avaliar ("corrigir
# a hipocalemia", "avaliar a resposta ao tratamento"): por isso a frase precisa dizer
# que quem vai responder é a pessoa.
_NOTA = (
    r"\b(?:avali(?:a|e|ar|ando)?|corri(?:ge|ja|gir|gindo)|classifi(?:ca|que|car|cando)|julg(?:a|ue|ar|ando)|analis(?:a|e|ar|ando)|conf(?:ere|ira|erir|erindo)|"
    r"d(?:á|a|ar|ando|ê)(?: a| as| uma)? notas?|mar(?:ca|que|car|cando)\b(?=.*\b(?:bom|errei|acert\w+|cart(?:ão|ões)))|"
    r"(?:diz|diga|fal[ae]|v[êe]) se (?:eu )?(?:acert\w+|(?:est|t)[áa] cert\w+))\b"
)
_CARTOES = r"\b(?:anki|cart(?:ão|ões)|cards?|flash ?cards?)\b"
_EU = (
    r"(?:\bminhas? respostas?\b|\brespostas? que eu der\b|\b(?:eu|vou) (?:vou |for )?(?:respond(?:o|er|endo)|fal(?:o|ar|ando)|digo|di(?:sser|zer|zendo))\b|"
    rf"\b(?:vamos|bora|vou|quero|ajuda a|come[çc]ar a) (?:(?:estudar|responder)\b|(?:revisar|fazer|treinar|praticar)\b.*{_CARTOES}))"
)
_AS_RESPOSTAS = r"\bas respostas\b(?=\W*(?:$|e\b|n[oa]s?\b|d[oa]s?\b|que\b|quando\b|a[íi]\b))"
_CORRIGIR = re.compile(rf"{_NOTA}.*{_EU}|{_EU}.*{_NOTA}|{_CARTOES}.*\bvoc[êe] (?:vai |j[áa] )?{_NOTA}|(?:^\W*|\bvoc[êe]\b.*){_NOTA}.*{_AS_RESPOSTAS}", re.I)
_ACEITO = re.compile(r"\W*combinado\b", re.I)


def pede_correcao(texto: str) -> bool:
    """Pede para avaliar o que a pessoa vai responder?"""
    return bool(_CORRIGIR.search(texto))


def e_combinado(texto: str) -> bool:
    """A frase ensina uma regra para daqui em diante?"""
    m = _COMBINADO.search(texto)
    return bool(m and _ORDEM.search(texto, m.end())) or pede_correcao(texto)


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
        # As frases possíveis não cabem numa lista: vale também o que a IA aceitou como regra.
        if e_combinado(pedido) or _ACEITO.match(resposta) and len(pedido.split()) > 2:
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
