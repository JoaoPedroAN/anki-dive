"""Aperta os botões do Anki e lê o cartão da tela, sem IA e sem mexer no mouse.

O que está na tela (pergunta ou resposta) vem do recurso que os leitores de
tela usam (olho.py). A nota vai pelas teclas de atalho do próprio Anki,
entregues só à janela dele. O texto do cartão vem do complemento AnkiMCP, que
roda neste computador. Nada sai daqui.
"""
import ctypes
import http.client
import json
import re
import time
from ctypes import wintypes
from html.parser import HTMLParser

from comtypes import COMError

from olho import Olho, da_janela

PORTA = 3141  # AnkiMCP, só neste computador
ESPERA_S = 1.5  # para o cartão virar ou trocar depois da tecla
ENTER = 0x0D  # mostra a resposta mesmo com o cursor num campo de digitar a resposta
DESCRICAO = 30159  # onde o Windows guarda a dica do botão: "Tecla de atalho: 3"
RODAPE = "BottomWebView"  # como o Anki chama a parte de baixo da janela dele, onde ficam os botões
SUMIU = -2147220991  # erro do Windows: o que estava sendo lido deixou de existir
BOTOES = {
    "mostrar": ("mostrar resposta", "show answer"),
    "errei": ("de novo", "errei", "again"),
    "difícil": ("difícil", "hard"),
    "bom": ("bom", "good"),
    "fácil": ("fácil", "easy"),
}
NOTAS = ("errei", "difícil", "bom", "fácil")
_u32 = ctypes.WinDLL("user32")
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.VkKeyScanW.argtypes = [wintypes.WCHAR]


def _e_anki(h) -> bool:
    """É a janela principal do Anki ("Perfil - Anki")?"""
    titulo = ctypes.create_unicode_buffer(300)
    _u32.GetWindowTextW(h, titulo, 300)
    return titulo.value.endswith(" - Anki") and da_janela(h) == "anki.exe"


def janela() -> int:
    """A janela do Anki, mesmo atrás de outras. 0 se não houver."""
    h = _u32.GetForegroundWindow()
    if h and _u32.IsWindowVisible(h) and _e_anki(h):
        return h  # na revisão é quase sempre esta; percorrer todas as abertas leva 1 ms
    achada = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def ve(h, _):
        if _u32.IsWindowVisible(h) and _e_anki(h):
            achada.append(h)
        return not achada

    _u32.EnumWindows(ve, 0)
    return achada[0] if achada else 0


def na_frente() -> bool:
    h = _u32.GetForegroundWindow()
    return bool(h) and _e_anki(h)


def em_uso() -> bool:
    """O Anki é o programa na frente? Vale também para as janelas dele de adicionar e procurar."""
    return da_janela(_u32.GetForegroundWindow()) == "anki.exe"


def qual(nome: str) -> str:
    """ "Mostrar resposta 604 + 0 + 43" -> mostrar; "De novo <1min(s)" -> errei."""
    palavras = re.sub(r"[^\w\s]", " ", nome.lower())
    for botao, nomes in BOTOES.items():
        if any(re.search(rf"\b{n}\b", palavras) for n in nomes):
            return botao
    return ""


def _tecla(h: int, vk: int) -> None:
    """Entrega a tecla à janela `h`, e a nenhuma outra."""
    varredura = _u32.MapVirtualKeyW(vk, 0) << 16
    _u32.PostMessageW(h, 0x100, vk, varredura | 1)
    _u32.PostMessageW(h, 0x101, vk, varredura | 0xC0000001)


