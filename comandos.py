"""Frases que viram ação na hora, sem IA: janelas, abas, rolagem, sites, pastas,
buscas, teclas e cliques em botões que estão na tela. Em português e inglês.

Aqui só se entende a frase; quem age é janelas.py. Só vale a frase inteira: se
sobrar qualquer coisa que não reconheço, o pedido segue para a assinatura.
"""
import difflib
import re
from urllib.parse import quote_plus



def _v(*verbos: str) -> str:
    """ "fechar" -> fecha, fechar, feche. Só ordem: "fechou" é conversa."""
    formas = []
    for v in verbos:
        raiz, ar = v[:-2], v.endswith("ar")
        troca = {"c": "qu", "g": "gu", "ç": "c"}.get(raiz[-1], raiz[-1]) if ar else raiz[-1]
        formas += [raiz + "a", v, raiz[:-1] + troca + "e"]
    return f"(?:{'|'.join(formas)})".replace("ç", "c")


_O = r"(?: (?:o|a|os|as|um|uma|esse|essa|este|esta|meu|minha|the|this|my))?"
_PRA = r"(?: (?:para|pra|pro|ao|a|to))?"
_VAI_ = rf"(?:(?:vai|va|ir|{_v('mudar', 'passar', 'voltar')})(?: (?:para|pra|pro|ao|a|to))?(?: a| o)? )?"
_FECHA = _v("fechar", "encerrar")
_SOBE, _DESCE = r"(?:sobe|suba|subir)", _v("descer")

# Como o reconhecedor costuma escrever estas ordens (medido com várias vozes). Só
# vale no modo rápido: no cuidadoso, "abriu o YouTube" é conversa.
_SOA_COMO = tuple((re.compile(p), certo) for p, certo in (
    (r"^(?:abriu|abro|abrem|abri|abreu) (?=(?:o|a|os|as|um|uma) )", "abre "),
    (r"^(?:fecham|fashion|facial) ", "fecha "),
    (r"^(?:toca|toque) (?=de janela)", "troca "),
    (r"^(?:aumento|aumentou) (?=o zoom)", "aumenta "),
    (r"\b(nova|essa|esta|proxima|outra|ultima) (?:agua|abra|eba|reba|revas|ava)$", r"\1 aba"),
))  # fmt: skip

