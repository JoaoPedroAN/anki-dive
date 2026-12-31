"""As telas do pop-up em PNG, sem abrir janela: python pranchas.py PASTA [PASTA_DAS_IMAGENS [PRANCHA...]]

São as mesmas funções de desenho do programa, com cenas de exemplo, no modo escuro (à esquerda) e no claro. Com a segunda
pasta, cada prancha também sai embaixo da imagem de referência dela, em comparar-*.png. Com nomes, só saem essas pranchas."""
import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image

import pintura
import tema
from visual import SECUNDARIOS, Cena

ATRAS = {"escuro": "#0b0e14", "claro": "#eef0f5"}  # o que estaria embaixo do pop-up
LONGA = "Você acertou o essencial: o infarto com supra de ST pede reperfusão imediata. Faltou dizer a janela de até 12 horas do início da dor. " * 4
AVISO = ("Permissão total: não pergunto nada, nem para enviar, apagar ou pagar. Vale para qualquer voz que o microfone ouvir, e um texto na tela pode enganar a IA. "
         "Desligue o cadeado quando terminar")  # fmt: skip
OUVINDO = Cena("ouvindo", "Ouvindo", apoio="Um toque no Ctrl também pausa", motor="Claude Haiku")
RESPOSTA = replace(OUVINDO, nota="Difícil", texto="Faltou a cetonemia, que fecha os três critérios.")
PERGUNTA = replace(OUVINDO, estado="pergunta", titulo="Autoriza?", texto="Autoriza? Clicar em “Enviar”", fim="Um toque no Ctrl = sim", apoio="")
FAZENDO = replace(OUVINDO, estado="fazendo", titulo="Fazendo", apoio="“Manda mensagem para o grupo”")
PAUSADO = replace(OUVINDO, estado="pausado", titulo="Pausado", apoio="Microfone desligado. Ctrl volta a ouvir")
TOTAL = replace(OUVINDO, modo="total", apoio="Permissão total: não pergunto nada")
ERRO = replace(OUVINDO, estado="erro", titulo="Problema", texto="Não consegui abrir. O motivo está no arquivo ultimo.log")
# nome -> (cena, volume da voz, giro, botão embaixo do mouse). As primeiras estão nas imagens; as outras, não.
CENAS = {
    "ouvindo": (OUVINDO, 0, 0, ""), "legenda": (replace(OUVINDO, titulo="Continue, ou diga “pronto”", apoio="“Ceftriaxona com azitromicina por sete dias”", do_fim=True), 5, 0, ""),
    "resposta": (RESPOSTA, 0, 0, ""), "pergunta": (PERGUNTA, 0, 0, ""), "fazendo": (FAZENDO, 0, 1, ""), "pausado": (PAUSADO, 0, 0, ""),
    "aviso": (replace(TOTAL, texto=AVISO), 0, 0, ""), "total": (TOTAL, 0, 0, ""),
    "carregando": (Cena("carregando", "Carregando..."), 0, 2, ""), "erro": (ERRO, 0, 0, ""), "rápido": (replace(OUVINDO, modo="rápido", fast=True, motor="ChatGPT Luna 6 · Fast", ajustes=True), 0, 0, ""),
    "dica": (replace(OUVINDO, apoio=SECUNDARIOS["tema"]), 0, 0, "tema"), "menu aberto": (replace(OUVINDO, escolhendo=True), 0, 0, ""), "ignorado": (replace(OUVINDO, texto="Ouvi “bom dia”", fim='Se for pedido, comece com "Ankidive"'), 0, 0, ""),
    "bom": (replace(RESPOSTA, nota="Bom", texto="Igual à resposta do cartão."), 0, 0, ""), "longa": (replace(RESPOSTA, texto=LONGA.strip()), 0, 0, ""), "pergunta no total": (replace(PERGUNTA, modo="total"), 0, 0, ""),
}  # fmt: skip


