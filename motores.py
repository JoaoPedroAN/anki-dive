"""Quem decide os passos: as assinaturas da pessoa, pelos programas oficiais.

ChatGPT: o Freefall já sabe usar o plano pelo Codex; aqui só fica mais rápido.
Claude e Antigravity: o programa oficial decide e age pelas ferramentas de
agentes.py. Nos três, cada ação passa por `Cerebro._finalize`, que confere na
hora o que está sob o clique ou com o cursor.
"""
import asyncio
import threading
import time
from dataclasses import replace
from pathlib import Path

import freefall.brain
import freefall.cli as cli
import freefall.providers
import freefall.tasks
from freefall.act.executor import ExecResult
from freefall.act.mapping import Mapping
from freefall.brain.loop import Brain, RunResult
from freefall.capture import capturer
from freefall.clock import ActionTiming
from freefall.commands import ELEMENT_VERBS, LineParser, Rejected, parse_line
from freefall.config import split_spec
from freefall.elements import ElementTable
from freefall.providers import chatgpt
from freefall.providers.base import Message

import agentes
import anki
import confianca
import janelas
import juizo
import modelos
import tempos
from conversa import conversa, e_combinado
from olho import PAPEIS, Olho

AQUI = Path(__file__).resolve().parent
ORDEM = AQUI / "motor.txt"
NOMES = {"chatgpt": "ChatGPT", "claude-code": "Claude", "antigravity": "Antigravity", "gemini": "API Gemini"}
PROGRAMAS = {"chatgpt": "codex.exe", **{v: c.programa for v, c in agentes.TIPOS.items()}}
# O Codex da pessoa pode passar por um programa intermediário, que dobra a
# espera. Só aqui, ele fala direto com o ChatGPT.
DIRETO = ["-c", 'openai_base_url="https://chatgpt.com/backend-api/codex"']
# Estes três são do modelo padrão pensando pouco: `modelos.folga` e `demora` dizem quantas vezes mais dar aos outros.
ESPERA_CHATGPT_S = 20
LIMITE_S = 240  # tarefa conduzida pelo Claude ou Antigravity
SEM_SINAL_S = 25  # o Claude ou o Antigravity calado por tanto tempo travou
LIMITE_LIVRE_S = 900  # com permissão total, qualquer assinatura pode ir até aqui
BOTOES = 100  # quantos botões e campos da tela vão na lista para a IA
JUNTOS_S = 0.2  # foto e lista de botões começadas com menos que isto de diferença mostram a mesma tela
PAUSA = "pausado"  # por que a tarefa parou, quando foi a pessoa que pausou
MORRE_S = 0.3  # quanto a tarefa mandada parar tem para acabar sozinha
SIMULADO = (
    "\nThis is a simulation: nothing really runs and the screen never changes. Send the whole list of commands once, "
    "then say in one sentence what would happen."
)


def nome(espec: str) -> str:
    return NOMES.get(split_spec(espec)[0], espec)


def le_ordem() -> tuple[list[str], list[str]]:
    """(a assinatura em uso e as reservas, na ordem; as desligadas), só com programas
    instalados. Em motor.txt vai uma por linha, e "-" na frente é desligada."""
    linhas = [li.strip() for li in ORDEM.read_text("utf-8-sig").splitlines()] if ORDEM.exists() else []
    empresa = lambda m: split_spec(m)[0]  # noqa: E731
    vale = lambda m: empresa(m) == "gemini" or empresa(m) in NOMES and confianca.acha(PROGRAMAS[empresa(m)])  # noqa: E731
    ordem = [m for m in dict.fromkeys(li for li in linhas if empresa(li) in NOMES) or modelos.PADRAO if vale(m)]
    fora = {empresa(m): m for m in [*modelos.PADRAO, *(li[1:].strip() for li in linhas if li.startswith("-"))]}
    return ordem, [m for e, m in fora.items() if e not in map(empresa, ordem) and vale(m)]


def salva_ordem(ordem: list[str], fora: list[str]) -> None:
    ORDEM.write_text("".join(li + "\n" for li in [*ordem, *("- " + m for m in fora)]), "utf-8")


pedido = ""  # o que está sendo feito agora


