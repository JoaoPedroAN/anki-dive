"""Comandos que não precisam de IA: entendidos e feitos neste computador.

`entende` só diz o que a fala pede. Na dúvida devolve None, e o pedido segue
para a assinatura, como sempre.
"""
import ctypes
import difflib
import re
import subprocess
import threading
import unicodedata

import comandos
from juizo import CHAMADO, e_pedido

_GENTILEZA = r"(?:por favor|por gentileza|agora|entao|ok|ai|la|pra mim|para mim|pode|voce pode)"
_GENTILEZA_CRUA = r"(?:por favor|por gentileza|please|agora|ent[ãa]o|ok|a[íi]|l[áa]|(?:pra|para) mim|voc[êe] pode|pode)"
_LIGA = r"(?: (?:o|a|os|as|um|uma|no|na|em|para|pra|pro|de|do|da|com|the|meu|minha))*"


def limpa(texto: str) -> str:
    """ "Clica em Difícil, por favor." -> "clica em dificil" """
    t = unicodedata.normalize("NFD", CHAMADO.sub("", texto).lower())
    t = " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if not unicodedata.combining(c))).split())
    return re.sub(rf"^(?:{_GENTILEZA} )+|(?: {_GENTILEZA})+$", "", t)


def crua(texto: str) -> str:
    """A frase como foi escrita, com acentos, sem o chamado nem a gentileza."""
    t = " ".join(CHAMADO.sub("", texto).split()).strip(" .!?,;")
    return re.sub(rf"^(?:{_GENTILEZA_CRUA}[\s,]+)+|(?:[\s,]+{_GENTILEZA_CRUA})+$", "", t, flags=re.I)


# ---------------------------------------------------------------------- Anki
# O botão se chama "De novo", mas todo mundo diz "errei". "Clica de novo" é
# outra coisa (repetir o clique): para o botão, "clica em de novo".
_NOTAS = {"errei": "errei", "errado": "errei", "errada": "errei", "de novo": "errei", "dificil": "difícil", "facil": "fácil",
          "again": "errei", "hard": "difícil", "easy": "fácil",
          **dict.fromkeys(("bom", "boa", "bons", "bon", "bone", "bones", "bong", "bond", "bonus", "good"), "bom")}  # fmt: skip
_BOTAO = re.compile(
    r"(?:(clic\w+|cliqu\w+|click\w*|apert\w+|marc\w+|marqu\w+|escolh\w+|coloc\w+|bota|poe|nota|botao)(?: (?:em|no|na|o|a|como|de|botao|on|the))*"
    r"|(foi|esse foi|essa foi|eu)) (errei|errado|errada|(?<=(?:em|no) )de novo|dificil|boa|bo[mn]s?|bones?|bon[gd]|bonus|facil|good|again|hard|easy)(?: essa| esse)?"
)
# Como o reconhecedor às vezes escreve "clica em", "errei" e "desfazer". Vale só
# com um cartão na tela e só com o verbo na frente: "é raiva" pode ser resposta.
_SOA_COMO = (
    (re.compile(r"^vou (?=clic|apert|marc)|^esse (?=botao )"), ""),
    (re.compile(r"^(?:(?:fica|fique|ficar|explica|clicking|nutrite|(?:o )?escrito) (?:em|no)|fiquem|ficarem|um tri(?:cam|king))(?= )"), "clica em"),
    (re.compile(r"^(\w+)(?: (?:em|no|e|o|a))* (?:errar|er?rei|rei|irei|error|array)$"), r"\1 em errei"),
    (re.compile(r"^(?:erei|irei)$"), "errei"),
    (re.compile(r"^(?:e|di)sfazer$"), "desfazer"),
)
_MOSTRAR = re.compile(r"(?:(?:clic\w+|cliqu\w+|click|apert\w+) (?:em |no |on )?)?(?:me )?(?:mostr\w+|v[eê]r?|vej\w+|vir\w+|revel\w+|abr\w+|show)(?: me)?(?: a| o| the)? (?:respostas?|verso|answer|carta|cartao)")
_LER = re.compile(r"(?:le|leia|ler|ouvir|repete|repita|repetir)(?: em voz alta)?(?: (?:a|o|essa|esse|de))*(?: (pergunta|questao|cartao|carta|frente|resposta|verso|novo|isso))?")
_DESFAZER = re.compile(r"(?:desf(?:az|azer|aca)|volt(?:a|ar|e))(?: (?:isso|a nota|a resposta|o ultimo|a ultima|o cartao|a carta))?")