# ------------------------------------------------------------------- teclas
_TECLAS = tuple((re.compile(p), teclas, aviso) for p, teclas, aviso in (
    (rf"(?:{_v('abrir')}{_O} |open(?: a)? )?(?:nova aba|aba nova|new tab)|{_v('abrir')} uma aba", "ctrl+t", "Nova aba"),
    (rf"{_FECHA}{_O} (?:aba|guia)(?: atual| aberta)?|close{_O} tab", "ctrl+w", "Aba fechada"),
    (rf"(?:{_v('reabrir', 'voltar')}|{_v('abrir')} de novo){_O}(?: ultima)? aba(?: fechada| que \w+ fech\w+)?|(?:voce |se |e )?{_v('abrir')} a ultima aba|reopen{_O}(?: last| closed)* tab", "ctrl+shift+t", "Aba reaberta"),
    (rf"{_VAI_}(?:proxima|outra) aba|{_v('trocar')} de aba|next tab", "ctrl+tab", "Próxima aba"),
    (rf"{_VAI_}aba anterior|previous tab", "ctrl+shift+tab", "Aba anterior"),
    (rf"{_v('voltar', 'retornar')}(?: uma|{_PRA}{_O}) pagina(?: anterior)?|(?:vai para a )?pagina anterior|go back|{_v('voltar')}", "alt+left", "Página anterior"),
    (rf"{_v('avançar')}(?: uma|{_O}) pagina|go forward", "alt+right", "Página seguinte"),
    (rf"{_v('atualizar', 'recarregar')}{_O} (?:pagina|site|aba)|(?:refresh|reload)(?:{_O} page)?", "f5", "Página atualizada"),
    (rf"(?:(?:{_v('colocar', 'botar', 'entrar')}|poe|sai|sair) (?:em |na |da )?)?tela cheia|full ?screen", "f11", "Tela cheia"),
    (rf"{_v('copiar')}(?: isso| isto|{_O} (?:texto|selecao|trecho))?|copy(?: this| that| it)?", "ctrl+c", "Copiado"),
    (rf"{_v('copiar')} tudo|copy (?:all|everything)", "ctrl+a ctrl+c", "Tudo copiado"),
    (rf"{_v('colar')}(?: isso| isto| aqui|{_O} texto)*|paste(?: this| that| it| here)?", "ctrl+v", "Colado"),
    (rf"{_v('recortar')}(?: isso| isto|{_O} (?:texto|selecao))?|cut(?: this| that| it)", "ctrl+x", "Recortado"),
    (r"desf(?:az|azer|aca)(?: isso| isto)?|undo(?: this| that| it)?", "ctrl+z", "Desfeito"),
    (r"ref(?:az|azer|aca)(?: isso| isto)?|redo(?: this| that| it)?", "ctrl+y", "Refeito"),
    (rf"{_v('selecionar')} tudo|select (?:all|everything)", "ctrl+a", "Tudo selecionado"),
    (rf"{_v('salvar')}(?: isso| isto|{_O} (?:arquivo|documento|nota|texto|alteracoes))?|save(?: this| it|{_O} (?:file|document))?", "ctrl+s", "Salvo"),
    (rf"(?:{_v('aumentar', 'dar')}|mais)(?: um pouco)?(?: o| mais)? zoom|zoom in(?: a bit)?", "ctrl+=", "Zoom maior"),
    (rf"(?:diminu(?:i|a|ir)|reduz(?:a|ir)?|{_v('tirar')}|menos)(?: um pouco)?(?: o)? zoom|zoom out(?: a bit)?", "ctrl+-", "Zoom menor"),
    (rf"zoom (?:normal|padrao|original)|{_v('voltar', 'restaurar')}(?: o)? zoom|reset zoom", "ctrl+0", "Zoom normal"),
    (rf"{_v('procurar', 'buscar', 'localizar', 'pesquisar')} (?:aqui )?(?:na|nessa|nesta) pagina|find on page", "ctrl+f", "Escreva ou dite o que procurar"),
    (rf"(?:{_v('mostrar')}|ver|vai|va|ir)(?: para| pra)?{_O} (?:area de trabalho|desktop)|{_v('minimizar')} (?:tudo|todas(?: as janelas)?)|show{_O} desktop", "win+d", "Área de trabalho"),
    (rf"{_v('trocar', 'mudar')} de janela|{_VAI_}(?:outra|proxima) janela|alt tab|switch windows?", "alt+tab", "Outra janela"),
    (rf"(?:{_v('colocar', 'jogar')}{_O} )?janela (?:para|pra|na|a){_O} esquerda", "win+left", "Janela à esquerda"),
    (rf"(?:{_v('colocar', 'jogar')}{_O} )?janela (?:para|pra|na|a){_O} direita", "win+right", "Janela à direita"),
    (rf"(?:vai|va|ir|{_v('rolar')}|{_DESCE})(?: ate| para| pra)?{_O} (?:fim|final)(?: da pagina)?|(?:go|scroll) to{_O} (?:bottom|end)", "ctrl+end", "Fim da página"),
    (rf"(?:vai|va|ir|{_v('rolar', 'voltar')}|{_SOBE})(?: ate| para| pra)?{_O} (?:topo|inicio|comeco)(?: da pagina)?|(?:go|scroll) to{_O} top", "ctrl+home", "Começo da página"),
    (rf"(?:{_VAI_}proxima|{_v('pular', 'avançar')}(?: a| essa| esta)?) (?:musica|faixa)|next (?:song|track)|skip(?: this)? (?:song|track)", "midia+proxima", "Próxima música"),
    (rf"{_VAI_}(?:musica|faixa) anterior|previous (?:song|track)", "midia+anterior", "Música anterior"),
    (rf"(?:{_v('tirar', 'bater', 'capturar')}|faz|faca|fazer)(?: um| uma)? (?:print|captura|foto)(?: d?a tela)?|{_v('capturar')}(?: a)? tela|(?:take a )?screenshot", "win+print", "Print salvo em Imagens > Capturas de tela"),
))  # fmt: skip
_NOMES_DE_TECLA = {
    "enter": "return", "ter": "return", "inter": "return", "esc": "escape", "escape": "escape", "tab": "tab", "espaco": "space", "barra de espaco": "space",
    "space": "space", "backspace": "backspace", "seta para baixo": "down", "seta para cima": "up", "seta para a direita": "right",
    "seta para a esquerda": "left", "seta para direita": "right", "seta para esquerda": "left", "seta direita": "right",
    "seta esquerda": "left", "page down": "pagedown", "page up": "pageup", "home": "home", "end": "end",
    **{f"f{n}": f"f{n}" for n in range(1, 13)},
}  # fmt: skip
_APERTA = re.compile(rf"(?:(?:{_v('apertar', 'pressionar', 'teclar')}|press|hit|da(?: um)?|de um)(?: (?:em|no|na))?{_O}(?: tecla| key)? )?({'|'.join(_NOMES_DE_TECLA)})(?: key)?")