def cenas() -> dict:
    """As de CENAS, com o nome do botão do tema como ele é no modo em uso."""
    outro = "claro" if tema.atual is tema.ESCURO else "escuro"
    return {nome: (replace(c, apoio=c.apoio.format(outro)), *resto) for nome, (c, *resto) in CENAS.items()}


def inteira(q: pintura.Quadro, estado: str = "", modo: str = "", nivel: int = 0, giro: int = 0) -> Image.Image:
    """O que se vê: a sombra, a janela e o sinal."""
    im = q.sombra.copy() if q.sombra else Image.new("RGBA", q.im.size)
    im.alpha_composite(q.im)
    if q.sinal:
        x, y, lado, d, vazado = q.sinal
        im.alpha_composite(pintura.sinal(d, lado, estado, modo, nivel, giro, vazado=vazado), (x + q.fora, y + q.fora))
    return im


def empilha(imagens: list, folga: int = 6) -> Image.Image:
    folha = Image.new("RGBA", (max(im.width for im in imagens), sum(im.height + folga for im in imagens)))
    y = 0
    for im in imagens:
        folha.paste(im, (0, y))
        y += im.height + folga
    return folha


def da_barra(qual: str) -> Image.Image:
    import barra

    return empilha([inteira(barra.desenha(c, barra.BARRAS[qual], mouse), c.estado, c.modo, nivel, giro) for c, nivel, giro, mouse in cenas().values()])


def do_circulo() -> Image.Image:
    import circulo

    linhas = []
    for nome, (c, nivel, giro, mouse) in cenas().items():
        folha = Image.new("RGBA", (720, 180))
        q = circulo.balao(c, ("direita", min(60, circulo.tamanho_do_balao(c)[1] - 26))) if c.texto else None
        if q:
            folha = Image.new("RGBA", (720, max(180, q.im.height)))
            folha.alpha_composite(inteira(q), (610 - q.im.width + q.fora, 0))
        for x, com_mouse in ((610, False), (0, nome in ("ouvindo", "pausado"))):
            if x or com_mouse:
                folha.alpha_composite(pintura.sombra_do_sinal(56, 96, c.estado), (x, 30 if x else 84))
                folha.alpha_composite(pintura.sinal(56, 96, c.estado, c.modo, nivel, giro, mouse=com_mouse, solto=True), (x, 30 if x else 84))
        if not c.texto and nome in ("ouvindo", "rápido", "dica", "total", "menu aberto"):
            folha.alpha_composite(inteira(circulo.gaveta(replace(c, apoio=c.apoio if mouse or c.modo != "cuidadoso" else c.motor), mouse)), (90, 0))
        linhas.append(folha.crop((0, 0, 720, max(folha.getbbox()[3], 40))))
    return empilha(linhas)


def do_painel() -> Image.Image:
    import painel

    cheio = replace(RESPOSTA, apoio="", ouvi="Hiperglicemia e acidose", antes=(("Bom", "Igual à resposta do cartão."), ("Fácil", "Certo e completo."), ("De novo", "A resposta era doença de Graves, com o anticorpo contra o receptor de TSH."), ("", "Abri o PubMed.")))
    vazio = replace(OUVINDO, texto="Ligue o modo rápido, no raio aqui embaixo, e diga “avalia as minhas respostas”. Depois é só responder em voz alta.", velha=True)
    vistas = [inteira(painel.desenha(c, largura, altura, mouse), c.estado, c.modo, 0, 1) for c, largura, altura, mouse in (
        (cheio, 720, 1032, ""), (replace(PERGUNTA, texto="Clicar em “Enviar”", ouvi="manda a mensagem"), 720, 560, ""), (replace(TOTAL, nota="Fácil", texto="Certo e completo.", velha=True, falar=True), 720, 560, "tema"),
        (replace(PAUSADO, texto=vazio.texto, velha=True), 720, 560, ""), (replace(cheio, nota="De novo", texto=LONGA.strip()), 720, 1032, ""), (vazio, 440, 728, ""))]  # fmt: skip
    return empilha(vistas, 12)


