"""O microfone, sem abrir nenhum de verdade: python teste_microfone.py

O som imita o que foi medido em 28/12/2026 no Lark A1, com o volume dele em 100%
no Windows (+30 dB): ruído de sala entre -51 e -36 dB, batidas até -21 dB e voz
até 11 vezes acima do teto."""
import asyncio
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np

import microfone
from freefall.audio import voice
from freefall.audio.sources import read_wav, resample
from freefall.audio.vad import EnergyVAD

RATE, JANELA = microfone.RATE, microfone.JANELA
AUDIOS = Path(__file__).parent / "teste_audio"
microfone.print = lambda *a: None  # as linhas do ultimo.log


def db(onda) -> float:
    return 20 * np.log10(np.sqrt((onda**2).mean()) + 1e-9)


def fala(nome: str, volume: float) -> np.ndarray:
    """Uma gravação de teste, só o trecho falado, com esse volume (dB)."""
    pcm, rate = read_wav(AUDIOS / nome)
    x = np.frombuffer(resample(pcm, rate, RATE), np.int16).astype(np.float32) / 32768
    onde = np.nonzero(np.abs(x) > np.abs(x).max() * 0.05)[0]
    x = x[onde[0] : onde[-1]]
    return x * 10 ** ((volume - db(x)) / 20)


