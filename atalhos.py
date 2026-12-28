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

from juizo import CHAMADO

_GENTILEZA = r"(?:por favor|por gentileza|agora|entao|ok|ai|la|pra mim|para mim|pode|voce pode)"
_LIGA = r"(?: (?:o|a|os|as|um|uma|no|na|em|para|pra|pro|de|do|da|com|the|meu|minha))*"


def limpa(texto: str) -> str:
    """ "Clica em Difícil, por favor." -> "clica em dificil" """
    t = unicodedata.normalize("NFD", CHAMADO.sub("", texto).lower())
    t = " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if not unicodedata.combining(c))).split())
    return re.sub(rf"^(?:{_GENTILEZA} )+|(?: {_GENTILEZA})+$", "", t)


# ---------------------------------------------------------------------- Anki
# O botão se chama "De novo", mas todo mundo diz "errei". "Clica de novo" é
# outra coisa (repetir o clique): para o botão, "clica em de novo".
_NOTAS = {"errei": "errei", "errado": "errei", "errada": "errei", "de novo": "errei", "dificil": "difícil", "facil": "fácil",
          **dict.fromkeys(("bom", "boa", "bons", "bon", "bone", "bones", "bong"), "bom")}  # fmt: skip
_BOTAO = re.compile(
    r"(?:(clic\w+|cliqu\w+|click\w*|apert\w+|marc\w+|marqu\w+|escolh\w+|coloc\w+|bota|poe|nota|botao)(?: (?:em|no|na|o|a|como|de|botao))*"
    r"|(foi|esse foi|essa foi|eu)) (errei|errado|errada|(?<=(?:em|no) )de novo|dificil|boa|bo[mn]s?|bones?|bong|facil)(?: essa| esse)?"
)
_MOSTRAR = re.compile(r"(?:me )?(?:mostr\w+|v[eê]r?|vej\w+|vir\w+|revel\w+|abr\w+|show)(?: me)?(?: a| o| the)? (?:respostas?|verso|answer|carta|cartao)")
_LER = re.compile(r"(?:le|leia|ler|ouvir|repete|repita|repetir)(?: em voz alta)?(?: (?:a|o|essa|esse|de))*(?: (pergunta|questao|cartao|carta|frente|resposta|verso|novo|isso))?")
_DESFAZER = re.compile(r"(?:desf(?:az|azer|aca)|volt(?:a|ar|e))(?: (?:isso|a nota|a resposta|o ultimo|a ultima|o cartao|a carta))?")


def _anki(t: str, lado: str, frente: bool, solto: bool):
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


def frases_do_anki(lado: str) -> dict[str, str]:
    """O que dá para pedir agora, para o ouvido comparar com o som. Ficam de
    fora "bom" sozinho, igual demais a "hum", e "de novo", que a transcrição
    sempre acerta: aqui ele só concorre, para ruído não virar nota."""
    f = {"desfazer": "desfazer", "desfaz": "desfazer", "ler de novo": "ler", "de novo": ""}
    if lado == "pergunta":
        f |= {x: "mostrar" for x in ("mostrar resposta", "mostrar a resposta", "mostra a resposta", "mostre a resposta", "resposta")}
        f |= {x: "ler" for x in ("leia a pergunta", "lê a pergunta")}
    elif lado == "resposta":
        f |= {v + n: n for n in ("errei", "difícil", "bom", "fácil") for v in ("clica em ", "clique em ")}
        f |= {"errei": "errei", "errei essa": "errei", "marca errei": "errei", "errado": "errei", "difícil": "difícil", "fácil": "fácil"}
        f |= {"leia a resposta": "ler"}
    return f


# ----------------------------------------------------------------- Freefall
_MODO = re.compile(r"(?:(lig\w+|ativ\w+|entr\w+|desl\w+|desativ\w+|sai\w*)" + _LIGA + r" )?modo (rapido|turbo|livre|normal|cuidadoso|seguro)")
_TROCA = r"(?:us\w+|troc\w+|mud\w+|passa\w*|coloc\w+)"
_EMPRESA = re.compile(_TROCA + _LIGA + r" (claude|cloud|chat ?gpt|gpt|antigravity|anti gravity|gemini)")
_MODELO = re.compile(rf"(?:{_TROCA}{_LIGA} )?modelo (?:mais )?(rapido|leve|barato|simples|medio|forte|avancado|inteligente)")
_LEITURA = re.compile(r"(lig\w+|ativ\w+|desl\w+|desativ\w+|par\w+)" + _LIGA + r" leitura")
_EMPRESAS = {"claude": "claude-code", "cloud": "claude-code", "antigravity": "antigravity", "gemini": "antigravity"}
_NIVEIS = {"rapido": 0, "leve": 0, "barato": 0, "simples": 0, "medio": 1, "forte": 2, "avancado": 2, "inteligente": 2}


def _freefall(t: str):
    if m := _MODO.fullmatch(t):
        sai = (m[1] or "").startswith(("desl", "desativ", "sai"))
        return "modo", "rápido" if (m[2] in ("rapido", "turbo", "livre")) != sai else "cuidadoso"
    if m := _EMPRESA.fullmatch(t):
        return "empresa", _EMPRESAS.get(m[1].replace("anti gravity", "antigravity"), "chatgpt")
    if m := _MODELO.fullmatch(t):
        return "modelo", _NIVEIS[m[1]]
    if m := _LEITURA.fullmatch(t):
        return "leitura", m[1].startswith(("lig", "ativ"))
    return None


# ----------------------------------------------------------- som e programas
_VOLUME = re.compile(r"(aument\w+|sob\w+|diminu\w+|abaix\w+|baix\w+)(?: um pouco)?(?: o)? (?:volume|som)(?: um pouco)?")
_MUSICA = re.compile(r"(?:paus\w+|continu\w+|despaus\w+)(?: a| o)? (?:musica|video)")
_MUDO = re.compile(r"(?:tir\w+|deslig\w+|silenci\w+|volt\w+|lig\w+|corta)(?: o)? som|mudo")
_ABRIR = re.compile(r"(?:abr\w+|open|inici\w+)(?: (?:o|a|os|as|the|meu|minha|aplicativo|programa))* (.+)")


def entende(texto: str, lado: str = "", frente: bool = False, solto: bool = False):
    """(ação, alvo) ou None. `lado`: o que o Anki mostra ("pergunta" ou
    "resposta"); `frente`: ele é a janela em uso; `solto`: modo rápido."""
    t = limpa(texto)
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
    if (m := _ABRIR.fullmatch(t)) and (p := programas.acha(m[1])):
        return "abrir", p
    return None


class Programas:
    """Os programas do menu Iniciar. A lista leva uns 3 s: é lida ao abrir."""

    FORA = re.compile(
        r"^(?:uninstall|desinstalar|remover|desconectar)\b|\b(?:ajuda|help|manuals?|docs|documentation|documentacao|website|"
        r"web|faqs?|release notes|reset|sobre|samples|tools for)\b"
    )
    APELIDOS = {
        "chrome": "google chrome", "google": "google chrome", "edge": "microsoft edge", "zap": "whatsapp", "whats": "whatsapp",
        "whats app": "whatsapp", "vs code": "visual studio code", "explorador": "explorador de arquivos",
        "arquivos": "explorador de arquivos", "ankey": "anki", "anky": "anki", "anti": "anki", "enki": "anki", "anke": "anki",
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
