"""Regras do pop-up, sem rede, sem tela e sem mexer no mouse: python teste_rapido.py"""
import asyncio
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import agentes
import confianca
import juizo
import rapido
from freefall.commands import parse_line
from olho import Alvo

CTRL = rapido.TECLAS["ctrl direito"]
PEDIDOS = """Abra a calculadora.|Pesquisa aí o clima de Salvador.|Aumenta o volume.|Fecha essa janela.|Freefall, abre o Chrome.
Free fall, apaga a luz|O que é isso na minha tela?|Rola a página pra baixo.|Você pode abrir o Obsidian?|Então, por favor, abre o Anki.
Tá bom. Agora fecha a janela.|Manda mensagem pra Ana no WhatsApp.|Mande um e-mail para o professor.|Quero ver um vídeo no YouTube.
Escreve um resumo sobre dengue.|Apaga esse arquivo.|Que horas são?|Diminui o brilho.|Toca Legião Urbana.|Entra no site da USP
Me mostra as fotos de ontem|Dá pra abrir o Word?|Tira um print da tela|Procura uma receita de café|Clica em salvar"""
CONVERSAS = """Você vai almoçar que horas hoje?|Mãe, já tô indo.|O paciente chegou com dor torácica há duas horas.
Abre a porta pra mim, por favor.|Apaga a luz aí.|Então eu falei pra ela que não dava.|Manda um abraço pra sua família.
Fecha a janela que tá chovendo.|Boa noite, no jornal de hoje você vai ver.|Pega a água pra mim.|Tá bom, tchau.
Liga pra minha mãe depois.|Vi o filme Freefall ontem|Passa o sal, por favor.|Vai lá e me espera.|E aí, beleza?
Eu abri o arquivo ontem e não gostei.|Aumenta o ar, tá quente.|Ele mandou mensagem pra mim no WhatsApp."""


def frases(bloco):
    return [f for f in bloco.replace("\n", "|").split("|") if f]


def alvo(nome="", tipo="botão", programa="chrome.exe", **k):
    return Alvo(nome, tipo, k.pop("senha", False), programa, **k)


def motivo(linha, onde, pedido="Abra o site", **k):
    return juizo.motivo(parse_line(linha), onde, pedido, **k)


class Fala(unittest.TestCase):
    def test_pedido_sim_conversa_nao(self):
        for f in frases(PEDIDOS):
            self.assertTrue(juizo.e_pedido(f), f)
        for f in frases(CONVERSAS):
            self.assertFalse(juizo.e_pedido(f), f)

    def test_conversa_e_frase_pela_metade_nao_viram_pedido(self):
        for texto, metade, vale in (("Abra o Chrome", False, 1.0), ("Abra o Chrome", True, 0.0), ("Já tô indo", False, 0.0)):
            self.assertEqual(asyncio.run(rapido.dirigida(None, texto, metade))[0], vale, texto)


class Autorizacao(unittest.TestCase):
    MENSAGEM = alvo("Digite uma mensagem", "campo", "whatsapp.exe")
    BUSCA = alvo("Caixa de pesquisa", "campo", "searchhost.exe")
    ARQUIVO = alvo("prova.docx", "item de lista", "explorer.exe")

    def test_abrir_programa_e_navegar_nao_pergunta(self):
        for linha, onde in (
            ("press return", self.BUSCA), ('type "calculadora"', self.BUSCA), ("press win", None), ("press return", None),
            ("click 5 5", alvo("Cancelar")), ("double 5 5", self.ARQUIVO), ("click 5 5", alvo("Como remover manchas", "link")),
            ("press return", alvo("Barra de endereço e de pesquisa", "campo")), ('type "bom dia, Ana"', self.MENSAGEM),
            ("press return", alvo("Editor de texto", "documento", "notepad.exe", grande=True)),
            ("press del", alvo("Editor de texto", "documento", "notepad.exe", grande=True)),
        ):  # fmt: skip
            self.assertEqual(motivo(linha, onde), "", (linha, onde))

    def test_enviar_apagar_pagar_e_senha_perguntam_em_qualquer_pedido(self):
        for linha, onde in (
            ("click 5 5", alvo("Enviar")), ("click 5 5", alvo("Enviar", "texto")), ("click 5 5", alvo("Excluir conversa")),
            ("click 5 5", alvo("Excluir", "item de menu", "explorer.exe")), ("click 5 5", alvo("Pagar agora")),
            ("press return", self.MENSAGEM), ("press return", alvo("Enviar")), ('type "oi\\n"', self.MENSAGEM),
            ("press return", alvo("Nome", "campo")), ("press space", alvo("Excluir")), ("press ctrl+return", alvo("Texto", "campo")),
            ("press del", self.ARQUIVO), ("press shift+del", self.ARQUIVO), ("press del", None), ("drag 1 1 5 5", alvo("Lixeira", "item de lista")),
            ("press return", alvo("PowerShell", "documento", "windowsterminal.exe")), ('type "x"', alvo("Senha", "campo", senha=True)),
        ):  # fmt: skip
            self.assertTrue(motivo(linha, onde), (linha, onde))

    def test_sem_saber_onde_so_pergunta_em_pedido_sensivel_ou_depois_de_escrever(self):
        pagina = alvo("WhatsApp Web", "documento", grande=True)
        for onde in (None, pagina, alvo("", "painel")):
            self.assertEqual(motivo("click 5 5", onde), "", onde)
            self.assertTrue(motivo("click 5 5", onde, "Mande mensagem para a Ana"), onde)
            self.assertTrue(motivo("click 5 5", onde, digitou=True), onde)
        self.assertTrue(motivo('type "#"', pagina, "Apague esse e-mail"))

    def test_janela_executar_so_aceita_nome_simples(self):
        executar = alvo("Abrir:", "campo", "explorer.exe")
        self.assertEqual(motivo("press return", executar, digitado="calc"), "")
        self.assertTrue(motivo("press return", executar, digitado="cmd /c del /q C:\\x"))