def sala(segundos: float, meio: float = -43, batida: float = -21) -> np.ndarray:
    """Ruído que sobe e desce, com uma batida a cada 1,5 s."""
    sorte, n = np.random.default_rng(3), int(segundos * RATE)
    nivel = sorte.normal(meio, 6, n // 800 + 2)
    nivel[15::30] = batida
    return (sorte.standard_normal(n) * 10 ** (np.interp(np.arange(n), np.arange(len(nivel)) * 800, nivel) / 20)).astype(np.float32)


def cena(segundos: float, *falas, **k) -> np.ndarray:
    """A sala com falas: (segundo em que começa, som)."""
    som = sala(segundos, **k)
    for inicio, x in falas:
        i = int(inicio * RATE)
        som[i : i + len(x)] += x
    return som


def recebe(aparelho, som) -> None:
    for i in range(0, len(som) - JANELA + 1, JANELA):
        aparelho._recebe(som[i : i + JANELA, None], JANELA, None, None)


MOSTRAR, BOM = fala("mostrar - mostrar resposta (fa).wav", 0), fala("bom - clica em bom (f3).wav", 0)
CONVERSA = np.tile(fala("nada - eletrocardiograma (fa).wav", 0), 12)


class Falas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        microfone.prepara()

    def setUp(self):
        self.assertIsNotNone(microfone.ouvinte, "sem o Silero")
        microfone.ouvinte.esquece()

    def ouve(self, som):
        """(quando fechou, duração) de cada gravação."""
        aparelho, saida = microfone.Microfone(), []
        aparelho.fila = []
        recebe(aparelho, som)
        for i, (pcm, microfone.ouvinte.ganho) in enumerate(aparelho.fila):
            saida += [((i + 1) * JANELA / RATE, len(e.pcm) / 2 / RATE) for e in microfone.ouvinte.feed(pcm, emit_speech=False) if e.kind == "end"]
        return saida

    def fecha_logo(self, som, *fins):
        """Uma gravação por fala, fechada em até 0,6 s e sem sobras."""
        saida = self.ouve(som)
        self.assertEqual(len(saida), len(fins), saida)
        for (quando, dura), fim in zip(saida, fins):
            self.assertTrue(0.3 < quando - fim < 0.62 and dura < 2.2, (quando - fim, dura))

    def test_o_detector_antigo_prendia_o_comando(self):
        """O defeito: com este mesmo som, o do Freefall não fecha a gravação."""
        som, antigo = (np.clip(cena(12, (2, MOSTRAR)), -1, 1) * 32767).astype(np.int16), EnergyVAD()
        eventos = [e.kind for i in range(0, len(som), 480) for e in antigo.feed(som[i : i + 480].tobytes(), emit_speech=False)]
        self.assertNotEqual(eventos, ["start", "end"])

    def test_ruido_amplificado_nao_e_fala(self):
        self.assertEqual(self.ouve(sala(20)), [])

    def test_comando_no_ruido_fecha_em_meio_segundo(self):
        a, b = 2 + len(MOSTRAR) / RATE, 6 + len(BOM) / RATE
        self.fecha_logo(cena(9, (2, MOSTRAR), (6, BOM)), a, b)

    def test_microfone_do_notebook_tambem(self):
        """Mais baixo e com menos ruído: já funcionava e continua."""
        self.fecha_logo(cena(5, (2, MOSTRAR * 10 ** (-40 / 20)), meio=-75, batida=-60), 2 + len(MOSTRAR) / RATE)

    def test_conversa_ao_fundo_nao_estica_nem_entra_no_comando(self):
        baixa = CONVERSA * 10 ** (-28 / 20)  # outra pessoa, longe do microfone
        som = cena(9, (0, baixa[: int(8.5 * RATE)]), (4, MOSTRAR))
        fim = 4 + len(MOSTRAR) / RATE
        (quando, dura), = [x for x in self.ouve(som) if fim < x[0] < fim + 1]
        self.assertTrue(quando - fim < 0.62 and dura < 2.2, (quando - fim, dura))

    def test_fala_sem_fim_e_cortada_aos_20_s(self):
        quando, dura = self.ouve(np.concatenate([CONVERSA, CONVERSA]))[0]
        self.assertTrue(19 < quando < 21 and 19 < dura <= 20, (quando, dura))

    def test_fala_no_meio_da_troca_de_pedido_nao_se_perde(self):
        """Cada pedido recomeça a escuta. O que estava sendo dito continua."""
        partes = np.array_split(cena(5, (2, MOSTRAR)), [int(2.4 * RATE)])
        aparelho, terminou = microfone.Microfone(), []
        aparelho.confere = lambda: None

        async def um_pedido(som):
            detector = voice.EnergyVAD(rate=RATE)
            recebe(aparelho, som)
            fonte = microfone.blocos()
            async for pcm, _ in fonte:
                terminou.extend(e for e in detector.feed(pcm, emit_speech=False) if e.kind == "end")
                if not aparelho.fila:
                    break
            await fonte.aclose()

        with mock.patch.object(microfone, "mic", aparelho), mock.patch.object(voice, "EnergyVAD", lambda rate: microfone.ouvinte):
            for som in partes:
                asyncio.run(um_pedido(som))
        self.assertEqual(len(terminou), 1)
        self.assertGreater(len(terminou[0].pcm) / 2 / RATE, len(MOSTRAR) / RATE)

    def test_pausa_esquece_a_fala_pela_metade(self):
        self.ouve(cena(2.5, (2, MOSTRAR[: RATE // 2])))
        self.assertTrue(microfone.ouvinte.fala)
        with mock.patch.object(microfone, "mic", microfone.Microfone()):
            microfone.fecha()
        self.assertEqual(self.ouve(sala(2)), [])

    def test_adianta_a_transcricao_e_um_estalo_nao_a_descarta(self):
        async def roda():
            pedidas = []

            async def transcribe(pcm, rate):
                pedidas.append(len(pcm))
                return "Mostrar resposta."

            cedo = microfone.Adianta(NS(transcribe=transcribe), RATE)
            for quieto in [0] * 10 + [*range(1, 12)]:
                microfone.ouvinte.quieto = quieto
                cedo.feed(b"\0" * 2 * JANELA, b"tudo")
                await asyncio.sleep(0)
            return pedidas, await cedo.take()

        self.assertEqual(asyncio.run(roda()), ([4], "Mostrar resposta."))
        # Uma janela só com voz, no meio do silêncio, não conta como voltar a falar.
        self.ouve(cena(2 + len(MOSTRAR) / RATE + 0.2, (2, MOSTRAR), meio=-90, batida=-90))
        antes = microfone.ouvinte.quieto
        with mock.patch.object(microfone.ouvinte.silero, "chance", side_effect=[0.9, 0.0]):
            microfone.ouvinte.feed((np.ones(2 * JANELA) * 9000).astype(np.int16).tobytes(), emit_speech=False)
        self.assertEqual(microfone.ouvinte.quieto, antes + 2)

    def test_sem_o_silero_vale_o_detector_do_freefall(self):
        with mock.patch.multiple(microfone, ouvinte=None, Silero=mock.Mock(side_effect=OSError("faltou"))), \
             mock.patch.multiple(voice, EnergyVAD=None, EarlyTranscriber=None), mock.patch.object(microfone.freefall.audio, "mic_chunks"):  # fmt: skip
            microfone.prepara()
            microfone.instala()
            self.assertIsInstance(voice.EnergyVAD(rate=RATE), EnergyVAD)
            self.assertEqual(voice.EarlyTranscriber(None, RATE)._level(b"\0\0" * 480), "quiet")


class Som(unittest.TestCase):
    def test_o_que_passa_do_teto_e_baixado_e_nao_cortado(self):
        aparelho, onda = microfone.Microfone(), 11 * np.sin(np.arange(RATE) / 9).astype(np.float32)
        recebe(aparelho, onda)
        saiu = np.concatenate([np.frombuffer(pcm, np.int16) for pcm, _ in aparelho.fila]).astype(np.float32)
        self.assertLessEqual(np.abs(saiu).max(), 0.9 * 32767)
        self.assertGreater(np.corrcoef(saiu, onda[: len(saiu)])[0, 1], 0.9999, "a forma da onda mudou")

    def test_som_normal_passa_igual_e_o_volume_volta_aos_poucos(self):
        aparelho = microfone.Microfone()
        recebe(aparelho, sala(1))
        self.assertEqual(aparelho.ganho, 1.0)
        recebe(aparelho, np.full(JANELA, 30, np.float32))  # um tapa no microfone
        baixo = aparelho.ganho
        recebe(aparelho, sala(2))
        self.assertTrue(baixo < aparelho.ganho < 1.05 * baixo)
        recebe(aparelho, np.zeros(RATE * 60 * 6, np.float32))
        self.assertEqual(aparelho.ganho, 1.0)
        self.assertEqual(len(aparelho.fila), microfone.GUARDA, "sem ninguém ouvindo, guarda só os últimos segundos")


class Aparelho(unittest.TestCase):
    def setUp(self):
        self.abertos, self.relidas, self.avisos, self.id, self.recusa = [], [], [], "notebook", 0
        teste = self

        class Fluxo:
            def __init__(self, **k):
                if teste.recusa:
                    teste.recusa -= 1
                    raise OSError("aparelho saiu")
                self.k, self.aberto = k, False
                teste.abertos.append(self)

            def start(self):
                self.aberto = True

            def close(self):
                self.aberto = False

        falso = NS(InputStream=Fluxo, WasapiSettings=lambda **k: k, _terminate=lambda: None, _initialize=lambda: self.relidas.append(1),
                   query_hostapis=lambda: [{"name": "MME"}, {"name": "Windows WASAPI", "default_input_device": 7}],
                   query_devices=lambda n: {"name": f"Microfone ({self.id})"})  # fmt: skip
        for p in (mock.patch.dict(sys.modules, sounddevice=falso), mock.patch.object(microfone, "padrao", lambda: self.id),
                  mock.patch.object(microfone, "ao_trocar", self.avisos.append)):  # fmt: skip
            p.start()
            self.addCleanup(p.stop)
        self.mic = microfone.Microfone()

    def test_abre_uma_vez_e_segue_o_que_a_pessoa_ligou(self):
        self.mic.confere()
        self.mic.confere()
        self.assertEqual((len(self.abertos), self.relidas, self.avisos), (1, [], []))
        self.assertEqual((self.abertos[0].k["dtype"], self.abertos[0].k["device"]), ("float32", 7), "em inteiro, o som amplificado vem cortado")
        self.id, self.mic.ganho = "Lark A1", 0.1
        self.mic.confere()
        self.assertEqual([f.aberto for f in self.abertos], [False, True])
        self.assertEqual((self.avisos, self.mic.ganho, self.relidas), (["Microfone (Lark A1)"], 1.0, [1]))

    def test_microfone_que_emudeceu_e_reaberto_sem_aviso(self):
        self.mic.confere()
        self.mic.chegou, self.mic.ganho = time.monotonic() - 5, 0.1
        self.mic.confere()
        self.assertEqual(([f.aberto for f in self.abertos], self.avisos, self.mic.ganho), ([False, True], [], 0.1))

    def test_recusa_nao_deixa_a_escuta_presa(self):
        """Tirar o receptor no meio pode dar erro uma vez. A próxima conferida tenta de novo."""
        self.mic.confere()
        self.id, self.recusa = "outro", 1
        with self.assertRaises(OSError):
            self.mic.confere()
        self.mic.confere()
        self.assertTrue(self.abertos[-1].aberto)
        self.assertEqual(self.avisos, ["Microfone (outro)"])

    def test_pausa_desliga_o_microfone(self):
        self.mic.confere()
        recebe(self.mic, sala(1))
        with mock.patch.multiple(microfone, mic=self.mic, ouvinte=None):
            microfone.fecha()
            microfone.fecha()
        self.assertEqual((self.abertos[0].aberto, self.mic.fluxo, len(self.mic.fila)), (False, None, 0))


if __name__ == "__main__":
    unittest.main()