# ------------------------------------------------------------------ rolagem
_POUCO, _MUITO = r"um pouc\w+|um pouquinho|so um pouco|a bit|a little", r"bastante|muito|mais|bem mais|a lot|more"
_ROLA = re.compile(
    rf"(?:({_v('rolar')}|scroll|page)|({_DESCE}|{_SOBE}|{_v('baixar')}))(?:{_O} (pagina|tela|page))?(?: ({_POUCO}|{_MUITO}))?"
    rf"(?: (?:para |pra )?(baixo|cima|down|up))?(?:{_O} (pagina|tela|page))?(?: ({_POUCO}|{_MUITO}))?"
)
_ANDA = re.compile(r"(?:mais )?(?:para|pra) (baixo|cima)(?: mais)?")
_PAGINA = re.compile(r"(?:\w+ )?(?:a )?(?:pagina|tela) (?:mais )?(?:para|pra) (baixo|cima)")  # "pula a página para baixo": era "rola"

# ------------------------------------------------------------ sites e pastas
SITES = {
    "youtube": "https://www.youtube.com/", "google": "https://www.google.com/", "gmail": "https://mail.google.com/",
    "google drive": "https://drive.google.com/", "google agenda": "https://calendar.google.com/", "google docs": "https://docs.google.com/",
    "google planilhas": "https://sheets.google.com/", "google apresentacoes": "https://slides.google.com/",
    "google tradutor": "https://translate.google.com/", "google maps": "https://maps.google.com/", "google academico": "https://scholar.google.com/",
    "whatsapp": "https://web.whatsapp.com/", "chatgpt": "https://chatgpt.com/", "claude": "https://claude.ai/", "gemini": "https://gemini.google.com/",
    "github": "https://github.com/", "pubmed": "https://pubmed.ncbi.nlm.nih.gov/", "scielo": "https://www.scielo.br/", "uptodate": "https://www.uptodate.com/",
    "cochrane": "https://www.cochranelibrary.com/", "instagram": "https://www.instagram.com/", "facebook": "https://www.facebook.com/",
    "twitter": "https://x.com/", "linkedin": "https://www.linkedin.com/", "reddit": "https://www.reddit.com/", "netflix": "https://www.netflix.com/",
    "spotify": "https://open.spotify.com/", "notion": "https://www.notion.so/", "canva": "https://www.canva.com/", "wikipedia": "https://pt.wikipedia.org/",
    "amazon": "https://www.amazon.com.br/", "mercado livre": "https://www.mercadolivre.com.br/", "outlook": "https://outlook.live.com/",
    "telegram": "https://web.telegram.org/", "perplexity": "https://www.perplexity.ai/", "figma": "https://www.figma.com/", "twitch": "https://www.twitch.tv/",
    "colab": "https://colab.research.google.com/", "hugging face": "https://huggingface.co/", "globo": "https://www.globo.com/", "uol": "https://www.uol.com.br/",
}  # fmt: skip
NOMES = {
    "youtube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT", "pubmed": "PubMed", "scielo": "SciELO", "uptodate": "UpToDate", "whatsapp": "WhatsApp",
    "linkedin": "LinkedIn", "uol": "UOL",
}  # fmt: skip
_APELIDOS = {
    "you tube": "youtube", "yt": "youtube", "git hub": "github", "github com": "github", "drive": "google drive", "agenda": "google agenda",
    "calendario": "google agenda", "google calendar": "google agenda", "google sheets": "google planilhas", "tradutor": "google tradutor", "maps": "google maps",
    "mapa": "google maps", "google scholar": "google academico", "whats": "whatsapp", "zap": "whatsapp", "whatsapp web": "whatsapp", "chat gpt": "chatgpt",
    "pub med": "pubmed", "clube med": "pubmed", "up to date": "uptodate", "insta": "instagram", "linked in": "linkedin", "wiki": "wikipedia", "google colab": "colab", "x": "twitter",
}  # fmt: skip
PASTAS = {
    "downloads": "shell:Downloads", "documentos": "shell:Personal", "imagens": "shell:My Pictures", "fotos": "shell:My Pictures", "videos": "shell:My Video",
    "musicas": "shell:My Music", "area de trabalho": "shell:Desktop", "desktop": "shell:Desktop", "lixeira": "shell:RecycleBinFolder",
    "este computador": "shell:MyComputerFolder", "meu computador": "shell:MyComputerFolder", "documents": "shell:Personal", "pictures": "shell:My Pictures",
    "videos folder": "shell:My Video", "music": "shell:My Music", "recycle bin": "shell:RecycleBinFolder",
}  # fmt: skip
_BUSCAS = {
    "google": "https://www.google.com/search?q=", "internet": "https://www.google.com/search?q=", "web": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=", "pubmed": "https://pubmed.ncbi.nlm.nih.gov/?term=", "scielo": "https://search.scielo.org/?q=",
    "wikipedia": "https://pt.wikipedia.org/w/index.php?search=", "google maps": "https://www.google.com/maps/search/", "github": "https://github.com/search?q=",
    "google academico": "https://scholar.google.com/scholar?q=", "google imagens": "https://www.google.com/search?udm=2&q=",
    "amazon": "https://www.amazon.com.br/s?k=", "mercado livre": "https://lista.mercadolivre.com.br/",
}  # fmt: skip
_ONDE = "|".join(sorted([*_BUSCAS, "you tube", "pub med", "clube med", "maps", "google scholar", "git hub", "wikipédia", "google acadêmico"], key=len, reverse=True))
_SOBRE = r"(?: (?:por|sobre|for|about))?"
_PROCURA = r"(?:pesquis(?:a|e|ar)|procur(?:a|e|ar)|bus(?:ca|que|car)|search|look up)" + _SOBRE
_BUSCA = re.compile(rf"{_PROCURA} (?P<q>.+?) (?:no|na|on|in|em)(?: site d[oa])? (?P<onde>{_ONDE})", re.I)
_BUSCA_LA = re.compile(rf"{_PROCURA} (?:no|na|on|in)(?: site d[oa])? (?P<onde>{_ONDE}),?{_SOBRE} (?P<q>.+)", re.I)
_BUSCA_EM = re.compile(rf"(?:(?:abr\w+|entr\w+|acess\w+|v[aá]i?|open|go to)(?: (?:o|a|no|na|para o|pro))? (?P<onde>{_ONDE}),? (?:e|and)|(?:no|na|on) (?P<onde2>{_ONDE}),?) {_PROCURA} (?P<q>.+)", re.I)
_SO_PESQUISA = re.compile(rf"pesquis(?:a|e|ar){_SOBRE} (?P<q>.+)", re.I)
_AQUI = re.compile(r"\b(?:aqui|p[aá]gina|site|arquivos?|pastas?|computador|windows|anki|obsidian|whatsapp|conversas?|e-?mails?|gmail|drive|nota|cart[ãa]o|cart[õo]es|depois|abr[ea]|clica|manda|resum\w+)\b", re.I)
_TIPO_DE_PESQUISA = re.compile(r"(?:cl[ií]nic|cient[ií]fic|qualitativ|quantitativ|operaciona|m[eé]dic|b[aá]sic|de campo)", re.I)  # não é uma busca
_VERBO_ABRIR = r"(?:abr(?:e|a|ir)|acess(?:a|e|ar)|entr(?:a|e|ar)|visit(?:a|e|ar)|open|launch|start|inici(?:a|e|ar))"
_VERBO_IR = r"(?:vai|va|ir|mud(?:a|e|ar)|troc(?:a|ar|que)|volt(?:a|ar|e)|pass(?:a|e|ar)|traz(?:er)?|traga|foc(?:a|ar|o)|go|switch|go back|back)"
_MIUDEZAS = r"(?: (?:o|a|os|as|no|na|em|para|pra|pro|ao|de|do|da|dos|das|meu|minha|meus|minhas|the|my|to|site|pagina|janela|programa|aplicativo|app))*"
_ABRE = re.compile(rf"{_VERBO_ABRIR}(?P<meio>{_MIUDEZAS}(?: pasta(?: de| do| da| dos)?)?) (?P<nome>.+?)(?: (?:no|in|on)(?: (?:o|the|my))? (?:navegador|browser)| (?:em|numa|n?uma) (?:nova|outra) aba)?")
_VAI = re.compile(rf"{_VERBO_IR}(?P<aba>{_MIUDEZAS}(?: (?:aba|guia)(?: de| do| da)?)?) (?P<nome>.+?)(?: tab| window)?")
# No modo cuidadoso, "vai para o hospital" é conversa; "vai para o Anki" e "vai para a janela do hospital", não.
_PARA, _DESTINO = re.compile(r"\b(?:para|pra|pro|ao|to)\b"), re.compile(r"\b(?:aba|guia|janela|programa|aplicativo|app)\b")
_ENDERECO = re.compile(r"(?:https?://)?(?:[\w-]+\.)+(?:com|br|org|net|gov|edu|io|ai|dev|app|tv|co|me|info)(?:\.br)?(?:/\S*)?", re.I)