class Popup(unittest.TestCase):
    def setUp(self):
        for e in (rapido.pausado, rapido.autorizado, rapido.trocou):
            e.clear()
            self.addCleanup(e.clear)
        self.addCleanup(setattr, rapido, "cerebro", None)
        self.addCleanup(setattr, rapido, "pendente", "")
        self.avisos()

    def avisos(self):
        lista = []
        while not rapido.avisos.empty():
            lista.append(rapido.avisos.get())
        return lista

    def cerebro(self, task=None, **k):
        async def nada():
            pass

        base = dict(task=task, transcript=[], confirmed=[], killswitch=rapido.safety.KillSwitch(), liberado=None, pergunta="",
                    agente=None, aquece=lambda: None, esfria=nada)  # fmt: skip
        return NS(**{**base, **k})

    def pergunta(self, durante=None, **k):
        rapido.cerebro = self.cerebro("Mande mensagem", pergunta='clicar em "Enviar"', **k)

        async def roda():
            t = asyncio.create_task(rapido.confirma("cmd", NS(reason="risk 1.00", action="confirm", force=False)))
            await asyncio.sleep(0.1)
            if durante:
                durante()
            return await t

        with mock.patch.object(rapido.winsound, "Beep"), mock.patch.object(rapido, "ESPERA_AUTORIZACAO_S", 0.3):
            return asyncio.run(roda())

    def test_tecla_autoriza_e_silencio_recusa(self):
        self.assertTrue(self.pergunta(rapido.tecla_tocada))
        self.assertIn(("pergunta", 'clicar em "Enviar"'), self.avisos())
        self.assertFalse(rapido.pausado.is_set())
        rapido.autorizado.set()  # toque antigo não vale
        self.assertFalse(self.pergunta())

    def test_acao_conferida_nao_pergunta(self):
        self.assertTrue(self.pergunta(liberado="cmd"))
        self.assertFalse(self.pergunta(liberado="outro comando"))

    def test_agente_nao_autoriza_a_si_mesmo(self):
        t = rapido.Toque(CTRL, rapido.tecla_tocada)
        self.assertFalse(self.pergunta(lambda: (t.evento(True, CTRL, 0x10, 0), t.evento(False, CTRL, 0x10, 0.1))))

    def test_so_toque_curto_e_sozinho_conta(self):
        n = []
        t = rapido.Toque(CTRL, lambda: n.append(1))
        t.evento(True, CTRL, 0, 0), t.evento(True, CTRL, 0, 0.3), t.evento(False, CTRL, 0, 0.4)
        self.assertEqual(len(n), 1)
        t.evento(True, CTRL, 0, 1), t.evento(True, 0x43, 0, 1.1), t.evento(False, 0x43, 0, 1.2), t.evento(False, CTRL, 0, 1.3)
        t.evento(True, CTRL, 0, 2), t.evento(False, CTRL, 0, 4)
        self.assertEqual(len(n), 1)

    def ouve(self, durante):
        async def nunca(*a):
            await asyncio.sleep(60)

        b = self.cerebro()

        async def roda():
            t = asyncio.create_task(rapido.voz_continua(None, None, None, b, None))
            await asyncio.sleep(0.1)
            durante()
            return await asyncio.wait_for(t, 1)

        with mock.patch.object(rapido, "_voz_original", nunca):
            return b, asyncio.run(roda())

    def test_pausa_e_troca_param_de_ouvir(self):
        b, texto = self.ouve(rapido.tecla_tocada)
        self.assertTrue(texto is None and rapido.pausado.is_set() and b.killswitch.stopped)
        rapido.pausado.clear()
        self.assertIsNone(self.ouve(rapido.trocou.set)[1])

    def test_pedido_pendente_nao_precisa_ser_repetido(self):
        rapido.pendente = "Abra o Chrome"
        self.assertEqual(self.ouve(lambda: None)[1], "Abra o Chrome")
        self.assertEqual(rapido.pendente, "")

    def ciclos(self, *rodadas, ordem=("chatgpt:a", "claude-code:b")):
        """Cada rodada: (erro, ações já feitas). Devolve (motor, pendente) de cada uma."""
        vistos, registro = [], rapido.Registro(io.StringIO())

        def main(argv):
            vistos.append((argv[argv.index("--provider") + 1], rapido.pendente))
            if len(vistos) > len(rodadas):
                raise KeyboardInterrupt
            erro, feitas = rodadas[len(vistos) - 1]
            rapido.cerebro = self.cerebro("Abra o Chrome", confirmed=feitas)
            registro.write(f"[ 1.0] result: error after 1 turn(s) [{erro}]\n" if erro else "[ 1.0] result: done after 1 turn(s)\n")
            return 1 if erro else 0

        with mock.patch.multiple(rapido.motores, prepara=lambda m: None, le_ordem=lambda: list(ordem), comando_chatgpt=lambda: []), \
             mock.patch.object(rapido.cli, "main", main), mock.patch.object(rapido.local_speech, "_run"), \
             mock.patch.object(rapido.trocou, "wait"), self.assertRaises(KeyboardInterrupt):  # fmt: skip
            rapido.ciclo(True, registro)
        return vistos

    def test_falhou_antes_de_agir_repete_com_a_proxima(self):
        self.assertEqual(self.ciclos(("usage limit", [])), [("chatgpt:a", ""), ("claude-code:b", "Abra o Chrome")])
        self.assertIn(("fala", "ChatGPT chegou no limite do plano. Agora uso: Claude."), self.avisos())

    def test_falhou_no_meio_nao_repete_sozinho(self):
        self.assertEqual(self.ciclos(("caiu", ["press win (ok)"])), [("chatgpt:a", ""), ("claude-code:b", "")])

    def test_sem_falha_fica_na_mesma_e_todas_falhando_nao_insiste(self):
        self.assertEqual([m for m, _ in self.ciclos(("", []), ("", []))], ["chatgpt:a"] * 3)
        self.assertEqual(self.ciclos(("x", []), ("x", []))[-1], ("chatgpt:a", ""))
        self.assertIn("erro", [a for a, _ in self.avisos()])

    def test_clique_no_nome_troca_e_lembra(self):
        rapido.rodizio = rapido.Rodizio(["chatgpt:a", "claude-code:b", "antigravity:c"])
        self.addCleanup(setattr, rapido, "rodizio", None)
        with mock.patch.object(rapido.motores, "salva_ordem") as salva:
            rapido.troca_motor()
        salva.assert_called_once_with(["claude-code:b", "antigravity:c", "chatgpt:a"])
        self.assertTrue(rapido.trocou.is_set())

    def test_explica_por_que_falhou(self):
        for erro, texto in (
            ("You've hit your session limit", "chegou no limite do plano"), ("RESOURCE_EXHAUSTED: quota", "chegou no limite do plano"),
            ("the Codex CLI is not signed in", "precisa entrar na conta de novo"), ("Not logged in · Please run /login", "precisa entrar na conta de novo"),
            ("the Codex turn took longer than 20 s", "demorou demais"), ("caiu", "falhou"),
        ):  # fmt: skip
            self.assertEqual(rapido.porque(erro), texto, erro)

    def test_registro_le_resultado(self):
        r = rapido.Registro(io.StringIO())
        r.write("[ 2.0] result: done after 1 turn(s): IGNORADO\n[ 2.0] resu")
        r.write("lt: stopped after 1 turn(s)\n")
        self.assertEqual(self.avisos(), [("resultado", "ignorado"), ("resultado", "stopped")])
        self.assertEqual(r.erro, "")


