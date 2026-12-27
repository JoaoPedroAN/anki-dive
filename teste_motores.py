"""O Freefall de verdade com tela, mouse, teclado e modelo falsos: python teste_motores.py"""
import asyncio
import contextlib
import io
import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ |= {"FREEFALL_DATA_DIR": pasta.name, "FREEFALL_RUNS_DIR": pasta.name}

import freefall.act.backend as ab  # noqa: E402
import freefall.act.interrupt as ai  # noqa: E402
import freefall.brain.loop as loop  # noqa: E402
import freefall.capture.backends as cb  # noqa: E402
import freefall.cli as cli  # noqa: E402
from freefall import safety  # noqa: E402
from freefall.act.quartz import DryRunBackend  # noqa: E402
from PIL import Image  # noqa: E402

import agentes  # noqa: E402
import motores  # noqa: E402
import rapido  # noqa: E402
from olho import Alvo  # noqa: E402

BUSCA = Alvo("Caixa de pesquisa", "campo", False, "searchhost.exe")
ENVIAR = Alvo("Enviar", "botão", False, "chrome.exe")
ARQUIVO = Alvo("prova.docx", "item de lista", False, "explorer.exe")
SENHA = Alvo("Senha", "campo", True, "chrome.exe")
ABRE = ["press win", 'type "calculadora"', "press return"]


class Tela:
    name = "falsa"

    def grab(self, *a):
        return Image.new("RGB", (640, 360), (20, 70, 130))


class Roteiro(agentes.Agente):
    """Agente que segue um roteiro: cada lista de linhas é uma chamada."""

    programa = pasta = "roteiro"
    lotes, respostas, mexeu = [], [], False

    async def abre(self):
        pass

    async def pede(self, texto, jpeg):
        maos = self.ponte.maos
        for lote in type(self).lotes:
            if type(self).mexeu:
                maos.cerebro.interrupt("user mouse")
            type(self).respostas.append(await maos.executar(lote))
        return agentes.Fim(True, "Pronto, terminei.")


