"""A medição dos pedidos (tempos.py): anota só números, nunca uma fala, e nunca atrapalha o pedido."""
import contextlib
import csv
import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import avalia
import motores
import tempos
import teste_abertura
import teste_motores
from benchmarks import sessao
from conversa import conversa


class Medido(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        for nome in ("acabou", "arquivo", "comeco", "sessao", "pedidos"):
            self.addCleanup(setattr, tempos, nome, getattr(tempos, nome))

    def linhas(self):
        with open(self.pasta / "tempos.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))


class Arquivos(Medido):
    def test_desligado_nao_escreve(self):
        tempos.arquivo = None
        tempos.anota(caminho="tela")
        self.assertEqual(os.listdir(self.pasta), [])

    def test_anota_em_ordem_e_continua_o_arquivo_na_vez_seguinte(self):
        for _ in range(2):
            tempos.liga(str(self.pasta))
            tempos.anota(caminho="nota", segundos=2.5)
            tempos.anota(caminho="tela", segundos=9.0)
        linhas = self.linhas()
        self.assertEqual([(li["pedido"], li["caminho"], li["segundos"]) for li in linhas], [("1", "nota", "2.50"), ("2", "tela", "9.00")] * 2)
        self.assertGreater(int(linhas[0]["pop_mb"]), 5)
        self.assertGreater(int(linhas[0]["livre_mb"]), 0)

    def test_erro_ao_medir_nao_chega_ao_pedido(self):
        tempos.liga(str(self.pasta / "nao-existe"))
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            tempos.anota(caminho="tela")
        self.assertIn("FileNotFoundError", saida.getvalue())

    def test_guarda_os_registros_e_tira_so_os_mais_velhos(self):
        for i in range(tempos.GUARDA + 3):
            (self.pasta / "ultimo.log").write_text(str(i), "utf-8")
            os.utime(self.pasta / "ultimo.log", (1_700_000_000 + i * 60,) * 2)
            tempos.guarda_registro(str(self.pasta))
        (self.pasta / "registros" / "meu.txt").write_text("x")
        tempos.guarda_registro(str(self.pasta))  # sem ultimo.log, nada muda
        logs = sorted((self.pasta / "registros").glob("*.log"))
        self.assertEqual([p.read_text("utf-8") for p in logs], [str(i) for i in range(3, tempos.GUARDA + 3)])
        self.assertTrue((self.pasta / "registros" / "meu.txt").exists())
        self.assertFalse((self.pasta / "ultimo.log").exists())


    def test_dois_registros_do_mesmo_segundo_ficam_e_um_preso_nao_impede_a_limpeza(self):
        for i in range(tempos.GUARDA + 4):
            (self.pasta / "ultimo.log").write_text(str(i), "utf-8")
            os.utime(self.pasta / "ultimo.log", (1_700_000_000 + i // 2,) * 2)
            if i == 2:
                preso = open(next((self.pasta / "registros").glob("*_2.log")))
                self.addCleanup(preso.close)
            tempos.guarda_registro(str(self.pasta))
        lidos = [p.read_text("utf-8") for p in sorted((self.pasta / "registros").glob("*.log"))]
        self.assertEqual(lidos, ["1", *map(str, range(4, tempos.GUARDA + 4))])

    def test_quem_baixa_nao_mede_nem_guarda_registro(self):
        for liga in (False, True):
            if liga:
                (self.pasta / "medir.txt").write_text("")
            (self.pasta / "ultimo.log").write_text("antes\n", "utf-8")
            for nome in ("abrir.pyw", "tempos.py"):
                teste_abertura.shutil.copy(teste_abertura.AQUI / nome, self.pasta)
            (self.pasta / "porta.py").write_text("import tempos; print('medindo', tempos.arquivo is not None); 1/0", "utf-8")
            sem_a_trava = "import ctypes, runpy; ctypes.WinDLL = lambda *a, **k: type('', (), {'CreateMutexW': lambda *a: 1}); ctypes.get_last_error = lambda: 0; "
            with self.assertRaises(AssertionError):
                teste_abertura.em_outro_python(sem_a_trava + "runpy.run_path('abrir.pyw', run_name='__main__')", self.pasta)
            texto = (self.pasta / "ultimo.log").read_text("utf-8")
            self.assertTrue(texto.startswith(f"medindo {liga}"), texto)
            self.assertEqual((self.pasta / "registros").exists(), liga)
            self.assertFalse((self.pasta / "tempos.csv").exists())

    def test_desligado_nao_guarda_fala_nem_abre_conexao(self):
        tempos.arquivo = None
        with mock.patch.object(tempos.socket, "create_connection") as abre:
            tempos.calou(1.0)
            tempos.transcreveu(0.2)
            self.assertEqual((tempos.da_fala(0), tempos.rede("claude-code:haiku")), ({}, {}))
        abre.assert_not_called()

    def test_a_espera_antes_do_pedido_conta_uma_vez_so(self):
        tempos.liga(str(self.pasta))
        tempos.transcreveu(0.2)
        tempos.calou(1.0)
        f = tempos.da_fala(tempos.time.monotonic() + 0.5)
        self.assertEqual((f["silencio_s"], f["transcrita_s"]), (1.0, 0.2))
        self.assertAlmostEqual(f["antes_s"], 1.5, 1)
        self.assertEqual(tempos.da_fala(0), {})

    def test_fala_dita_durante_outro_pedido_so_conta_depois_dele(self):
        tempos.liga(str(self.pasta))
        tempos.calou(5.0)
        tempos.anota(caminho="tela")
        self.assertLess(tempos.da_fala(tempos.time.monotonic())["antes_s"], 0.5)

    def test_colunas_antigas_presas_em_outro_programa_nao_se_misturam(self):
        (self.pasta / "tempos.csv").write_text("quando,sessao\n1,2\n", "utf-8")
        with open(self.pasta / "tempos.csv"):
            tempos.liga(str(self.pasta))
        tempos.anota(caminho="nota")
        self.assertEqual((self.pasta / "tempos.csv").read_text("utf-8"), "quando,sessao\n1,2\n")

    def test_resumo_nao_chama_a_ia_de_resto_nem_passa_do_total(self):
        base = dict(quando="2026-01-01 10:00:00", aberto_min="1", motivo="", antes_s="1", segundos="9")
        dito = "\n".join(sessao.resumo([base | dict(caminho="tela", fim="asked", mouse_s="4"), base | dict(caminho="tela", fim="done", ia_s="5", acoes_s="4", mouse_s="3")]))
        self.assertIn("0 interrompidos", dito)
        self.assertIn("45%       9 s  pela tela, sem divisão", dito)
        self.assertEqual(sum(int(x) for x in re.findall(r"(\d+)%  ", dito)), 100)

    def test_rede_lenta_ou_fora_do_ar_nao_segura_o_pedido(self):
        tempos.liga(str(self.pasta))
        for efeito in (lambda *a, **k: tempos.time.sleep(1), OSError):
            with mock.patch.object(tempos.socket, "create_connection", side_effect=efeito):
                antes = tempos.time.monotonic()
                self.assertEqual(tempos.rede("claude-code:haiku"), {})
                self.assertLess(tempos.time.monotonic() - antes, 0.3)

    def test_colunas_antigas_ficam_guardadas_e_o_arquivo_recomeca(self):
        (self.pasta / "tempos.csv").write_text("quando,sessao\n1,2\n", "utf-8")
        tempos.liga(str(self.pasta))
        tempos.anota(caminho="nota")
        self.assertEqual(len(self.linhas()), 1)
        (antigo,) = (self.pasta / "registros").glob("tempos-ate-*.csv")
        self.assertIn("1,2", antigo.read_text("utf-8"))
        tempos.liga(str(self.pasta))
        self.assertEqual(len(self.linhas()), 1, "as mesmas colunas: continua")

    def test_registro_que_nao_da_para_mover_continua_em_vez_de_sumir(self):
        (self.pasta / "medir.txt").write_text("")
        (self.pasta / "registros").write_text("não é pasta")
        (self.pasta / "ultimo.log").write_text("antes\n", "utf-8")
        teste_abertura.shutil.copy(teste_abertura.AQUI / "abrir.pyw", self.pasta)
        teste_abertura.shutil.copy(teste_abertura.AQUI / "tempos.py", self.pasta)
        sem_a_trava = "import ctypes, runpy; ctypes.WinDLL = lambda *a, **k: type('', (), {'CreateMutexW': lambda *a: 1}); ctypes.get_last_error = lambda: 0; "
        with self.assertRaises(AssertionError):
            teste_abertura.em_outro_python(sem_a_trava + "runpy.run_path('abrir.pyw', run_name='__main__')", self.pasta)
        texto = (self.pasta / "ultimo.log").read_text("utf-8")
        self.assertTrue(texto.startswith("antes\n"), texto)
        self.assertIn("No module named 'porta'", texto)


class NoPrograma(Medido):
    """Pelo programa inteiro, com a IA de mentira."""

    setUpClass = classmethod(teste_motores.Fluxo.setUpClass.__func__)
    botoes, ao_fazer, feitas, escreve = [], None, None, None
    linha, roda = teste_motores.Fluxo.linha, teste_motores.Fluxo.roda

    def setUp(self):
        super().setUp()
        conversa.esquece()
        self.addCleanup(conversa.esquece)
        rede = mock.patch.object(tempos.socket, "create_connection")  # teste nenhum sai para a internet
        rede.start()
        self.addCleanup(rede.stop)
        tempos.liga(str(self.pasta))

    def test_sem_ia_anota_so_o_tipo_da_acao(self):
        for deu in (True, False):
            with mock.patch.object(teste_motores.rapido, "_faz", lambda acao, alvo: deu):
                self.assertEqual(teste_motores.rapido.faz("site", "segredo.com"), deu)
        (li,) = self.linhas()
        self.assertEqual((li["caminho"], li["motivo"], li["fim"]), ("local", "site", "done"))
        self.assertNotIn("segredo", (self.pasta / "tempos.csv").read_text("utf-8"))

    def test_as_etapas_da_tela_somam_o_pedido_e_o_resumo_sai(self):
        self.roda("Abra a calculadora", teste_motores.ABRE, foco=teste_motores.BUSCA)
        (li,) = self.linhas()
        etapas = sum(float(li[c]) for c in ("ia_s", "preparo_s", "acoes_s"))
        self.assertGreater(float(li["acoes_s"]), 0)
        self.assertLessEqual(etapas, float(li["segundos"]) + 0.05)
        saida = io.StringIO()
        with mock.patch.object(sessao, "ARQUIVO", self.pasta / "tempos.csv"), contextlib.redirect_stdout(saida):
            self.assertEqual(sessao.main(), 0)
        self.assertIn("pela tela", saida.getvalue())

    def test_pedido_pela_tela_sem_nenhuma_fala_no_arquivo(self):
        conversa.anota("segredo falado antes", "resposta secreta")
        self.roda("Abra a calculadora", teste_motores.ABRE, foco=teste_motores.BUSCA)
        (li,) = self.linhas()
        self.assertEqual((li["caminho"], li["fim"], li["trocas"], li["regras"]), ("tela", "done", "1", "0"))
        self.assertGreater(int(li["letras"]), 20)
        self.assertGreater(float(li["segundos"]), 0)
        texto = (self.pasta / "tempos.csv").read_text("utf-8").lower()
        for fala in ("calculadora", "segredo", "secreta"):
            self.assertNotIn(fala, texto)

    def test_atalho_e_nota_e_a_espera_pela_ia_conta(self):
        async def atalho(cerebro, pedido):
            await cerebro.escreve("x")
            return motores.RunResult("done", summary="Bom.")

        async def demora(cerebro, texto):
            await motores.asyncio.sleep(0.2)

        with mock.patch.object(motores, "atalho", atalho), mock.patch.object(motores.Cerebro, "_escreve", demora):
            self.roda("Ceftriaxona")
        (li,) = self.linhas()
        self.assertEqual((li["caminho"], li["motivo"], li["fim"]), ("nota", "", "done"))
        self.assertGreaterEqual(float(li["ia_s"]), 0.18)

    def test_a_espera_pelo_mouse_conta_em_toda_assinatura(self):
        async def espera(cerebro, inicio):
            await motores.asyncio.sleep(0.2)

        for chatgpt in (False, True):
            with mock.patch.object(motores.Brain, "_after_interrupt", espera):
                async def pede(cerebro):
                    await cerebro._after_interrupt(0)
                original = motores.Cerebro._faz

                async def faz(cerebro, pedido):
                    await pede(cerebro)
                    return await original(cerebro, pedido)

                with mock.patch.object(motores.Cerebro, "_faz", faz):
                    self.roda("Abra a calculadora", teste_motores.ABRE, foco=teste_motores.BUSCA, chatgpt=chatgpt)
            self.assertGreaterEqual(float(self.linhas()[-1]["mouse_s"]), 0.18, chatgpt)

    def test_motivo_diz_o_que_impediu(self):
        cerebro, conta = teste_motores.NS(cfg=teste_motores.NS(dry_run=False)), lambda: motores.asyncio.run(avalia.corrige(cerebro, "Ceftriaxona", None, None, None, False))
        conta()
        self.assertEqual(avalia.motivo, "sem regra")
        conversa.anota("Quando eu responder, dá a nota", "Combinado")
        with mock.patch.object(avalia.anki, "na_frente", lambda: False):
            conta()
        self.assertEqual(avalia.motivo, "fora do Anki")
        with mock.patch.object(avalia.anki, "na_frente", lambda: 1 / 0), self.assertRaises(ZeroDivisionError):
            conta()
        self.assertEqual(avalia.motivo, "erro")

    def test_uma_regra_com_outra_acao_aparece_como_motivo(self):
        """A suspeita principal: depois dela, todo cartão vai pela tela."""
        for regra, motivo in (("Quando eu responder, dá a nota", "sem texto"), ("Quando eu errar, abre o PubMed", "regra")):
            conversa.anota(regra, "Combinado")
            tela = teste_motores.NS(lado=lambda: "pergunta")
            with mock.patch.object(avalia.anki, "na_frente", lambda: True), mock.patch.object(avalia.anki, "dois_lados", lambda: ((1, 0), "p", "")):
                cerebro = teste_motores.NS(cfg=teste_motores.NS(dry_run=False))
                avalia.agentes.ligeiro.set()
                self.addCleanup(avalia.agentes.ligeiro.clear)
                self.assertIsNone(motores.asyncio.run(avalia.corrige(cerebro, "Ceftriaxona", tela, None, None, False)))
            self.assertEqual(avalia.motivo, motivo)


if __name__ == "__main__":
    unittest.main()
