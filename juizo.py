"""Julgamentos feitos neste computador, sem mandar nada para fora:
a fala é um pedido? a ação precisa de autorização?"""
import re

from freefall.decide.local import risky

# ------------------------------------------------------- a fala é um pedido?
# O nome do programa, como o reconhecedor o escreve (medido em 31/12/2026 com 75 falas
# sintéticas): "Anki Dive", "AnkiDive", "Ankidiv", "Ankediv", "Ank Dive".
NOME = r"an(?:k|c|qu)[iey]?[\s,.-]{0,2}d(?:[ií]v[ei]?|[aá]iv[ei]?)"
CHAMADO = re.compile(rf"^\W*(?:(?:ei|oi|ok|hey)[\s,]+)?{NOME}\b\W*", re.I)
_ANTES = (
    r"(?:por (?:favor|gentileza)|ei|oi|olá|ó|olha|agora|então|e|aí|lá|bom|ok|beleza|certo|tá bom|tá|não|sim|depois|"
    r"também|só|você (?:pode|consegue|poderia)|pode|consegue|poderia|dá (?:pra|para)|(?:eu )?(?:quero|queria|preciso)"
    r"(?: que você)?|me|vai|vamos|bora|tent[ae]|ajud[ae] a)"
)
_INICIO = rf"^\W*(?:{_ANTES}[\s,.;:!]+)*"
# Verbos que, no começo da frase, já são coisa de computador.
_VERBOS = (
    r"cli(?:ca|que|car)|digit(?:a|e|ar)|rol(?:a|e|ar)|minimiz(?:a|e|ar)|maximiz(?:a|e|ar)|pesquis(?:a|e|ar)|"
    r"copi(?:a|e|ar)|col(?:a|e|ar)|salv(?:a|e|ar)|imprim(?:e|a|ir)|renome(?:ia|ie|ar)|selecion(?:a|e|ar)|"
    r"atualiz(?:a|e|ar)|desfa(?:z|ça|zer)|paus(?:a|e|ar)|instal(?:a|e|ar)|desinstal(?:a|e|ar)|baix(?:a|e|ar)|"
    r"exclu(?:i|a|ir)|delet(?:a|e|ar)|remov(?:e|a|er)|arrast(?:a|e|ar)|mov(?:e|a|er)|silenci(?:a|e|ar)|"
    r"tradu(?:z|za|zir)|resum(?:e|a|ir)|reprodu(?:z|za|zir)|mostr(?:a|e|ar)|procur(?:a|e|ar)|bus(?:ca|que|car)|"
    r"escrev(?:e|a|er)|cri(?:a|e|ar)|lê|leia|ler|anot(?:a|e|ar)|calcul(?:a|e|ar)|envi(?:a|e|ar)"
)
# Também servem para coisas da casa: valem se a frase não falar de uma delas.
_FISICOS = (
    r"abr(?:e|a|ir)|fech(?:a|e|ar)|apag(?:a|ue|ar)|aument(?:a|e|ar)|diminu(?:i|a|ir)|abaix(?:a|e|ar)|to(?:ca|que|car)"
)
_CASA = re.compile(
    r"\b(?:portas?|portão|geladeira|boca|olhos?|cortinas?|carro|garrafa|lata|torneira|luz|luzes|lâmpadas?|fogo|fogão|"
    r"forno|velas?|ventilador|ar|água|chuveiro|gavetas?|armário|mala|mochila|sacola|panela|campainha|guarda-chuva|"
    r"janela\b.{0,30}\b(?:chov\w*|vento|frio|calor|mosquito|barulho))\b",
    re.I,
)
# Verbos e perguntas de qualquer conversa: valem se citarem algo do computador.
_COMUNS = (
    r"des(?:ce|ça|cer)|sob[ea]|suba|subir|li(?:ga|gue|gar)|desli(?:ga|gue|gar)|tro(?:ca|que|car)|volt(?:a|e|ar)|"
    r"entr(?:a|e|ar)|mud(?:a|e|ar)|tir(?:a|e|ar)|colo(?:ca|que|car)|bot(?:a|e|ar)|põe|ponha|pass(?:a|e|ar)|vá|ir|"
    r"mand(?:a|e|ar)|respond(?:e|a|er)|mar(?:ca|que|car)|compr(?:a|e|ar)|di(?:z|ga|zer)|fal[ae]|expli(?:ca|que|car)|"
    r"faz|faça|fazer|continu(?:a|e|ar)|par[ae]|cancel(?:a|e|ar)|confirm(?:a|e|ar)|ver|vê|veja|ouvir|assistir|us(?:a|e|ar)|"
    r"dá|dê|conect(?:a|e|ar)|o que|que|qual|quais|quant[oa]s?|onde|como|quem|quando|tem|existe|está"
)
_COISAS = re.compile(
    r"\b(?:telas?|janelas?|abas?|páginas?|sites?|arquivos?|pastas?|programas?|aplicativos?|apps?|computador|notebook|pc|"
    r"navegador|chrome|edge|firefox|google|youtube|whats\w*|zap|telegram|instagram|facebook|gmail|e-?mails?|mensage\w+|"
    r"spotify|word|excel|powerpoint|planilhas?|documentos?|pdfs?|fotos?|imagens?|imagem|vídeos?|músicas?|volume|brilho|som|"
    r"wi-?fi|bluetooth|mouse|teclado|cursor|bot(?:ão|ões)|links?|menu|barra|área de trabalho|desktop|downloads?|prints?|"
    r"captura|configuraç\w+|notificaç\w+|modo (?:escuro|claro|avião)|calculadora|bloco de notas|anki|obsidian|notion|"
    r"discord|zoom|teams|meet|drive|agenda|calendário|textos?|célula|coluna|internet|clima|previsão|horas|lembrete|"
    r"cronômetro|claude|chatgpt|gemini|codex|antigravity)\b",
    re.I,
)
# O reconhecedor às vezes escreve em inglês o que foi dito em português.
_EM_INGLES = re.compile(r"^\W*(?:open|close|click|show|type|search|scroll|play|minimize|maximize)\b(?! (?:\d|one\b|two\b|i+\b))(?!.*\b(?:door|gate|fridge|lights?)\b).+\w", re.I)
_E_VERBO, _E_FISICO, _E_COMUM = (re.compile(rf"{_INICIO}(?:{v})\b", re.I) for v in (_VERBOS, _FISICOS, _COMUNS))