class Contencao(unittest.TestCase):
    """O que Claude e Antigravity podem fazer fora das duas ferramentas: nada."""

    def test_antigravity_so_usa_as_duas_ferramentas_e_as_proprias_imagens(self):
        g = agentes.GUARDADOS / "sessao1"
        mcp = lambda s, f: {"name": "call_mcp_tool", "args": {"ServerName": s, "ToolName": f}}  # noqa: E731
        le = lambda c: {"name": "read_file", "args": {"AbsolutePath": str(c)}}  # noqa: E731
        for c in (mcp("computador", "executar"), mcp("computador_9f2c", "ver_tela"), le(g / ".system_generated" / "media_0.jpg")):
            self.assertTrue(agentes.permitida(c, g), c)
        for c in (mcp("anki", "delete_notes"), mcp("computador", "outra"), mcp("computadores", "executar"), {"name": "run_command"},
                  {"name": "write_file", "args": {"Path": str(g / "x")}}, le(Path.home() / "Documents" / "x.txt"), le(g / ".." / "outra" / "x.jpg"),
                  {"name": "read_file", "args": {}}, {}):  # fmt: skip
            self.assertFalse(agentes.permitida(c, g), c)
        opcoes = [{"optionId": "s", "kind": "allow_once"}, {"optionId": "sempre", "kind": "allow_always"}, {"optionId": "n", "kind": "reject_once"}]
        for c, escolha in ((mcp("computador", "executar"), "s"), ({"name": "run_command"}, "n")):
            self.assertEqual(agentes.permissao({"toolCall": c, "options": opcoes}, g)["optionId"], escolha)

    def test_claude_sem_ferramentas_proprias_e_sem_senha_exposta(self):
        with tempfile.TemporaryDirectory() as d:
            c = agentes.Claude("haiku", NS(endereco="http://127.0.0.1:1/mcp", senha="SEGREDO"), "claude.exe")
            c.pasta = Path(d)
            argv, extra = c.comando()
            self.assertEqual(argv[argv.index("--tools") + 1], "")
            self.assertIn("--strict-mcp-config", argv)
            self.assertFalse([a for a in argv if "skip-permissions" in a])
            self.assertNotIn("SEGREDO", " ".join(argv) + "".join(f.read_text("utf-8") for f in c.pasta.iterdir()))
            self.assertEqual(extra, {"FREEFALL_PONTE": "SEGREDO"})

    def test_ponte_exige_senha_e_so_age_durante_a_tarefa(self):
        p = agentes.Ponte()

        def chama(senha):
            corpo = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "executar", "arguments": {"commands": ["press win"]}}}
            cabecas = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": f"Bearer {senha}"}
            for _ in range(50):
                try:
                    return urllib.request.urlopen(urllib.request.Request(p.endereco, json.dumps(corpo).encode(), cabecas), timeout=5).read().decode()
                except urllib.error.HTTPError as e:
                    return e.code
                except OSError:
                    asyncio.run(asyncio.sleep(0.1))

        self.assertEqual(chama("errada" * 11), 401)
        self.assertIn("Nenhuma tarefa em andamento", chama(p.senha))


