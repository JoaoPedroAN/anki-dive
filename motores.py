"""Quem decide os passos: as assinaturas da pessoa, pelos programas oficiais.

ChatGPT: o Freefall já sabe usar o plano pelo Codex; aqui só fica mais rápido.
Claude e Antigravity: o programa oficial decide e age pelas ferramentas de
agentes.py. Nos três, cada ação passa por `Cerebro._finalize`, que confere na
hora o que está sob o clique ou com o cursor.
"""
import asyncio
import threading
from dataclasses import replace
from pathlib import Path

import freefall.brain
import freefall.cli as cli
import freefall.providers
import freefall.tasks
from freefall.act.mapping import Mapping
from freefall.brain.loop import Brain, RunResult
from freefall.clock import ActionTiming
from freefall.commands import LineParser, Rejected
from freefall.config import split_spec
from freefall.providers import chatgpt
from freefall.providers.base import Message

import agentes
import confianca
import juizo
from olho import Olho

AQUI = Path(__file__).resolve().parent
ORDEM = AQUI / "motor.txt"
# Três modelos de cada empresa, do mais rápido e barato ao mais forte.
MODELOS = {
    "chatgpt": (("Luna", "gpt-6-luna"), ("Terra", "gpt-6.1-terra"), ("Astra", "gpt-6.3-astra")),
    "claude-code": (("Haiku", "haiku"), ("Sonnet", "sonnet"), ("Opus", "opus")),
    "antigravity": (("Hydrogen", "gemini-4-hydrogen-low"), ("Neon", "gemini-4-neon-low"), ("Carbon", "gemini-4-carbon-low")),
}  # fmt: skip
PADRAO = [f"{e}:{m[0][1]}" for e, m in MODELOS.items()]
NOMES = {"chatgpt": "ChatGPT", "claude-code": "Claude", "antigravity": "Antigravity", "gemini": "API Gemini"}
PROGRAMAS = {"chatgpt": "codex.exe", **{v: c.programa for v, c in agentes.TIPOS.items()}}
# O Codex da pessoa pode passar por um programa intermediário, que dobra a
# espera. Só aqui, ele fala direto com o ChatGPT.
DIRETO = ["-c", 'openai_base_url="https://chatgpt.com/backend-api/codex"']
ESPERA_CHATGPT_S = 20  # o modelo mais rápido; os outros pensam mais
LIMITE_S = 240  # tarefa conduzida pelo Claude ou Antigravity
SIMULADO = (
    "\nThis is a simulation: nothing really runs and the screen never changes. Send the whole list of commands once, "
    "then say in one sentence what would happen."
)


def nome(espec: str) -> str:
    return NOMES.get(split_spec(espec)[0], espec)


def modelo(espec: str) -> str:
    """ "claude-code:haiku" -> "Haiku" """
    empresa, id = split_spec(espec)
    return next((n for n, m in MODELOS.get(empresa, ()) if m == id), id)


def le_ordem() -> list[str]:
    """motor.txt (um por linha) ou a ordem padrão, só com programas instalados."""
    linhas = ORDEM.read_text("utf-8-sig").splitlines() if ORDEM.exists() else []
    ordem = list(dict.fromkeys(li.strip() for li in linhas if split_spec(li.strip())[0] in NOMES)) or PADRAO
    return [m for m in ordem if split_spec(m)[0] == "gemini" or confianca.acha(PROGRAMAS[split_spec(m)[0]])]


def salva_ordem(ordem: list[str]) -> None:
    ORDEM.write_text("\n".join(ordem) + "\n", "utf-8")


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
    def _launch(self) -> list[str]:
        return comando_chatgpt()

    async def stream(self, messages, **k):
        escuta = Message("system", agentes.escuta(f'write only: done "{agentes.IGNORADO}"'))
        async for parte in ate_a_pausa(super().stream([*messages, escuta], **k)):
            yield parte

    def _thread_params(self, instructions: str) -> dict:
        p = super()._thread_params(instructions)
        if agentes.ligeiro.is_set():
            p["serviceTier"] = "priority"  # o "Fast" do ChatGPT: responde antes e gasta mais do plano
        return p


def chat(modelo: str, config=None) -> ChatGPT:
    espera = ESPERA_CHATGPT_S * (1 if modelo == MODELOS["chatgpt"][0][1] else 3)
    return ChatGPT(modelo, workdir=str(agentes.PASTA / "chatgpt-workdir"), turn_timeout_s=espera)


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


# ------------------------------------------------------------------ cérebro
# Motivos genéricos do Freefall, de quando ele não sabe onde a ação cai. Aqui
# o Windows diz, e juizo.motivo decide com essa informação.
_GENERICOS = ("risk ", "the focused element is", "no element table", "target is ", "multiline text presses Return")
_AGEM = {"click", "double", "drag", "type", "press", "hold", "release"}
olho = None
ao_falar = print  # quem mostra a resposta para a pessoa