def _anki(t: str, lado: str, frente: bool, solto: bool):
    for errado, certo in _SOA_COMO if frente else ():
        t = errado.sub(certo, t)
    if _MOSTRAR.fullmatch(t) or frente and lado == "pergunta" and t in ("resposta", "mostra", "mostrar"):
        return "anki", "mostrar"
    if (m := _BOTAO.fullmatch(t)) and (m[1] or frente and lado == "resposta"):
        return "anki", _NOTAS[m[3]]
    if frente and lado == "resposta" and (nota := _NOTAS.get(re.sub(r" ess[ae]$", "", t))) and (nota != "bom" or solto):
        return "anki", nota  # "bom" sozinho é vício de fala: só no modo rápido
    if frente and _DESFAZER.fullmatch(t):
        return "anki", "desfazer"
    if (m := _LER.fullmatch(t)) and (frente or m[1] not in (None, "novo", "isso")):
        return "ler", {"resposta": "resposta", "verso": "resposta", "novo": "", "isso": "", None: ""}.get(m[1], "pergunta")
    return None


# ----------------------------------------------------------------- Freefall
_ACENDE = r"(lig\w+|ativ\w+|entr\w+|us[ae]r?|mud[ae]r?|troc\w+|pass[ae]r?|coloc\w+|bot[ae]|vai|volt[ae]r?|desl\w+|desativ\w+|sai\w*|tir\w+)"
# A permissão total só com ordem clara: "sem restrição" pode ser uma resposta.
_MODO = re.compile(
    rf"(?:{_ACENDE}{_LIGA} )?(?:modo(?: de)? (?:(rapido|turbo|normal|cuidadoso|seguro)"
    r"|(permissao total|acesso total|total|sem travas?|sem restric(?:ao|oes)|livre|irrestrito))|(permissao total))"
)
_SOA_MODO = re.compile(r"\b(?:modo|movel|moro|mago|mogou) (rapido|cuidadoso)s?$")  # como às vezes é ouvido
_TRAVAS = re.compile(r"(tir\w+|desl\w+|remov\w+)?(?:lig\w+|volt\w+|coloc\w+|bot[ae]|poe)?(?: todas)?(?: com)?(?: as)? travas(?: de volta| todas)?")
_FAST = re.compile(rf"(?:{_ACENDE}|legal){_LIGA}(?: modo)? (?:fast|feste?|fast[eo])(?: do chat ?gpt| do codex)?")
# "Pausa" sozinho pode ser a resposta de um cartão, ou o vídeo: vale com "Freefall" na frente.
_PAUSAR = re.compile(
    r"paus\w+(?: tudo)?(?: (?:o|a|os|as|esse|essa))? (?:freefall|free fall|escuta|microfone|hands? ?free|programa|pop ?up)"
    r"|(?:par[ae]r?)(?: de)?(?: me)? (?:ouvir|escutar)|(?:deslig|desativ)\w+(?: o| a)? (?:microfone|escuta)"
)
_ESQUECE = re.compile(r"esquec\w+ (?:tudo|isso tudo|o que (?:a gente )?combin\w+|a conversa|as regras)|nova conversa|comec\w+ de novo a conversa")
_TROCA = r"(?:us\w+|troc\w+|mud\w+|passa\w*|coloc\w+)"
_EMPRESA = re.compile(_TROCA + _LIGA + r" (claude|cloud|chat ?gpt|gpt|antigravity|anti gravity|gemini)")
_MODELO = re.compile(rf"(?:{_TROCA}{_LIGA} )?modelo (?:mais )?(rapido|leve|barato|simples|medio|forte|avancado|inteligente)")
_LEITURA = re.compile(r"(lig\w+|ativ\w+|desl\w+|desativ\w+|tir\w+|par\w+)" + _LIGA + r" leitura")
# As falas da IA em voz alta. "Fala mais alto" é outra coisa: o volume.
_REPETE_FALA = re.compile(
    r"(?:rep[ei]t\w+|fal[ae]|diz|diga|le|leia) (?:de novo )?(?:o que (?:voce|vc|tu) (?:disse|falou|escreveu)|a? ?(?:sua|tua|ultima|sua ultima) (?:fala|resposta|frase))"
    r"(?: de novo| em voz alta)*|(?:o )?que (?:foi que )?(?:voce|vc|tu) (?:disse|falou)"
)
_FALAS = re.compile(
    rf"(?:quero|queria|pode|vou) (?:te )?ouvir{_LIGA} suas (?:falas|respostas)|(?:fala|fale|falar|responde|responda|responder) em voz alta"
    rf"|(lig\w+|ativ\w+|desl\w+|desativ\w+|tir\w+){_LIGA} (?:sua (?:voz|fala)|suas (?:falas|respostas)|voz alta)|(par[ae]r?)(?: de)? falar(?: em voz alta)?|(fi(?:ca|que)) (?:quiet[oa]|mud[oa]|em silencio)"
)
_TAMANHO = re.compile(
    rf"(?:{_ACENDE}{_LIGA} )?(?:(?:modo|tamanho|formato) (?:(circulo|bolinha|redondo|pequeno|mini|minimo|enxuto)|(grande)|(regular|medio|padrao)|(?:do )?(anki))|tamanho (normal))"
    r"|(vira(?: uma?)? (?:circulo|bolinha|bola))|((?:fica|fique|encosta) (?:do|ao|no) lado(?: do anki)?)"
)
_SAIR = ("desl", "desativ", "sai", "tir", "par")
_EMPRESAS = {"claude": "claude-code", "cloud": "claude-code", "antigravity": "antigravity", "gemini": "antigravity"}
_NIVEIS = {"rapido": 0, "leve": 0, "barato": 0, "simples": 0, "medio": 1, "forte": 2, "avancado": 2, "inteligente": 2}


