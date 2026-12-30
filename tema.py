"""As cores e o acabamento do pop-up, no modo escuro e no claro. Só valores: quem desenha é pintura.py.

Quem desenha lê `tema.atual` na hora e nunca guarda uma cor: assim a troca vale para todas as janelas abertas.
Os tons foram medidos nas telas de referência. Os que não alcançavam o contraste mínimo mudaram o menos possível,
e teste_tema.py refaz a conta em cima do desenho pronto.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Luz:
    """Uma mancha de luz no vidro. `onde`: "canto" (de cima, à esquerda), "fim" (de baixo, à direita)
    ou "topo" (no alto). `forca` vai de 0 a 1; `largo`, `alto` e `x`, em fração da janela."""

    onde: str
    cor: str
    forca: float
    largo: float = 0.75
    alto: float = 0.6
    x: float = 0.36


@dataclass(frozen=True)
class Vidro:
    """O corpo de uma janela, de um cartão ou de um botão."""

    corpo: str
    ate: str = ""  # a cor do lado direito, se o corpo muda ao longo da largura
    luzes: tuple[Luz, ...] = ()
    borda: tuple = ("#ffffff", 0.0, 0.0)  # cor, força no alto à esquerda e força embaixo à direita
    fio: tuple = ()  # a linha acesa no alto: cor, força, centro e meia largura (em fração)
    sombras: tuple = ()  # (cor, força, quanto desce, quanto borra) de cada uma


@dataclass(frozen=True)
class Tema:
    nome: str
    # letras e ícones
    texto: str
    fraco: str
    apagado: str
    icone: str
    link: str  # o que está ligado ou muda com um clique, nas Configurações
    tinta: str  # letra e ícone sobre o âmbar
    no_vinho: str  # com a permissão total ligada
    no_vinho_fraco: str
    ouro: str  # o Fast, em letra
    risco: str  # linhas que separam
    # o sinal
    anel: tuple[str, str]  # ouvindo, de cima para baixo
    halo: str  # o brilho em volta
    voz: tuple[str, str]  # voz entrando: o disco cheio
    na_voz: str
    microfone: str
    mudo: str
    giro: tuple[str, str]  # fazendo: o arco e o trilho dele
    espera: tuple[str, str]  # carregando: o mesmo
    ambar: tuple[str, str]  # o losango da pergunta, de cima para baixo
    fio_do_ambar: str
    placa: str
    selo: str  # modo rápido
    no_selo: str
    perigo: str  # permissão total: o selinho
    no_perigo: str
    aro_do_perigo: str
    # as notas do cartão: letra e quantas barrinhas. A cor nunca vai sozinha
    notas: dict
    barra_vazia: str
    # peças
    botao: Vidro
    botao_no_vinho: Vidro
    botao_no_ambar: Vidro
    voltar: Vidro
    no_voltar: str
    realce: Vidro  # atrás do ícone com o mouse em cima, ou com a janela dele aberta
    realce_no_vinho: Vidro
    quadro_do_raio: Vidro
    quadro_do_cadeado: Vidro
    # janelas
    regular: Vidro
    grandes: dict  # estado -> Vidro: na barra grande, a luz do alto tem a cor do estado
    pergunta: Vidro
    total: Vidro
    balao: Vidro
    balao_da_pergunta: Vidro
    disco: Vidro  # o corpo do círculo
    painel: Vidro
    painel_total: Vidro
    pe: Vidro
    pe_total: Vidro
    cartoes: dict  # nota -> Vidro: a luz do cartão tem a cor da nota
    cartoes_no_vinho: dict
    cartao_da_pergunta: Vidro
    janela: Vidro  # Configurações e menu de tamanhos
    miniatura: tuple  # no menu: o contorno, o pop-up e o fundo
    miniatura_escolhida: tuple
    # Configurações
    pilulas: dict  # modo -> (Vidro, letra)
    etiqueta: tuple  # "em uso agora": (Vidro, letra)
    linha: Vidro  # o modelo escolhido
    canaleta: Vidro  # quanto pensa
    marcador: Vidro


_BRANCO, _NOITE, _VINHO = "#ffffff", "#1b2130", "#5a1020"
_SOMBRA_ESCURA = (("#000000", 0.34, 2, 3.0), ("#000000", 0.30, 6, 7.0))
_SOMBRA_CLARA = ((_NOITE, 0.10, 1, 2.0), (_NOITE, 0.16, 5, 6.0))


def _cartoes(corpo: str, borda: tuple, fio: float, sombras: tuple, luzes: dict) -> dict:
    return {nota: Vidro(corpo, luzes=(Luz("topo", cor, forca, 0.52, 0.62, 0.5),), borda=borda, fio=(cor, fio, 0.5, 0.5), sombras=sombras) for nota, (cor, forca) in luzes.items()}


ESCURO = Tema(
    nome="escuro",
    texto="#ffffff", fraco="#bfc5d1", apagado="#a0a6b3", icone="#b6bdc9", link="#92b8dc", tinta="#1c1100",
    no_vinho="#ffffff", no_vinho_fraco="#e2ccd2", ouro="#f9c74b", risco="#383c46",
    anel=("#62e0ab", "#2dba85"), halo="#2dba85", voz=("#53dea6", "#2dbd88"), na_voz="#0b2519", microfone="#d6dce6", mudo="#a3aab8",
    giro=("#4a8ffa", "#27405f"), espera=("#b6bdc9", "#3a414e"), ambar=("#f0bd5c", "#dd9a28"), fio_do_ambar="", placa="#d92d20",
    selo="#f9c74b", no_selo="#2e1c00", perigo="#a8344b", no_perigo="#ffffff", aro_do_perigo="#d4566d",
    notas={"De novo": ("#ff9c92", 1), "Difícil": ("#f0a35b", 2), "Bom": ("#6fe08f", 3), "Fácil": ("#86c5ff", 4)}, barra_vazia="#686f7e",
    botao=Vidro("#2c303b", borda=(_BRANCO, 0.15, 0.10)), botao_no_vinho=Vidro("#4c2c37", borda=(_BRANCO, 0.13, 0.09)), botao_no_ambar=Vidro("#e0ac3a", borda=("#fff0c0", 0.55, 0.25)),
    voltar=Vidro("#f2f3f6"), no_voltar="#020710", realce=Vidro("#343a47", borda=(_BRANCO, 0.10, 0.06)), realce_no_vinho=Vidro("#5b3843", borda=(_BRANCO, 0.10, 0.06)),
    quadro_do_raio=Vidro("#f9c74b", borda=("#fff0c0", 0.5, 0.2)), quadro_do_cadeado=Vidro("#8f2f42", borda=(_BRANCO, 0.12, 0.08)),
    regular=Vidro("#161a23", luzes=(Luz("canto", _BRANCO, 0.11),), borda=(_BRANCO, 0.20, 0.13), sombras=_SOMBRA_ESCURA),
    grandes={e: Vidro("#161a23", luzes=(Luz("topo", cor, 0.30, 0.34, 0.62),), borda=(_BRANCO, 0.17, 0.15), fio=(fio, 0.55, 0.36, 0.36), sombras=_SOMBRA_ESCURA) for e, cor, fio in (
        ("ouvindo", "#36a2bf", "#bfe9f5"), ("fazendo", "#329efb", "#b4dcff"), ("pausado", "#8692af", "#c9d2e2"), ("carregando", "#8692af", "#c9d2e2"), ("erro", "#e2574c", "#ffc9c4"))},
    pergunta=Vidro("#e6aa24", "#c6941d", luzes=(Luz("canto", "#fff0c0", 0.16),), borda=("#ffe39b", 0.75, 0.30), sombras=_SOMBRA_ESCURA),
    total=Vidro("#34141d", luzes=(Luz("canto", _BRANCO, 0.10),), borda=(_BRANCO, 0.20, 0.17), sombras=_SOMBRA_ESCURA),
    balao=Vidro("#262c38", luzes=(Luz("canto", _BRANCO, 0.15, 0.7, 0.8), Luz("fim", _BRANCO, 0.07, 0.6, 0.6)), borda=(_BRANCO, 0.24, 0.10), sombras=_SOMBRA_ESCURA),
    balao_da_pergunta=Vidro("#dd9d2e", luzes=(Luz("canto", "#fff0c0", 0.20, 0.7, 0.8), Luz("fim", "#ffb020", 0.30, 0.6, 0.6)), borda=("#ffe9c0", 0.60, 0.30), sombras=(("#e0a030", 0.20, 0, 6.0), *_SOMBRA_ESCURA)),
    disco=Vidro("#262b36", luzes=(Luz("canto", _BRANCO, 0.10, 1.2, 0.9),), borda=(_BRANCO, 0.27, 0.14), sombras=_SOMBRA_ESCURA),
    painel=Vidro("#0d0e13", borda=(_BRANCO, 0.12, 0.0)), painel_total=Vidro("#210c13", borda=(_BRANCO, 0.12, 0.0)),
    pe=Vidro("#161922", borda=(_BRANCO, 0.07, 0.0)), pe_total=Vidro("#34141d", borda=(_BRANCO, 0.09, 0.0)),
    cartoes=_cartoes("#1b1e25", (_BRANCO, 0.16, 0.10), 0.75, _SOMBRA_ESCURA, {
        "": ("#8692af", 0.16), "De novo": ("#f0645a", 0.27), "Difícil": ("#f0a040", 0.29), "Bom": ("#34c77b", 0.25), "Fácil": ("#4a9ff5", 0.27)}),
    cartoes_no_vinho=_cartoes("#3b1a24", (_BRANCO, 0.16, 0.10), 0.75, _SOMBRA_ESCURA, {
        "": ("#c9a0aa", 0.14), "De novo": ("#f0645a", 0.22), "Difícil": ("#f0a040", 0.20), "Bom": ("#34c77b", 0.16), "Fácil": ("#4a9ff5", 0.18)}),
    cartao_da_pergunta=Vidro("#e6aa24", "#c6941d", luzes=(Luz("canto", "#fff0c0", 0.16),), borda=("#ffe39b", 0.75, 0.30), sombras=_SOMBRA_ESCURA),
    janela=Vidro("#14151a", borda=(_BRANCO, 0.18, 0.15), sombras=_SOMBRA_ESCURA), miniatura=("#bcc4cf", "#b4bac6", ""), miniatura_escolhida=("#3fc29b", "#15ce96", ""),
    pilulas={"cuidadoso": (Vidro("#105445", borda=("#5fe0b4", 0.22, 0.16)), "#7ff3cc"), "rápido": (Vidro("#5a4312", borda=("#f9c74b", 0.35, 0.22)), "#ffd976"),
             "total": (Vidro("#74283a", borda=(_BRANCO, 0.16, 0.10)), "#ffffff")},
    etiqueta=(Vidro("#313843"), "#c6d2e2"), linha=Vidro("#3a4052"), canaleta=Vidro("#262c37", borda=(_BRANCO, 0.15, 0.13)),
    marcador=Vidro("#454d5a", luzes=(Luz("canto", _BRANCO, 0.08, 2.0, 0.6),), borda=(_BRANCO, 0.22, 0.14)),
)  # fmt: skip

CLARO = Tema(
    nome="claro",
    texto="#000208", fraco="#2b323e", apagado="#4a525c", icone="#454b56", link="#2f5688", tinta="#2e1c00",
    no_vinho="#4c0b17", no_vinho_fraco="#6a2230", ouro="#8a5a00", risco="#d3d6dc",
    anel=("#159366", "#0f7d55"), halo="#2cbd84", voz=("#1c9d67", "#12855a"), na_voz="#ffffff", microfone="#2b303a", mudo="#5a606b",
    giro=("#2f7cf6", "#cddcf8"), espera=("#5a606b", "#d3d8e2"), ambar=("#fcdf9c", "#f4b946"), fio_do_ambar="#a06a00", placa="#d92d20",
    selo="#f8be2d", no_selo="#2e1c00", perigo="#b3304a", no_perigo="#ffffff", aro_do_perigo="#b3304a",
    notas={"De novo": ("#b3261e", 1), "Difícil": ("#a34a10", 2), "Bom": ("#0c7240", 3), "Fácil": ("#1b62b5", 4)}, barra_vazia="#d5d9e1",
    botao=Vidro("#fefefe", borda=(_NOITE, 0.13, 0.17)), botao_no_vinho=Vidro("#fbf2f4", borda=(_VINHO, 0.13, 0.17)), botao_no_ambar=Vidro("#ffdf85", borda=("#a87400", 0.35, 0.45)),
    voltar=Vidro("#ffffff", borda=(_NOITE, 0.13, 0.17)), no_voltar="#00040c", realce=Vidro("#e3e6ec", borda=(_NOITE, 0.05, 0.07)), realce_no_vinho=Vidro("#e6ccd2", borda=(_VINHO, 0.06, 0.08)),
    quadro_do_raio=Vidro("#f8be2d", borda=("#a87400", 0.25, 0.35)), quadro_do_cadeado=Vidro("#a93247", borda=(_VINHO, 0.12, 0.16)),
    regular=Vidro("#f7f8fa", luzes=(Luz("canto", _BRANCO, 0.7),), borda=(_BRANCO, 0.9, 0.9), sombras=_SOMBRA_CLARA),
    grandes={e: Vidro("#f5f6f8", luzes=(Luz("topo", cor, forca, 0.40, 0.75),), borda=(_BRANCO, 0.95, 0.9), sombras=_SOMBRA_CLARA) for e, cor, forca in (
        ("ouvindo", _BRANCO, 0.8), ("fazendo", _BRANCO, 0.8), ("pausado", _BRANCO, 0.8), ("carregando", _BRANCO, 0.8), ("erro", "#ffb3aa", 0.5))},
    pergunta=Vidro("#ffd154", "#ffc83a", luzes=(Luz("canto", "#fff7d8", 0.35),), borda=("#fff3c8", 0.95, 0.7), sombras=_SOMBRA_CLARA),
    total=Vidro("#f3dfe3", luzes=(Luz("canto", _BRANCO, 0.45),), borda=("#a8344b", 0.30, 0.45), sombras=_SOMBRA_CLARA),
    balao=Vidro("#e9ecf2", luzes=(Luz("canto", _BRANCO, 0.95, 0.9, 1.1), Luz("fim", _BRANCO, 0.75, 0.6, 0.6)), borda=(_BRANCO, 0.95, 0.9), sombras=_SOMBRA_CLARA),
    balao_da_pergunta=Vidro("#f8d28c", luzes=(Luz("canto", "#fff4dc", 0.80, 0.9, 1.0), Luz("fim", "#ffe9bf", 0.60, 0.6, 0.6)), borda=("#fff6e0", 0.95, 0.7), sombras=(("#e0a030", 0.22, 0, 6.0), *_SOMBRA_CLARA)),
    disco=Vidro("#e7eaf0", luzes=(Luz("canto", _BRANCO, 0.75, 1.2, 0.9),), borda=(_BRANCO, 0.95, 0.85), sombras=_SOMBRA_CLARA),
    painel=Vidro("#f2f3f8", borda=(_NOITE, 0.11, 0.0)), painel_total=Vidro("#f8e9ec", borda=("#a8344b", 0.30, 0.0)),
    pe=Vidro("#f9fafc", borda=(_NOITE, 0.10, 0.0)), pe_total=Vidro("#f1dade", borda=("#a8344b", 0.22, 0.0)),
    cartoes=_cartoes("#f9fafc", (_BRANCO, 0.95, 0.9), 0.85, _SOMBRA_CLARA, {
        "": ("#c3cbdc", 0.35), "De novo": ("#ff9d92", 0.38), "Difícil": ("#ffb75e", 0.38), "Bom": ("#74dba2", 0.36), "Fácil": ("#86bdff", 0.38)}),
    cartoes_no_vinho=_cartoes("#fdf5f6", (_BRANCO, 0.95, 0.9), 0.85, _SOMBRA_CLARA, {
        "": ("#d9a9b3", 0.30), "De novo": ("#ff9d92", 0.38), "Difícil": ("#ffb75e", 0.38), "Bom": ("#74dba2", 0.36), "Fácil": ("#86bdff", 0.38)}),
    cartao_da_pergunta=Vidro("#ffd154", "#ffc83a", luzes=(Luz("canto", "#fff7d8", 0.35),), borda=("#fff3c8", 0.95, 0.7), sombras=_SOMBRA_CLARA),
    janela=Vidro("#f3f4f8", borda=(_BRANCO, 0.95, 0.9), sombras=_SOMBRA_CLARA), miniatura=("#6f7888", "#737f93", ""), miniatura_escolhida=("#1a936b", "#0e8059", "#b1e3d8"),
    pilulas={"cuidadoso": (Vidro("#97dac8"), "#00402e"), "rápido": (Vidro("#fbd977"), "#4a3200"), "total": (Vidro("#e3a9b4"), "#4c0b17")},
    etiqueta=(Vidro("#d4d8e4"), "#303c4f"), linha=Vidro("#d0d5e1"), canaleta=Vidro("#e3e6ed", borda=(_NOITE, 0.13, 0.05)), marcador=Vidro("#ffffff", borda=(_NOITE, 0.10, 0.18)),
)  # fmt: skip

TEMAS = {t.nome: t for t in (ESCURO, CLARO)}
atual = ESCURO


def usa(nome) -> None:
    """Um nome que não existe (quem nunca escolheu, ou arquivo mexido à mão) fica no escuro."""
    global atual
    atual = TEMAS.get(nome, ESCURO) if isinstance(nome, str) else ESCURO


def troca() -> None:
    usa("escuro" if atual is CLARO else "claro")