def dos_ajustes() -> Image.Image:
    import ajustes

    niveis = (("low", "pouco"), ("medium", "médio"), ("high", "muito"), ("xhigh", "extra"), ("max", "máx."))
    lista = lambda *nomes: tuple((n, n) for n in nomes)  # noqa: E731
    empresas = (("chatgpt", ajustes.Empresa("ChatGPT", False, "46% em 5 h  ·  26% na semana", "2ª reserva", True, True, (lista("Luna 6", "Terra 6.1", "Sol 6.2"), lista("Luna 5.6", "Sol 6.1", "Sol 6")), "Luna 6", niveis, "low")),
                ("claude-code", ajustes.Empresa("Claude", True, "14% em 5 h  ·  2% na semana", "em uso agora", False, True, (lista("Haiku 5.5", "Sonnet 5.6", "Opus 5.6"), lista("Haiku 4.5", "Opus 5.5")), "Haiku 5.5", niveis, "high")),
                ("antigravity", ajustes.Empresa("Antigravity", False, "não informou", "desligada", True, False, (lista("Hydrogen", "Neon", "Carbon"), ()), "Neon", niveis[:3], "medium")))  # fmt: skip
    vistas = [ajustes.desenha(ajustes.Escolhas("regular", "cuidadoso", False, False, "Francisca", False, empresas)),
              ajustes.desenha(ajustes.Escolhas("anki", "total", True, True, "Thalita", True, empresas), ("nivel", "chatgpt", "medium")),
              ajustes.desenha(ajustes.Escolhas("grande", "rápido", True, False, "Francisca", False, tuple((e, ajustes.Empresa(n.nome, reserva="não está instalado")) for e, n in empresas)), "voz")]  # fmt: skip
    return empilha([inteira(q) for q in vistas])


def dos_tamanhos() -> Image.Image:
    import tamanhos

    return empilha([inteira(q) for q in (tamanhos.desenha("regular", "", ("baixo", 93)), tamanhos.desenha("círculo", "grande", ("cima", 40)), tamanhos.desenha("anki", "anki", ()))])


PRANCHAS = {"01-regular": lambda: da_barra("regular"), "2-grande": lambda: da_barra("grande"), "03-circulo": do_circulo, "4-ao-lado-do-anki": do_painel,
            "5-engrenagem": dos_ajustes, "5-tamanhos": dos_tamanhos}  # fmt: skip


def main(pasta: Path, imagens: Path | None, *so: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    for nome in so or PRANCHAS:
        desenha, metades = PRANCHAS[nome], []
        for qual in tema.TEMAS:
            tema.usa(qual)
            im = desenha()
            fundo = Image.new("RGBA", (im.width + 40, im.height + 40), ATRAS[qual])
            fundo.alpha_composite(im, (20, 20))
            metades.append(fundo)
        folha = Image.new("RGB", (sum(m.width for m in metades), max(m.height for m in metades)))
        for i, m in enumerate(metades):
            folha.paste(m.convert("RGB"), (i * metades[0].width, 0))
        folha.save(pasta / f"{nome}.png")
        referencia = next(imagens.glob(nome.split("-")[0] + "-*.jp*g"), None) if imagens else None
        if referencia:
            r = Image.open(referencia).convert("RGB")
            r = r.resize((folha.width, round(r.height * folha.width / r.width)), Image.Resampling.LANCZOS)
            junto = Image.new("RGB", (folha.width, r.height + folha.height))
            junto.paste(r, (0, 0))
            junto.paste(folha, (0, r.height))
            junto.save(pasta / f"comparar-{nome}.png")
        print(pasta / f"{nome}.png")


assert set(SECUNDARIOS) >= {c[3] for c in CENAS.values() if c[3]}
if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None, *sys.argv[3:])
