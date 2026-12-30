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


def espera(condicao, ate: float = 2.0) -> None:
    fim = time.monotonic() + ate
    while not condicao() and time.monotonic() < fim:
        time.sleep(0.01)


MOSTRAR, BOM = fala("mostrar - mostrar resposta (fa).wav", 0), fala("bom - clica em bom (f3).wav", 0)
CONVERSA = np.tile(fala("nada - eletrocardiograma (fa).wav", 0), 12)


class Falas(unittest.TestCase):
    """Onde a fala começa e acaba, com meio segundo de espera: o ruído não pode esticar nada."""

    @classmethod
    def setUpClass(cls):
        microfone.prepara()

    def setUp(self):
        self.assertIsNotNone(microfone.ouvinte, "sem o Silero")
        microfone.ouvinte.esquece()
        p = mock.patch.object(microfone, "ESPERA_S", 0.5)
        p.start()
        self.addCleanup(p.stop)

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

    def test_o_popup_ve_a_voz_e_nao_o_ruido(self):
        """O desenho só se mexe quando a pessoa fala, e cresce com a voz."""
        self.ouve(sala(3))
        self.assertEqual(microfone.nivel(), 0.0)
        niveis = []
        for volume in (-38, -22):
            microfone.ouvinte.esquece()
            self.ouve(cena(1, (0.3, fala("nada - eletrocardiograma (fa).wav", volume)[: int(0.5 * RATE)]), meio=-60, batida=-60)[: int(0.75 * RATE)])
            niveis.append(microfone.nivel())
        self.assertTrue(0.2 <= niveis[0] < niveis[1] <= 1, niveis)
        with mock.patch.object(microfone.calado, "is_set", lambda: True):
            self.assertEqual(microfone.nivel(), 0.0, "pausado")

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

    def test_fala_sem_fim_e_cortada_aos_40_s(self):
        quando, dura = self.ouve(np.concatenate([CONVERSA] * 4))[0]
        self.assertTrue(39 < quando < 41 and 39 < dura <= 40, (quando, dura))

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

    def test_voz_antes_de_a_pausa_se_completar_refaz_a_transcricao(self):
        """Nos primeiros 0,2 s de silêncio, até uma janela só com voz pode ser o fim da palavra. Depois deles, é estalo."""
        async def roda(estalo, faladas=20):
            pedidas, o = [], microfone.ouvinte

            async def transcribe(pcm, rate):
                pedidas.append(o.quieto)
                return "Bom."

            o.fala, o.fortes, cedo = [(b"", 0.0)] * faladas, [0.0], microfone.Adianta(NS(transcribe=transcribe), RATE)
            for o.quieto in range(1, 20):
                o.com_voz = o.quieto == estalo
                o.fala.append((b"", 0.0 if o.com_voz else None))
                cedo.feed(b"", b"tudo")
                for _ in range(5):
                    await asyncio.sleep(0)
            return pedidas

        with mock.patch.object(microfone, "paciencia", lambda texto: 0.0):
            self.assertEqual(asyncio.run(roda(5)), [microfone.CEDO, microfone.PAUSA])
            self.assertEqual(asyncio.run(roda(10)), [microfone.CEDO])
            self.assertEqual(asyncio.run(roda(10, microfone.CURTA)), [microfone.PAUSA], "fala maior que um comando não começa antes")

    def test_sei_quando_a_pessoa_ainda_esta_falando(self):
        """A nota de um cartão espera quem ainda fala, e também a fala que acabou de
        fechar e ainda não foi entendida."""
        self.ouve(cena(2.5, (2, MOSTRAR[: RATE // 2])))
        self.assertTrue(microfone.falando())
        microfone.ouvinte.flush()
        self.assertTrue(microfone.falando())
        self.ouve(sala(0.5))
        self.assertFalse(microfone.falando())

    def test_a_leitura_em_voz_alta_sai_da_frente_da_resposta(self):
        """O microfone ouve o computador lendo a pergunta, e a pessoa responde logo depois.
        Sem separar os dois, a resposta saía misturada com a pergunta e era descartada."""
        a, b = len(MOSTRAR) / RATE, len(BOM) / RATE
        som = cena(1 + a + b + 1.5, (1, MOSTRAR * 10 ** (-18 / 20)), (1 + a - 0.1, BOM), meio=-55)
        janela = [0]
        with mock.patch.object(microfone, "tocando", lambda: 1 <= janela[0] * JANELA / RATE < 1 + a):
            def conta(som_da_janela, original=microfone.Ouvinte._janela):
                janela[0] += 1
                return original(microfone.ouvinte, som_da_janela)

            with mock.patch.object(microfone.ouvinte, "_janela", conta):
                ligou = microfone.time.monotonic()
                (_, dura), = self.ouve(som)
        self.assertLess(dura, b + 0.6, "só a resposta")
        self.assertGreater(microfone.desde() - ligou, a - 0.6, "e ela começou quando a pessoa falou, não quando a leitura começou")
        self.assertGreater(microfone.limpa(), 0.4)
        self.ouve(cena(1 + a + 1.5, (1, MOSTRAR * 10 ** (-18 / 20)), meio=-55))
        with mock.patch.object(microfone, "tocando", lambda: True):
            self.ouve(cena(1 + a + 1.5, (1, MOSTRAR * 10 ** (-18 / 20)), meio=-55))
        self.assertEqual(microfone.limpa(), 0, "só a leitura: nada disso foi a pessoa")

    def test_sem_o_silero_vale_o_detector_do_freefall(self):
        with mock.patch.multiple(microfone, ouvinte=None, Silero=mock.Mock(side_effect=OSError("faltou"))), \
             mock.patch.multiple(voice, EnergyVAD=None, EarlyTranscriber=None), mock.patch.object(microfone.freefall.audio, "mic_chunks"):  # fmt: skip
            microfone.prepara()
            microfone.instala()
            self.assertIsInstance(voice.EnergyVAD(rate=RATE), EnergyVAD)
            self.assertEqual(voice.EarlyTranscriber(None, RATE)._level(b"\0\0" * 480), "quiet")


class Pausas(unittest.TestCase):
    """A escuta inteira do Freefall. O que já foi dito decide quanto silêncio encerra a fala."""

    A, B = len(MOSTRAR) / RATE, len(BOM) / RATE  # duas falas quaisquer, aqui os dois pedaços de uma resposta

    @classmethod
    def setUpClass(cls):
        microfone.prepara()

    def setUp(self):
        microfone.ouvinte.esquece()

    def escuta(self, sons, textos, falhas=0):
        """[(segundo em que fechou, texto)]. `sons`: um trecho por pedido que ouve.
        `textos`: {texto: (duração a partir da qual o reconhecedor o escreve, segundos
        de paciência, segundo em que a transcrição fica pronta)}. `falhas`: quantas
        das primeiras vezes ele dá erro."""
        agora, fins, self.pedidas, self.pediu, self.decidiu = [0.0], [], [], [], []

        def paciencia(texto):
            self.decidiu.append(microfone.ouvinte.quieto)
            return textos[texto][1]

        async def transcribe(pcm, rate):
            dura = len(pcm) / 2 / RATE
            self.pedidas.append(dura)
            self.pediu.append(microfone.ouvinte.quieto)
            if len(self.pedidas) <= falhas:
                raise OSError("falhou")
            texto = [t for t, x in textos.items() if dura >= x[0]][-1]
            for _ in range(5000):  # com a fala fechada o relógio daqui não anda
                if agora[0] >= (*textos[texto], 0)[2]:
                    break
                await asyncio.sleep(0)
            return texto

        async def janelas(som):
            pcm = (np.clip(som, -1, 1) * 32767).astype(np.int16)
            for i in range(0, len(pcm) - JANELA + 1, JANELA):
                agora[0] += JANELA / RATE
                yield pcm[i : i + JANELA].tobytes(), RATE
                for _ in range(8):
                    await asyncio.sleep(0)

        async def aqui_mesmo(f, *a):
            return f(*a)

        with mock.patch.multiple(voice, EnergyVAD=microfone._escuta, EarlyTranscriber=microfone.Adianta), \
             mock.patch.object(microfone, "paciencia", paciencia), mock.patch.object(asyncio, "to_thread", aqui_mesmo), \
             mock.patch.object(microfone.Ouvinte, "flush", self.sem_fim(microfone.Ouvinte.flush, len(sons))):  # fmt: skip
            for som in sons:
                cano = voice.VoicePipeline(NS(transcribe=transcribe), None, partial_every_s=1e9, early=True)
                cano.on_final = lambda texto: fins.append((round(agora[0], 2), texto))
                asyncio.run(cano.run(janelas(som)))
        return fins

    @staticmethod
    def sem_fim(flush, pedidos):
        """O Freefall encerra a fala quando o som acaba; aqui o microfone nunca acaba."""
        return lambda ouvinte: flush(ouvinte) if ouvinte.quieto or len(ouvinte.fala) >= microfone.LIMITE else []

    def resposta(self, pausa, sobra=4.0, meio=-43):
        return cena(1 + self.A + pausa + self.B + sobra, (1, MOSTRAR), (1 + self.A + pausa, BOM), meio=meio), 1 + self.A + pausa + self.B

    def test_pausa_para_lembrar_nao_corta_a_resposta(self):
        """O defeito de 28/12/2026: a fala fechava com 0,5 s de silêncio, e 1 em cada 5 respostas chegava pela metade."""
        inteira = {"Ceftriaxona e": (0, 3.0), "Ceftriaxona e azitromicina.": (self.A + 0.9, 1.6)}
        for pausa in (0.7, 0.9, 1.5):
            som, fim = self.resposta(pausa)
            (quando, texto), = self.escuta([som], inteira)
            self.assertEqual(texto, "Ceftriaxona e azitromicina.")
            self.assertTrue(1.5 < quando - fim < 1.95, (pausa, quando - fim))
        som, _ = self.resposta(2.3)
        self.assertEqual(len(self.escuta([som], inteira)), 1, 'terminou em "e": espera mais')

    def test_comando_inteiro_nao_espera(self):
        for pausa, esperado in ((3.0, 2), (0.9, 2)):
            som, fim = self.resposta(pausa)
            fins = self.escuta([som], {"Mostrar resposta.": (0, 0.0)})
            self.assertEqual(len(fins), esperado)
            self.assertTrue(0.15 < fins[0][0] - (1 + self.A) < 0.5 and fins[1][0] - fim < 0.5, fins)

    def test_transcreve_com_01_s_de_silencio_e_so_decide_com_02(self):
        """O modelo trabalha enquanto o silêncio se completa: o comando sai mais cedo sem a escuta ficar mais apressada."""
        som, _ = self.resposta(0.9)
        self.assertEqual(len(self.escuta([som], {"Mostrar resposta.": (0, 0.0)})), 2)
        self.assertLess(max(self.pediu), microfone.PAUSA)
        self.assertGreaterEqual(min(self.decidiu), microfone.PAUSA)

    def test_respiro_de_015_s_nao_decide_e_a_parte_nova_e_ouvida(self):
        som, _ = self.resposta(0.16)
        (_, texto), = self.escuta([som], {"Bom": (0, 0.0), "Bom prognóstico": (self.A + 0.9, 0.0)})
        self.assertEqual(texto, "Bom prognóstico")
        self.assertEqual(len(self.decidiu), 1, "decidiu com menos de 0,2 s de silêncio")
        self.assertGreaterEqual(self.decidiu[0], microfone.PAUSA)

    def test_so_o_comando_inteiro_vale_com_o_fim_ainda_chegando(self):
        """O resto é transcrito de novo com todo o silêncio do fim, como sempre foi: "Clica em enviar" virava "Clica em dia"."""
        som = cena(1 + self.A + 2, (1, MOSTRAR))
        self.escuta([som], {"Qualquer coisa": (0, 0.5)})
        cedo, inteira = self.pedidas
        self.assertLess(cedo, inteira)
        (_, texto), = self.escuta([som], {"Clica em dia.": (0, 0.5), "Clica em enviar.": (inteira, 0.5)})
        self.assertEqual((texto, self.pedidas), ("Clica em enviar.", [cedo, inteira]))

    def test_ruido_no_silencio_nao_prende_a_resposta(self):
        for meio in (-43, -60):
            som, fim = self.resposta(0.8, 6, meio)
            (quando, _), = self.escuta([som], {"Uma": (0, 1.6), "Uma e outra": (self.A + 0.9, 1.6)})
            self.assertLess(quando - fim, 2.3, meio)

    def test_decisao_que_chega_tarde_nao_vale_para_o_que_foi_dito_depois(self):
        """A transcrição do começo só fica pronta quando a pessoa já continuou, ou já acabou."""
        som, fim = self.resposta(0.7)
        for pronta in (fim - self.B + 0.3, fim + 0.1):
            (quando, texto), = self.escuta([som], {"Bom": (0, 0.0, pronta), "Bom prognóstico": (self.A + 0.9, 1.0)})
            self.assertEqual(texto, "Bom prognóstico")
            self.assertTrue(0.9 < quando - fim < 1.4, (pronta, quando - fim))

    def test_quem_volta_a_falar_ganha_tempo_de_novo(self):
        """ "Abre o Word" fecharia em 0,5 s. Se veio mais, vale o que for decidido sobre a frase nova."""
        som, fim = self.resposta(0.4)
        (quando, _), = self.escuta([som], {"Abre o Word": (0, 0.5), "Abre o Word e": (self.A + 0.6, 2.0, fim + 1.0)})
        self.assertTrue(1.9 < quando - fim < 2.4, quando - fim)

    def test_sem_transcricao_a_fala_fecha_em_3_s(self):
        som, fim = self.resposta(0.7)
        (quando, _), = self.escuta([som], {"Qualquer coisa": (0, 1.0)}, falhas=3)  # as duas do começo e a da fala inteira
        self.assertTrue(2.9 < quando - fim < 3.4, quando - fim)

    def test_fala_que_ja_vinha_do_pedido_anterior_tambem_e_adiantada(self):
        """Cada pedido recomeça a escuta. O Freefall não sabia da fala aberta, e o comando esperava os 3 s."""
        som = cena(2 + self.A + 4, (2, MOSTRAR))
        corte = int(2.5 * RATE) // JANELA * JANELA
        (quando, _), = self.escuta([som[:corte], som[corte:]], {"Mostrar resposta.": (0, 0.0)})
        self.assertLess(quando - (2 + self.A), 0.6)

    def test_resposta_comprida_nao_e_transcrita_a_cada_respiro(self):
        """Refazer 10 s de fala a cada pausa de 0,3 s atrasaria a transcrição final."""
        pedacos, t = [], 1.0
        while t < 14:
            pedacos.append((t, MOSTRAR))
            t += self.A + 0.28
        self.escuta([cena(t + 3, *pedacos)], {"Uma": (0, 1.6)})
        longas = [d for d in self.pedidas if d > 8.5]
        self.assertEqual(len(longas), 1, self.pedidas)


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

    def test_pausa_vale_antes_de_o_pedido_acabar(self):
        """A tarefa ainda está parando, e o microfone já não ouve nem é reaberto."""
        self.mic.confere()
        self.addCleanup(microfone.calado.clear)
        ouvinte = microfone.Ouvinte(NS(chance=lambda onda: 0.9, zera=lambda: None))
        with mock.patch.multiple(microfone, mic=self.mic, ouvinte=ouvinte):
            for i in range(5):
                ouvinte.feed(b"\x00\x10" * JANELA)
            recebe(self.mic, sala(1))
            self.assertTrue(ouvinte.fala and self.mic.fila)
            microfone.cala()
            recebe(self.mic, sala(1))
            self.assertEqual(len(self.mic.fila), 0)
            espera(lambda: self.mic.fluxo is None)
            self.assertFalse(self.abertos[0].aberto, "desligado de verdade")
            self.mic.chegou = 0
            self.mic.confere()
            self.assertEqual(len(self.abertos), 1, "não reabre durante a pausa")
            microfone.ouve()
            self.assertTrue(self.abertos[-1].aberto and len(self.abertos) == 2, "volta a ouvir na hora")
            recebe(self.mic, sala(1))
            self.assertTrue(self.mic.fila)
            ouvinte.feed(bytes(2 * microfone.JANELA))
            self.assertEqual(ouvinte.fala, [], "a fala que a pausa cortou não continua")


if __name__ == "__main__":
    unittest.main()