def e_pedido(texto: str) -> bool:
    """A fala é um pedido para o computador? Começar por "Ankidive" sempre vale.
    Na dúvida, não: a pessoa pode repetir começando por "Ankidive"."""
    if CHAMADO.match(texto) or _EM_INGLES.match(texto):
        return True
    for frase in re.split(r"(?<=[.!?;])\s+", texto):
        if _E_VERBO.match(frase) or _E_FISICO.match(frase) and not _CASA.search(frase):
            return True
        if _E_COMUM.match(frase) and _COISAS.search(frase):
            return True
    return False


def cita_o_computador(texto: str) -> bool:
    """Fala de algo do computador: janela, aba, vídeo, volume..."""
    return bool(_COISAS.search(texto))


# ------------------------------------------- a ação precisa de autorização?
# Pedidos em que um Enter ou clique às cegas pode enviar, apagar ou pagar.
PEDIDO_SENSIVEL = re.compile(
    r"mensag|whats|telegram|e-?mail|envi|mand[aeo]|respond|respost|coment|post[aeo]|public|"
    r"apag|exclu|delet|remov|lixeira|limp[ae]|format|desinstal|compr|pag[aou]|pix|transfer|"
    r"senha|login|entrar na conta|assin|confirm|aceit|desligu|reinici",
    re.I,
)
_ACAO = re.compile(
    r"\b(?:enviar|envie|mandar|publicar|postar|tuitar|responder a todos|apagar|excluir|deletar|eliminar|remover|"
    r"descartar|esvaziar|formatar|desinstalar|redefinir|comprar|pagar|finalizar|fazer pedido|concluir (?:compra|pedido)|"
    r"confirmar|transferir|assinar|doar|encerrar conta|sair da conta|desligar|reiniciar|"
    r"cancelar (?:assinatura|inscrição|plano|pedido|conta)|send|submit|publish|post|tweet|reply all|delete|remove|"
    r"discard|erase|empty|uninstall|reset|buy|pay|purchase|checkout|place order|confirm|transfer|sign|subscribe|"
    r"unsubscribe|donate|shut down|restart)\b",
    re.I,
)
_LIXEIRA = re.compile(r"lixeira|recycle bin|trash", re.I)
_MENSAGEM = re.compile(r"mensag|message|coment|comment|respon[ds]|reply|assunto|subject|chat|pergunt|\bask\b|publica|post\b", re.I)
_BUSCA = re.compile(
    r"pesquis|busc|procur|search|find|filtr|locali[sz]|endereço|address|\burl\b|nome do arquivo|file name|"
    r"conteúdo do documento|document content",
    re.I,
)
_EXECUTAR = re.compile(r"^(?:abrir|open):?$", re.I)  # campo da janela Executar (Win+R)
_SO_NOME = re.compile(r"[\w .+-]{1,40}|https?://\S+")  # nome de programa ou site, sem comando
EDITORES = {"notepad.exe", "winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe", "obsidian.exe", "code.exe",
            "notepad++.exe", "soffice.bin"}  # fmt: skip
