"""O microfone: usa o que está valendo no Windows, não deixa o som estourar e
percebe quando a pessoa começou e parou de falar.

O Freefall separava fala de silêncio só pelo volume. Com um microfone que o
Windows amplifica (o Lark A1 em 100% são +30 dB), o ruído da sala passava por
fala, a gravação só fechava aos 20 s e o comando ficava preso nela. Aqui quem
decide é o Silero (rede neural de 2 MB, licença MIT), neste computador.
"""
import asyncio
import collections
import contextlib
import ctypes
import heapq
import math
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass

import comtypes
import numpy as np
from comtypes import COMMETHOD, GUID, HRESULT

import freefall.audio
import ouvido
import tempos
from freefall.audio import local_speech, voice
from freefall.audio.early import EarlyTranscriber
from freefall.audio.vad import EnergyVAD, VADEvent

RATE, JANELA = 16_000, 512  # o Silero julga de 32 em 32 ms; os números abaixo são contados nessas janelas
VOZ, SEGUE = 0.5, 0.35  # chance de ser voz para começar e para continuar uma fala
INICIO, LIMITE = 3, 1250  # 0,1 s de voz abre; 40 s é o máximo
ESPERA_S = 3.0  # silêncio que fecha a fala enquanto não se sabe o que foi dito; depois, `paciencia` diz
# Quantas janelas de silêncio fazem transcrever: 0,2 s, e 0,45 s em fala de mais de 8 s. Em fala de até 2,5 s, o tamanho
# de um comando, o modelo já começa com 0,1 s, para o texto estar pronto quando os 0,2 s se completarem.
CEDO, PAUSA, PAUSA_LONGA, CURTA, LONGA = 3, 7, 14, 80, 250
ANTES, DEPOIS = 7, 6  # o que vai junto antes da primeira e depois da última janela com voz
FUNDO_DB = 20  # voz tão mais fraca que a da pessoa é conversa ao fundo
ECO_DB = 8  # enquanto o computador lê em voz alta, o som fraco vale menos ainda: é o eco da leitura
TETO, VOLTA = 0.9, 1.0004  # nenhuma amostra passa do teto; o volume volta 6 dB por minuto
GUARDA = 150  # 5 s de som esperam por quem ouve, de um pedido para o outro
CONFERE_S = 2.0
MODELO, CERTO = "silero_vad.onnx", "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"

ao_trocar = lambda nome: None  # noqa: E731  (o pop-up avisa a pessoa)
tocando = lambda: False  # noqa: E731  (a voz do computador está soando agora?)
paciencia = lambda texto: ESPERA_S  # noqa: E731  (pelo que foi dito, quantos segundos de silêncio encerram a fala)
calado = threading.Event()  # pausado: nada mais entra, mesmo que o aparelho ainda esteja desligando


# ------------------------------------------------------------ há voz?
class Silero:
    def __init__(self):
        import onnxruntime as ort  # leva 1 s

        pasta = local_speech.models_root() / "silero-vad"
        ouvido.traz(ouvido.ORIGEM, pasta, {MODELO: CERTO})
        o = ort.SessionOptions()
        o.intra_op_num_threads = o.inter_op_num_threads = 1
        self.rede = ort.InferenceSession(str(pasta / MODELO), o, providers=["CPUExecutionProvider"])
        self.zera()

    def zera(self) -> None:
        self.estado, self.ultimas = np.zeros((2, 1, 128), np.float32), np.zeros(64, np.float32)

    def chance(self, onda: np.ndarray) -> float:
        """De 0 a 1, a chance de haver voz nesta janela."""
        entrada = {"input": np.concatenate([self.ultimas, onda])[None], "state": self.estado, "sr": np.array(RATE, np.int64)}
        saida, self.estado = self.rede.run(None, entrada)
        self.ultimas = onda[-64:]
        return float(saida[0, 0])


