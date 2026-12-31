"""Testes do instalador e do Ankidive.exe já montados (instalador/montar.ps1 antes). python teste_instalador.py

Tudo acontece em pastas temporárias, com atalhos e registro à parte (/teste): nada muda na Área de Trabalho.
O pop-up nunca abre: quem o Ankidive.exe chama aqui é um abrir.pyw de mentira.
"""
import ctypes
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import winreg
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SAIDA = AQUI / "instalador" / "saida"
INSTALADOR, ABRIDOR = SAIDA / "Instalar-Ankidive.exe", SAIDA / "Ankidive.exe"
MARCA = "instalado-pelo-ankidive.txt"
CHAVE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\AnkidiveTeste-"


def registrado(teste: Path) -> bool:
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE + teste.name))
        return True
    except FileNotFoundError:
        return False


def espera(certo, segundos: float = 30) -> bool:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if certo():
            return True
        time.sleep(0.1)
    return False


def retrato(pasta: Path) -> dict:
    return {str(p.relative_to(pasta)): p.read_bytes() for p in pasta.rglob("*") if p.is_file()}


class EmPasta(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="Instalação do João "))
        self.addCleanup(shutil.rmtree, self.t, ignore_errors=True)
        self.lugares = self.t / "lugares"

    def instala(self, pasta: Path, **ambiente) -> subprocess.CompletedProcess:
        return subprocess.run([INSTALADOR, "/silencioso", "/pasta", pasta, "/teste", self.lugares], capture_output=True, env={**os.environ, **ambiente}, timeout=600)

    def programa_de_mentira(self, pasta: Path) -> Path:
        pasta.mkdir(parents=True, exist_ok=True)
        for nome in ("abrir.pyw", "porta.py"):
            (pasta / nome).write_text("# da pessoa", "utf-8")
        return pasta

    def atalhos(self) -> set:
        return {str(p.relative_to(self.lugares)) for p in self.lugares.rglob("*.lnk")}


TODOS = {"area\\Ankidive.lnk", "menu\\Ankidive.lnk", "menu\\Ankidive (simulado).lnk"}


