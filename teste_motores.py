"""O Freefall de verdade com tela, mouse, teclado e modelo falsos: python teste_motores.py"""
import asyncio
import contextlib
import ctypes
import io
import os
import tempfile
import threading
import time
import unittest
import warnings
from types import SimpleNamespace as NS
from unittest import mock

pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ |= {"FREEFALL_DATA_DIR": pasta.name, "FREEFALL_RUNS_DIR": pasta.name}
os.environ["FREEFALL_APP_RESPONSE_TIMEOUT_S"] = "0.1"  # a tela falsa nunca muda: esperar 1,5 s por ela não testa nada

import freefall.act.backend as ab  # noqa: E402
import freefall.act.interrupt as ai  # noqa: E402
import freefall.brain.loop as loop  # noqa: E402
import freefall.capture.backends as cb  # noqa: E402
import freefall.cli as cli  # noqa: E402
from freefall import safety  # noqa: E402
from freefall.act.quartz import DryRunBackend  # noqa: E402
from freefall.audio import local_speech  # noqa: E402
from freefall.capture.ring import FrameRing  # noqa: E402
from PIL import Image  # noqa: E402

import agentes  # noqa: E402
import anki  # noqa: E402
import avalia  # noqa: E402
import microfone  # noqa: E402
import motores  # noqa: E402
import rapido  # noqa: E402
from olho import Alvo, Controle  # noqa: E402


def _proibido(*a, **k):
    raise AssertionError(f"um teste tentou agir no computador: {a}")


# Os testes nunca abrem, digitam, clicam nem mexem em janela de verdade.
motores.janelas.WindowsBackend = motores.janelas.os.startfile = motores.janelas.abre_no_explorador = motores.janelas.atalhos.abre = _proibido
motores.janelas.traz = motores.janelas._u32.PostMessageW = motores.janelas._u32.ShowWindow = motores.janelas._u32.keybd_event = _proibido


def _sem_anki(*a, **k):
    raise OSError("sem Anki nos testes")


# Nem veem o Anki da pessoa, que pode estar aberto numa revisão de verdade.
anki._u32.PostMessageW, anki.chama, anki.janela, anki.na_frente = _proibido, _sem_anki, lambda: 0, lambda: False
# Nem ligam o microfone de verdade.
microfone.Microfone.confere = lambda self: None

BUSCA = Alvo("Caixa de pesquisa", "campo", False, "searchhost.exe")
ENVIAR = Alvo("Enviar", "botão", False, "chrome.exe")
ARQUIVO = Alvo("prova.docx", "item de lista", False, "explorer.exe")
SENHA = Alvo("Senha", "campo", True, "chrome.exe")
TERMINAL = Alvo("PowerShell", "documento", False, "windowsterminal.exe")
Monitor = ai.UserInputMonitor  # o de verdade; os outros testes não o usam
ABRE = ["press win", 'type "calculadora"', "press return"]


class Tela:
    name = "falsa"

    def grab(self, *a):
        return Image.new("RGB", (640, 360), (20, 70, 130))


class Roteiro(agentes.Agente):
    """Agente que segue um roteiro: cada lista de linhas é uma chamada."""

    programa = pasta = "roteiro"
    lotes, respostas, mexeu, no_meio, no_fim, viu = [], [], False, "", "", None  # `viu`: a imagem que veio com o pedido
    notas, perguntas, trava = [], [], 0.0  # o que ele responde quando só pedem a nota de um cartão

    async def abre(self):
        pass

    async def pede(self, texto, jpeg):
        await asyncio.sleep(type(self).trava)
        if jpeg is None:
            type(self).perguntas.append(texto)
            nota = type(self).notas.pop(0)
            return agentes.Fim(True, nota() if callable(nota) else nota)
        maos, type(self).pedido, type(self).viu = self.ponte.maos, texto, jpeg
        for lote in type(self).lotes:
            if type(self).mexeu:
                maos.cerebro.interrupt("user mouse")
            if type(self).no_meio:  # dita enquanto o modelo pensava
                maos.cerebro.add_utterance(type(self).no_meio)
                type(self).no_meio = ""
            type(self).respostas.append(await maos.executar(lote))
        if type(self).no_fim:  # dita quando ele já estava terminando
            maos.cerebro.add_utterance(type(self).no_fim)
        return agentes.Fim(True, "Pronto, terminei.")