class Fluxo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rapido.instala()
        agentes.TIPOS["roteiro"] = Roteiro
        agentes.TIPOS["claude-code"] = Roteiro
        monitor = lambda *a, **k: NS(start=lambda: NS(error=None, idle_for=lambda: 9, stop=lambda: None))  # noqa: E731
        for alvo, nome, valor in (
            (cb, "make_backend", lambda *a, **k: Tela()), (ab, "make_input_backend", lambda live: DryRunBackend()),
            (ai, "UserInputMonitor", monitor), (loop, "acting", contextlib.nullcontext), (rapido.winsound, "Beep", lambda *a: None),
            (rapido, "ESPERA_AUTORIZACAO_S", 0.3), (motores.confianca, "acha", lambda p: "x.exe"),
            (motores.Cerebro, "_assenta", lambda self: asyncio.sleep(0)),
        ):  # fmt: skip
            p = mock.patch.object(alvo, nome, valor)
            p.start()
            cls.addClassCleanup(p.stop)

    def roda(self, pedido, *lotes, sob=None, foco=None, chatgpt=False, mexeu=False):
        """Devolve (linhas que rodaram, perguntas feitas, falas, saída)."""
        feitas, falas, saida = [], [], io.StringIO()
        Roteiro.lotes, Roteiro.respostas, Roteiro.mexeu = lotes, [], mexeu
        original = motores.Cerebro._dispatch

        async def dispatch(cerebro, cmd, *a, **k):
            rapido.cerebro = cerebro
            await original(cerebro, cmd, *a, **k)
            x = cerebro.timings[-1].extra
            if x.get("verdict") == "allow" and not x.get("skipped"):
                feitas.append(cmd.raw)

        async def escreve(provedor, mensagens, **k):
            self.mensagens = mensagens
            for lote in lotes:
                for linha in lote:
                    yield linha + "\n"

        while not rapido.avisos.empty():
            rapido.avisos.get()
        motor = "chatgpt:x" if chatgpt else "claude-code:x"
        with mock.patch.object(motores, "olho", NS(sob=lambda x, y: sob, foco=lambda: foco)), \
             mock.patch.object(motores.Cerebro, "_dispatch", dispatch), mock.patch.object(motores, "ao_falar", falas.append), \
             mock.patch.object(motores.chatgpt.ChatGPTProvider, "stream", escreve), contextlib.redirect_stdout(saida):  # fmt: skip
            cli.main(["run", "--text", pedido, "--provider", motor, "--decider", "local", "--quiet", "--live", "--yes-live"])
        perguntas = []
        while not rapido.avisos.empty():
            tipo, texto = rapido.avisos.get()
            perguntas += [texto] if tipo == "pergunta" else []
        return feitas, perguntas, falas, saida.getvalue()

    def test_abrir_programa_vai_sem_perguntar(self):
        feitas, perguntas, falas, _ = self.roda("Abra a calculadora", ABRE, foco=BUSCA)
        self.assertEqual((feitas, perguntas, falas), (ABRE, [], ["Pronto, terminei."]))
        texto, imagens = Roteiro.respostas[0]
        self.assertIn("press return (ok)", texto)
        self.assertTrue(imagens[0].startswith(b"\xff\xd8"))

    def test_apagar_sem_autorizacao_para_tudo(self):
        feitas, perguntas, _, saida = self.roda("Apague a prova", ["click 60 40", "press del", "press return"], ABRE, sob=ARQUIVO, foco=ARQUIVO)
        self.assertEqual((feitas, perguntas), (["click 60 40"], ['apertar Delete em "prova.docx"']))
        self.assertIn("result: stopped", saida)

    def test_enviar_e_senha_perguntam_mesmo_em_pedido_comum(self):
        self.assertEqual(self.roda("Leia essa página", ["click 60 40"], sob=ENVIAR)[:2], ([], ['clicar em "Enviar"']))
        feitas, perguntas, *_ = self.roda("Leia essa página", ['type "abc"'], foco=SENHA)
        self.assertEqual((feitas, len(perguntas)), ([], 1))

    def test_chatgpt_passa_pelas_mesmas_travas(self):
        feitas, perguntas, *_ = self.roda("Leia essa página", ["click 60 40"], sob=ENVIAR, chatgpt=True)
        self.assertEqual((feitas, perguntas), ([], ['clicar em "Enviar"']))
        self.assertIn(motores.CONVERSA, [m.content for m in self.mensagens])
        feitas, perguntas, *_ = self.roda("Abra a calculadora", [*ABRE, 'say "Abri"', 'done "Abri"'], foco=BUSCA, chatgpt=True)
        self.assertEqual((feitas[:3], perguntas), (ABRE, []))

    def test_pessoa_mexeu_no_mouse_nada_roda_as_cegas(self):
        feitas, *_ = self.roda("Abra a calculadora", ABRE, foco=BUSCA, mexeu=True)
        self.assertEqual(feitas, [])
        self.assertIn("The user interrupted", Roteiro.respostas[0][0])

    def test_comando_invalido_volta_como_aviso(self):
        feitas, *_ = self.roda("Abra a calculadora", ["win", "press win"], ["click 9999 1", "press win"], foco=BUSCA)
        self.assertNotIn("click 9999 1", feitas)
        self.assertIn("rejected", Roteiro.respostas[1][0])

    def test_texto_com_quebra_de_linha_e_um_comando_so(self):
        self.assertEqual(motores.linhas('type "a\nb"'), ['type "a\\nb"'])
        self.assertEqual(motores.linhas("press win\nwait 5"), ["press win", "wait 5"])

    def test_corte_entrega_tudo_o_que_chegou_junto(self):
        async def partes():
            for p in "abc":
                yield p
            await asyncio.sleep(5)
            yield "tarde"

        async def junta():
            return [p async for p in motores.ate_a_pausa(partes(), 0.05)]

        self.assertEqual(asyncio.run(junta()), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
