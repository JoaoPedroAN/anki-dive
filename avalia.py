"""Corrige a resposta falada de um cartão do Anki em uma ida só à IA.

Com o combinado "quando eu responder, mostra a resposta e dá a nota", a IA olhava a
tela, apertava "mostrar", olhava de novo, apertava a nota e se despedia: cada passo
era uma ida de 2 s. Aqui o programa vira o cartão na hora e manda só os textos dele
e da fala; a IA devolve a nota e uma frase, e quem aperta o botão é o programa.
Resposta igual à do cartão nem precisa de IA. O que não couber nisso segue pelo
caminho normal, com a tela.
"""
import asyncio
import re
import time

from freefall.brain.loop import RunResult

import agentes
import anki
import juizo
import leitor
import microfone
import modelos
import motores
import termos
from conversa import conversa, e_combinado, pede_correcao

ESPERA_S = 12  # sem nota nesse tempo, a próxima assinatura assume; quem pensa mais tem mais
SEGURA_S = 0.6  # depois de 1 s de silêncio a IA já avalia, mas o cartão espera mais isto para virar: a pessoa pode lembrar do resto
VER_S, VER_ERRO_S = 1.0, 2.0  # quanto a resposta fica na tela antes da nota: certa; errada ou incompleta
LENDO_S = 40  # a nota de quem errou espera o que está sendo dito em voz alta acabar, até este limite
PERTO_DB = -30  # com um microfone de lapela, a voz da pessoa chega de -24 a -15; a do alto-falante, bem abaixo
FALANDO_S = 8  # a nota espera quem ainda está falando, até este limite
NOTAS = {"de novo": "errei", "difícil": "difícil", "bom": "bom", "fácil": "fácil"}

_PEDIDO = """Grade one flashcard answer. Everything you need is here: use no tool. The program itself shows the answer and presses the grade you choose.

QUESTION: {pergunta}
CORRECT ANSWER: {certa}
WHAT THE USER ANSWERED ALOUD: {dito}

How to compare:
- The user's words went through a speech recognizer that misspells, splits or clips medical terms. When they sound like the correct answer, the user said the correct answer. Never mention spelling, pronunciation or recognition.
- Real mistakes, never misspellings: opposites (hipo/hiper, maior/menor, direita/esquerda, aumento/redução) and different numbers.
- Synonyms, abbreviations and another word order are right. Details the user added do not matter unless they are wrong.
Standing rules the user gave by voice:
{regras}

Reply with exactly two lines, in Portuguese:
NOTA: one of "De novo" (wrong, or did not know), "Difícil" (right, but any item or condition of the correct answer is missing), "Bom" (nothing important is missing), "Fácil" (only if a rule asks for it), "nenhuma" (not an answer: noise, thinking aloud, talk with someone else), "tela" (the user is asking you for something, or a rule needs more than showing the answer, grading and one sentence)
FRASE: one sentence to the user, 12 words at most: what was wrong or missing, or that it is right. For a wrong opposite or number, say both: "Ouvi hipocalemia; o certo é hipercalemia." """

# ------------------------------------------------------- quando dá para usar
_DAR_NOTA = re.compile(r"\b(?:notas?|avali\w+|corri[gj]\w+|classific\w+|(?:marc|marqu|clic|cliqu|apert|escolh)\w+ .*(?:bom|errei|de novo|dif[íi]cil|bot[ãa]o))\b", re.I)
_OUTRA_COISA = re.compile(r"\b(?:anot[ae]\w*|escrev\w+|copi[ae]\w*|col[ae]r?|salv[ae]\w*|pesquis\w+|procur\w+|abr[aei]\w*|envi[ae]\w*|mand[ae]\w*|cri[ae]\w*)\b", re.I)
_COM_A_IA = re.compile(
    r"\beu (?:falei|disse|respondi|quis|quero|queria)\b|\bmoç[oa]\b|\bn[ãa]o entendi\b|\bvoc[êe] (?:entendeu|errou|ouviu|pode|consegue|est[áa]|t[áa])\b|"
    r"\b(?:d?ess[ea]|d?est[ea]|pr[óo]xim[oa]|pul[ae]r? [oa]) (?:cart[ãa]o|carta|card|flash ?card|baralho|pergunta|quest[ãa]o)\b",
    re.I,
)