def generico(v) -> bool:
    return v.action == "confirm" and not v.force and v.reason.startswith(_GENERICOS)


class Cerebro(Brain):
    def __init__(self, *, provider, **k):
        super().__init__(provider=provider, **k)
        self.agente = self.liberado = None
        self.pergunta = ""
        self.contadas = 0  # quantas falas o modelo já recebeu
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

    # ------------------------------------------------------------- travas
    def _alvo(self, cmd):
        """O que está agora sob o clique ou, para teclas, com o cursor."""
        a = cmd.args
        if cmd.verb == "drag" or "x" in a:
            ponto = (a["x2"], a["y2"]) if cmd.verb == "drag" else (a["x"], a["y"])
            return olho.sob(*Mapping.for_frame(self.ring.newest()).to_global(*ponto))
        if cmd.verb in ("click", "double") or a.get("key") in ("mouse", "all"):
            return olho.sob(*self.cursor())
        return olho.foco()

    async def _dispatch(self, cmd, *a, **k):
        if cmd.verb in ("say", "answer") and not self._stopping():
            ao_falar(cmd.args["text"])  # direto: o registro esconde o que foi digitado
        await super()._dispatch(cmd, *a, **k)

    async def _finalize(self, cmd, v):
        self.liberado, self.pergunta = None, ""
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
                self.pergunta = juizo.motivo(cmd, alvo, pedido, self.gate.typed_line, self.gate.typed_in_task)
                v = replace(v, action="confirm" if self.pergunta else "allow", reason=self.pergunta)
                self.liberado = None if self.pergunta else cmd
        return await super()._finalize(cmd, v)

    # ------------------------------------------------------------- agentes
    def aquece(self) -> None:
        """Abre o programa do agente enquanto o Freefall só ouve."""
        if self.agente is not None:
            self._abrindo = asyncio.create_task(self.agente.abre())
            self._abrindo.add_done_callback(lambda t: t.cancelled() or t.exception())

    async def esfria(self) -> None:
        if self.agente is not None:
            await asyncio.to_thread(self.agente.fecha)

    async def _run(self, task: str) -> RunResult:
        if self.agente is None:
            return await super()._run(task)
        self.task, inicio, r = task, self.clock.now(), RunResult("done")
        if await self.ring.wait_first(timeout=5.0) is None:
            return RunResult("error", error="sem imagem da tela")
        if self._abrindo is not None:
            await asyncio.wait({self._abrindo}, timeout=30)
        maos = ponte().maos = Maos(self, inicio)
        self.contadas = len(self.transcript)
        texto = f'Spoken request: "{task}"' + (SIMULADO if self.cfg.dry_run else "")
        conversa = asyncio.create_task(self.agente.pede(texto, self.ring.newest().jpeg))
        try:
            while not conversa.done() and not self.killswitch.stopped and self.clock.now() - inicio < LIMITE_S:
                await asyncio.wait({conversa}, timeout=0.1)
            if self.killswitch.stopped:
                r.status, r.summary = "stopped", self.killswitch.reason or "stopped"
            elif not conversa.done():
                r.status = "timeout"
            else:
                fim = conversa.result()
                r.status, r.summary, r.error = ("done", fim.texto, None) if fim.ok else ("error", "", fim.texto)
                if fim.ok and fim.texto and agentes.IGNORADO not in fim.texto:
                    ao_falar(" ".join(fim.texto.split()))
        finally:
            ponte().maos = None
            conversa.cancel()
            await asyncio.gather(conversa, return_exceptions=True)
            await self.esfria()
            await self._let_go_before_exit("run ended")
            self.executor.release_all()
        r.turns, r.commands, r.timings = maos.passo, len(self.confirmed), self.timings
        return r

    _abrindo = None

    async def lote(self, comandos: list[str], passo: int, inicio: float) -> tuple[str, list[bytes]]:
        """Executa as linhas de um agente pelas mesmas travas do Freefall."""
        antes, self.feedback = len(self.confirmed), []
        if self.interrupted.is_set():
            comandos = []  # planejadas antes de a pessoa mexer: olhar de novo
            await self._retoma(inicio)
        quadro = self.ring.newest()
        self._turn_no, self._client_stale, self._planned_held = passo, False, set(self.gate.held)
        self._turn_verbs, self._turn_actions = set(), []
        self._focus_at.clear()
        leitor = LineParser(width=quadro.width, height=quadro.height, space=self.agente.grade, elements=None)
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
        return "\n".join(partes) or "ok", imagens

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


# ---------------------------------------------------------------- instalação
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
    global olho
    confianca.instala()
    olho = Olho()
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
    cli.asyncio = Laco()
