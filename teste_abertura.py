"""A abertura do programa, sem mostrar janela nem ligar o microfone: python teste_abertura.py"""
import asyncio
import contextlib
import io
import os
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import teste_rapido  # as proibições de lá valem aqui: nada age no computador nem enxerga o Anki aberto  # noqa: F401
import agentes
import microfone
import motores
import ouvido
import rapido

AQUI = Path(__file__).resolve().parent


def em_outro_python(codigo: str) -> list[str]:
    """O que `codigo` escreve em um Python recém-aberto, linha por linha: só nele dá para ver o que cada import traz."""
    p = subprocess.run([sys.executable, "-X", "utf8", "-c", codigo], cwd=AQUI, capture_output=True, text=True, encoding="utf-8", creationflags=agentes.SEM_JANELA)
    if p.returncode:
        raise AssertionError(p.stderr)
    return p.stdout.splitlines()


def ciclo(ordem: list[str], **trocas) -> None:
    """O começo do ciclo, até a hora de escutar: sem voz, sem microfone e sem IA."""
    trocas = {"le_ordem": lambda: (ordem, []), "prepara": lambda motor: None, "comando_chatgpt": lambda: [], "ponte": lambda: None, **trocas}
    with mock.patch.multiple(motores, **trocas), mock.patch.object(ouvido, "carrega"), mock.patch.object(microfone, "prepara"), \
         mock.patch.object(rapido.cli, "main", side_effect=KeyboardInterrupt), contextlib.suppress(KeyboardInterrupt):  # fmt: skip
        rapido.ciclo(True, rapido.Registro(io.StringIO()))


class Ponte(unittest.TestCase):
    """O servidor das duas ferramentas é grande e só o Claude e o Antigravity usam."""

    def test_o_servidor_so_e_carregado_se_for_usado(self):
        grandes = ("mcp", "uvicorn", "starlette", "pydantic", "websockets")
        self.assertEqual(em_outro_python(f"import sys, rapido; print([m for m in {grandes} if m in sys.modules])"), ["[]"])

    def test_com_o_claude_ou_o_antigravity_ele_abre_enquanto_a_voz_carrega(self):
        for ordem, vezes in ((["claude-code:haiku", "chatgpt:a"], 1), (["antigravity:b"], 1), (["chatgpt:a", "claude-code:haiku"], 0)):
            ponte = mock.Mock()
            ciclo(ordem, ponte=ponte)
            self.assertEqual(ponte.call_count, vezes, ordem)

    def ponte(self, servidor):
        with mock.patch.object(agentes.Ponte, "_servidor", servidor):
            return agentes.Ponte()

    def test_criar_nao_espera_e_quem_liga_antes_e_atendido_depois(self):
        """Ligou enquanto o servidor ainda abria: fica na fila, e não é recusado."""
        solta, verdadeiro, codigos = threading.Event(), agentes.Ponte._servidor, []
        p = self.ponte(lambda self: solta.wait(20) and verdadeiro(self))
        self.assertFalse(p.pronta.is_set())

        def liga():
            try:
                urllib.request.urlopen(urllib.request.Request(p.endereco, b"{}", {"Content-Type": "application/json"}), timeout=20)
            except urllib.error.HTTPError as erro:
                codigos.append(erro.code)

        cedo = threading.Thread(target=liga)
        cedo.start()
        cedo.join(0.3)
        self.assertTrue(cedo.is_alive() and not codigos, "ainda na fila")
        solta.set()
        cedo.join(20)
        self.assertEqual(codigos, [401], "sem a senha, a resposta é não")
        p.espera()
        self.assertNotIn("FREEFALL_MCP_TOKEN", os.environ, "a senha não fica onde outro programa possa ler")

    def test_se_o_servidor_nao_abre_a_assinatura_falha_em_vez_de_responder_sem_as_ferramentas(self):
        def quebra(self):
            raise ImportError("faltou um pedaço")

        with mock.patch("builtins.print"):
            p = self.ponte(quebra)
            p.pronta.wait(5)
        claude = agentes.Claude("haiku", p, "claude.exe")
        claude.comando = lambda: self.fail("nem pode abrir o programa")
        fim = asyncio.run(claude.pede("Abra o Word", None))
        self.assertFalse(fim.ok)
        self.assertIn("faltou um pedaço", fim.texto)


if __name__ == "__main__":
    unittest.main()