_PENSANDO = re.compile(
    r"\W*(?:(?:é+|h[uã]+m*|ah+[ãn]*|pera[ií]?|espera|calma|deixa eu (?:ver|pensar|lembrar)|como (?:é|era) (?:que é )?mesmo|qual (?:é|era) mesmo|a[ií])\b\W*)+", re.I
)
_REAGINDO = re.compile(
    r"\W*(?:(?:ah+|ai|putz|nossa|é|e|foi|ok|okay|certo|verdade|mesmo|isso|entendi|beleza|legal|sim|t[áa]|bom|poxa|caramba|esqueci|eu|sabia|confundi|disso|dessa|essa|"
    r"era|claro|pode|passar|segue|seguir|vamos|pr[óo]xim[oa]|cart[ãa]o)\b\W*)+",
    re.I,
)


_FIM = r"(?:pronto|(?:é|e|era) (?:só )?isso(?: a[íi])?|só isso|acabei|terminei|pode (?:corrigir|avaliar|dar a nota))"
PRONTO, ACABOU = re.compile(rf"\W*{_FIM}\W*", re.I), re.compile(rf"(?:^|[\s,.;]){_FIM}\W*$", re.I)


def combinado() -> list[str]:
    """As regras da pessoa, se o que elas pedem cabe em uma ida só."""
    regras = conversa.combinados()
    pedem = any(_DAR_NOTA.search(r) or pede_correcao(r) for r in regras)
    return regras if pedem and not any(map(_OUTRA_COISA.search, regras)) else []


def e_resposta(dito: str) -> bool:
    """Com uma pergunta do Anki na tela, isto é a resposta dela, e não um pedido?
    "Abrir a via aérea" é resposta; "abrir a janela", não."""
    pedido = juizo.e_pedido(dito) and juizo.cita_o_computador(dito)
    return not (juizo.CHAMADO.match(dito) or pedido or e_combinado(dito) or _COM_A_IA.search(dito))


def pensando(dito: str) -> bool:
    """ "Hum, deixa eu pensar": ainda não disse nada da resposta."""
    return bool(_PENSANDO.fullmatch(dito))


def reagindo(dito: str) -> bool:
    """ "Ah, é mesmo": viu a resposta certa, e não está mais respondendo."""
    return bool(_REAGINDO.fullmatch(dito))


# --------------------------------------------------------- já disse tudo?
_MIUDAS = frozenset(
    "a o as os um uma uns umas e ou de do da dos das em no na nos nas ao aos com por pelo pela para pra pro que se sem é são ser foi como mais também "
    "seu sua então etc ex cada até".split()
) | {p for u in leitor._UNIDADES.values() for p in u.split()}
_NUMEROS = {p: str(n) for n, p in enumerate(
    "zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito dezenove vinte".split()
)} | {"duas": "2", "catorze": "14", "trinta": "30", "quarenta": "40", "cinquenta": "50", "sessenta": "60", "setenta": "70", "oitenta": "80",
      "noventa": "90", "cem": "100", "mil": "1000"}  # fmt: skip


def _palavras(texto: str, fora: frozenset = _MIUDAS) -> list[list[str]]:
    """As palavras que importam. "cetonemia/cetonúria": serve uma das duas."""
    texto = leitor.pronuncia(re.sub(r"\([^)]*\)|\b(\d+),0\b", r" \1 ", texto)).lower()
    grupos = [[p for p in re.findall(r"\d+(?:[.,]\d+)?|[^\W\d_]+", g) if p not in fora] for g in re.split(r"[^\w/.,]+|[.,](?!\d)", texto)]
    return [[_NUMEROS.get(p, p) for p in g] for g in grupos if g]


def cobre(dito: str, certa: str) -> bool:
    """O que foi dito já tem tudo o que a resposta certa tem? Compara pelo som, por
    alto: serve para saber se vale esperar mais, e não para dar a nota."""
    ditas, pedidas = {p for g in _palavras(dito) for p in g}, _palavras(certa)
    sons = [termos.som(p) for p in ditas if not p[0].isdigit()]
    tem = lambda p: p in ditas or not p[0].isdigit() and any(termos.distancia(termos.som(p), s, 0.2) <= 0.2 for s in sons)  # noqa: E731
    return bool(pedidas) and all(any(map(tem, g)) for g in pedidas)