# ------------------------------------------------- janelas, cliques e ditado
_JANELA = re.compile(rf"({_v('minimizar', 'maximizar', 'restaurar')}|{_FECHA}|close|restore|quit){_MIUDEZAS}(?: (.+))?")
_FECHA_ABA = re.compile(rf"(?:{_FECHA}|close){_O} (?:(?:aba|guia) d[oae] (.+)|(.+) tab)")
_SEM_SITE = {"navegador", "browser", "terminal", "explorador de arquivos", "bloco de notas", "planilha"}  # programas, por outro nome
_ESTA = {None, "isso", "isto", "essa", "esta", "janela", "essa janela", "esta janela", "esse programa", "este programa", "it", "this", "that", "window", "this window", "atual", "janela atual"}
_DIZ_JANELA = re.compile(r"\b(?:janela|programa|aplicativo|app|window)\b")
_CLICA = re.compile(r"(?:cli(?:ca|que|car)|click|to(?:ca|car|que)(?= (?:em|no|na) )|selecion(?:a|e|ar)|escolh(?:a|e|er))(?: (?:em|no|na|nos|nas|o|a|on|the|botao|link|opcao|item|button))* (.+)")
_DIGITA = re.compile(r"(?:digit(?:a|e|ar)|type)(?: (?:a[ií]|aqui|isso|o seguinte|o texto|a palavra))*[:,]? (?P<q>.+)", re.I)
_CONTINUA = re.compile(r"[,;]? (?:e|and|depois|then) (?:depois |ent[ãa]o )?(?=(?:me )?\w+)", re.I)
_MAIS_COISA = re.compile(r"\b(?:e|and|depois|then) (?:aper\w+|cli\w+|envi\w+|mand\w+|pesquis\w+|abr\w+|press\w*|salv\w+|send|click|d[aá])\b", re.I)