class Completo(EmPasta):
    def test_instala_atualiza_e_remove(self):
        pasta = self.t / "Meus programas" / "Ankidive"
        r = self.instala(pasta)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.atalhos(), TODOS)
        self.assertTrue(registrado(self.t))
        python = pasta / ".venv" / "Scripts" / "python.exe"
        # As peças de verdade abrem na pasta nova, e o programa inteiro é importado de lá, sem abrir janela.
        r = subprocess.run([python, "-X", "utf8", "-c", "import rapido, porta; print(rapido.__file__)"], cwd=pasta, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(Path(r.stdout.strip()), pasta / "rapido.py")
        dentro = {p.name for p in pasta.iterdir()}
        self.assertFalse(dentro & {"chave.dat", "ajustes.json", "motor.txt", "ultimo.log", "runs", "design", "modelos.json", "AGENTS.md"}, "nada pessoal no pacote")

        escolhas = {"ajustes.json": b'{"tamanho": "grande"}', "motor.txt": b"claude", "chave.dat": b"00"}
        for nome, dado in escolhas.items():
            (pasta / nome).write_bytes(dado)
        (pasta / "rapido.py").write_text("velho", "utf-8")
        with open(pasta / "termos.txt", "a", encoding="utf-8") as f:
            f.write("\nxilofonina dipirona\n")
        (pasta / "termos.txt").write_text((pasta / "termos.txt").read_text("utf-8").replace("\nxilofonina", "\nxilofonína"), "cp1252")  # salvo por um editor antigo
        (pasta / "Desinstalar.exe").chmod(0o444)
        outra = self.lugares / "menu" / "Ankidive (simulado).lnk"
        outra.unlink()
        self.assertEqual(self.instala(pasta).returncode, 0)
        self.assertEqual({n: (pasta / n).read_bytes() for n in escolhas}, escolhas, "atualizar não mexe nas escolhas")
        self.assertEqual((pasta / "rapido.py").read_bytes(), (AQUI / "rapido.py").read_bytes())

        ensinadas = (pasta / "termos.txt").read_text("utf-8")
        self.assertTrue(ensinadas.endswith("# Suas palavras\nxilofonína\n"), "a palavra ensinada fica, sem repetir as que já existem")
        self.assertEqual(self.instala(pasta).returncode, 0)
        self.assertEqual((pasta / "termos.txt").read_text("utf-8"), ensinadas, "atualizar de novo não acumula")
        self.assertEqual(self.atalhos(), TODOS)

        (pasta / "LEIA-ME.md").chmod(0o444)
        (pasta / "foto.jpg").write_text("da pessoa")
        em_uso = open(python.parent / "em-uso.txt", "w")  # noqa: SIM115
        r = subprocess.run([INSTALADOR, "/silencioso", "/remover", pasta, "/teste", self.lugares], capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.assertTrue((pasta / "Desinstalar.exe").exists() and registrado(self.t), "se falhar, dá para tentar de novo")
        em_uso.close()
        with open(pasta / "Desinstalar.exe", "rb"):  # aberto: o Windows não deixa apagar
            r = subprocess.run([INSTALADOR, "/silencioso", "/remover", pasta, "/teste", self.lugares], capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(registrado(self.t), "nem no último passo se perde o caminho para remover")
        alheio = self.lugares / "area" / "Outro.lnk"
        alheio.write_bytes(b"x")
        subprocess.run([pasta / "Desinstalar.exe", "/silencioso", "/teste", self.lugares], check=True)
        self.assertTrue(espera(lambda: not (pasta / MARCA).exists()))
        self.assertEqual([p.name for p in pasta.iterdir()], ["foto.jpg"], "só fica o que é da pessoa")
        self.assertEqual(self.atalhos(), {"area\\Outro.lnk"})
        self.assertFalse(registrado(self.t))


class Cuidados(EmPasta):
    def test_na_pasta_do_projeto_so_entram_o_exe_e_os_atalhos(self):
        projeto = self.programa_de_mentira(self.t / "anki-dive")
        (projeto / ".git").mkdir()
        (projeto / "ajustes.json").write_text("{}")
        (projeto / ".venv" / "Scripts").mkdir(parents=True)
        (projeto / ".venv" / "Scripts" / "python.exe").write_bytes(b"")
        antes = retrato(projeto)
        self.assertEqual(self.instala(projeto).returncode, 0)
        self.assertEqual(retrato(projeto), {**antes, "Ankidive.exe": ABRIDOR.read_bytes()})
        self.assertEqual(self.atalhos(), TODOS)
        self.assertFalse(registrado(self.t), "o Windows não oferece remover o projeto")

    def test_pasta_com_outras_coisas(self):
        """Os arquivos vão para uma subpasta. Se ela também for de outra coisa, nada é tocado."""
        (self.t / "Ankidive").mkdir()
        (self.t / "Ankidive" / "tese.docx").write_text("da pessoa")
        antes = retrato(self.t)
        r = self.instala(self.t)
        self.assertEqual(r.returncode, 1)
        self.assertIn("tem outras coisas".encode(), r.stderr)
        self.assertEqual(retrato(self.t), antes)

    def test_falha_diz_o_motivo_e_da_para_remover(self):
        falso = self.t / "falso"
        falso.mkdir()
        shutil.copy(Path(os.environ["WINDIR"]) / "System32" / "where.exe", falso / "uv.exe")  # um uv que sempre falha
        pasta = self.t / "x"
        r = self.instala(pasta, PATH=str(falso))
        self.assertEqual(r.returncode, 1)
        self.assertIn("O Python não foi preparado".encode(), r.stderr)
        self.assertEqual(self.atalhos(), set(), "sem atalho para um programa pela metade")
        self.assertTrue((pasta / "Desinstalar.exe").exists() and registrado(self.t))
        self.assertEqual(subprocess.run([INSTALADOR, "/silencioso", "/remover", pasta, "/teste", self.lugares]).returncode, 0)
        self.assertFalse(pasta.exists())

    def test_projeto_pela_metade_nao_passa_por_pronto(self):
        falso = self.t / "falso"
        falso.mkdir()
        shutil.copy(Path(os.environ["WINDIR"]) / "System32" / "where.exe", falso / "uv.exe")
        projeto = self.programa_de_mentira(self.t / "anki-dive")
        (projeto / ".git").mkdir()
        (projeto / ".venv" / "Scripts").mkdir(parents=True)
        (projeto / ".venv" / "instalacao-incompleta.txt").touch()
        (projeto / ".venv" / "Scripts" / "python.exe").write_bytes(b"")
        self.assertEqual(self.instala(projeto, PATH=str(falso)).returncode, 1)
        self.assertEqual(self.atalhos(), set())

    def test_atalho_de_outra_coisa_com_o_mesmo_nome_fica(self):
        projeto = self.programa_de_mentira(self.t / "anki-dive")
        (projeto / ".git").mkdir()
        (projeto / ".venv" / "Scripts").mkdir(parents=True)
        (projeto / ".venv" / "Scripts" / "python.exe").write_bytes(b"")
        (self.lugares / "area").mkdir(parents=True)
        dele = self.lugares / "area" / "Ankidive.lnk"
        subprocess.run(["powershell", "-NoProfile", "-Command", "$a = (New-Object -ComObject WScript.Shell).CreateShortcut($env:DELE); $a.TargetPath = 'C:\\Windows\\notepad.exe'; $a.Save()"],
                       check=True, env={**os.environ, "DELE": str(dele)})  # fmt: skip
        antes = dele.read_bytes()
        for _ in range(2):
            self.assertEqual(self.instala(projeto).returncode, 0)
        self.assertEqual(dele.read_bytes(), antes)
        self.assertEqual(self.atalhos(), TODOS | {"area\\Ankidive 2.lnk"})

    def test_lugares_que_nao_servem_dizem_por_que(self):
        (self.t / "arquivo").write_text("x")
        for pasta, motivo in ((self.t / "arquivo", "é um arquivo"), (self.t / ("a" * 110), "longo demais"), (self.t / "日本", "não aceita letras")):
            r = self.instala(pasta)
            self.assertEqual(r.returncode, 1)
            self.assertIn(motivo, r.stderr.decode())

    def test_so_apaga_o_que_instalou(self):
        for nome, prepara in (("sem marca", lambda p: None), ("projeto", lambda p: ((p / ".git").mkdir(), (p / MARCA).write_text("x\na\nb\nc"))),
                              ("só a marca", lambda p: ((p / MARCA).write_text("x\na\nb\nc"), (p / "porta.py").unlink()))):  # fmt: skip
            with self.subTest(nome):
                pasta = self.programa_de_mentira(self.t / nome)
                prepara(pasta)
                antes = retrato(pasta)
                r = subprocess.run([INSTALADOR, "/silencioso", "/remover", pasta, "/teste", self.lugares], capture_output=True)
                self.assertEqual(r.returncode, 1)
                self.assertEqual(retrato(pasta), antes)

    def test_um_elo_dentro_da_pasta_nao_leva_embora_o_destino(self):
        fora = self.t / "fora"
        fora.mkdir()
        (fora / "foto.jpg").write_text("da pessoa")
        pasta = self.programa_de_mentira(self.t / "x")
        (pasta / MARCA).write_text(f"x\n{self.t}\n{self.t}\nAnkidiveTeste-elo\nabrir.pyw\nporta.py")
        subprocess.run(["cmd", "/c", "mklink", "/J", pasta / "runs", fora], check=True, capture_output=True)
        self.assertEqual(subprocess.run([INSTALADOR, "/silencioso", "/remover", pasta, "/teste", self.lugares]).returncode, 0)
        self.assertFalse(pasta.exists())
        self.assertTrue((fora / "foto.jpg").exists())

    def test_com_o_pop_up_aberto_nao_mexe(self):
        trava = ctypes.windll.kernel32.CreateMutexW(None, False, "FreefallVozPopup" + self.t.name)
        try:
            r = self.instala(self.t / "x")
        finally:
            ctypes.windll.kernel32.CloseHandle(trava)
        self.assertEqual(r.returncode, 1)
        self.assertIn("está aberto".encode(), r.stderr)
        self.assertFalse((self.t / "x").exists())


class Abre(EmPasta):
    def test_a_trava_do_instalador_e_a_do_programa(self):
        self.assertIn('Trava = "FreefallVozPopup";', (AQUI / "instalador" / "Instalador.cs").read_text("utf-8"))
        self.assertIn('"FreefallVozPopup")', (AQUI / "abrir.pyw").read_text("utf-8"))

    def test_as_opcoes_chegam_ao_programa(self):
        shutil.copy(ABRIDOR, self.t)
        subprocess.run(["python", "-m", "venv", "--without-pip", self.t / ".venv"], check=True)
        (self.t / "abrir.pyw").write_text(
            "import sys, os, json, ctypes\nopen('parte', 'w').write(json.dumps([sys.argv[1:], os.getcwd(), sys.flags.utf8_mode, bool(ctypes.windll.kernel32.GetConsoleCP())]))\nos.replace('parte', 'saiu')", "utf-8")
        saiu = self.t / "saiu"
        for opcoes, esperado in (([], ["--real"]), (["--simulado"], []), (["--pausado"], ["--real", "--pausado"])):
            with self.subTest(opcoes):
                saiu.unlink(missing_ok=True)
                self.assertEqual(subprocess.run([self.t / "Ankidive.exe", *opcoes], cwd="C:\\").returncode, 0)
                self.assertTrue(espera(saiu.exists))
                self.assertEqual(json.loads(saiu.read_text()), [esperado, str(self.t), 1, True], "na pasta dele e com um console, que os filhos herdam")


if __name__ == "__main__":
    if not INSTALADOR.exists():
        raise SystemExit("Monte antes: powershell -ExecutionPolicy Bypass -File instalador\\montar.ps1")
    unittest.main()