TERMINAIS = {"windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "mintty.exe"}
INICIAR = {"searchhost.exe", "startmenuexperiencehost.exe", "searchapp.exe"}
WEB = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "whatsapp.exe", "whatsapp.root.exe",
       "msedgewebview2.exe", "telegram.exe", "discord.exe", "slack.exe", "ms-teams.exe", "outlook.exe", "olk.exe",
       "thunderbird.exe"}  # fmt: skip


def sensivel(pedido: str) -> bool:
    return bool(PEDIDO_SENSIVEL.search(pedido)) or risky(pedido)


def perigosa(alvo) -> bool:
    """O nome do que será clicado diz enviar, apagar, pagar...?"""
    if alvo.texto:
        return False  # clicar num campo só põe o cursor nele
    if alvo.tipo in ("botão", "item de menu"):
        return bool(_ACAO.search(alvo.nome)) or risky(alvo.nome)
    return len(alvo.nome.split()) <= 5 and bool(_ACAO.match(alvo.nome))


def vago(alvo) -> bool:
    """O Windows não soube dizer o que é: sem nome, ou só a página ou janela
    inteira. Num editor de texto, a área grande é o próprio texto."""
    if alvo is None or not alvo.nome:
        return True
    return (alvo.grande or alvo.tipo in ("documento", "janela", "painel")) and alvo.programa not in EDITORES


def motivo(cmd, alvo, pedido: str, digitado: str = "", digitou: bool = False) -> str:
    """O que será perguntado à pessoa, ou "" se a ação pode ir sem perguntar.
    `alvo`: o que o Windows diz que está sob o clique ou com o cursor agora."""
    delicado, web = sensivel(pedido), alvo is None or alvo.programa in WEB
    teclas = set(cmd.args.get("keys") or [cmd.args.get("key")])
    texto = cmd.args.get("text", "") if cmd.verb in ("type", "el_type") else ""
    if cmd.verb in ("click", "double", "drag") or teclas & {"mouse", "all"}:
        if alvo is not None and cmd.verb == "drag" and _LIXEIRA.search(alvo.nome):
            return "soltar na Lixeira"
        if alvo is not None and perigosa(alvo):
            return f'clicar em "{alvo.nome}"'
        return "clicar em algo que não identifiquei" if vago(alvo) and (delicado or digitou and web) else ""
    if alvo is not None and alvo.senha:
        return "digitar num campo de senha"
    escrevendo = alvo is not None and (alvo.texto and not alvo.grande or alvo.programa in EDITORES)
    if teclas & {"delete", "forwarddelete", "backspace"} and not escrevendo:
        return "apertar Delete" + (f' em "{alvo.nome}"' if alvo is not None and alvo.nome else "")
    if teclas & {"return", "enter"} or "\n" in texto or "\r" in texto:
        return _enter(alvo, teclas, delicado, digitado + texto, digitou and web)
    if alvo is not None and (teclas & {"space"} or " " in texto) and perigosa(alvo):
        return f'apertar "{alvo.nome}"'
    atalho = teclas - {None} and "cmd" not in teclas and not teclas & {"tab", "escape", "up", "down", "left", "right"}
    if delicado and not escrevendo and (atalho and len(teclas) == 1 or 0 < len(texto) <= 2):
        return f"usar o atalho {texto or '+'.join(teclas)}"  # no Gmail, # apaga
    return ""


def _enter(alvo, teclas: set, delicado: bool, digitado: str, depois_de_escrever: bool) -> str:
    if alvo is None:
        return "apertar Enter sem saber onde" if delicado or depois_de_escrever else ""
    nome = alvo.nome or "campo sem nome"
    if alvo.programa in TERMINAIS or "terminal" in alvo.nome.lower():
        return "rodar um comando no terminal"
    if perigosa(alvo):
        return f'apertar "{nome}"'
    if alvo.programa in INICIAR:
        return ""
    if not alvo.texto:
        return "apertar Enter sem saber onde" if vago(alvo) and (delicado or depois_de_escrever) else ""
    if alvo.programa == "explorer.exe" and _EXECUTAR.match(alvo.nome):
        return "" if _SO_NOME.fullmatch(digitado.strip()) else "rodar um comando"
    if "control" not in teclas and (alvo.programa in EDITORES or _BUSCA.search(alvo.nome) and not _so_mensagem(alvo.nome)):
        return ""
    if _MENSAGEM.search(alvo.nome) or alvo.programa in WEB or delicado:
        return f'enviar com Enter em "{nome}"'
    return ""


def _so_mensagem(nome: str) -> bool:
    """ "Mensagem para #busca-de-vagas" é campo de mensagem, não de busca."""
    m, b = _MENSAGEM.search(nome), _BUSCA.search(nome)
    return bool(m and b and m.start() < b.start())
