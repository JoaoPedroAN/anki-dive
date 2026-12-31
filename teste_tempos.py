"""A medição dos pedidos (tempos.py): anota só números, nunca uma fala, e nunca atrapalha o pedido."""
import contextlib
import csv
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import avalia
import motores
import tempos
import teste_motores
from conversa import conversa


class Medido(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        for nome in ("arquivo", "comeco", "sessao", "pedidos"):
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


class NoPrograma(Medido):
    """Pelo programa inteiro, com a IA de mentira."""

    setUpClass = classmethod(teste_motores.Fluxo.setUpClass.__func__)
    botoes, ao_fazer, feitas, escreve = [], None, None, None
    linha, roda = teste_motores.Fluxo.linha, teste_motores.Fluxo.roda

    def setUp(self):
        super().setUp()
        conversa.esquece()
        self.addCleanup(conversa.esquece)
        tempos.liga(str(self.pasta))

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
