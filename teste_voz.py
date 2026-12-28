"""O reconhecedor de verdade com vozes sintéticas: python teste_voz.py

Cada gravação de teste_audio se chama "ação - o que foi dito (voz).wav". Leva
poucos segundos, porque abre o modelo de voz."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import atalhos
import microfone
import ouvido
import teste_microfone as som
from freefall.audio.sources import read_wav

AUDIOS = sorted((Path(__file__).parent / "teste_audio").glob("*.wav"))


class Ouvido(unittest.TestCase):
    def test_comando_vira_acao_e_ruido_nao(self):
        self.assertGreater(len(AUDIOS), 10)
        for arquivo in AUDIOS:
            acao = arquivo.name.split(" - ")[0]
            lado = "pergunta" if acao == "mostrar" else "resposta"
            with self.subTest(arquivo.name):
                texto = ouvido.transcreve(*read_wav(str(arquivo)))
                entendida = atalhos.entende(texto, lado, True) or ("", "")
                self.assertEqual(entendida[1] if entendida[0] == "anki" else "", "" if acao == "nada" else acao, texto)
        self.assertIsInstance(ouvido._motor, ouvido.Cohere, "usou a reserva")

    def test_comandos_com_o_som_amplificado_do_lark(self):
        """Do som como o Windows entrega até a ação, com o ruído da sala."""
        microfone.prepara()
        for nome, lado in (("mostrar - mostrar resposta (fa).wav", "pergunta"), ("bom - clica em bom (f3).wav", "resposta"),
                           ("errei - clicar em errei (f3).wav", "resposta"), ("difícil - difícil (al).wav", "resposta")):  # fmt: skip
            aparelho, textos = microfone.Microfone(), []
            som.recebe(aparelho, som.cena(4, (1.5, som.fala(nome, 0))))
            with mock.patch.object(microfone, "ESPERA_S", 0.5):  # aqui ninguém adianta a transcrição para decidir quanto esperar
                for pcm, microfone.ouvinte.ganho in aparelho.fila:
                    textos += [ouvido.transcreve(e.pcm) for e in microfone.ouvinte.feed(pcm, emit_speech=False) if e.kind == "end"]
            with self.subTest(nome):
                self.assertEqual([atalhos.entende(t, lado, True) for t in textos], [("anki", nome.split(" - ")[0])], textos)

    def test_silencio_e_som_curto_demais(self):
        self.assertEqual(ouvido.transcreve(b"\0\0" * 500), "")
        self.assertEqual(ouvido.transcreve(b""), "")

    def test_arruma_o_texto(self):
        for ouvi, fica in {
            '"Abre o git hub."': "Abre o GitHub.", "Open cloud code": "Open Claude Code", "ご視聴ありがとう": "", "Да.": "", "Abre o Ankey": "Abre o Anki",
            "Dose de 2 µg/kg, 1ª opção": "Dose de 2 µg/kg, 1ª opção", "Hiperποτασimmία e acidose": "Hiperpotasimmia e acidose",
            "β-bloqueador, 5 μg, γGT, TNFα": "β-bloqueador, 5 μg, γGT, TNFα", "ποτάσσιο": "potassio", "Abre o Google Cromo": "Abre o Google Chrome",
        }.items():  # fmt: skip
            self.assertEqual(ouvido.arruma(ouvi), fica)

    def test_so_traz_o_arquivo_certo(self):
        """Um arquivo trocado na pasta do BUA Dive não vem para cá."""
        with tempfile.TemporaryDirectory() as d:
            origem, pasta = Path(d, "a"), Path(d, "b")
            origem.mkdir()
            (origem / "x.dll").write_bytes(b"oi")
            certo = "d0966a78bb3a5b9b09fd80bd5a0ed40a3d10a51c8bbd1d9a7d3ed8a1b0f3a1c7"
            with self.assertRaises(OSError):
                ouvido.traz(origem, pasta, {"x.dll": certo})
            self.assertFalse((pasta / "x.dll").exists())
            import hashlib

            ouvido.traz(origem, pasta, {"x.dll": hashlib.sha256(b"oi").hexdigest()})
            self.assertEqual((pasta / "x.dll").read_bytes(), b"oi")

    def test_sem_o_motor_novo_usa_o_do_freefall(self):
        with mock.patch.object(ouvido, "_motor", None), mock.patch.object(ouvido, "Cohere", side_effect=OSError("faltou")), \
             mock.patch.object(ouvido, "Reserva", lambda: "reserva"), mock.patch("builtins.print"):  # fmt: skip
            ouvido.carrega()
            self.assertEqual(ouvido._motor, "reserva")


if __name__ == "__main__":
    unittest.main()