class Ouvinte:
    """Separa as falas. No lugar do EnergyVAD do Freefall, com as mesmas funções."""

    noise_db = -60.0  # o Freefall lê; aqui não faz diferença

    def __init__(self, silero):
        self.silero, self.resto, self.ganho = silero, b"", 1.0
        self.antes = collections.deque(maxlen=ANTES + INICIO)
        self.fala: list = []  # (som, volume se houver voz) de cada janela da fala aberta
        self.fortes: list = []  # os 4 maiores volumes dela: um estalo só não conta
        self.com_voz, self.quieto = False, 0  # há voz nesta janela? há quantas a pessoa se calou?
        self.agora = -60.0  # o volume desta janela, em dB
        self.espera = ESPERA_S  # quantos segundos calada encerram esta fala
        self.desde = 0.0  # quando a última fala começou
        self.anuncia = False  # quem ouve chegou no meio da fala e não soube que ela começou
        self.fechada = False  # a fala que acabou de fechar ainda está sendo entendida
        self.limpas = 0  # quantas janelas de voz da última fala vieram sem o computador falando
        self.cortada = False  # houve uma pausa: a fala aberta não continua

    def feed(self, pcm: bytes, *, emit_speech: bool = True) -> list[VADEvent]:
        if self.cortada:
            self.esquece()
        dados, passo, eventos = self.resto + pcm, 2 * JANELA, []
        inteiro = len(dados) // passo * passo
        self.resto, self.fechada = dados[inteiro:], False  # o som seguinte só vem depois de ela ser entendida
        for i in range(0, inteiro, passo):
            eventos += self._janela(dados[i : i + passo])
        return eventos + ([VADEvent("speech", self.utterance())] if emit_speech and self.fala else [])

    def _janela(self, som: bytes) -> list[VADEvent]:
        onda = np.frombuffer(som, np.int16).astype(np.float32) / 32768
        chance, antes = self.silero.chance(onda), self.com_voz
        # O volume como chegou, antes de baixado para não estourar.
        volume = self.agora = 10 * math.log10(float((onda**2).mean()) / self.ganho**2 + 1e-12)
        eco = tocando()
        vale = volume - (ECO_DB if eco else 0)
        self.com_voz = chance >= (SEGUE if self.fala else VOZ) and (not self.fala or vale >= self.fortes[-1] - FUNDO_DB)
        janela = som, vale if self.com_voz else None
        if not self.fala:
            self.antes.append(janela)
            if sum(v is not None for _, v in list(self.antes)[-INICIO - 1 :]) < INICIO:
                return []
            self.fala, self.quieto, self.espera, self.desde = list(self.antes), 0, ESPERA_S, time.monotonic() - 0.1
            self.fortes = heapq.nlargest(4, (v for _, v in self.antes if v is not None))
            self.antes.clear()
            self.anuncia, self.limpas = False, 0
            return [VADEvent("start")]
        self.fala.append(janela)
        self.quieto = 0 if self.com_voz and antes else self.quieto + 1  # uma janela só, no silêncio, é estalo
        if not self.quieto:
            self.espera = ESPERA_S  # voltou a falar: o que foi decidido na pausa não vale mais
        if self.com_voz:
            self.fortes = heapq.nlargest(4, [*self.fortes, volume])
            self.limpas += not eco
        chegou, self.anuncia = [VADEvent("start")] if self.anuncia else [], False
        return chegou + (self.flush() if self.quieto * JANELA >= self.espera * RATE or len(self.fala) >= LIMITE else [])

    def primeira(self) -> int:
        """A janela em que a fala começa mesmo, sem a leitura ou a conversa ao fundo que veio antes."""
        return max(0, next((i for i, (_, v) in enumerate(self.fala) if v is not None and v >= self.fortes[-1] - FUNDO_DB), 0) - ANTES)

    def mudas(self) -> int:
        """Há quantas janelas não se ouve nem um estalo."""
        return next((i for i, (_, v) in enumerate(reversed(self.fala)) if v is not None), 0)

    def utterance(self) -> bytes:
        """A fala aberta até aqui, sem o que veio antes ou depois dela."""
        com_voz = [i for i, (_, v) in enumerate(self.fala) if v is not None and v >= self.fortes[-1] - FUNDO_DB]
        return b"".join(som for som, _ in self.fala[self.primeira() : com_voz[-1] + 1 + DEPOIS]) if com_voz else b""

    def flush(self) -> list[VADEvent]:
        if not self.fala:
            return []
        som, volume = self.utterance(), self.fortes[-1]
        self.desde += self.primeira() * JANELA / RATE
        self.fala, self.com_voz, self.fechada = [], False, True
        tempos.calou(self.quieto * JANELA / RATE)
        print(f"fala de {len(som) / 2 / RATE:.1f} s, fechada com {self.quieto * JANELA / RATE:.1f} s de silêncio, volume {volume:.0f} dB, "
              f"baixado {-20 * math.log10(self.ganho):.0f} dB")  # fmt: skip
        return [VADEvent("end", som)]

    def esquece(self) -> None:
        """A fala que a pausa cortou não continua quando a pessoa voltar."""
        self.fala, self.resto, self.com_voz, self.cortada = [], b"", False, False
        self.antes.clear()
        self.silero.zera()