class Anki:
    def __init__(self, olho: Olho | None = None):
        self._olho = olho
        self._rodape = 0, None  # (janela, a parte de baixo dela)

    @property
    def olho(self) -> Olho:
        self._olho = self._olho or Olho()
        return self._olho

    def _botoes(self) -> dict[str, str]:
        """Os botões da revisão na tela. Se não houver nenhum no rodapé, procura na janela toda."""
        if not (h := janela()):
            return {}
        return self._no_rodape(h) or self._le(self.olho.uia.ElementFromHandle(h))

    def _no_rodape(self, h: int) -> dict[str, str]:
        """Só a parte de baixo da janela, achada uma vez e guardada: quase todo o tempo
        da leitura era o Anki percorrer a barra de cima e o cartão."""
        if self._rodape[0] != h:
            uia = self.olho.uia
            self._rodape = h, uia.ElementFromHandle(h).FindFirst(4, uia.CreatePropertyCondition(30012, RODAPE))
        if not self._rodape[1]:
            return {}  # outra versão do Anki
        rodape, self._rodape = self._rodape, (0, None)  # se não der certo, fica esquecido
        for _ in range(2):  # o cartão pode trocar no meio da leitura: a segunda já vê os botões novos
            try:
                achados = self._le(rodape[1])
                self._rodape = rodape
                return achados
            except COMError as erro:
                if erro.hresult != SUMIU:
                    raise
        return {}

    def _le(self, onde) -> dict[str, str]:
        """Os botões da revisão que há em `onde`, cada um com a tecla que a dica dele
        anuncia: a pessoa pode ter trocado as teclas nas preferências."""
        uia, achados = self.olho.uia, {}
        pedido = uia.CreateCacheRequest()  # nome e dica vêm junto com a busca, e não em uma viagem ao Anki para cada
        for propriedade in (30005, DESCRICAO):
            pedido.AddProperty(propriedade)
        lista = onde.FindAllBuildCache(4, uia.CreatePropertyCondition(30003, 50000), pedido)  # só botões
        for el in (lista.GetElement(i) for i in range(lista.Length)):
            if botao := qual(el.CachedName or ""):
                achados[botao] = re.sub(r"\W", "", str(el.GetCachedPropertyValue(DESCRICAO)).rpartition(":")[2])
        return achados

    def botoes(self) -> dict[str, str]:
        try:
            return self.olho.fila.submit(self._botoes).result(2)
        except Exception as erro:  # o Anki travou ou fechou no meio
            print(f"Anki: {erro!r}")
            return {}

    def lado(self) -> str:
        """ "pergunta", "resposta" ou "" quando não há revisão na tela."""
        return _lado(self.botoes())

    def aperta(self, botao: str) -> str:
        """Mostra a resposta, dá a nota ou desfaz. Devolve o que impediu, ou ""."""
        botoes = self.botoes()
        antes = _lado(botoes)
        if not antes:
            return "não há cartão na tela"
        if not na_frente():
            return 'está atrás de outra janela. Diga "abre o Anki"'
        if botao == "mostrar" and antes == "resposta":
            return "a resposta já está na tela"
        if botao in NOTAS and antes == "pergunta":
            return 'diga "mostrar resposta" antes da nota'
        tecla = botoes.get(botao, "")
        if botao in NOTAS and len(tecla) != 1:
            return "não achei a tecla dessa nota"
        _tecla(janela(), ENTER if botao == "mostrar" else _u32.VkKeyScanW(tecla) & 0xFF)
        fim = time.monotonic() + ESPERA_S
        while time.monotonic() < fim:
            if self.lado() != antes:
                return ""
            time.sleep(0.02)
        return "não respondeu"


def _lado(botoes: dict[str, str]) -> str:
    return "pergunta" if "mostrar" in botoes else "resposta" if "errei" in botoes else ""