def _freefall(t: str):
    t = _SOA_MODO.sub(r"modo \1", t)
    if m := _MODO.fullmatch(t):
        if (m[1] or "").startswith(_SAIR):
            return "modo", "cuidadoso" if m[2] else "anterior"
        return "modo", "total" if m[3] or m[4] else "rápido" if m[2] in ("rapido", "turbo") else "cuidadoso"
    if m := _TRAVAS.fullmatch(t):
        return "modo", "total" if m[1] else "anterior"
    if m := _FAST.fullmatch(t):
        return "fast", not (m[1] or "").startswith(_SAIR)
    if _ESQUECE.fullmatch(t):
        return "esquecer", ""
    if m := _EMPRESA.fullmatch(t):
        return "empresa", _EMPRESAS.get(m[1].replace("anti gravity", "antigravity"), "chatgpt")
    if m := _MODELO.fullmatch(t):
        return "modelo", _NIVEIS[m[1]]
    if m := _LEITURA.fullmatch(t):
        return "leitura", not m[1].startswith(_SAIR)
    if m := _TAMANHO.fullmatch(t):
        if (m[1] or "").startswith(_SAIR):
            return "tamanho", "anterior"
        return "tamanho", "círculo" if m[2] or m[7] else "grande" if m[3] else "anki" if m[5] or m[8] else "regular"
    if _REPETE_FALA.fullmatch(t):
        return "repetir a fala", ""
    if m := _FALAS.fullmatch(t):
        return "falas", not (m[2] or m[3] or (m[1] or "").startswith(_SAIR))
    return None


# ----------------------------------------------------------- som e programas
_VOLUME = re.compile(r"(aument\w+|sob\w+|diminu\w+|abaix\w+|baix\w+)(?: um pouco)?(?: o)? (?:volume|som)(?: um pouco)?")
_MUSICA = re.compile(r"(?:paus\w+|continu\w+|despaus\w+)(?: a| o)? (?:musica|video)")
_MUDO = re.compile(r"(?:tir\w+|deslig\w+|silenci\w+|volt\w+|lig\w+|corta)(?: o)? som|mudo")


_FRASES, _TRECHOS = re.compile(r"(?<=[.!?…])\s+"), re.compile(r"[.!?…,;:]+\s+")
_REPETIDA = re.compile(r"(\S+(?: \S+)+?)(?: \1)+")