@dataclass
class Adianta(EarlyTranscriber):
    """Transcreve já na pausa, sem esperar a fala fechar, e pelo que foi dito
    decide quanto esperar: "mostrar resposta" fecha na hora; quem para no meio de
    uma resposta tem tempo de lembrar do resto."""

    pause_ms: int = 200  # sem o Silero, vale a conta do Freefall
    _decidida: asyncio.Task | None = None  # a última transcrição que `_decide` julgou
    _cedo: bool = False  # a transcrição de agora começou antes de a pausa se completar?

    def feed(self, chunk: bytes, audio) -> None:
        if ouvinte is None:
            super().feed(chunk, audio)
            return
        # Quem diz se há voz é o Silero, e ele já disse. Antes de a pausa se completar, até um estalo pode ser o fim da palavra.
        if self._valid and (not ouvinte.quieto or ouvinte.com_voz and ouvinte.quieto <= PAUSA):
            self._valid = False
            self.stats.discarded += 1
        tamanho = len(ouvinte.fala) - ouvinte.primeira()
        # Refazer uma transcrição longa a cada respiro atrasaria a última.
        parou = ouvinte.quieto >= (PAUSA_LONGA if tamanho > LONGA else PAUSA) or tamanho <= CURTA and ouvinte.mudas() >= CEDO
        if parou and not self._valid and (self._task is None or self._task.done()):
            self._cedo = ouvinte.quieto < PAUSA
            self._start(audio() if callable(audio) else bytes(audio))
        if self._valid and self._decidida is not self._task and ouvinte.quieto >= PAUSA:
            self._decidida, self._decisao = self._task, asyncio.get_running_loop().create_task(self._decide(self._task))

    async def _decide(self, transcricao: asyncio.Task) -> None:
        await asyncio.wait({transcricao})
        falhou = transcricao.cancelled() or transcricao.exception()
        segundos = ESPERA_S if falhou else await asyncio.to_thread(paciencia, voice.clean_transcript(transcricao.result()))
        if self._task is not transcricao or not self._valid:
            return  # voltou a falar enquanto isso
        if self._cedo and segundos:
            self._valid = False  # não é um comando inteiro: transcreve de novo, agora com todo o silêncio do fim
            self.stats.discarded += 1
        elif not falhou:
            ouvinte.espera = segundos


# ------------------------------------------------------------ o aparelho
class _Aparelho(comtypes.IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [COMMETHOD([], HRESULT, "Activate"), COMMETHOD([], HRESULT, "OpenPropertyStore"),
                 COMMETHOD([], HRESULT, "GetId", (["out"], ctypes.POINTER(ctypes.c_void_p), "id"))]  # fmt: skip


class _Aparelhos(comtypes.IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints"),
                 COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], wintypes.DWORD, "sentido"), (["in"], wintypes.DWORD, "papel"),
                           (["out"], ctypes.POINTER(ctypes.POINTER(_Aparelho)), "aparelho"))]  # fmt: skip


def padrao() -> str:
    """O microfone padrão do Windows agora. Muda quando um é ligado ou desligado."""
    ctypes.windll.ole32.CoInitializeEx(None, 0)
    try:
        aparelhos = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), _Aparelhos)
        id = aparelhos.GetDefaultAudioEndpoint(1, 1).GetId()
    except comtypes.COMError:
        return ""  # nenhum microfone
    try:
        return ctypes.wstring_at(id)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(ctypes.c_void_p(id))


class Microfone:
    """Fica aberto enquanto o pop-up ouve, de um pedido para o outro: fechar e
    abrir a cada um deixaria um instante surdo."""

    def __init__(self):
        self.fluxo, self.id, self.nome, self.ganho = None, "", "", 1.0
        self.fila: collections.deque = collections.deque(maxlen=GUARDA)
        self.chegou = 0.0
        self.avisa = lambda: None

    def confere(self) -> None:
        """Abre o microfone padrão. Se ele mudou ou parou de mandar som, reabre."""
        if calado.is_set():
            return
        id = padrao()
        if self.fluxo is not None and id == self.id and time.monotonic() - self.chegou < CONFERE_S:
            return
        import sounddevice as sd

        trocou = bool(self.id) and id != self.id
        self.solta()
        if self.id:  # a lista de microfones dele é lida uma vez só; esta é a forma de reler
            sd._terminate()
            sd._initialize()
        if id != self.id:
            self.ganho = 1.0
        api = next(a for a in sd.query_hostapis() if "WASAPI" in a["name"])
        # Em número real, e não inteiro: só assim o que passa do teto chega sem ser cortado.
        fluxo = sd.InputStream(
            device=api["default_input_device"], samplerate=RATE, channels=1, dtype="float32", blocksize=JANELA, latency="low",
            extra_settings=sd.WasapiSettings(auto_convert=True), callback=self._recebe,
        )  # fmt: skip
        self.nome, self.id, self.chegou = sd.query_devices(api["default_input_device"])["name"], id, time.monotonic()
        fluxo.start()
        self.fluxo = fluxo
        print(f"microfone: {self.nome}")
        if trocou:
            ao_trocar(self.nome)

    def _recebe(self, dados, n, tempo, estado) -> None:
        if calado.is_set():
            return
        onda = dados[:, 0]
        pico = float(np.abs(onda).max())
        self.ganho = min(1.0, self.ganho * VOLTA, TETO / max(pico, 1e-9))
        self.fila.append(((onda * self.ganho * 32767).astype(np.int16).tobytes(), self.ganho))
        self.chegou = time.monotonic()
        self.avisa()

    def solta(self) -> None:
        fluxo, self.fluxo = self.fluxo, None
        if fluxo is not None:
            with contextlib.suppress(Exception):  # o aparelho pode ter sido desligado
                fluxo.close()