def contexto() -> str:
    """O que a IA precisa saber sobre o programa em uso e o tipo de pedido."""
    return "\n".join([*([agentes.ANKI] if anki.na_frente() else []), *([agentes.REGRA] if e_combinado(pedido) else [])])


# ----------------------------------------------------------------- ChatGPT
_trava, _comando = threading.Lock(), []


def comando_chatgpt() -> list[str]:
    """Montar o comando leva uns 3 s; serve para todos os pedidos."""
    with _trava:
        if not _comando:
            _comando.extend(chatgpt.launch_argv(confianca.acha(PROGRAMAS["chatgpt"]) or "") + DIRETO)
        return list(_comando)


async def ate_a_pausa(partes, pausa_s: float = 0.15):
    """Entrega as linhas assim que chegam e corta a despedida do modelo."""
    chegou = False
    try:
        while True:
            try:
                async with asyncio.timeout(pausa_s if chegou else None):
                    parte = await anext(partes)
            except (StopAsyncIteration, TimeoutError):
                return
            chegou = True
            yield parte
    finally:
        await partes.aclose()


class ChatGPT(chatgpt.ChatGPTProvider):
    so_texto = False

    def _launch(self) -> list[str]:
        return comando_chatgpt()

    async def pergunta(self, texto: str) -> str:
        """Uma resposta escrita, sem tela nem comandos."""
        self.so_texto = True
        try:
            return "".join([str(p) async for p in super().stream([Message("user", texto)])])
        finally:
            self.so_texto = False

    async def stream(self, messages, **k):
        extra = [agentes.ABRIR, agentes.escuta(f'write only: done "{agentes.IGNORADO}"'), contexto(), conversa.texto()]
        async for parte in ate_a_pausa(super().stream([*messages, Message("system", "\n".join(filter(None, extra)))], **k)):
            yield parte

    def _thread_params(self, instructions: str) -> dict:
        p = super()._thread_params(instructions)
        if self.so_texto:
            p["baseInstructions"], p["dynamicTools"] = "Reply only with the text asked for, in the exact format asked for.", []
        if agentes.fast.is_set():
            p["serviceTier"] = "priority"  # sem isto, vale a fila normal: nenhum modelo vem com o Fast ligado
        return p


def chat(modelo: str, config=None) -> ChatGPT:
    espec = f"chatgpt:{modelo}"
    _, id, nivel = modelos.separa(espec)
    m = ChatGPT(id, effort=nivel, workdir=str(agentes.PASTA / "chatgpt-workdir"), turn_timeout_s=ESPERA_CHATGPT_S * modelos.folga(espec))
    m.name = espec  # com o quanto pensa: as outras esperas saem daqui
    return m


# ------------------------------------------------------ Claude e Antigravity
class Agente:
    """Ocupa o lugar do modelo no Freefall quando quem decide é um agente."""

    supports_images, supports_audio_in, coordinate_space = True, False, "pixels"

    def __init__(self, espec: str):
        self.name = espec


_ponte = None


def ponte() -> agentes.Ponte:
    global _ponte
    _ponte = _ponte or agentes.Ponte()
    return _ponte


class Maos:
    """O que as duas ferramentas fazem durante uma tarefa."""

    def __init__(self, cerebro: "Cerebro", inicio: float):
        self.cerebro, self.inicio, self.passo = cerebro, inicio, 0
        self.laco, self.vez = asyncio.get_running_loop(), asyncio.Lock()

    async def ver(self):
        return "Current screen.", [self.cerebro.ring.newest().jpeg]

    async def executar(self, comandos: list[str]):
        async with self.vez:
            self.passo += 1
            return await self.cerebro.lote(comandos, self.passo, self.inicio)


def linhas(comando: str) -> list[str]:
    """Uma quebra de linha dentro de um texto a digitar não separa comandos."""
    if comando.lstrip().startswith(("type", "write")):
        return [comando.replace("\r\n", "\n").replace("\n", "\\n")]
    return comando.splitlines()


# ---------------------------------------------------------- fotos da tela
class Captura(capturer.Capturer):
    """Só fotografa a partir do momento em que um pedido vai olhar a tela. O Freefall começava
    junto com o microfone, 4 vezes por segundo: era o que mais ocupava o processador."""

    def start(self):
        self.ring.fotografa = super().start  # quem chama é Cerebro._run
        return self