def site(nome: str) -> tuple[str, str] | None:
    """(nome bonito, endereço) de um site conhecido ou de um endereço falado."""
    nome = _APELIDOS.get(nome, nome)
    if nome not in SITES:
        nome = next(iter(difflib.get_close_matches(nome, SITES, 1, 0.86)), "")
    return (NOMES.get(nome, nome.title()), SITES[nome]) if nome else None


def endereco(texto: str) -> str:
    """ "abre uol ponto com ponto br" -> "https://uol.com.br"; "" se não houver."""
    texto = re.sub(r"\s+ponto\s+", ".", texto.strip(), flags=re.I)
    alvo = re.sub(rf"^{_VERBO_ABRIR}{_MIUDEZAS} (?=\S+$)", "", texto, flags=re.I)
    if not _ENDERECO.fullmatch(alvo):
        return ""
    return alvo if "://" in alvo else "https://" + alvo.lower()


def _busca(cru: str):
    cru = re.sub(rf"^({_PROCURA}) [ao]s? (?=\S+ )", r"\1 ", cru, flags=re.I)  # "pesquisa a sepse no PubMed"
    m = _BUSCA_EM.fullmatch(cru) or _BUSCA_LA.fullmatch(cru) or _BUSCA.fullmatch(cru)
    if m:
        d = m.groupdict()
        onde = (d.get("onde") or d.get("onde2")).lower().replace("ê", "e").replace("é", "e")
        onde = _APELIDOS.get(onde, onde)
        return "site", (f'{NOMES.get(onde, onde.title())}: "{m["q"]}"', _BUSCAS[onde] + quote_plus(m["q"]))
    m = _SO_PESQUISA.fullmatch(cru)
    if m and not _AQUI.search(m["q"]) and not _TIPO_DE_PESQUISA.match(m["q"]) and len(m["q"].split()) <= 12:
        return "site", (f'Google: "{m["q"]}"', _BUSCAS["google"] + quote_plus(m["q"]))
    return None