mic = Microfone()
ouvinte: Ouvinte | None = None  # None: sem o Silero, vale o detector do Freefall


def cala() -> None:
    """A pessoa pausou: deixa de ouvir agora, sem esperar a tarefa parar. Não demora,
    porque quem chama pode ser o vigia da tecla."""
    calado.set()
    mic.fila.clear()
    if ouvinte is not None:
        ouvinte.cortada = True  # quem a esquece é `feed`, que pode estar no meio dela
    threading.Thread(target=mic.solta, daemon=True).start()


def ouve() -> None:
    """Volta a ouvir já: o som espera na fila até o pedido novo começar."""
    calado.clear()
    mic.confere()


def fecha() -> None:
    """Na pausa, o microfone é desligado de verdade e o que ele ouviu é esquecido."""
    mic.solta()
    mic.fila.clear()
    if ouvinte is not None:
        ouvinte.esquece()


def prepara() -> None:
    global ouvinte
    try:
        ouvinte = Ouvinte(Silero())
    except Exception as erro:
        print(f"microfone: sem o Silero ({erro!r}); uso o detector do Freefall")


async def blocos(rate: int = RATE, chunk_ms: int = 32):
    """O som, janela por janela. No lugar do mic_chunks do Freefall."""
    laco, novo, conferido = asyncio.get_running_loop(), asyncio.Event(), 0.0

    def avisa() -> None:
        with contextlib.suppress(RuntimeError):  # o pedido acabou
            laco.call_soon_threadsafe(novo.set)

    mic.avisa = avisa
    while True:
        if time.monotonic() - conferido >= CONFERE_S:
            await asyncio.to_thread(mic.confere)
            conferido = time.monotonic()
        novo.clear()
        while mic.fila:
            som, ganho = mic.fila.popleft()
            if ouvinte is not None:
                ouvinte.ganho = ganho
            yield som, RATE
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(novo.wait(), CONFERE_S)


def desde() -> float | None:
    """Quando a pessoa começou a última fala. None sem o Silero."""
    return ouvinte and ouvinte.desde + (ouvinte.primeira() * JANELA / RATE if ouvinte.fala else 0)


def volume() -> float:
    """O volume da última fala, em dB: perto do microfone, de -25 para cima."""
    return ouvinte.fortes[-1] if ouvinte and ouvinte.fortes else 0.0


def nivel() -> float:
    """De 0 a 1, a força da voz neste instante, para o pop-up mostrar que está ouvindo."""
    if calado.is_set() or not (ouvinte and ouvinte.com_voz):
        return 0.0
    return min(1.0, max(0.2, (ouvinte.agora + 50) / 35))


def limpa() -> float:
    """Quantos segundos de voz da última fala vieram sem o computador falando."""
    return ouvinte.limpas * JANELA / RATE if ouvinte else 0.0


def falando() -> bool:
    """A pessoa está no meio de uma fala, ou o que ela disse ainda está sendo entendido?"""
    return bool(ouvinte and (ouvinte.fala or ouvinte.fechada))


def _escuta(rate: int = RATE):
    if ouvinte is None:
        return EnergyVAD(rate=rate)
    ouvinte.anuncia = bool(ouvinte.fala)  # a pessoa já falava quando este pedido começou a ouvir
    return ouvinte


def instala() -> None:
    freefall.audio.mic_chunks = blocos
    voice.EnergyVAD = _escuta
    voice.EarlyTranscriber = Adianta