class Confianca(unittest.TestCase):
    """O programa só roda se ninguém além da pessoa puder trocá-lo."""

    def test_permissoes_do_arquivo_e_da_pasta(self):
        confianca.instala()
        d = Path(tempfile.mkdtemp(dir=rapido.AQUI))
        self.addCleanup(shutil.rmtree, d)
        f = d / "x.exe"
        icacls = lambda alvo, *a: subprocess.run(["icacls", str(alvo), *a], capture_output=True, check=True)  # noqa: E731
        icacls(d, "/inheritance:r", "/grant:r", f"*{confianca._eu()}:(OI)(CI)(F)", "*S-1-5-18:(OI)(CI)(F)")
        f.write_bytes(b"MZ")
        aceita = lambda: bool(confianca.chatgpt.trusted_executable(f))  # noqa: E731
        self.assertTrue(aceita())
        icacls(f, "/grant", "*S-1-1-0:(RX)")
        self.assertTrue(aceita(), "todos podem ler")
        icacls(f, "/grant", "*S-1-1-0:(M)")
        self.assertFalse(aceita(), "todos podem alterar o arquivo")
        icacls(f, "/remove", "*S-1-1-0")
        self.assertTrue(aceita())
        icacls(d, "/grant", "*S-1-5-32-545:(M)")
        self.assertFalse(aceita(), "outros usuários podem alterar a pasta")


if __name__ == "__main__":
    unittest.main()