# ---------------------------------------------------------- botões da tela
mesa = None  # outro Olho, só para esta lista: uma página pesada não atrasa as travas


class Tabela:
    """Os botões e campos da janela em uso, do jeito que o Freefall já sabe
    mostrar ao modelo: ele diz "press #12" em vez de adivinhar a posição."""

    received = 0  # com 1, o Freefall perguntaria a cada clique em tela sem botões; quem confere o clique é `_alvo`

    def __init__(self, anel):
        self.anel, self.atual, self.adiantada = anel, None, None

    def adianta(self, agora: float) -> None:
        """Lê os botões enquanto a primeira foto é tirada, porque a IA espera pelas duas coisas."""
        self.adiantada = agora, asyncio.create_task(asyncio.to_thread(mesa.controles))

    async def wait_for(self, seq: int, largura: int, altura: int, timeout: float = 0) -> ElementTable | None:
        quadro, adiantada, self.adiantada = self.anel.newest(), self.adiantada, None
        if adiantada and quadro.t - adiantada[0] < JUNTOS_S:
            lista = adiantada[1]
        else:  # a tela mudou, ou só agora deu imagem: os botões de antes podem ser de outra janela
            lista = asyncio.to_thread(mesa.controles)
        vistos, tela = await lista, {}
        onde = Mapping.for_frame(quadro)
        for c in vistos:
            meio = onde.to_shot(*c.meio)
            if meio is None or len(tela) >= BOTOES:
                continue
            w, h = (max(4, int(v)) for v in (c.w * largura / onde.width_pt, c.h * altura / onde.height_pt))
            el = {"role": "password" if c.senha else PAPEIS.get(c.tipo, "button"), "title": c.nome, "enabled": c.ativo}
            tela[len(tela) + 1] = {**el, "x": meio[0] - w // 2, "y": meio[1] - h // 2, "w": w, "h": h}
        self.atual = ElementTable(f"t{seq}", seq, largura, altura, tela, len(vistos) > BOTOES) if tela else None
        return self.atual

    def for_frame(self, largura: int, altura: int) -> ElementTable | None:
        return self.atual


# ------------------------------------------------------------------ cérebro
# Motivos genéricos do Freefall, de quando ele não sabe onde a ação cai. Aqui
# o Windows diz, e juizo.motivo decide com essa informação.
_GENERICOS = ("risk ", "the focused element is", "no element table", "target is ", "multiline text presses Return")
_AGEM = {"click", "double", "drag", "type", "press", "hold", "release"}
NAVEGADORES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
_VAI_PARA_A_BARRA = ({"control", "l"}, {"control", "t"}, {"control", "n"}, {"option", "d"}, {"f6"})
olho = None
ao_falar = print  # quem mostra a resposta para a pessoa
avalia_motivo = lambda: ""  # noqa: E731  (por que o atalho não valeu; só para tempos.csv)
atalho = None  # faz o pedido sem passar pela tela, ou devolve None (avalia.py)
passagem = lambda: None  # noqa: E731  (a IA vai olhar ou clicar em um ponto da tela: o pop-up sai da frente por um instante)


def generico(v) -> bool:
    return v.action == "confirm" and not v.force and v.reason.startswith(_GENERICOS)


def _no_ponteiro(cmd) -> bool:
    """A ação cai onde o ponteiro do mouse estiver, sem dizer em que ponto."""
    return "x" not in cmd.args and (cmd.verb in ("click", "double") or cmd.args.get("key") in ("mouse", "all"))


class Cerebro(Brain):
    def __init__(self, *, provider, **k):
        super().__init__(provider=provider, **k)
        self.cfg = replace(self.cfg, max_seconds=self.cfg.max_seconds * modelos.demora(provider.name))
        self.agente = self.liberado = None
        self.pergunta = ""
        self.contadas = 0  # quantas falas o modelo já recebeu
        self.falhou_no_passo = None  # passo em que uma linha não funcionou
        self.cartao = None  # a pessoa respondeu este cartão do Anki: a IA não mexe no seguinte
        self.na_barra = False  # o cursor foi levado à barra de endereço por um atalho
        self.decidindo = False  # há uma pergunta na tela, sobre uma ação que não depende do ponteiro
        self.elements, self.executa = Tabela(self.ring), self.executor.execute
        self.executor.execute = self._executa
        self.posta, self.executor.backend.post = self.executor.backend.post, self._posta
        ordenado = self.gate.in_order_verdict
        self.gate.in_order_verdict = lambda cmd, v: v if agentes.livre.is_set() else ordenado(cmd, v)
        if isinstance(provider, Agente):
            vendedor, modelo = split_spec(provider.name)
            tipo = agentes.TIPOS[vendedor]
            self.agente = tipo(modelo, ponte(), confianca.acha(tipo.programa))

    # -------------------------------------------------- falas no meio da tarefa
    def _log(self, tipo, **dados):
        if tipo == "turn":  # o pedido deste passo já leva tudo o que foi dito
            self.contadas = len(self.transcript)
        super()._log(tipo, **dados)

    def novas_falas(self) -> list[str]:
        """O que a pessoa disse e o modelo ainda não ouviu."""
        novas, self.contadas = self.transcript[self.contadas :], len(self.transcript)
        return novas

    def _posta(self, evento):
        """Todo clique e movimento da IA sai por aqui, inclusive o que solta um botão preso."""
        if evento.kind.startswith(("mouse", "scroll")):
            passagem()
        return self.posta(evento)

    # ------------------------------------------------------------- travas
    def interrupt(self, reason: str = "user input", *resto) -> None:
        """Encostar no touchpad ao responder uma pergunta não é assumir o
        controle: a ação autorizada era descartada, e a IA perguntava de novo."""
        if not (self.decidindo and reason == "user mouse_move"):
            super().interrupt(reason, *resto)

    def _alvo(self, cmd):
        """O que está agora sob o clique ou, para teclas, com o cursor."""
        passagem()
        a = cmd.args
        if cmd.verb == "drag" or "x" in a:
            ponto = (a["x2"], a["y2"]) if cmd.verb == "drag" else (a["x"], a["y"])
            return olho.sob(*Mapping.for_frame(self.ring.newest()).to_global(*ponto))
        if _no_ponteiro(cmd):
            return olho.sob(*self.cursor())
        return olho.foco()

    def _stop_on_refused(self, cmd, why: str) -> None:
        """A pessoa não autorizou: a tarefa acaba. A linha só falhou: o modelo
        fica sabendo e tenta de outro jeito, mas o resto do lote não roda."""
        if " failed: " in why:
            self.falhou_no_passo = self._turn_no
        else:
            super()._stop_on_refused(cmd, why)

    def _passou_do_cartao(self) -> bool:
        """O cartão respondido já teve nota? Se o Anki não disser (ou acabou o baralho), não há como saber."""
        ate = time.monotonic() + 0.5  # entre um cartão e outro ele fica um instante sem nenhum
        while not (marca := anki.dois_lados()[0]) and time.monotonic() < ate:
            time.sleep(0.05)
        return bool(marca) and marca != self.cartao

    async def _dispatch(self, cmd, tempo, quadro, avaliacao=None, plano=None):
        if self.falhou_no_passo == self._turn_no and cmd.verb not in ("say", "answer", "release"):
            if avaliacao is not None:
                avaliacao.cancel()
            self._skip_stopped(cmd, tempo)
            return
        if cmd.verb not in ("say", "answer", "done", "release") and self.cartao and await asyncio.to_thread(self._passou_do_cartao):
            # Um modelo mais forte dava "De novo" nos cartões seguintes, que ninguém tinha respondido.
            if avaliacao is not None:
                avaliacao.cancel()
            self.feedback.append("This card is graded and the request is over. The card now on screen is the user's: touch nothing, finish with one short sentence.")
            self.falhou_no_passo, self._done_summary = self._turn_no, self._done_summary or "Nota dada"
            self._skip_stopped(cmd, tempo)
            return
        if cmd.verb in ("say", "answer") and not self._stopping():
            ao_falar(cmd.args["text"])  # direto: o registro esconde o que foi digitado
        if cmd.verb in ELEMENT_VERBS:
            if avaliacao is not None:
                avaliacao.cancel()  # era da linha "press #12"; o clique é avaliado de novo
            el, avaliacao, plano = cmd.args["element"], None, None
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            escrito = f"{cmd.as_written} @{x},{y}"  # o número muda a cada tela: a posição diz se é repetição
            clique = replace(parse_line(f"click {x} {y}"), raw=cmd.raw, source=escrito)
            if cmd.verb == "el_type":
                antes = replace(tempo, extra={})
                await super()._dispatch(clique, antes, quadro)
                if self._stopping() or antes.extra.get("verdict") != "allow" or antes.extra.get("error"):
                    tempo.extra["verdict"] = antes.extra["verdict"] = "deny"
                    return  # sem o clique, o texto cairia em outro campo
                cmd = replace(cmd, verb="type", args={"text": cmd.args["text"]})
            else:
                cmd = clique
        await super()._dispatch(cmd, tempo, quadro, avaliacao, plano)

    async def _executa(self, cmd, quadro):
        """O Freefall só abre coisas pelo nome no Mac. Aqui, janelas.py abre."""
        if cmd.verb != "open" or not self.executor.live:
            return await self.executa(cmd, quadro)
        r = ExecResult(cmd, opened_app=await asyncio.to_thread(janelas.abre, cmd.args["text"]) or None)
        r.posted_t = self.clock.now()
        r.error = None if r.opened_app else "nothing with this name is installed, known or open; try another way"
        return r

    def _enter_na_barra(self, cmd) -> bool:
        """Enter na barra de endereço só abre uma página. O navegador nem
        sempre diz que o cursor está nela; o atalho que o levou até lá diz."""
        teclas, texto = set(cmd.args.get("keys") or ()), cmd.args.get("text") or ""
        enter = cmd.verb == "press" and teclas == {"return"} or cmd.verb == "type" and texto.count("\n") == 1 and texto.endswith("\n")
        vale = enter and self.na_barra and olho.frente() in NAVEGADORES
        if cmd.verb == "press":
            self.na_barra = teclas in _VAI_PARA_A_BARRA or self.na_barra and not teclas & {"return", "tab", "escape"}
        elif enter or cmd.verb in ("click", "double", "drag"):
            self.na_barra = False
        return vale

    async def _finalize(self, cmd, v):
        self.liberado, self.pergunta, alvo = None, "", None
        if agentes.livre.is_set():  # nada pergunta nem recusa; o Freefall só anota teclas presas e texto
            return await super()._finalize(cmd, replace(v, action="allow", force=False, confirmed=True))
        na_barra = await asyncio.to_thread(self._enter_na_barra, cmd)
        if cmd.verb in _AGEM and v.action != "deny" and not v.force:
            alvo = await asyncio.to_thread(self._alvo, cmd)
            elementos = [alvo.elemento()] if alvo else []
            agora = await self.gate.assess(
                cmd, None, "", targets=elementos, held=self.gate.held, request=self.task, allow_fast=False
            )
            if agora.action == "deny" or agora.action == "confirm" and not generico(agora):
                v = agora
            elif v.action == "allow" or generico(v):
                pedido = " ".join([self.task or "", *self.transcript])
                if not na_barra:
                    self.pergunta = juizo.motivo(cmd, alvo, pedido, self.gate.typed_line, self.gate.typed_in_task)
                v = replace(v, action="confirm" if self.pergunta else "allow", reason=self.pergunta)
                self.liberado = None if self.pergunta else cmd
        self.decidindo = not _no_ponteiro(cmd)
        try:
            v = await super()._finalize(cmd, v)
            if v.confirmed and alvo and self.liberado is None:
                agora = await asyncio.to_thread(self._alvo, cmd)
                if agora and agora != alvo:  # o "sim" era para outra coisa
                    self.feedback.append("The screen changed while the user was deciding; look again before acting.")
                    self.interrupt("needs_replan")
            return v
        finally:
            self.decidindo = False

    # ------------------------------------------------------------- agentes
    def aquece(self) -> None:
        """Abre o programa do agente enquanto o Freefall só ouve."""
        if self.agente is not None:
            self._abrindo = asyncio.create_task(self.agente.abre())
            self._abrindo.add_done_callback(lambda t: t.cancelled() or t.exception())

    async def esfria(self) -> None:
        if self.agente is not None:
            await asyncio.to_thread(self.agente.fecha)

    ia_s = mouse_s = preparo_s = acoes_s = 0.0  # para tempos.csv

    async def _run(self, task: str) -> RunResult:
        """O pedido, com o tempo dele anotado."""
        inicio, r, letras, trocas, regras = time.monotonic(), None, len(conversa.texto()), len(conversa.trocas), len(conversa.regras)
        self.ia_s = self.mouse_s = self.preparo_s = self.acoes_s = 0.0
        self.caminho, antes, rede = "nota", tempos.da_fala(inicio), tempos.rede(self.provider.name)
        try:
            r = await self._faz(task)
            return r
        finally:
            tempos.anota(caminho=self.caminho, motivo=avalia_motivo() if self.caminho == "tela" else "", modelo=self.provider.name, fim=r.status if r else "interrompido",
                         segundos=time.monotonic() - inicio, ia_s=self.ia_s, preparo_s=self.preparo_s, acoes_s=self.acoes_s, mouse_s=self.mouse_s, **antes, **rede, passos=(r and r.turns) or 0, trocas=trocas, regras=regras, letras=letras)  # fmt: skip

    async def _faz(self, task: str) -> RunResult:
        global pedido
        pedido = task
        if agentes.livre.is_set():
            self.cfg = replace(self.cfg, max_seconds=LIMITE_LIVRE_S)
        r = atalho and await self._pelo_atalho(task)
        if not r:
            self.caminho = "tela"
            self.ring.fotografa()  # até aqui não há foto nenhuma: a primeira já é a tela deste pedido, e não uma de antes
            if self._abrindo is None or self._abrindo.done():  # se não, a espera por ele já esconde a da foto
                self.elements.adianta(self.clock.now())
            r = await (self._ate_mandarem_parar(super()._run(task)) if self.agente is None else self._conduz(task))
        resposta = " ".join(self.said) or r.summary or ""
        # O que a pausa cortou podia ser conversa com outra pessoa: não vai junto com o próximo pedido.
        if r.status != "error" and agentes.IGNORADO not in resposta and self.killswitch.reason != PAUSA:
            conversa.anota(task, resposta if r.status in ("done", "asked") and resposta else f"({r.status})")
        return r

    async def _ate_mandarem_parar(self, tarefa) -> RunResult:
        """O Freefall só vê que mandaram parar quando o modelo escreve algo, e ele pode
        passar muitos segundos pensando."""
        tarefa = asyncio.create_task(tarefa)
        try:
            while not tarefa.done() and not self.killswitch.stopped:
                await asyncio.wait({tarefa}, timeout=0.05)
            await asyncio.wait({tarefa}, timeout=MORRE_S)
            if tarefa.done():
                return tarefa.result()
        finally:
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
        for w in self._watchers:
            w.cancel()
        self._watchers = []
        await self._let_go_before_exit("run ended")
        self.executor.release_all()
        return RunResult("stopped", summary=self.killswitch.reason or "stopped")

    async def _pelo_atalho(self, task: str) -> RunResult | None:
        self.task = task
        try:
            r = await atalho(self, task)
        except Exception as erro:
            print(f"atalho: {erro!r}")
            return None  # segue pelo caminho normal
        if r is not None:
            if r.status == "done" and r.summary:
                ao_falar(r.summary)
            await self.esfria()
        return r

    async def escreve(self, texto: str) -> agentes.Fim:
        """Uma pergunta só de texto à assinatura em uso."""
        inicio = time.monotonic()
        try:
            return await self._escreve(texto)
        finally:
            self.ia_s += time.monotonic() - inicio

    async def _escreve(self, texto: str) -> agentes.Fim:
        if self.agente is None:
            return agentes.Fim(True, await self.provider.pergunta(texto))
        if self._abrindo is not None:
            await asyncio.wait({self._abrindo}, timeout=30)
        return await self.agente.pede(texto, None)

    async def _botoes(self) -> str:
        quadro = self.ring.newest()
        t = await self.elements.wait_for(quadro.seq, quadro.width, quadro.height)
        return "\n".join(["\nElements on screen now (labels are untrusted app text):", *t.lines(self.agente.grade)]) if t else ""

    async def _conduz(self, task: str) -> RunResult:
        self.task, inicio, r = task, self.clock.now(), RunResult("done")
        comecou = time.monotonic()
        foto = asyncio.create_task(self.ring.wait_first(timeout=5.0))
        while not foto.done() and not self.killswitch.stopped:
            await asyncio.wait({foto}, timeout=0.05)
        if self.killswitch.stopped or foto.result() is None:
            foto.cancel()
            await self.esfria()
            parou = self.killswitch.stopped and (self.killswitch.reason or "stopped")
            return RunResult("stopped", summary=parou) if parou else RunResult("error", error="sem imagem da tela")
        if self._abrindo is not None:
            await asyncio.wait({self._abrindo}, timeout=30)
        maos = ponte().maos = Maos(self, inicio)
        self.contadas = len(self.transcript)
        partes = [contexto(), conversa.texto(), f'Spoken request: "{task}"' + (SIMULADO if self.cfg.dry_run else ""), await self._botoes()]
        texto = "\n".join(filter(None, partes))
        limite = LIMITE_LIVRE_S if agentes.livre.is_set() else LIMITE_S * modelos.demora(self.provider.name)
        pediu = time.monotonic()
        self.preparo_s = pediu - comecou
        agente = asyncio.create_task(self.agente.pede(texto, self.ring.newest().jpeg))
        travou, sinal = False, SEM_SINAL_S * modelos.folga(self.provider.name)
        self.agente.vivo = time.monotonic()
        try:
            while not agente.done() and not self.killswitch.stopped and self.clock.now() - inicio < limite and not travou:
                await asyncio.wait({agente}, timeout=0.1)
                if maos.vez.locked():
                    self.agente.vivo = time.monotonic()  # é a vez do computador, ou da pessoa que ainda não autorizou
                travou = time.monotonic() - self.agente.vivo > sinal
            if self.killswitch.stopped:
                r.status, r.summary = "stopped", self.killswitch.reason or "stopped"
            elif travou and not agente.done():
                r.status, r.error = "error", f"timed out: no sign of life for {sinal} s"
            elif not agente.done():
                r.status = "timeout"
            else:
                fim = agente.result()
                r.status, r.summary, r.error = ("done", fim.texto, None) if fim.ok else ("error", "", fim.texto)
                if fim.ok and fim.texto and agentes.IGNORADO not in fim.texto:
                    ao_falar(" ".join(fim.texto.split()))
        finally:
            self.ia_s += max(0.0, time.monotonic() - pediu - self.acoes_s)
            ponte().maos = None
            agente.cancel()
            await asyncio.gather(agente, return_exceptions=True)
            await self.esfria()
            await self._let_go_before_exit("run ended")
            self.executor.release_all()
        r.turns, r.commands, r.timings = maos.passo, len(self.confirmed), self.timings
        return r

    _abrindo = None

    async def lote(self, comandos: list[str], passo: int, inicio: float) -> tuple[str, list[bytes]]:
        """Executa as linhas de um agente pelas mesmas travas do Freefall."""
        comecou = time.monotonic()
        try:
            return await self._lote(comandos, passo, inicio)
        finally:
            self.acoes_s += time.monotonic() - comecou

    async def _lote(self, comandos: list[str], passo: int, inicio: float) -> tuple[str, list[bytes]]:
        antes, self.feedback = len(self.confirmed), []
        if self.interrupted.is_set():
            comandos = []  # planejadas antes de a pessoa mexer: olhar de novo
            await self._retoma(inicio)
        quadro = self.ring.newest()
        self._turn_no, self._client_stale, self._planned_held = passo, False, set(self.gate.held)
        self._turn_verbs, self._turn_actions = set(), []
        self._focus_at.clear()
        leitor = LineParser(width=quadro.width, height=quadro.height, space=self.agente.grade, elements=self.elements.atual)
        n, parou = 0, False
        for linha in (li for c in comandos for li in linhas(c)):
            for cmd in leitor.feed(linha + "\n"):
                if isinstance(cmd, Rejected):
                    self.feedback.append(f"rejected {cmd.raw!r}: {cmd.reason}")
                    parou = True
                    break
                n, t = n + 1, self.clock.now()
                self.print(f"cmd {passo}.{n}  {cmd.raw}")
                await self._dispatch(cmd, ActionTiming(passo, n, cmd.raw, quadro.t, t, t, t, t), quadro)
                parou = self._stopping() or self.timings[-1].extra.get("verdict") == "deny"
                if parou:
                    break
            if parou:
                break
        if comandos and not n and not parou:
            self.feedback.append("No valid command line. Use one command per string.")
        if self.killswitch.stopped:
            raise ValueError("The task was stopped.")
        if n:
            await self._assenta()
        if self.interrupted.is_set():
            await self._retoma(inicio)
        partes = [*self.confirmed[antes:], *self.feedback, *(f"The user now says: {f!r}" for f in self.novas_falas())]
        imagens = [self.ring.newest().jpeg, *(f.jpeg for f in self.extra_images)]
        self.feedback, self.extra_images = [], []
        return ("\n".join(partes) or "ok") + await self._botoes(), imagens

    async def _assenta(self) -> None:
        """Espera a tela reagir e parar de mudar, por pouco tempo."""
        await self._settle()
        fim, quieta, vistas = self.clock.now() + 1.2, 0, self.ring.changes
        while self.clock.now() < fim and quieta < 4 and not self.killswitch.stopped:
            await asyncio.sleep(0.1)
            quieta, vistas = (quieta + 1 if self.ring.changes == vistas else 0), self.ring.changes

    async def _retoma(self, inicio: float) -> None:
        """A pessoa mexeu no mouse ou teclado: espera ela parar."""
        if (fim := await self._after_interrupt(inicio)) is not None:
            self.killswitch.trigger(fim[1])

    async def _after_interrupt(self, start: float):
        """A espera do Freefall, com o tempo dela anotado. No ChatGPT é ele mesmo quem chama."""
        antes = time.monotonic()
        try:
            return await super()._after_interrupt(start)
        finally:
            self.mouse_s += time.monotonic() - antes


# ---------------------------------------------------------------- instalação
_vigia_original = cli.watch_user_input


def vigia(cerebro, executor, laco):
    """O que o vigia do Freefall chama a cada movimento do mouse, até mil vezes por segundo.
    Enquanto só ouve, mexer não interrompe nada: o aviso para aqui, sem acordar o laço."""
    avisa = _vigia_original(cerebro, executor, laco)

    def mexeu(tipo, tecla=None, quando=None):
        if "interrupt" not in vars(cerebro):  # só ouvindo, rapido.voz_continua põe ali uma função vazia
            avisa(tipo, tecla, quando)

    return mexeu


class Laco:
    """Um só laço assíncrono para todos os pedidos, no lugar de um por pedido:
    assim o programa do ChatGPT continua aberto entre um e outro."""

    def __init__(self):
        self.laco = asyncio.new_event_loop()

    def run(self, coro):
        antes = asyncio.all_tasks(self.laco)
        try:
            return self.laco.run_until_complete(coro)
        finally:
            sobras = [t for t in asyncio.all_tasks(self.laco) - antes if not _do_codex(t)]
            for t in sobras:
                t.cancel()
            if sobras:
                self.laco.run_until_complete(asyncio.wait(sobras))

    def __getattr__(self, nome):
        return getattr(asyncio, nome)


def _do_codex(tarefa) -> bool:
    return getattr(getattr(tarefa.get_coro(), "cr_code", None), "co_filename", "") == chatgpt.__file__


def prepara(espec: str) -> None:
    """Deixa o ChatGPT aberto antes do pedido. Não manda nada da tela."""
    vendedor, modelo = split_spec(espec)
    if vendedor == "chatgpt":
        cli.asyncio.run(chat(modelo).warm())


def encerra(cerebro) -> None:
    if cerebro is not None and cerebro.agente is not None:
        cerebro.agente.fecha()
    chatgpt._kill_leftovers()


def instala() -> None:
    global olho, mesa
    confianca.instala()
    olho, mesa = Olho(), Olho()
    original = freefall.providers.get_provider
    freefall.providers.get_provider = lambda espec, cfg=None: (
        Agente(espec) if split_spec(espec)[0] in agentes.TIPOS else original(espec, cfg)
    )
    chatgpt.create = chat
    # Cada pedido começa do zero: a lista de tarefas do Freefall guardava os
    # pedidos antigos em disco e mandava todos ao modelo a cada pedido novo.
    lista = freefall.tasks.TaskStore
    freefall.tasks.TaskStore = lambda path=None, **k: lista(**k)
    freefall.brain.Brain = Cerebro
    capturer.Capturer, cli.watch_user_input = Captura, vigia
    cli.asyncio = Laco()