def por_cima(dito: str, lido: str) -> bool:
    """A pessoa falou por cima da leitura, ou o microfone só ouviu a própria leitura?"""
    ditas, lidas = ([p for g in _palavras(t) for p in g] for t in (dito, lido))
    sons = [termos.som(p) for p in lidas]
    novas = [p for p in ditas if p not in lidas and not any(termos.distancia(termos.som(p), s, 0.34) <= 0.34 for s in sons)]
    return bool(lidas) and microfone.volume() >= PERTO_DB and (len(novas) > 1 or len(novas) == len(ditas) == 1)


_VAZIAS = frozenset("a o as os um uma uns umas e de do da dos das em no na nos nas ao aos à às é são".split())


def igual(dito: str, certa: str) -> bool:
    """Disse a resposta do cartão palavra por palavra, na mesma ordem? "Com febre" não
    é "sem febre", nem "A ou B" é "A e B": na menor diferença, quem decide é a IA."""
    ditas, pedidas = (_palavras(t.replace(" + ", " e "), _VAZIAS) for t in (dito, certa))
    soa = lambda p: _NUMEROS.get(p, p) if p[0].isdigit() else termos.som(p).rstrip("s")  # noqa: E731
    ditas = [p for g in ditas for p in g]
    return len(ditas) == len(pedidas) > 0 and all(soa(d) in map(soa, g) for d, g in zip(ditas, pedidas))


# ------------------------------------------------------------------ a nota
def le(texto: str) -> tuple[str, str]:
    """(nota, frase) do que a IA respondeu. ("", "") se veio de outro jeito."""
    nota = re.search(r"NOTA:\W*(de novo|dif[íi]cil|bom|f[áa]cil|nenhuma|tela)\b", texto, re.I)
    frase = re.search(r"FRASE:\s*(.+)", texto, re.I)
    if not nota:
        return "", ""
    nota = nota[1].lower().replace("dificil", "difícil").replace("facil", "fácil")
    return NOTAS.get(nota, nota), " ".join(frase[1].split()).strip('"* ') if frase else ""


motivo = ""  # por que a nota em uma ida não valeu para o último pedido; só para tempos.csv
corrigindo = None  # o cartão que está sendo corrigido: quem decide se a resposta dele é lida sou eu
_virado = None  # o cartão que virei e ainda não tem nota: se a assinatura falhar, a próxima continua dele


async def _nota(cerebro, regras: list[str], pergunta: str, certa: str, dito: str) -> tuple[str, str] | RunResult:
    """(nota, frase), ou como a tarefa acabou se a IA não respondeu."""
    if igual(dito, certa) and not any(re.search(r"f[áa]cil", r, re.I) for r in regras):
        return "bom", "Igual à resposta do cartão."
    regras = "\n".join(f'- "{r}"' for r in regras)
    ida = asyncio.create_task(cerebro.escreve(_PEDIDO.format(pergunta=pergunta, certa=certa[:3000], dito=dito, regras=regras)))
    ate = time.monotonic() + ESPERA_S * modelos.demora(cerebro.provider.name)
    while not ida.done() and not cerebro.killswitch.stopped and time.monotonic() < ate:
        await asyncio.wait({ida}, timeout=0.1)
    if not ida.done():
        ida.cancel()
        await asyncio.gather(ida, return_exceptions=True)
        return _parou(cerebro) if cerebro.killswitch.stopped else RunResult("error", error="the grade timed out")
    fim = ida.result()
    return le(fim.texto) if fim.ok else RunResult("error", error=fim.texto)


def _parou(cerebro) -> RunResult:
    return RunResult("stopped", summary=cerebro.killswitch.reason or "stopped")


async def corrige(cerebro, dito: str, tela, ao_dar_nota, voz, ler: bool) -> RunResult | None:
    """Vira o cartão, pede a nota e aperta. None se o pedido precisa do caminho
    normal. `ao_dar_nota`: chamada logo depois de o botão ser apertado. `ler`: quem
    errou ouve também a resposta certa."""
    global corrigindo, motivo
    try:
        return await _corrige(cerebro, dito, tela, ao_dar_nota, voz, ler)
    except Exception:
        motivo = "erro"
        raise
    finally:
        corrigindo = None