# --------------------------------------------------------- complemento AnkiMCP
def chama(ferramenta: str, **args) -> dict:
    """Pede algo ao AnkiMCP. {} se ele não responder."""
    corpo = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": ferramenta, "arguments": args}}
    c = http.client.HTTPConnection("127.0.0.1", PORTA, timeout=3)
    try:
        c.request("POST", "/", json.dumps(corpo), {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        bruto = c.getresponse().read(4 << 20).decode("utf-8", "replace")
        dados = [li[5:] for li in bruto.splitlines() if li.startswith("data:")]
        r = json.loads(dados[-1] if dados else bruto)["result"]
        return {} if r.get("isError") else r.get("structuredContent") or json.loads(r["content"][0]["text"])
    except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError):
        return {}
    finally:
        c.close()


def desfaz() -> str:
    """Desfaz a última nota. Devolve o que impediu, ou ""."""
    r = chama("gui_undo")
    return "" if r.get("undone") else "nada para desfazer" if r else "o complemento AnkiMCP não respondeu"


# ------------------------------------------------------------- texto do cartão
class _Texto(HTMLParser):
    """Só o que interessa ouvir: sem estilo, etiqueta, extra e fonte."""

    PULA = {"badge", "extra-box", "source-line", "section-label", "extra", "tags", "hint"}
    BLOCO = {"div", "p", "br", "li", "tr", "h1", "h2", "h3", "h4", "ul", "ol", "table"}
    SEPARA = {"td", "th", "hr", "blockquote", "h5", "h6", "section", "article", "dl", "dt", "dd", "pre", "figure"}  # só dentro da lacuna
    SEM_FIM = {"br", "img", "hr", "input", "meta", "link", "wbr", "source"}

    def __init__(self):
        super().__init__()
        self.partes, self.lacunas, self.pilha, self.fora, self.na_lacuna = [], [], [], 0, 0
        self.acima = []  # as lacunas que vieram antes da linha da resposta

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if tag == "hr" and a.get("id") == "answer":
            self.partes, self.lacunas, self.acima = [], [], self.lacunas  # daqui para baixo é a resposta
        elif tag == "img" and not self.fora:
            self._junta(" (imagem) ")
        elif tag in self.BLOCO and not self.fora:
            self._junta("\n")
        elif tag in self.SEPARA and self.na_lacuna and self.lacunas:
            self.lacunas[-1] += " "
        if tag in self.SEM_FIM:
            return
        escondido = re.search(r"display:\s*none", a.get("style") or "", re.I)
        pula, lacuna = tag in ("style", "script", "button") or bool(classes & self.PULA or escondido), "cloze" in classes
        self.pilha.append((tag, pula, lacuna))
        self.fora += pula
        self.na_lacuna += lacuna
        if lacuna:
            self.lacunas.append("")

    def handle_endtag(self, tag):
        while self.pilha and any(t == tag for t, *_ in self.pilha):
            t, pula, lacuna = self.pilha.pop()
            self.fora -= pula
            self.na_lacuna -= lacuna
            if t == tag:
                break
        if tag in self.BLOCO and not self.fora:
            self._junta("\n")

    def handle_data(self, dados):
        if not self.fora:
            self._junta(dados)

    def _junta(self, dados):
        self.partes.append(dados)
        if self.na_lacuna and self.lacunas:
            self.lacunas[-1] += dados if dados == "\n" else re.sub(r"\s+", " ", dados)  # a quebra do código-fonte não é linha


def _lido(html: str) -> _Texto:
    p = _Texto()
    p.feed(re.sub(r"\[(?:sound|anki:play)[^\]]*\]", " ", html))
    p.close()
    return p


def texto(html: str, resposta: bool = False, frente: str = "") -> str:
    """O texto a ser lido. Na resposta de um cartão de lacunas, só as lacunas. `frente`: a
    pergunta, para não ler outra vez o que o verso repete dela sem marcar onde a resposta começa."""
    p = _lido(html)
    linhas = "".join(p.partes).split("\n")
    if resposta:
        lacunas = p.lacunas if 'id="answer"' not in html and "id=answer" not in html else []
        if not "".join(linhas).replace("(imagem)", "").strip() and p.acima != _lido(frente).lacunas:
            lacunas = p.acima  # abaixo da linha só há extra, fonte ou imagem: a resposta é a lacuna, na frase de cima
        if lacunas:
            if any("(imagem)" in la or not la.strip() for la in lacunas) and any(map(str.strip, lacunas)):
                return "(imagem)"  # imagem, som ou desenho em alguma: só o texto seria meia resposta: quem corrige precisa ver a tela
            return "\n".join(limpa for li in "\n".join(lacunas).split("\n") if (limpa := " ".join(li.split())))
    linhas = [limpa for li in linhas if (limpa := " ".join(li.split()))]
    if resposta and frente and linhas and "(imagem)" in linhas[-1] and "\n".join(linhas) == texto(frente):
        return "(imagem)"  # no verso só a imagem mudou
    if resposta and frente:
        for repetida in texto(frente).split("\n"):
            if len(linhas) > 1 and linhas[0] == repetida:
                del linhas[0]
    return "\n".join(linhas)


def dois_lados() -> tuple[tuple, str, str]:
    """(marca, pergunta, resposta) do cartão na tela, sem virar nada. A marca é a
    mesma nos dois lados e muda quando a nota é dada."""
    d = chama("gui_current_card", include_answer=True)
    info = d.get("cardInfo") or {}
    if d.get("advancing") or not info:
        return (), "", ""
    return (info.get("cardId"), d.get("answered_count")), texto(info.get("question") or ""), texto(info.get("answer") or "", True, info.get("question") or "")


def cartao(resposta: bool = False) -> tuple[tuple, str]:
    """(marca, texto) do cartão na tela. A marca muda a cada cartão ou nota."""
    d = chama("gui_current_card", include_answer=resposta)
    info = d.get("cardInfo") or {}
    if d.get("advancing") or not info:
        return (), ""
    frente = info.get("question") or ""
    lido = texto(info.get("answer") or "", True, frente) if resposta else texto(frente)
    return (resposta, info.get("cardId"), d.get("answered_count")), lido
