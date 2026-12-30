"""O reconhecedor de verdade com vozes sintéticas: python teste_voz.py

Cada gravação de teste_audio se chama "ação - o que foi dito (voz).wav". Leva
poucos segundos, porque abre o modelo de voz."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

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


class Longa(unittest.TestCase):
    """O que uma pausa já fez transcrever não volta inteiro para o modelo. Aqui o modelo é de mentira: o som é a hora
    de cada amostra, e ele "ouve" as palavras do roteiro que estiverem inteiras no trecho."""

    ROTEIRO = [(0.5 * i, 0.5 * i + 0.4, f"palavra{i}") for i in range(60)]

    def setUp(self):
        self.trechos, self.roteiro, self.no_meio = [], self.ROTEIRO, lambda: None
        self.addCleanup(ouvido.esquece)
        ouvido.esquece()
        remenda = mock.patch.object(ouvido, "_motor", self)
        remenda.start()
        self.addCleanup(remenda.stop)

    def ouve(self, onda):
        self.de, self.ate = onda[0] * 327.68 - 0.01, onda[-1] * 327.68
        self.trechos.append(round(self.ate - self.de))
        self.no_meio()
        return " ".join(p for *_, p in self.palavras())

    def palavras(self):
        return [(a - self.de, b - self.de, p) for a, b, p in self.roteiro if a >= self.de - 0.005 and b <= self.ate + 0.005]

    @staticmethod
    def som(segundos):
        return (np.arange(int(segundos * ouvido.RATE)) // 160 + 1).astype(np.int16).tobytes()

    def dito(self, segundos):
        return " ".join(p for _, b, p in self.ROTEIRO if b <= segundos)

    def test_so_o_trecho_novo_volta_e_nada_se_perde_nem_se_repete(self):
        for segundos in (10, 13, 21, 29):
            self.assertEqual(ouvido.transcreve(self.som(segundos)), self.dito(segundos))
            self.assertEqual(ouvido.duracao, segundos)
        self.assertEqual(self.trechos, [10, 7, 15, 12])

    def test_outra_fala_vai_inteira(self):
        ouvido.transcreve(self.som(10))
        ouvido.transcreve(self.som(13)[320:])
        self.assertEqual(self.trechos, [10, 13])

    def test_fala_curta_nao_e_guardada(self):
        ouvido.transcreve(self.som(7))
        ouvido.transcreve(self.som(12))
        self.assertEqual(self.trechos, [7, 12])

    def test_sem_palavra_igual_vai_inteira(self):
        ouvido.transcreve(self.som(10))
        self.roteiro = [(a, b, f"outra{i}") for i, (a, b, _) in enumerate(self.ROTEIRO)]
        self.assertEqual(ouvido.transcreve(self.som(13)), " ".join(p for _, b, p in self.roteiro if b <= 13))
        self.assertEqual(self.trechos, [10, 7, 13])

    def test_o_que_a_pausa_cortou_nao_volta(self):
        """Nem o que já estava guardado, nem o que o modelo ainda ouvia quando a pessoa pausou."""
        ouvido.transcreve(self.som(10))
        with mock.patch.object(microfone, "mic", microfone.Microfone()):
            microfone.fecha()
        self.assertEqual(ouvido._comeco, (b"", []))
        self.no_meio = ouvido.esquece
        ouvido.transcreve(self.som(13))
        self.assertEqual(ouvido._comeco, (b"", []))
        self.assertEqual(self.trechos, [10, 13])


if __name__ == "__main__":
    unittest.main()