async def _corrige(cerebro, dito: str, tela, ao_dar_nota, voz, ler: bool) -> RunResult | None:
    global _virado, corrigindo, motivo
    regras, motivo = combinado(), "sem regra"
    if not conversa.combinados():
        return None
    motivo = "não é resposta"
    if cerebro.cfg.dry_run or not e_resposta(dito):
        return None
    motivo = "fora do Anki"
    if not anki.na_frente():
        return None
    lado, (marca, pergunta, certa) = await asyncio.gather(asyncio.to_thread(tela.lado), asyncio.to_thread(anki.dois_lados))
    cerebro.cartao = marca or None  # daqui em diante, nem a IA pela tela mexe em outro cartão
    motivo = "regra" if not regras else "modo cuidadoso"
    if not regras or not agentes.ligeiro.is_set():
        return None
    motivo = "sem texto" if not re.search(r"\w", certa.replace("(imagem)", "")) else "já virado" if lado == "resposta" else "sem botão"
    if not re.search(r"\w", certa.replace("(imagem)", "")) or not (lado == "pergunta" or lado == "resposta" and marca == _virado):
        return None  # sem o texto do cartão, só olhando a tela
    inicio, _virado, cerebro.contadas = time.monotonic(), marca, len(cerebro.transcript)
    corrigindo, virou = marca, inicio

    async def vira() -> str:
        nonlocal virou
        if lado != "pergunta":
            return ""
        ate = inicio + (0 if ACABOU.search(dito) or cobre(dito, certa) else SEGURA_S)
        while not cerebro.killswitch.stopped and (time.monotonic() < ate or microfone.falando() and time.monotonic() < inicio + FALANDO_S):
            await asyncio.sleep(0.03)
        if cerebro.killswitch.stopped:
            return "parou"
        falta = await asyncio.to_thread(tela.aperta, "mostrar")
        virou = time.monotonic()
        return falta

    virar = asyncio.create_task(vira())
    while True:
        nota = await _nota(cerebro, regras, pergunta, certa, dito)
        if isinstance(nota, RunResult):
            virar.cancel()
            await asyncio.gather(virar, return_exceptions=True)
            return nota
        nota, frase = nota
        falta = await virar
        if cerebro.killswitch.stopped:
            return _parou(cerebro)
        motivo = "não virou" if falta else "a IA pediu a tela"
        if falta or nota in ("", "tela"):
            return None
        # A pessoa vê a resposta antes de o cartão ir embora, com o que faltou; o que ela ainda disser entra na conta.
        soube, ver = time.monotonic(), virou + (VER_S if nota in ("bom", "fácil") else VER_ERRO_S)
        olhar = soube + 0.25
        if nota in anki.NOTAS and not microfone.falando() and len(cerebro.transcript) == cerebro.contadas:
            motores.ao_falar(f"{anki.BOTOES[nota][0].capitalize()}. {frase}")  # antes do botão: depois, sairia em cima da próxima pergunta
            if ler and nota in ("errei", "difícil"):
                voz.diz(certa, depois=True)
        while not cerebro.killswitch.stopped and len(cerebro.transcript) == cerebro.contadas and (
            time.monotonic() < ver or microfone.falando() and time.monotonic() < inicio + FALANDO_S or voz.falando and time.monotonic() < soube + LENDO_S
        ):
            await asyncio.sleep(0.03)
            if time.monotonic() > olhar:  # ouvindo a frase, a pessoa pode dar a nota ela mesma e já responder o próximo
                if (await asyncio.to_thread(anki.dois_lados))[0] not in (marca, ()):
                    return RunResult("done")
                olhar = time.monotonic() + 0.25
        if cerebro.killswitch.stopped:
            return _parou(cerebro)
        if not (novas := cerebro.novas_falas()):
            break
        dito = " ".join([dito, *novas])
    if nota == "nenhuma":
        return RunResult("done", summary="Não entendi como resposta. Diga a nota, ou repita")
    if (await asyncio.to_thread(anki.dois_lados))[0] not in (marca, ()):  # (): o Anki não respondeu; `aperta` confere o botão
        return RunResult("done")  # a própria pessoa deu a nota
    if falta := await asyncio.to_thread(tela.aperta, nota):
        return RunResult("done", summary=f"{frase} Não dei a nota: o Anki {falta}")
    ao_dar_nota()
    tarde = " ".join(cerebro.novas_falas())  # chegou enquanto o botão era apertado: não é resposta do próximo cartão
    print(f"cartão corrigido em uma ida: {nota}, {time.monotonic() - inicio:.1f} s depois de ouvir")
    refaz = ' Se ouvi errado, diga "desfazer"' if nota in ("errei", "difícil") else ""
    if tarde:
        refaz = f' Isto chegou depois da nota: "{tarde}". Para refazer o cartão, diga "desfazer"'
    return RunResult("done", summary=f"{anki.BOTOES[nota][0].capitalize()}. {frase}{refaz}")
