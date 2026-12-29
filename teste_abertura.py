"""A abertura do programa, sem mostrar janela nem ligar o microfone: python teste_abertura.py"""
import asyncio
import builtins
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import win32crypt

import teste_rapido  # as proibições de lá valem aqui: nada age no computador nem enxerga o Anki aberto  # noqa: F401
import abrir
import agentes
import microfone
import motores
import ouvido
import rapido

AQUI = Path(__file__).resolve().parent
POWERSHELL = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass"]


def roda(*linha: str, pasta: Path = AQUI) -> str:
    """O que o programa escreve. Não abre janela."""
    p = subprocess.run(linha, cwd=pasta, capture_output=True, text=True, encoding="utf-8", creationflags=agentes.SEM_JANELA)
    if p.returncode:
        raise AssertionError(p.stderr)
    return p.stdout


def em_outro_python(codigo: str, pasta: Path = AQUI) -> list[str]:
    """O que `codigo` escreve em um Python recém-aberto, linha por linha: só nele dá para ver o que cada import traz."""
    return roda(sys.executable, "-X", "utf8", "-c", codigo, pasta=pasta).splitlines()


class EmPastaVazia(unittest.TestCase):
    """Os arquivos da pessoa (motor.txt, chave.dat, ajustes.json e ultimo.log) nunca são os de verdade."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.pasta, antes = Path(pasta.name), os.getcwd()
        os.chdir(self.pasta)
        self.addCleanup(pasta.cleanup)
        self.addCleanup(os.chdir, antes)
        for troca in (mock.patch.object(abrir, "AQUI", pasta.name), mock.patch.dict(os.environ)):
            troca.start()
            self.addCleanup(troca.stop)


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
        p = self.ponte(lambda self: solta.wait(60) and verdadeiro(self))
        self.assertFalse(p.pronta.is_set())

        def liga():
            try:
                urllib.request.urlopen(urllib.request.Request(p.endereco, b"{}", {"Content-Type": "application/json"}), timeout=60)
            except urllib.error.HTTPError as erro:
                codigos.append(erro.code)

        cedo = threading.Thread(target=liga)
        cedo.start()
        cedo.join(0.3)
        self.assertTrue(cedo.is_alive() and not codigos, "ainda na fila")
        solta.set()
        cedo.join(60)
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


class Chave(EmPastaVazia):
    """A do Gemini. Aqui ela é sempre inventada."""

    CHAVE = "chave-inventada-ção-123"

    def setUp(self):
        super().setUp()
        os.environ.pop("GEMINI_API_KEY", None)
        self.guarda(self.CHAVE.encode("utf-16-le"))

    def guarda(self, conteudo: bytes) -> None:
        (self.pasta / "chave.dat").write_text(win32crypt.CryptProtectData(conteudo, None, None, None, None, 0).hex() + "\n", "ascii")

    def abre(self, motor: str) -> str | None:
        (self.pasta / "motor.txt").write_text(motor, "utf-8-sig")
        abrir.chave_do_gemini()
        return os.environ.pop("GEMINI_API_KEY", None)

    def test_so_abre_se_o_gemini_estiver_na_lista(self):
        for motor in ("gemini:flash\n", "chatgpt:a\n  Gemini:flash\n- claude-code:b\n"):
            self.assertEqual(self.abre(motor), self.CHAVE, motor)
        arquivos, abre = [], builtins.open
        with mock.patch.object(builtins, "open", lambda nome, *a, **k: (arquivos.append(nome), abre(nome, *a, **k))[1]):
            for motor in ("", "chatgpt:a\n", "chatgpt:a\n- gemini:flash\n"):
                self.assertIsNone(self.abre(motor), motor)
        self.assertEqual(set(arquivos), {"motor.txt"}, "sem uso, o arquivo da chave nem é lido")

    def test_abre_o_que_o_configurar_chave_guarda(self):
        linha = next(li for li in (AQUI / "configurar-chave.ps1").read_text("utf-8-sig").splitlines() if "chave.dat" in li and "ConvertFrom-SecureString" in li)
        (self.pasta / "chave.dat").unlink()
        roda(*POWERSHELL, "-Command", f"$chave = 'chave-inventada-456'; {linha}", pasta=self.pasta)
        self.assertEqual(self.abre("gemini:flash"), "chave-inventada-456")

    def test_com_defeito_o_programa_abre_e_a_chave_nao_vai_para_o_registro(self):
        (self.pasta / "motor.txt").write_text("gemini:flash", "utf-8")
        for defeito in (lambda: self.guarda(b"abc" + b"\x00\xdc" * 3), lambda: (self.pasta / "chave.dat").write_text("isto não é a chave", "utf-8"), (self.pasta / "chave.dat").unlink):
            defeito()
            with contextlib.redirect_stdout(io.StringIO()) as registro:
                self.assertIsNone(self.abre("gemini:flash"))
            self.assertNotRegex(registro.getvalue(), "abc|isto|xdc")


class Entrada(EmPastaVazia):
    def abre(self, ja_aberto: bool = False, **rapido_) -> tuple[int, list]:
        """`abrir.main` com um rapido.py de mentira. A trava de verdade é a do pop-up que a pessoa pode estar usando."""
        avisos = []
        windows = NS(WinDLL=lambda *a, **k: NS(CreateMutexW=lambda *a: 1), get_last_error=lambda: 183 if ja_aberto else 0,
                     windll=NS(user32=NS(MessageBoxW=lambda *a: avisos.append(a[1]))))  # fmt: skip
        with mock.patch.object(abrir, "ctypes", windows), mock.patch.dict(sys.modules, rapido=NS(**rapido_)), mock.patch.multiple(sys, stdout=None, stderr=None):
            try:  # sem saída nenhuma, como o Windows abre um programa sem console
                return abrir.main(), avisos
            finally:
                if sys.stdout:
                    sys.stdout.close()

    def test_o_que_for_escrito_vai_para_o_registro(self):
        self.abre(main=lambda: print("ação"))
        self.assertEqual((self.pasta / "ultimo.log").read_text("utf-8"), "ação\n")

    def test_aberto_duas_vezes_avisa_e_nao_apaga_o_registro_do_primeiro(self):
        (self.pasta / "ultimo.log").write_text("o que o primeiro escreveu", "utf-8")
        codigo, avisos = self.abre(ja_aberto=True, main=lambda: self.fail("abriu de novo"))
        self.assertEqual((codigo, len(avisos)), (1, 1))
        self.assertEqual((self.pasta / "ultimo.log").read_text("utf-8"), "o que o primeiro escreveu")

    def test_um_erro_ao_abrir_fica_no_registro(self):
        """Antes ele ia para um console que ninguém vê."""
        shutil.copy(AQUI / "abrir.pyw", self.pasta)
        sem_a_trava = "import ctypes, runpy; ctypes.WinDLL = lambda *a, **k: type('', (), {'CreateMutexW': lambda *a: 1}); ctypes.get_last_error = lambda: 0; "
        with self.assertRaises(AssertionError):
            em_outro_python(sem_a_trava + "runpy.run_path('abrir.pyw', run_name='__main__')", self.pasta)
        self.assertIn("No module named 'rapido'", (self.pasta / "ultimo.log").read_text("utf-8"))

    def test_o_numpy_nao_reserva_memoria_a_toa_e_ninguem_herda_o_aviso(self):
        """Eram 247 dos 374 MB do programa."""
        codigo = """
            import ctypes, os, subprocess, sys
            sys.path.append({aqui!r})
            import abrir
            class Memoria(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_ulong), ("faltas", ctypes.c_ulong), *((n, ctypes.c_size_t) for n in ("pico", "uso", "a", "b", "c", "d", "privada", "pico_privada"))]
            def privada():
                m = Memoria(ctypes.sizeof(Memoria))
                ctypes.WinDLL("psapi").GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(m), m.cb)
                return m.privada / 1e6
            antes = privada()
            {mexe}
            assert "numpy" not in sys.modules
            abrir.numpy_em_uma_linha()
            print(sys.modules["numpy"].ones(3).sum() == 3 and privada() - antes < 60)
            print(subprocess.run("cmd /c echo %OPENBLAS_NUM_THREADS%", capture_output=True, text=True, creationflags=0x08000000).stdout.strip())
        """
        for mexe, herda in (("pass", "%OPENBLAS_NUM_THREADS%"), ("os.environ['OPENBLAS_NUM_THREADS'] = '6'", "6")):
            self.assertEqual(em_outro_python(textwrap.dedent(codigo.format(aqui=str(AQUI), mexe=mexe)), self.pasta), ["True", herda])

    def test_falar_ps1_abre_a_mesma_entrada(self):
        fala = (AQUI / "falar.ps1").read_text("utf-8-sig")
        self.assertIn("\\.venv\\Scripts\\python.exe", fala)
        (self.pasta / "falar.ps1").write_text(fala.replace("$PSScriptRoot\\.venv\\Scripts\\python.exe", sys.executable), "utf-8-sig")
        (self.pasta / "abrir.pyw").write_text("import sys; print(sys.argv[1:], sys.flags.utf8_mode, 'ação')", "utf-8")
        for opcoes, esperado in (([], "[] 1 ação"), (["-Real"], "['--real'] 1 ação"), (["-Real", "-Pausado"], "['--real', '--pausado'] 1 ação")):
            self.assertEqual(roda(*POWERSHELL, "-File", str(self.pasta / "falar.ps1"), *opcoes).strip(), esperado)

    def test_o_programa_nunca_e_carregado_duas_vezes(self):
        """Uma vez como programa e outra como módulo seriam dois pop-ups, cada um com a sua pausa."""
        self.assertNotIn("__main__", (AQUI / "rapido.py").read_text("utf-8"))
        importam = [f.name for f in [*AQUI.glob("*.py"), *AQUI.glob("*.pyw")] if "import rapido" in f.read_text("utf-8") and not f.name.startswith("teste_")]
        self.assertEqual(importam, ["abrir.pyw"])


if __name__ == "__main__":
    unittest.main()