def entende(texto: str, lado: str = "", frente: bool = False, solto: bool = False):
    """(ação, alvo) ou None. `lado`: o que o Anki mostra ("pergunta" ou
    "resposta"); `frente`: ele é a janela em uso; `solto`: modo rápido."""
    # Quem acha que não foi ouvido repete: "Mostrar resposta. Mostra a resposta."
    repetida = _REPETIDA.fullmatch(limpa(texto))
    partes = [repetida[1]] if repetida else [p for p in _FRASES.split(texto) if re.search(r"\w", p)]
    acao = _uma(partes[0], lado, frente, solto) if partes else None
    if acao and all(_uma(p, lado, frente, solto) == acao for p in partes[1:]):
        return acao
    return _uma(texto, lado, frente, solto) if len(partes) > 1 else None


def emendado(texto: str, lado: str):
    """O comando do Anki dito logo depois da resposta: "Pericardite aguda. Mostrar a
    resposta.", "não sei, mostra a resposta". None se antes houver outro pedido."""
    *antes, fim = _TRECHOS.split(texto.strip())
    if not antes or len(fim.split()) < 2 or any(map(e_pedido, antes)):
        return None
    acao = _anki(limpa(fim), lado, True, False)
    return acao if acao and acao[0] == "anki" else None


def _uma(texto: str, lado: str, frente: bool, solto: bool):
    t = limpa(texto)
    if _PAUSAR.fullmatch(t) or CHAMADO.match(texto) and re.fullmatch(r"paus(?:a|e|ar)", t):
        return "pausar", ""
    if lado and (a := _anki(t, lado, frente, solto)):
        return a
    if a := _freefall(t):
        return a
    if m := _VOLUME.fullmatch(t):
        return "som", "mais" if m[1].startswith(("aum", "sob")) else "menos"
    if _MUDO.fullmatch(t):
        return "som", "mudo"
    if _MUSICA.fullmatch(t):
        return "som", "pausa"
    # Com um cartão na frente, uma palavra só é a resposta dele, não um comando.
    return comandos.entende(crua(texto), t, solto and not (lado and frente), programas.acha)


class Programas:
    """Os programas do menu Iniciar. A lista leva uns 3 s: é lida ao abrir."""

    FORA = re.compile(
        r"^(?:uninstall|desinstalar|remover|desconectar)\b|\b(?:ajuda|help|manuals?|docs|documentation|documentacao|website|"
        r"web|faqs?|release notes|reset|sobre|samples|tools for)\b"
    )
    APELIDOS = {
        "chrome": "google chrome", "google": "google chrome", "edge": "microsoft edge", "zap": "whatsapp", "whats": "whatsapp",
        "whats app": "whatsapp", "vs code": "visual studio code", "explorador": "explorador de arquivos",
        "arquivos": "explorador de arquivos", "worst": "word", "ward": "word", "world": "word", "ankey": "anki", "anky": "anki", "anti": "anki", "enki": "anki", "anke": "anki",
    }  # fmt: skip

    def __init__(self):
        self.lista: dict[str, tuple[str, str]] = {}

    def carrega(self) -> None:
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        try:
            itens = comtypes.client.CreateObject("Shell.Application").NameSpace("shell:AppsFolder").Items()
            self.recebe([(i.Name, i.Path) for i in (itens.Item(n) for n in range(itens.Count))])
        except Exception as erro:
            print(f"não li a lista de programas: {erro!r}")
        finally:
            comtypes.CoUninitialize()

    def recebe(self, itens) -> None:
        self.lista = {limpa(n): (n, p) for n, p in reversed(itens) if limpa(n) and not self.FORA.search(limpa(n))}

    def acha(self, nome: str) -> tuple[str, str] | None:
        nome = self.APELIDOS.get(nome, nome)
        if nome not in self.lista:
            nome = next(iter(difflib.get_close_matches(nome, self.lista, 1, 0.85)), "")
        return self.lista.get(nome)


programas = Programas()


def abre(programa: tuple[str, str]) -> None:
    """Como um clique no menu Iniciar."""
    subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + programa[1]])


_TECLAS = {"mais": (0xAF, 5), "menos": (0xAE, 5), "mudo": (0xAD, 1), "pausa": (0xB3, 1)}


def som(qual: str) -> None:
    """Teclas de volume (de 10 em 10%) e de pausa do próprio Windows."""
    tecla, vezes = _TECLAS[qual]
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(tecla, 0, 0, 0)
        ctypes.windll.user32.keybd_event(tecla, 0, 2, 0)


def prepara() -> None:
    threading.Thread(target=programas.carrega, daemon=True).start()