class Fluxo(unittest.TestCase):
    botoes = []  # o que a lista de botões da tela mostra

    def setUp(self):
        motores.conversa.esquece()

    @classmethod
    def setUpClass(cls):
        warnings.simplefilter("ignore", ResourceWarning)  # quando ninguém pede nada, o Freefall não fecha o registro dele
        rapido.instala()
        agentes.TIPOS["roteiro"] = Roteiro
        agentes.TIPOS["claude-code"] = Roteiro
        monitor = lambda *a, **k: NS(start=lambda: NS(error=None, idle_for=lambda: 9, stop=lambda: None))  # noqa: E731
        for alvo, nome, valor in (
            (cb, "make_backend", lambda *a, **k: Tela()), (ab, "make_input_backend", lambda live: DryRunBackend()),
            (ai, "UserInputMonitor", monitor), (loop, "acting", contextlib.nullcontext), (rapido.winsound, "Beep", lambda *a: None),
            (rapido, "ESPERA_AUTORIZACAO_S", 0.3), (motores.confianca, "acha", lambda p: "x.exe"),
            (motores.Cerebro, "_assenta", lambda self: asyncio.sleep(0)), (motores, "mesa", NS(controles=lambda: cls.botoes)),
        ):  # fmt: skip
            p = mock.patch.object(alvo, nome, valor)
            p.start()
            cls.addClassCleanup(p.stop)

    ao_fazer = feitas = escreve = None
    linha = lambda self, motor, pedido: ["run", "--text", pedido, "--provider", motor, "--decider", "local", "--quiet", "--live", "--yes-live"]  # noqa: E731

    def roda(self, pedido, *lotes, sob=None, foco=None, chatgpt=False, mexeu=False, no_meio="", no_fim="", frente="", pensa="", ao_falar=lambda t: None):
        """Devolve (linhas que rodaram, perguntas feitas, falas, saída)."""
        feitas, falas, saida = [], [], io.StringIO()
        self.feitas, self.ao_fazer = feitas, self.ao_fazer or (lambda linha: None)
        Roteiro.lotes, Roteiro.respostas, Roteiro.mexeu, Roteiro.no_meio, Roteiro.no_fim = lotes, [], mexeu, no_meio, no_fim
        original = motores.Cerebro._dispatch

        roda_tarefa = motores.Cerebro._run

        async def tarefa(cerebro, pedido):
            rapido.cerebro = cerebro  # como em voz_continua
            return await roda_tarefa(cerebro, pedido)

        async def dispatch(cerebro, cmd, *a, **k):
            antes = len(cerebro.timings)
            await original(cerebro, cmd, *a, **k)
            x = cerebro.timings[-1].extra if len(cerebro.timings) > antes else {}  # sem registro novo, a linha nem foi avaliada
            if x.get("verdict") == "allow" and not x.get("skipped"):
                feitas.append(cmd.raw)
                self.ao_fazer(cmd.raw)

        async def escreve(provedor, mensagens, **k):
            self.mensagens, Roteiro.viu = mensagens, k["images"][-1].jpeg
            for lote in lotes:
                for linha in lote:
                    yield linha + "\n"

        escreve = self.escreve or escreve

        while not rapido.avisos.empty():
            rapido.avisos.get()
        motor = ("chatgpt:x" if chatgpt else "claude-code:x") + pensa
        with mock.patch.object(motores, "olho", NS(sob=lambda x, y: sob, foco=lambda: foco, frente=lambda: frente)), \
             mock.patch.object(motores.Cerebro, "_dispatch", dispatch), mock.patch.object(motores.Cerebro, "_run", tarefa), \
             mock.patch.object(motores, "ao_falar", lambda t: (falas.append(t), ao_falar(t))), \
             mock.patch.object(motores.chatgpt.ChatGPTProvider, "stream", escreve), contextlib.redirect_stdout(saida):  # fmt: skip
            cli.main(self.linha(motor, pedido))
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

    def autoriza(self, *avisos, linhas=("click 60 40",), aparece=None):
        """A pessoa toca o Ctrl na pergunta. O vigia do Freefall avisa o cérebro
        de tudo o que ela mexe, inclusive do próprio Ctrl."""

        def pessoa():
            rapido.perguntando.wait(5)
            for motivo in (*avisos, "user key_down"):
                cli.asyncio.laco.call_soon_threadsafe(rapido.cerebro.interrupt, motivo, 0xA2, time.monotonic())
            if aparece:
                motores.olho.sob = lambda x, y: aparece
            time.sleep(0.05)
            rapido.tecla_tocada()

        t = threading.Thread(target=pessoa)
        t.start()
        feitas, perguntas, *_ = self.roda("Leia essa página", list(linhas), ["press pageup"], sob=ENVIAR, foco=BUSCA)
        t.join()
        self.assertEqual(perguntas, ['clicar em "Enviar"'])
        return feitas

    def test_toque_autoriza_e_a_acao_roda(self):
        self.assertEqual(self.autoriza(), ["click 60 40", "press pageup"])

    def test_encostar_no_touchpad_nao_cancela_o_que_a_pessoa_autorizou(self):
        """O touchpad fica ao lado do Ctrl: a ação autorizada era descartada e a IA perguntava de novo."""
        self.assertEqual(self.autoriza("user mouse_move"), ["click 60 40", "press pageup"])

    def test_se_a_tela_mudou_o_sim_antigo_nao_vale(self):
        self.assertEqual(self.autoriza("user mouse_down"), ["press pageup"], "a pessoa clicou em outra coisa")
        segura = ["move 60 40", "hold mouse"]  # cai onde o ponteiro estiver
        self.assertEqual(self.autoriza("user mouse_move", linhas=segura), ["move 60 40", "press pageup"])
        self.assertEqual(self.autoriza(aparece=ARQUIVO), ["press pageup"], "o botão autorizado não está mais ali")
        self.assertIn("screen changed", Roteiro.respostas[0][0])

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
        self.assertIn("always on", self.mensagens[-1].content)
        feitas, perguntas, *_ = self.roda("Abra a calculadora", [*ABRE, 'say "Abri"', 'done "Abri"'], foco=BUSCA, chatgpt=True)
        self.assertEqual((feitas[:3], perguntas), (ABRE, []))

    def test_pedido_novo_nao_leva_os_antigos(self):
        """Todo pedido que não terminava ficava em disco e ia, como tarefa, junto com os seguintes."""
        self.assertIn("stopped", self.roda("Apague o relatório da Maria", ["press del"], foco=ARQUIVO)[3])
        motores.conversa.esquece()  # a memória da sessão é outra coisa, e tem teste próprio
        self.roda("Abra a calculadora", ['done "ok"'], chatgpt=True)
        enviado = " ".join(str(m.content) for m in self.mensagens)
        self.assertIn("calculadora", enviado)
        self.assertNotIn("Maria", enviado)

    def test_fala_no_meio_da_tarefa_chega_ao_modelo(self):
        """O que era dito enquanto ele pensava se perdia."""
        self.roda("Abra a calculadora", ABRE, ["press win"], foco=BUSCA, no_meio="e soma dois mais dois")
        self.assertIn("The user now says: 'e soma dois mais dois'", Roteiro.respostas[0][0])
        self.assertNotIn("now says", Roteiro.respostas[1][0], "só uma vez")
        self.assertEqual(rapido.sobra(), "")

    def test_fala_no_fim_da_tarefa_vira_o_proximo_pedido(self):
        self.roda("Abra a calculadora", ABRE, foco=BUSCA, no_fim="agora abre o Chrome")
        self.assertEqual(rapido.sobra(), "agora abre o Chrome")
        self.assertEqual(rapido.sobra(), "")

    def liga(self, *modos):
        for modo in modos:
            modo.set()
            self.addCleanup(modo.clear)

    def test_modo_rapido_muda_a_instrucao_e_continua_perguntando(self):
        self.assertIn("clearly people talking", agentes.instrucoes())
        self.liga(agentes.ligeiro)
        self.assertIn("without asking back", agentes.instrucoes())
        self.roda("aquele negócio lá", ['done "ok"'], chatgpt=True)
        self.assertIn("hands-free", self.mensagens[-1].content)
        self.assertEqual(self.roda("Leia essa página", ["click 60 40"], sob=ENVIAR)[:2], ([], ['clicar em "Enviar"']))

    def test_fast_so_quando_a_pessoa_liga(self):
        """O modo rápido entrava sozinho na fila do ChatGPT que gasta mais do plano."""
        gpt = motores.chat("gpt-6-luna")
        self.liga(agentes.ligeiro, agentes.livre)
        self.assertNotIn("serviceTier", gpt._thread_params("x"))
        self.liga(agentes.fast)
        self.assertEqual(gpt._thread_params("x")["serviceTier"], "priority")

    def test_permissao_total_nao_pergunta_nem_recusa(self):
        """Inclui o que o próprio Freefall recusa ou sempre pergunta."""
        casos = (
            (["click 60 40"], ENVIAR), (["press del", "press shift+del"], ARQUIVO), (['type "minha senha"', "press return"], SENHA),
            (['type "rm -rf /tmp/x"', "press return"], TERMINAL), (["press alt+f4", "press win+l"], None),
        )  # fmt: skip
        for linhas, onde in casos:
            with self.subTest(linhas=linhas):
                agentes.livre.clear()
                self.assertNotEqual(self.roda("Leia essa página", linhas, sob=onde, foco=onde)[0], linhas)
                self.liga(agentes.livre)
                self.assertEqual(self.roda("Leia essa página", linhas, sob=onde, foco=onde)[:2], (linhas, []))
        feitas, perguntas, *_ = self.roda("Leia essa página", [*casos[3][0], 'done "ok"'], foco=TERMINAL, chatgpt=True)
        self.assertEqual((feitas[:2], perguntas), (casos[3][0], []))
        self.assertIn("full permission", agentes.instrucoes())

    def test_endereco_na_barra_do_navegador_nao_pergunta(self):
        """Três pedidos pararam aqui em 27/12: o navegador não diz que o cursor está na barra."""
        site = ["press ctrl+l", 'type "github.com\\n"']
        self.assertEqual(self.roda("Acessa o GitHub e entra na conta", site, frente="chrome.exe")[:2], (site, []))
        em_dois = ["press ctrl+t", 'type "dose de adrenalina"', "press return"]
        self.assertEqual(self.roda("Pesquisa aí", em_dois, frente="msedge.exe")[:2], (em_dois, []))
        # No WhatsApp, Ctrl+L não leva a barra nenhuma. Depois de clicar na página, também não vale.
        self.assertEqual(self.roda("Manda oi pra Ana", site, frente="whatsapp.exe")[1], ["apertar Enter sem saber onde"])
        self.assertTrue(self.roda("Manda oi pra Ana", ["press ctrl+l", "click 60 40", 'type "oi\\n"'], sob=BUSCA, frente="chrome.exe")[1])

    def test_botao_pelo_numero_vira_clique_conferido(self):
        """A lista de botões da tela, ideia do BUA Dive: o modelo não adivinha a posição."""
        self.addCleanup(setattr, Fluxo, "botoes", [])
        ex, ey = (ctypes.windll.user32.GetSystemMetrics(i) / n for i, n in ((0, 640), (1, 360)))  # a imagem é reduzida
        ponto = lambda x, y: (int((x + 0.5) * ex) - 30, int((y + 0.5) * ey) - 9, 60, 18)  # noqa: E731
        Fluxo.botoes = [Controle("Buscar", "campo", *ponto(140, 50)), Controle("Enviar", "botão", *ponto(230, 50))]
        for chatgpt in (False, True):
            cliques = []
            with mock.patch.object(motores.Cerebro, "_executa", self.anota(cliques)):
                lote = ["press #1", 'type #1 "dengue"', *(['done "ok"'] if chatgpt else [])]
                feitas, perguntas, *_ = self.roda("Pesquisa dengue", lote, sob=BUSCA, foco=BUSCA, chatgpt=chatgpt)
            self.assertEqual(perguntas, [])
            self.assertEqual(cliques[:3], [("click", 140, 50), ("click", 140, 50), ("type", "dengue")])
        self.assertIn('#2 button "Enviar" @230,50', Roteiro.pedido)
        self.assertEqual(self.roda("Leia essa página", ["press #2"], sob=ENVIAR)[:2], ([], ['clicar em "Enviar"']))

    @staticmethod
    def anota(lista):
        async def executa(cerebro, cmd, quadro):
            a = cmd.args
            lista.append((cmd.verb, a["x"], a["y"]) if "x" in a else (cmd.verb, a.get("text", a.get("keys"))))
            return motores.ExecResult(cmd, posted_t=cerebro.clock.now())

        return executa

    def test_abrir_pelo_nome(self):
        """No Windows o Freefall recusava o comando open."""
        with mock.patch.object(motores.janelas, "abre", lambda nome: nome):
            self.assertEqual(self.roda("Abra o Word", ['open "Word"', 'type "oi"'], foco=BUSCA)[0], ['open "Word"', 'type "oi"'])

    def test_linha_que_falha_nao_encerra_a_tarefa_nem_deixa_o_resto_rodar(self):
        """Uma linha que falhava encerrava tudo, sem o modelo poder tentar de outro jeito."""
        with mock.patch.object(motores.janelas, "abre", lambda nome: ""):
            for chatgpt in (False, True):
                saida = self.roda("Abra o Wrod", ['open "Wrod"', 'type "oi"'], ["press win", 'done "ok"'], foco=BUSCA, chatgpt=chatgpt)[3]
                self.assertNotIn("result: stopped", saida)
                self.assertIn("SKIPPED type", saida)
                self.assertRegex(saida, r"cmd (2\.1|3\.3)  press win")
                self.assertTrue(chatgpt or "nothing with this name" in Roteiro.respostas[0][0])

    def test_no_anki_a_nota_e_um_botao(self):
        """ "Dá a nota" virava "nota 7 de 10", sem apertar nada no Anki."""
        for frente in (True, False):
            with mock.patch.object(motores.anki, "na_frente", lambda: frente):
                self.roda("Dá a nota", ["press 3"])
                self.assertEqual("never a score" in Roteiro.pedido, frente)
                self.roda("Dá a nota", ["press 3", 'done "ok"'], chatgpt=True)
                self.assertEqual("never a score" in str(self.mensagens), frente)

    def test_regra_nao_e_coisa_para_fazer_agora(self):
        """O modelo mais rápido avaliou um cartão ao ouvir "quando eu responder, dá a nota"."""
        for fala, regra in (("Quando eu responder, dá a nota", True), ("Dá a nota", False)):
            self.roda(fala, [])
            self.assertEqual("touch nothing" in Roteiro.pedido, regra, fala)
            self.roda(fala, ['done "ok"'], chatgpt=True)
            self.assertEqual("touch nothing" in str(self.mensagens), regra, fala)

    def test_ia_lembra_do_que_foi_pedido_antes(self):
        regra = "Quando eu responder, mostra a resposta e marca bom"
        for chatgpt in (False, True):
            motores.conversa.esquece()
            self.roda(regra, ["press win", 'done "Combinado"'], foco=BUSCA, chatgpt=chatgpt)
            self.roda("Infarto agudo", ["press win", 'done "Marquei bom"'], foco=BUSCA, chatgpt=chatgpt)
            enviado = self.mensagens[-1].content if chatgpt else Roteiro.pedido
            self.assertIn(f'- user: "{regra}"', enviado)
            self.assertIn("Standing rules", enviado)
        self.assertEqual(motores.conversa.combinados(), [regra])

    def pela_voz(self, pedido, *lotes, ouvindo=0.6, ao_pedir=lambda: None, **k):
        """Como `roda`, mas o pedido chega pelo microfone, depois de um tempo só ouvindo."""

        async def voz(*a):
            await asyncio.sleep(ouvindo)
            ao_pedir()
            return pedido

        rapido.trocou.clear()  # como em ciclo
        with mock.patch.object(rapido, "_voz_original", voz), mock.patch.object(local_speech, "problem", lambda espec: ""), \
             mock.patch.object(self, "linha", lambda motor, _: rapido.argumentos(motor, True)):  # fmt: skip
            return self.roda(pedido, *lotes, **k)

    # -------------------------------------------- cartão corrigido em uma ida
    REGRA = "Quando eu responder, mostra a resposta e dá a nota"

    def corrige(self, dito, *notas, lado="pergunta", certa="Ceftriaxona + azitromicina", regra=REGRA, lotes=(), ao_apertar=lambda b: None, **k):
        """Como `roda`, com um cartão na tela. Devolve (o que foi apertado no Anki, falas, saída)."""
        self.lado, self.cartao, apertou, original = lado, (1, 0), [], motores.atalho

        def aperta(botao):
            apertou.append((botao, time.monotonic()))
            self.lado = "resposta" if botao == "mostrar" else "pergunta"
            self.cartao = self.cartao if botao == "mostrar" else (2, 1)
            ao_apertar(botao)
            return ""

        def guarda(cerebro, pedido):
            self.cerebro = cerebro
            return original(cerebro, pedido)

        Roteiro.notas, Roteiro.perguntas = list(notas), []
        rapido.ligeiro.set()
        self.addCleanup(rapido.ligeiro.clear)
        if regra:
            motores.conversa.anota(regra, "Combinado")
        with mock.patch.object(rapido, "tela_anki", NS(lado=lambda: self.lado, aperta=aperta)), mock.patch.object(motores, "atalho", guarda), \
             mock.patch.multiple(anki, na_frente=lambda: True, dois_lados=lambda: (self.cartao, "Qual o antibiótico?", certa)), \
             mock.patch.multiple(avalia, VER_S=k.pop("ver", 0.02), VER_ERRO_S=k.pop("ver_erro", 0.02), ESPERA_S=k.pop("espera", 5),
                                 SEGURA_S=k.pop("segura", 0.02)):  # fmt: skip
            _, _, falas, saida = self.roda(dito, *lotes, **k)
        self.quando = [t for _, t in apertou]
        return [b for b, _ in apertou], falas, saida

    def test_cartao_respondido_e_corrigido_em_uma_ida(self):
        """Eram quatro idas à IA, com a tela: 4,6 s até a nota."""
        nota = "NOTA: Difícil\nFRASE: Faltou a azitromicina."
        apertou, falas, saida = self.corrige("Ceftriaxona.", nota)
        self.assertEqual(apertou, ["mostrar", "difícil"])
        self.assertEqual(falas, ["Difícil. Faltou a azitromicina.", 'Difícil. Faltou a azitromicina. Se ouvi errado, diga "desfazer"'], "já com a resposta na tela")
        self.assertEqual(len(Roteiro.perguntas), 1, "e sem a imagem da tela")
        for trecho in ("Qual o antibiótico?", "Ceftriaxona + azitromicina", "ALOUD: Ceftriaxona.", self.REGRA):
            self.assertIn(trecho, Roteiro.perguntas[0])
        self.assertIn("result: done", saida)
        self.assertEqual(motores.conversa.trocas[-1], ("Ceftriaxona.", 'Difícil. Faltou a azitromicina. Se ouvi errado, diga "desfazer"'))
        self.assertGreater(rapido.nota_em, self.quando[1], "o que já vinha sendo dito não vale para o próximo cartão")

    def test_resposta_igual_a_do_cartao_nem_vai_para_a_ia(self):
        apertou, falas, _ = self.corrige("Ceftriaxona e azitromicina.")
        self.assertEqual((apertou, Roteiro.perguntas), (["mostrar", "bom"], []))
        self.assertIn("Bom", falas[0])
        apertou, *_ = self.corrige("Ceftriaxona e azitromicina.", "NOTA: Fácil\nFRASE: Certo.", regra=self.REGRA + ", e se eu acertar tudo marca fácil")
        self.assertEqual((apertou, len(Roteiro.perguntas)), (["mostrar", "fácil"], 1), "a regra dela vale mais")

    def test_o_cartao_so_vira_depois_de_dar_tempo_de_lembrar_do_resto(self):
        """A IA já avalia com 1 s de silêncio, mas ver a resposta entregaria o que faltava lembrar."""
        for dito, fala, segundos in (("Ceftriaxona.", 0, 0.4), ("Ceftriaxona, pronto.", 0, 0), ("Ceftriaxona mais azitromicina", 0, 0), ("Ceftriaxona.", 0.8, 0.8)):
            pedida = []  # quando a IA recebeu a pergunta
            with mock.patch.object(microfone, "falando", lambda p=pedida, s=fala: bool(p) and time.monotonic() - p[0] < s):
                self.assertEqual(self.corrige(dito, lambda p=pedida: p.append(time.monotonic()) or "NOTA: Bom", segura=0.4)[0], ["mostrar", "bom"])
            espera = self.quando[0] - pedida[0]
            self.assertTrue(segundos - 0.2 < espera < segundos + 0.35, (dito, fala, espera))

    def test_quem_errou_ve_a_resposta_por_mais_tempo(self):
        self.corrige("Ceftriaxona e azitromicina.", ver=0.05, ver_erro=0.6)
        self.assertLess(self.quando[1] - self.quando[0], 0.5)
        self.corrige("Aciclovir.", "NOTA: De novo\nFRASE: Era outro.", ver=0.05, ver_erro=0.6)
        self.assertGreater(self.quando[1] - self.quando[0], 0.55)

    def test_o_resto_da_resposta_entra_na_nota(self):
        """A pessoa lembrou do resto quando a IA já estava dando a nota."""

        def ainda_fala():
            self.cerebro.add_utterance("e azitromicina também")
            return "NOTA: Difícil\nFRASE: Faltou a azitromicina."

        apertou, falas, _ = self.corrige("Ceftriaxona.", ainda_fala, "NOTA: Bom\nFRASE: Certo.")
        self.assertEqual((apertou, falas), (["mostrar", "bom"], ["Bom. Certo."] * 2))  # escrita antes e depois do botão; dita uma vez só
        self.assertIn("ALOUD: Ceftriaxona. e azitromicina também", Roteiro.perguntas[1])

    def test_com_a_leitura_ligada_quem_errou_ouve_a_resposta_certa_ate_o_fim(self):
        class Voz:
            falando, lidas = False, []

            def diz(self, texto, depois=False):
                self.lidas.append((texto, time.monotonic()))
                self.falando = True
                threading.Timer(0.5, setattr, (self, "falando", False)).start()
                return True

        rapido.lendo.set()
        self.addCleanup(rapido.lendo.clear)
        with mock.patch.object(rapido, "voz", Voz()):
            self.assertEqual(self.corrige("Ceftriaxona e azitromicina.")[0], ["mostrar", "bom"])
            self.assertEqual(Voz.lidas, [], "quem acertou vai direto para o próximo")
            self.assertEqual(self.corrige("Ceftriaxona.", "NOTA: Difícil\nFRASE: Faltou a azitromicina.")[0], ["mostrar", "difícil"])
            (texto, quando), = Voz.lidas
            self.assertEqual(texto, "Ceftriaxona + azitromicina")
            self.assertGreater(self.quando[1] - quando, 0.45)
        self.assertIsNone(avalia.corrigindo)

    def test_com_as_falas_em_voz_alta_a_nota_espera_a_frase_acabar(self):
        """Ouvir o que faltou com o próximo cartão já na tela confundiria."""
        voz = NS(falando=False)
        diz = lambda t: setattr(voz, "falando", True) or threading.Timer(0.5, setattr, (voz, "falando", False)).start()  # noqa: E731
        with mock.patch.object(rapido, "voz", voz):
            apertou, *_ = self.corrige("Ceftriaxona.", "NOTA: Difícil\nFRASE: Faltou a azitromicina.", ao_falar=diz)
        self.assertEqual(apertou, ["mostrar", "difícil"])
        self.assertGreater(self.quando[1] - self.quando[0], 0.45)

    def test_quem_acertou_tambem_ouve_a_frase_antes_do_proximo_cartao(self):
        """O "Bom" era dito só depois de o botão ser apertado, em cima da pergunta seguinte."""
        voz, ditas = NS(falando=False), []

        def diz(t):
            ditas.append(time.monotonic())
            voz.falando = True
            threading.Timer(1.5, setattr, (voz, "falando", False)).start()

        with mock.patch.object(rapido, "voz", voz):
            apertou, *_ = self.corrige("Ceftriaxona com azitro.", "NOTA: Bom\nFRASE: Está certo.", ao_falar=diz)
        self.assertEqual(apertou, ["mostrar", "bom"])
        self.assertGreater(self.quando[1] - ditas[0], 1.45, "dita com a resposta na tela, e o botão espera ela acabar")

    def test_se_a_pessoa_da_a_nota_enquanto_ouve_a_frase_a_correcao_acaba(self):
        """A leitura da pergunta seguinte prenderia a correção, e a resposta dela contaria para o cartão velho."""
        voz, inicio = NS(falando=True), time.monotonic()
        passa = lambda t: threading.Timer(0.2, setattr, (self, "cartao", (2, 1))).start()  # noqa: E731
        with mock.patch.object(rapido, "voz", voz):
            apertou, *_ = self.corrige("Ceftriaxona.", "NOTA: Bom\nFRASE: Certo.", ao_falar=passa)
        self.assertEqual(apertou, ["mostrar"])
        self.assertLess(time.monotonic() - inicio, 3)

    def test_o_que_chega_enquanto_o_botao_e_apertado_nao_responde_o_proximo_cartao(self):
        tarde = lambda botao: botao == "bom" and self.cerebro.add_utterance("por sete dias")  # noqa: E731
        apertou, falas, _ = self.corrige("Ceftriaxona e azitromicina.", ao_apertar=tarde)
        self.assertEqual(apertou, ["mostrar", "bom"])
        self.assertIn('Isto chegou depois da nota: "por sete dias"', falas[-1])
        rapido.cerebro = self.cerebro
        self.addCleanup(setattr, rapido, "cerebro", None)
        self.assertEqual(rapido.sobra(), "")

    def test_a_nota_espera_quem_ainda_esta_falando(self):
        fala = iter([True] * 5)

        def falando():
            if next(fala, False):
                return True
            if len(Roteiro.perguntas) == 1:
                self.cerebro.add_utterance("e azitromicina")
            return False

        with mock.patch.object(microfone, "falando", falando):
            apertou, *_ = self.corrige("Ceftriaxona.", "NOTA: Difícil", "NOTA: Bom")
        self.assertEqual((apertou, len(Roteiro.perguntas)), (["mostrar", "bom"], 2))

    def test_o_que_nao_cabe_em_uma_ida_segue_pelo_caminho_normal(self):
        lote = ["press 3"]
        self.assertEqual(self.corrige("O que é isso?", "NOTA: tela\nFRASE: ok", lotes=[lote])[0], ["mostrar"])
        self.assertIn("O que é isso?", Roteiro.pedido)
        self.assertEqual(self.corrige("O que é isso?", "Não entendi o formato", lotes=[lote])[0], ["mostrar"])
        for k in (dict(regra=""), dict(certa="(imagem)"), dict(certa=""), dict(regra="Quando eu responder, dá a nota e anota no Word"), dict(lado="resposta")):
            motores.conversa.esquece()
            Roteiro.pedido, avalia._virado = "", None
            apertou, *_ = self.corrige("Ceftriaxona.", lotes=[lote], **k)
            self.assertEqual((apertou, Roteiro.perguntas), ([], []), k)
            self.assertIn("Ceftriaxona.", Roteiro.pedido, k)
        with mock.patch.object(rapido.ligeiro, "is_set", lambda: False):
            self.assertEqual(self.corrige("Ceftriaxona.", lotes=[lote])[0], [], "no modo cuidadoso, não")

    def test_a_ia_nunca_da_nota_no_cartao_que_a_pessoa_nao_respondeu(self):
        """No ensaio, um modelo mais forte respondeu pela tela e seguiu dando "De novo" em
        três cartões que ninguém tinha respondido. Vale em todos os modos."""
        self.ao_fazer = lambda linha: linha == "press 3" and setattr(self, "cartao", (self.cartao[0] + 1, self.cartao[1] + 1))
        for chatgpt in (False, True):
            for livre in (False, True):
                motores.conversa.esquece()
                (agentes.livre.set if livre else agentes.livre.clear)()
                lotes = [["press 3", "press space", "press 1"], ["press 1"], ['done "Bom."']]
                self.corrige("O que é isso?", "NOTA: tela\nFRASE: ok", lotes=lotes, chatgpt=chatgpt)
                self.assertEqual([c for c in self.feitas if not c.startswith("done")], ["press 3"], (chatgpt, livre))
        agentes.livre.clear()
        motores.conversa.esquece()
        self.corrige("Dá bom em todos os cartões", regra="", lotes=[["press 3", "press 3"], ['done "Pronto."']])
        self.assertEqual(self.feitas[:2], ["press 3", "press 3"], "sem ser uma resposta, faz o que foi pedido")

    def test_anki_que_nao_responde_nao_bloqueia_a_ia(self):
        for marca, passou in (((), False), ((1, 0), False), ((2, 1), True)):
            with mock.patch.object(anki, "dois_lados", lambda: (marca, "", "")):  # noqa: B023
                self.assertEqual(motores.Cerebro._passou_do_cartao(NS(cartao=(1, 0))), passou, marca)

    def test_na_duvida_a_nota_nao_e_dada(self):
        apertou, falas, _ = self.corrige("Peraí que o telefone tocou", "NOTA: nenhuma\nFRASE: ok")
        self.assertEqual(apertou, ["mostrar"])
        self.assertIn("Diga a nota", falas[0])
        apertou, falas, _ = self.corrige("Ceftriaxona.", lambda: setattr(self, "cartao", (2, 1)) or "NOTA: Bom")
        self.assertEqual((apertou, falas), (["mostrar"], ["Bom. "]), "a própria pessoa já deu a nota")
        apertou, _, saida = self.corrige("Ceftriaxona.", lambda: self.cerebro.killswitch.trigger("você mandou parar") or "NOTA: Bom")
        self.assertEqual(apertou, [], "parou antes de o cartão virar")
        self.assertIn("result: stopped", saida)

    def test_ia_que_trava_na_nota_passa_a_vez_e_a_proxima_continua_do_mesmo_cartao(self):
        with mock.patch.object(Roteiro, "trava", 8):
            inicio = time.monotonic()
            apertou, _, saida = self.corrige("Ceftriaxona.", espera=0.2)
            self.assertLess(time.monotonic() - inicio, 6)
        self.assertEqual(apertou, ["mostrar"])
        self.assertEqual(rapido.porque(saida[saida.index("result: error") :]), "demorou demais")
        apertou, *_ = self.corrige("Ceftriaxona.", "NOTA: Difícil", lado="resposta")
        self.assertEqual(apertou, ["difícil"])

    def test_quem_pensa_mais_tem_mais_tempo_para_a_nota(self):
        with mock.patch.object(Roteiro, "trava", 0.5):
            self.assertEqual(self.corrige("Ceftriaxona.", "NOTA: Bom", espera=0.25, pensa="@high")[0], ["mostrar", "bom"])

    def test_quem_pensa_mais_tem_mais_tempo_para_a_tarefa(self):
        for pensa, segundos in (("", 120), ("@high", 360)):
            self.roda("Abra a calculadora", ABRE, foco=BUSCA, chatgpt=True, pensa=pensa)
            self.assertEqual(rapido.cerebro.cfg.max_seconds, segundos)
        with mock.patch.object(motores, "SEM_SINAL_S", 0.1), mock.patch.object(Roteiro, "trava", 0.6):  # 3 vezes por ser mais forte e 4 por pensar no máximo
            self.assertNotIn("result: error", self.roda("Abra a calculadora", ABRE, foco=BUSCA, pensa="@max")[3])
        m = motores.chat("gpt-6.2-sol@high")
        self.assertEqual((m.model, m.effort, m.name, m.turn_timeout_s), ("gpt-6.2-sol", "high", "chatgpt:gpt-6.2-sol@high", 9 * motores.ESPERA_CHATGPT_S))
        m = motores.chat("gpt-6-luna")
        self.assertEqual((m.effort, m.turn_timeout_s), ("low", motores.ESPERA_CHATGPT_S))

    # ------------------------------------------------------------- pausa
    def pausa_em(self, segundos):
        """A pessoa pausa depois de tanto tempo. Guarda quando foi."""
        self.addCleanup(rapido.pausa, False)

        def pessoa():
            self.pausou = time.monotonic()
            rapido.pausa(True)

        threading.Timer(segundos, pessoa).start()

    def test_pausa_encerra_a_tarefa_na_hora_mesmo_com_a_ia_calada(self):
        """Com o ChatGPT pensando, a pausa só valia quando a resposta chegasse."""

        async def calada(provedor, mensagens, **k):
            await asyncio.sleep(3)
            yield "press win\n"

        for chatgpt in (True, False):
            with self.subTest(chatgpt=chatgpt), mock.patch.object(Roteiro, "trava", 3):
                original, self.escreve = self.escreve, calada
                self.addCleanup(setattr, self, "escreve", original)
                self.pausa_em(0.5)
                feitas, _, falas, saida = self.roda("Abra a calculadora", ABRE, foco=BUSCA, chatgpt=chatgpt)
                self.assertLess(time.monotonic() - self.pausou, 1.0)
                self.assertEqual((feitas, falas), ([], []))
                self.assertIn("result: stopped", saida)
                rapido.pausa(False)

    def test_popup_sai_da_frente_antes_de_cada_clique_da_ia(self):
        """Fora disso ele aceita o clique da pessoa: o botão de pausa não funcionava durante a tarefa."""
        passos, posta = [], DryRunBackend.post
        with mock.patch.object(motores, "passagem", lambda: passos.append("sai")), \
             mock.patch.object(DryRunBackend, "post", lambda b, ev: passos.append(ev.kind) or posta(b, ev)):  # fmt: skip
            self.roda("Leia essa página", ["click 60 40"], sob=ARQUIVO)
            cliques = [i for i, p in enumerate(passos) if p == "mouse_down"]
            self.assertTrue(cliques and all(passos[i - 1] == "sai" for i in cliques), passos)
            self.assertEqual(passos[0], "sai", "também para ver o que está sob o clique")
            passos.clear()
            self.roda("Leia essa página", ["press pageup"], foco=BUSCA)
            self.assertNotIn("mouse_down", passos)

    def test_pausa_no_meio_nao_deixa_o_resto_rodar_e_nada_fica_na_memoria(self):
        """O pedido podia ser conversa com outra pessoa: não vai para a IA no pedido seguinte."""
        self.addCleanup(rapido.pausa, False)
        for chatgpt in (True, False):
            motores.conversa.esquece()
            self.ao_fazer = lambda linha: rapido.pausa(True)
            feitas, *_ = self.roda("Fala pra Maria que eu chego às oito", ABRE, ["press pageup"], foco=BUSCA, chatgpt=chatgpt)
            self.assertEqual((feitas, motores.conversa.trocas, rapido.sobra()), (ABRE[:1], [], ""), chatgpt)
            rapido.pausa(False)
        self.ao_fazer = None

    def test_pausa_antes_da_nota_deixa_o_cartao_para_depois(self):
        """Conversou com alguém no meio do cartão: ele não ganha nota, e dá para responder de novo."""
        self.addCleanup(rapido.pausa, False)
        self.pausa_em(0.3)
        self.assertEqual(self.corrige("Ceftriaxona.", "NOTA: Difícil", segura=5)[0], [], "nem virou")
        rapido.pausa(False)
        pausa = lambda: rapido.pausa(True) or "NOTA: De novo\nFRASE: Era outro."  # noqa: E731
        apertou, falas, _ = self.corrige("Ceftriaxona.", pausa, segura=0)
        self.assertEqual(([b for b in apertou if b != "mostrar"], falas), ([], []))
        rapido.pausa(False)
        self.assertEqual(self.corrige("Ceftriaxona e azitromicina.", lado="resposta")[0], ["bom"], "o cartão já virado ainda espera a nota")

    # -------------------------------------------------------- as fotos da tela
    ANTIGA, NOVA = (200, 30, 30), (30, 30, 200)  # a cor da tela diz qual janela a foto mostra

    def fotografa(self, tela):
        """Cada foto tem a cor que `tela(quantas já foram)` disser, se ela não falhar. Devolve quando cada uma foi pedida."""
        fotos = []

        def grab(_, *a):
            fotos.append(time.monotonic())
            return Image.new("RGB", (640, 360), tela(len(fotos)))

        p = mock.patch.object(Tela, "grab", grab)
        p.start()
        self.addCleanup(p.stop)
        return fotos

    def espera_pela_foto(self, segundos):
        """No lugar dos 5 s que o pedido espera pela primeira foto."""
        original = FrameRing.wait_first
        p = mock.patch.object(FrameRing, "wait_first", lambda anel, timeout: original(anel, segundos))
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def apagada(n):
        raise OSError("tela bloqueada")

    def test_so_ouvindo_nao_fotografa(self):
        """Eram 4 fotos por segundo sem ninguém pedir nada."""
        ouvindo, fotos = [], self.fotografa(lambda n: self.ANTIGA)
        self.pela_voz("Abra a calculadora", ABRE, foco=BUSCA, ao_pedir=lambda: ouvindo.append(len(fotos)))
        self.assertEqual((ouvindo, len(fotos) > 0), ([0], True))

    def test_o_pedido_ve_a_janela_de_agora_e_nao_a_de_antes(self):
        """A pessoa troca de janela e já pede: uma foto de um instante atrás mostraria a outra."""
        for chatgpt in (True, False):
            self.cor = self.ANTIGA
            self.fotografa(lambda n: self.cor)
            troca = lambda: setattr(self, "cor", self.NOVA)  # noqa: E731
            feitas = self.pela_voz("Abra a calculadora", [*ABRE, 'done "ok"'], ao_pedir=troca, foco=BUSCA, chatgpt=chatgpt)[0]
            self.assertEqual((self.cor_de(Roteiro.viu), feitas[:3]), (self.NOVA, ABRE), chatgpt)

    def test_pedido_que_passa_para_a_proxima_assinatura_tem_foto_nova(self):
        self.addCleanup(setattr, rapido, "pendente", "")
        self.cor = self.ANTIGA
        fotos = self.fotografa(lambda n: self.cor)
        with mock.patch.object(Roteiro, "pede", mock.AsyncMock(return_value=agentes.Fim(False, "usage limit"))) as pede:
            self.assertIn("result: error", self.pela_voz("Abra a calculadora", ouvindo=0)[3])
        self.assertEqual(self.cor_de(pede.call_args[0][1]), self.ANTIGA)
        self.cor, rapido.pendente, antes = self.NOVA, "Abra a calculadora", len(fotos)
        self.assertEqual(self.pela_voz("", ABRE, foco=BUSCA)[0], ABRE)
        self.assertEqual((self.cor_de(Roteiro.viu), len(fotos) > antes), (self.NOVA, True))

    def test_nota_do_cartao_nao_fotografa_e_se_precisar_da_tela_a_foto_e_do_cartao_ja_virado(self):
        fotos = self.fotografa(lambda n: self.ANTIGA if self.lado == "pergunta" else self.NOVA)
        self.assertEqual(self.corrige("Ceftriaxona.", "NOTA: Difícil\nFRASE: Faltou a azitromicina.")[0], ["mostrar", "difícil"])
        self.assertEqual(fotos, [])
        self.assertEqual(self.corrige("O que é isso?", "NOTA: tela\nFRASE: ok", lotes=[["press 3"]])[0], ["mostrar"])
        self.assertEqual((fotos[0] > self.quando[0], self.cor_de(Roteiro.viu)), (True, self.NOVA))

    def test_pausa_enquanto_a_tela_nao_da_imagem_vale_na_hora(self):
        """Com o Claude, a pausa só valia quando os 5 s de espera pela primeira foto acabavam. E o programa dele fecha."""
        for chatgpt in (True, False):
            Roteiro.viu = None
            self.fotografa(self.apagada)
            self.pausa_em(0.4)
            with mock.patch.object(Roteiro, "fecha") as fecha:
                saida = self.roda("Abra a calculadora", ABRE, foco=BUSCA, chatgpt=chatgpt)[3]
            self.assertLess(time.monotonic() - self.pausou, 1.0, chatgpt)
            self.assertRegex(saida, "result: stopped .*pausado")
            self.assertEqual((Roteiro.viu, fecha.called), (None, not chatgpt))
            rapido.pausa(False)

    def test_os_botoes_sao_lidos_enquanto_a_primeira_foto_e_tirada(self):
        """As duas coisas demoram, e a IA espera por ambas: uma depois da outra, a foto atrasaria todo pedido."""
        self.addCleanup(setattr, Fluxo, "botoes", [])
        for chatgpt in (True, False):
            prontas, listas = [], []

            def foto(n):
                time.sleep(0.4 if n == 1 else 0)  # com o computador ocupado, a foto demora mais que o intervalo entre elas
                prontas.append(time.monotonic())  # noqa: B023
                return self.ANTIGA

            def controles():
                listas.append(time.monotonic())  # noqa: B023
                return [Controle(f"Botão {len(listas)}", "botão", 100, 100, 60, 18)]  # noqa: B023

            self.fotografa(foto)
            with mock.patch.object(motores, "mesa", NS(controles=controles)):
                self.roda("O que é isso?", ["press win"], ["press win", 'done "ok"'], foco=BUSCA, chatgpt=chatgpt)
            self.assertLess(listas[0], prontas[0], chatgpt)
            enviados = [self.mensagens[1].content] if chatgpt else [Roteiro.pedido, *(texto for texto, _ in Roteiro.respostas)]
            for n, texto in enumerate(enviados, 1):
                self.assertIn(f'"Botão {n}"', texto, "lida uma vez para o pedido, e de novo depois de cada ação")

    def test_se_a_foto_demora_os_botoes_sao_lidos_de_novo(self):
        """A tela estava bloqueada e voltou: a lista lida antes dela é de outra janela."""
        self.addCleanup(setattr, Fluxo, "botoes", [])
        for chatgpt in (True, False):
            Fluxo.botoes = [Controle("Antigo", "botão", 100, 100, 60, 18)]

            def foto(n):
                if n == 1:
                    self.apagada(n)
                Fluxo.botoes = [Controle("Novo", "botão", 100, 100, 60, 18)]
                return self.NOVA

            self.fotografa(foto)
            self.roda("O que é isso?", ['done "ok"'] if chatgpt else [], chatgpt=chatgpt)
            enviado = self.mensagens[1].content if chatgpt else Roteiro.pedido
            self.assertEqual(("Novo" in enviado, "Antigo" in enviado), (True, False), chatgpt)

    def test_com_o_programa_da_ia_ainda_abrindo_os_botoes_sao_lidos_depois(self):
        """Ele pode levar segundos: uma lista lida antes disso já seria velha."""
        self.addCleanup(setattr, Fluxo, "botoes", [])
        Fluxo.botoes = [Controle("Antigo", "botão", 100, 100, 60, 18)]

        async def abre(agente):
            await asyncio.sleep(0.5)
            Fluxo.botoes = [Controle("Novo", "botão", 100, 100, 60, 18)]

        with mock.patch.object(Roteiro, "abre", abre):
            self.pela_voz("O que é isso?", ouvindo=0)
        self.assertEqual(("Novo" in Roteiro.pedido, "Antigo" in Roteiro.pedido), (True, False))

    def test_as_fotos_continuam_durante_a_tarefa(self):
        """São elas que dizem se a tela mudou depois de cada ação, e quando foi a última vez que se olhou."""
        for chatgpt in (True, False):
            visto = {}

            async def pensa(anel):
                visto["antes"], visto["foto"] = anel.changes, anel.newest()
                await asyncio.sleep(0.6)
                visto["conferida"] = visto["foto"].meta["verified_t"] - visto["foto"].t  # tela igual: não há foto nova, mas ela foi olhada
                self.cor = self.NOVA
                await asyncio.sleep(0.4)
                visto["depois"], visto["cor"] = anel.changes, self.cor_de(anel.newest().jpeg)

            async def escreve(provedor, mensagens, **k):
                await pensa(rapido.cerebro.ring)
                yield 'done "ok"\n'

            async def pede(agente, texto, jpeg):
                await pensa(agente.ponte.maos.cerebro.ring)
                return agentes.Fim(True, "Pronto.")

            self.cor, self.escreve = self.ANTIGA, escreve
            self.addCleanup(setattr, self, "escreve", None)
            fotos = self.fotografa(lambda n: self.cor)
            with mock.patch.object(Roteiro, "pede", pede):
                self.roda("O que é isso?", chatgpt=chatgpt)
            self.assertGreaterEqual(visto["conferida"], 0.2)
            self.assertEqual((visto["depois"] - visto["antes"], visto["cor"]), (1, self.NOVA))
            passos = [b - a for a, b in zip(fotos, fotos[1:])]
            self.assertTrue(len(fotos) >= 4 and 0.2 < sorted(passos)[len(passos) // 2] < 0.4, passos)

    def cor_de(self, jpeg):
        r, _, b = Image.open(io.BytesIO(jpeg)).getpixel((5, 5))
        return self.ANTIGA if r > b else self.NOVA

    def test_captura_que_cai_no_meio_da_tarefa_para_tudo(self):
        """Agir sem ver a tela seria agir às cegas."""
        for chatgpt in (True, False):
            with mock.patch.object(Roteiro, "trava", 1):

                async def escreve(provedor, mensagens, **k):
                    await asyncio.sleep(1)
                    yield "press win\n"

                self.escreve = escreve
                self.addCleanup(setattr, self, "escreve", None)
                fotos = self.fotografa(lambda n: self.ANTIGA if n < 2 else self.apagada(n))
                feitas, _, _, saida = self.roda("Abra a calculadora", ABRE, foco=BUSCA, chatgpt=chatgpt)
            self.assertEqual((feitas, len(fotos)), ([], 2), chatgpt)
            self.assertRegex(saida, r"result: stopped .*screen capture failed")

    def test_sem_imagem_da_tela_o_pedido_nao_fica_preso(self):
        """Tela bloqueada: é falha, e não parada, para a próxima assinatura poder tentar."""
        self.espera_pela_foto(0.4)
        for chatgpt, erro in ((True, "no frames captured"), (False, "sem imagem da tela")):
            fotos, Roteiro.viu = self.fotografa(self.apagada), None
            with mock.patch.object(Roteiro, "fecha") as fecha:
                feitas, _, falas, saida = self.roda("Abra a calculadora", ABRE, foco=BUSCA, chatgpt=chatgpt)
            self.assertEqual((feitas, falas, Roteiro.viu, fecha.called), ([], [], None, not chatgpt), chatgpt)
            self.assertRegex(saida, f"result: error .*{erro}")
            self.assertGreaterEqual(len(fotos), 2, "tenta de novo, porque a tela pode voltar")

    def test_tela_que_volta_a_tempo_o_pedido_segue(self):
        for chatgpt in (True, False):
            self.fotografa(lambda n: self.ANTIGA if n > 2 else self.apagada(n))
            self.assertEqual(self.roda("Abra a calculadora", [*ABRE, 'done "ok"'], foco=BUSCA, chatgpt=chatgpt)[0][:3], ABRE, chatgpt)

    # ----------------------------------------------- o vigia do mouse e do teclado
    def vigiado(self):
        """O vigia do Freefall, sem os ganchos no Windows. Devolve (a pessoa mexe em algo, avisos que acordaram o laço do programa)."""
        vigias, acordou, chama = [], [], cli.asyncio.laco.call_soon_threadsafe

        class Vigia(Monitor):
            def start(self):
                vigias.append(self)
                return self

            def stop(self):
                pass

        def avisa(funcao, *a, **k):
            if a and str(a[0]).startswith("user "):
                acordou.append(a[0])
            return chama(funcao, *a, **k)

        for p in (mock.patch.object(ai, "UserInputMonitor", Vigia), mock.patch.object(cli.asyncio.laco, "call_soon_threadsafe", avisa)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(setattr, self, "ao_fazer", None)
        return lambda tipo, tecla=None: vigias[-1].handle(tipo, tecla, False), acordou

    def test_mexer_no_mouse_interrompe_a_tarefa_e_so_ouvindo_nem_acorda_o_programa(self):
        """São de cem a mil avisos por segundo com o mouse andando. Antes de haver tarefa, nenhum interessa."""
        mexe, acordou = self.vigiado()
        ouvindo, quando = [], {}

        def usa_o_computador():
            mexe("mouse_move")
            mexe("key_down", 0x41)
            ouvindo.append((len(acordou), rapido.cerebro.user_idle() < 1))  # quando ela mexeu continua sabido

        def ao_fazer(linha):
            quando[linha] = time.monotonic()
            if linha == "press win":
                mexe("mouse_move")

        self.ao_fazer = ao_fazer
        with mock.patch.object(loop, "TAKEOVER_IDLE_S", 0.4):
            feitas = self.pela_voz("Abra a calculadora", ABRE, ["press pageup"], foco=BUSCA, ao_pedir=usa_o_computador)[0]
        self.assertEqual((feitas, rapido.cerebro.takeovers), (["press win", "press pageup"], 1), "o resto do lote não roda às cegas")
        self.assertGreater(quando["press pageup"] - quando["press win"], 0.35, "espera a pessoa parar de mexer")
        self.assertIn("The user interrupted", Roteiro.respostas[0][0])
        self.assertEqual((ouvindo, acordou), ([(0, True)], ["user mouse_move"]))

    def test_esc_duas_vezes_para_ouvindo_e_no_meio_da_tarefa(self):
        mexe, _ = self.vigiado()
        esc = lambda *_: [mexe("key_down", ai.ESC_KEYCODE) for _ in range(2)]  # noqa: E731
        threading.Timer(0.3, esc).start()
        inicio = time.monotonic()
        self.assertIn("no utterance", self.pela_voz("Abra a calculadora", ouvindo=5)[3])
        self.assertLess(time.monotonic() - inicio, 1.5)
        self.ao_fazer = esc
        feitas, _, _, saida = self.pela_voz("Abra a calculadora", ABRE, foco=BUSCA, ouvindo=0)
        self.assertEqual(feitas, ABRE[:1])
        self.assertRegex(saida, "result: stopped .*Esc pressed twice")

    def test_ia_sem_sinal_de_vida_passa_a_vez(self):
        """Um pedido ficou 50 s parado até a pessoa mandar parar."""
        with mock.patch.object(motores, "SEM_SINAL_S", 0.1), mock.patch.object(Roteiro, "trava", 8):
            inicio = time.monotonic()
            saida = self.roda("Abra a calculadora", ABRE, foco=BUSCA)[3]
            self.assertLess(time.monotonic() - inicio, 6)
        self.assertEqual(rapido.porque(saida[saida.index("result: error") :]), "demorou demais")
        with mock.patch.object(motores, "SEM_SINAL_S", 0.05):  # a pergunta fica 0,3 s na tela: quem demora é a pessoa
            saida = self.roda("Mande mensagem", ["click 10 10"], sob=ENVIAR)[3]
        self.assertNotIn("result: error", saida)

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