def _rola(t: str, solto: bool):
    if m := _PAGINA.fullmatch(t):
        return "rolar", (1 if m[1] == "baixo" else -1, 7)
    if m := _ANDA.fullmatch(t):
        return ("rolar", (1 if m[1] == "baixo" else -1, 7)) if solto else None
    m = _ROLA.fullmatch(t)
    if not m or not (solto or m[1] or m[3] or m[6]):
        return None  # "desce" sozinho pode ser conversa
    cima = m[5] in ("cima", "up") or (m[2] or "").startswith("sob") and m[5] is None
    quanto = " ".join(filter(None, (m[4], m[7])))
    return "rolar", (-1 if cima else 1, 3 if re.search(_POUCO, quanto) else 14 if quanto else 7)


def entende(cru: str, t: str, solto: bool, programa):
    """(ação, alvo) ou None. `cru`: a frase como foi escrita, sem o chamado;
    `t`: a mesma, sem acento nem pontuação; `solto`: ela com certeza é um pedido;
    `programa`: acha um instalado."""
    if not solto and " " not in t:
        return None  # "cola", "salve", "volta": uma palavra só pode ser conversa
    for errado, certo in _SOA_COMO if solto else ():
        t = errado.sub(certo, t)
    for padrao, teclas, aviso in _TECLAS:
        if padrao.fullmatch(t):
            return "tecla", (teclas, aviso)
    if m := _APERTA.fullmatch(t):
        tecla = _NOMES_DE_TECLA[m[1]]
        return "tecla", (tecla, "Apertei " + next(n for n, t in _NOMES_DE_TECLA.items() if t == tecla))
    if a := _rola(t, solto):
        return a
    if link := endereco(cru):
        return "site", (link.split("://", 1)[1].strip("/"), link)
    if a := _busca(cru):
        return a
    if m := _FECHA_ABA.fullmatch(t):
        return "janela", ("fechar a aba", m[1] or m[2])
    if m := _JANELA.fullmatch(t):
        acao, nome = {"min": "minimizar", "max": "maximizar", "res": "restaurar"}.get(m[1][:3], "fechar"), "" if m[2] in _ESTA else m[2]
        diz_janela = _DIZ_JANELA.search(t)
        if acao == "fechar" and nome and not (diz_janela or nome in _SEM_SITE or programa(nome) or site(nome)):
            return None  # "fecha a conta", "encerra o caso": a IA olha a tela e decide
        if acao == "fechar" and not nome and not diz_janela:
            acao = "fechar isto"  # "fecha essa" pode ter sido "fecha essa aba"
        return "janela", (acao, nome)
    if m := _ABRE.fullmatch(t):
        nome, pasta = m["nome"], "pasta" in m["meio"]
        if not pasta and "site" not in m["meio"] and (p := programa(nome)):
            return "abrir", p
        if not pasta and (s := site(nome)):
            return "site", s
        if nome in PASTAS:
            return "pasta", (nome, PASTAS[nome])
        return ("pasta", (nome, "")) if pasta else None
    if (m := _VAI.fullmatch(t)) and (solto or _DESTINO.search(m["aba"]) or _PARA.search(m["aba"]) and (programa(m["nome"]) or site(m["nome"]))):
        return "ir", (m["nome"], "aba" in m["aba"] or "guia" in m["aba"])
    if (m := _CLICA.fullmatch(t)) and (solto or not t.startswith("escolh")):
        return "clicar", m[1]
    if (m := _DIGITA.fullmatch(cru)) and (solto or t.startswith("digit")) and not _MAIS_COISA.search(m["q"]):
        return "digitar", m["q"]
    return None


def comeco(cru: str) -> str:
    """ "abre o YouTube e clica no primeiro vídeo" -> "abre o YouTube": dá para
    abrir já, enquanto a IA cuida do resto. "" se a frase não continua."""
    m = _CONTINUA.search(cru)
    return cru[: m.start()] if m else ""
