"""O ouvido fino com o reconhecedor de verdade e vozes sintéticas: python teste_voz.py

Cada gravação de teste_audio se chama "ação - o que foi dito (voz).wav". Leva
uns 10 s, porque abre o modelo de voz."""
import contextlib
import io
import unittest
from pathlib import Path

import atalhos
import ouvido
from freefall.audio.sources import read_wav

AUDIOS = sorted((Path(__file__).parent / "teste_audio").glob("*.wav"))


class Ouvido(unittest.TestCase):
    def ouve(self, arquivo, lado):
        """A ação do Anki entendida, no modo cuidadoso ("" se nenhuma)."""
        ouvido.frases = lambda: atalhos.frases_do_anki(lado)
        livre = lambda t: atalhos.entende(t, lado, True)  # noqa: E731
        with contextlib.redirect_stdout(io.StringIO()):
            texto = ouvido.transcreve("parakeet:v3", read_wav(str(arquivo))[0], 16000, "pt-BR", livre)
        return (atalhos.entende(texto, lado, True) or ("", ""))[1], texto

    def test_comando_vira_acao_e_ruido_nao(self):
        self.assertGreater(len(AUDIOS), 10)
        for arquivo in AUDIOS:
            acao = arquivo.name.split(" - ")[0]
            with self.subTest(arquivo.name):
                entendida, texto = self.ouve(arquivo, "pergunta" if acao == "mostrar" else "resposta")
                self.assertEqual(entendida, "" if acao == "nada" else acao, texto)


if __name__ == "__main__":
    unittest.main()
