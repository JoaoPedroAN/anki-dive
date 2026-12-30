"""A abertura do programa, sem mostrar janela nem ligar o microfone: python teste_abertura.py"""
import asyncio
import builtins
import contextlib
import ctypes
import gc
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import tkinter as tk
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import win32crypt
import win32gui
import win32process

import teste_rapido  # as proibições de lá valem aqui: nada age no computador nem enxerga o Anki aberto  # noqa: F401
import abrir
import agentes
import antigo
import janelas
import microfone
import motores
import ouvido
import porta
import rapido
import tema
import visual
from teste_visual import clica, evento, sem_tela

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
    def abre(self, *opcoes, ja_aberto: bool = False) -> tuple[int, list]:
        """`abrir.main` sem janela. A trava de verdade é a do pop-up que a pessoa pode estar usando."""
        feito = []
        windows = NS(WinDLL=lambda *a, **k: NS(CreateMutexW=lambda *a: 1), get_last_error=lambda: 183 if ja_aberto else 0,
                     windll=NS(user32=NS(MessageBoxW=lambda *a: feito.append("aviso"))))  # fmt: skip

        def janela(real, pausado):
            print("ação")
            feito.append((real, pausado))
            return NS(atende=lambda: feito.append("aparece"), raiz=NS(mainloop=lambda: feito.append("fica")), falhou=lambda: feito.append("falhou"))

        rapido_ = NS(assume=lambda porta: feito.append("assume"))
        with mock.patch.object(abrir, "ctypes", windows), mock.patch.dict(sys.modules, porta=NS(Porta=janela), rapido=rapido_), \
             mock.patch.object(abrir, "numpy_em_uma_linha"), mock.patch.multiple(sys, stdout=None, stderr=None, argv=["abrir.pyw", *opcoes]):  # fmt: skip
            try:  # sem saída nenhuma, como o Windows abre um programa sem console
                return abrir.main(), feito
            finally:
                if sys.stdout:
                    sys.stdout.close()

    def test_mostra_a_janela_carrega_e_passa_adiante(self):
        for opcoes, real_e_pausado in (((), (False, False)), (("--real",), (True, False)), (("--real", "--pausado"), (True, True))):
            self.assertEqual(self.abre(*opcoes), (0, [real_e_pausado, "aparece", "assume", "fica"]))
            self.assertEqual((self.pasta / "ultimo.log").read_text("utf-8"), "ação\n", "o que for escrito vai para o registro")

    def test_aberto_duas_vezes_avisa_e_nao_apaga_o_registro_do_primeiro(self):
        (self.pasta / "ultimo.log").write_text("o que o primeiro escreveu", "utf-8")
        self.assertEqual(self.abre("--real", ja_aberto=True), (1, ["aviso"]))
        self.assertEqual((self.pasta / "ultimo.log").read_text("utf-8"), "o que o primeiro escreveu")

    def test_um_erro_ao_abrir_fica_no_registro(self):
        """Antes ele ia para um console que ninguém vê."""
        shutil.copy(AQUI / "abrir.pyw", self.pasta)
        sem_a_trava = "import ctypes, runpy; ctypes.WinDLL = lambda *a, **k: type('', (), {'CreateMutexW': lambda *a: 1}); ctypes.get_last_error = lambda: 0; "
        with self.assertRaises(AssertionError):
            em_outro_python(sem_a_trava + "runpy.run_path('abrir.pyw', run_name='__main__')", self.pasta)
        self.assertIn("No module named 'porta'", (self.pasta / "ultimo.log").read_text("utf-8"))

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

    def test_a_janela_sabe_se_o_anki_esta_na_frente(self):
        with mock.patch.object(win32gui, "GetForegroundWindow", lambda: 0):
            self.assertFalse(porta.anki_em_uso(), "nada na frente")
        with mock.patch.object(win32gui, "GetForegroundWindow", lambda: 7), mock.patch.object(win32process, "GetWindowThreadProcessId", lambda h: (1, os.getpid())):
            self.assertFalse(porta.anki_em_uso(), "este Python")
            with mock.patch.object(win32process, "GetModuleFileNameEx", lambda *a: "C:\\Programas\\Anki.exe"):
                self.assertTrue(porta.anki_em_uso())

    def test_o_programa_nunca_e_carregado_duas_vezes(self):
        """Uma vez como programa e outra como módulo seriam dois pop-ups, cada um com a sua pausa."""
        self.assertNotIn("__main__", (AQUI / "rapido.py").read_text("utf-8"))
        importam = [f.name for f in [*AQUI.glob("*.py"), *AQUI.glob("*.pyw")] if "import rapido" in f.read_text("utf-8") and not f.name.startswith("teste_")]
        self.assertEqual(importam, ["abrir.pyw"])


class Carregando(EmPastaVazia):
    """A janela que aparece antes do programa, e a passagem para ele. As janelas são de verdade, mas nunca aparecem."""

    def setUp(self):
        # O Tk só pode ser descartado pela linha de execução que o criou: aqui, agora, e não quando o coletor de lixo
        # passar na linha do servidor de `Ponte`, que travaria. No programa a janela é uma só e nunca é descartada.
        self.addCleanup(lambda: (self.fios.clear(), gc.collect()))
        super().setUp()

        self.addCleanup(tema.usa, "escuro")
        self.fios, self.no_anki = [], False
        for troca in (*(mock.patch.object(classe, "na_tela", sem_tela) for classe in (visual.Camada, antigo.Janela, antigo.Camada)), mock.patch.object(antigo.Camada, "desenha"), mock.patch.object(tk.Tk, "winfo_pointerxy", lambda raiz: (5, 5)),
                      mock.patch.multiple(visual, alcas=[], sombras=[]), mock.patch.object(rapido, "AJUSTES", self.pasta / "ajustes.json"),
                      mock.patch.object(porta, "anki_em_uso", lambda: self.no_anki), mock.patch.object(rapido.anki, "em_uso", lambda: self.no_anki),
                      mock.patch.multiple(rapido, tamanho="regular", antes_do_anki="regular", lugares={}, rodizio=None, instala=mock.Mock()),
                      mock.patch.object(rapido.voz, "abre", lambda: False), mock.patch.multiple(sys, stdout=sys.stdout, stderr=sys.stderr)):  # fmt: skip
            troca.start()
            self.addCleanup(troca.stop)
        for e in (rapido.pausado, rapido.ligeiro, rapido.livre, rapido.trocou, microfone.calado):
            e.clear()
            self.addCleanup(e.clear)
        while not rapido.avisos.empty():
            rapido.avisos.get()

    def ajustes(self, **a) -> None:
        a = {"tamanho": "regular", "antes do anki": "regular", "lugares": {}} | {k.replace("_", " "): v for k, v in a.items()}
        (self.pasta / "ajustes.json").write_text(json.dumps(a), "utf-8")

    def abre(self, real: bool = True, pausado: bool = False) -> porta.Porta:
        p = porta.Porta(real, pausado)
        self.addCleanup(p.raiz.destroy)
        p.atende()
        return p

    def assume(self, p: porta.Porta) -> rapido.Popup:
        """O programa chegou. As linhas de execução dele ficam só anotadas: uma vigia o teclado, e outra liga o microfone."""
        popups, monta = [], rapido.Popup.__init__
        fio = lambda target, args=(), daemon=None: NS(start=lambda: self.fios.append((target, args)))  # noqa: E731
        with mock.patch.object(rapido.threading, "Thread", fio), mock.patch.object(rapido.Popup, "__init__", lambda popup, *a: (popups.append(popup), monta(popup, *a))[1]):
            rapido.assume(p)
        return popups[0]

    def visiveis(self, p) -> dict:
        return {nome: w.lugar for nome, w in p.tela.prontas.items() if w.aparece}

    # -------------------------------------------------------------- a janela
    def test_a_janela_nao_espera_o_programa(self):
        pesados = ("rapido", "motores", "freefall", "numpy", "asyncio", "comtypes", "httpx")
        self.assertEqual(em_outro_python(f"import sys, porta; print([m for m in {pesados} if m in sys.modules])"), ["[]"])

    def test_le_os_ajustes_como_o_programa(self):
        casos = ["", "estragado", "[]", "{}"] + [json.dumps(a) for a in (
            {"tamanho": "círculo", "antes do anki": "grande", "lugares": {"círculo": [900, 500], "grande": [1, 2, 3], "outra": [1, 2]}},
            {"tamanho": "anki", "antes do anki": "círculo", "lugares": None}, {"tamanho": "anki", "antes do anki": "anki"}, {"tamanho": "enorme", "antes do anki": "regular"},
            {"voz": "Thalita", "ler": True, "falar": True, "tamanho": "grande", "antes do anki": "regular", "lugares": {"regular": [30, 700]}})]  # fmt: skip
        for caso in casos:
            (self.pasta / "ajustes.json").write_text(caso, "utf-8")
            rapido.tamanho = rapido.antes_do_anki = "regular"
            rapido.lugares.clear()
            with contextlib.suppress(AttributeError):  # "[]": o programa não abre, e o motivo vai para o registro
                rapido.le_ajustes()
            self.assertEqual(porta.le_ajustes(), (rapido.tamanho, rapido.antes_do_anki, rapido.lugares), caso)

    def test_nasce_no_tema_gravado(self):
        """Quem nunca escolheu, ou tem um nome estranho no arquivo, fica no escuro."""
        for gravado, certo in (("claro", "claro"), ("escuro", "escuro"), (None, "escuro"), ("azul", "escuro"), (3, "escuro"), (["claro"], "escuro")):
            tema.usa("claro" if certo == "escuro" else "escuro")
            self.ajustes(**{"tema": gravado} if gravado is not None else {})
            self.assertEqual(self.abre().tela.prontas["regular"].vista[0], certo, gravado)

    def test_trocar_o_tema_enquanto_carrega_vale_na_hora_e_fica_gravado(self):
        for estado in ("carregando", "pausado"):
            self.ajustes(tema="escuro")
            p = self.abre(pausado=estado == "pausado")
            w = p.tela.prontas["regular"]
            clica(w, "tema")
            self.assertEqual((p.cena().estado, w.vista[0], w.quadro.vidros["corpo"]), (estado, "claro", tema.CLARO.regular))
            popup = self.assume(p)
            self.assertIs(tema.atual, tema.CLARO, "o programa, ao ler os ajustes, não desfaz o clique")
            rapido.rodizio = rapido.Rodizio(["chatgpt:a"], [])
            popup.atualiza()
            self.assertEqual((w.vista[0], json.loads((self.pasta / "ajustes.json").read_text("utf-8"))["tema"]), ("claro", "claro"))
            rapido.rodizio = None
            rapido.pausado.clear()

    def test_a_tela_e_a_mesma_do_programa(self):
        for ponto in ((), (0, 0), (700, 400), (-5000, 300), (9000, 9000)):
            self.assertEqual(porta.area_do_ponto(*ponto), janelas.area_do_ponto(*ponto), ponto)

    def test_nao_toma_o_foco_nem_sai_nas_capturas(self):
        for forma in list(visual.FORMAS)[:3]:
            self.ajustes(tamanho=forma)
            self.abre()
        u32, captura = visual._u32, ctypes.c_ulong()
        self.assertEqual(len(visual.alcas), 3)
        for h in visual.alcas:
            u32.GetWindowDisplayAffinity(ctypes.c_void_p(h), ctypes.byref(captura))
            self.assertEqual((captura.value, u32.GetWindowLongW(h, -20) & 0x08000080), (0x11, 0x08000080))

    def test_a_janela_e_atendida_entre_um_modulo_e_outro(self):
        for nome, conteudo in (("um", "import dois"), ("dois", ""), ("tres", "import um, quatro"), ("quatro", "raise ImportError('quebrado')"), ("cinco", "")):
            (self.pasta / f"{nome}.py").write_text(conteudo, "utf-8")
        p = self.abre()
        p.raiz.after(0, lambda: clica(p.tela.prontas["regular"], "pausar"))
        desenhos, atende = [], p.atende

        def conta():
            __import__("cinco")  # o que o desenho importar não chama outro desenho
            desenhos.append(threading.get_ident())
            atende()

        p.atende, antes = conta, list(sys.meta_path)
        with mock.patch.object(sys, "path", [str(self.pasta), *sys.path]), mock.patch.dict(sys.modules), mock.patch.object(abrir.Atendendo, "PASSO_S", 0.0):
            with self.assertRaises(ImportError), abrir.Atendendo(p):
                fio = threading.Thread(target=__import__, args=("dois",))  # como o detector de fala: não é a linha do Tk
                fio.start()
                fio.join()
                import tres  # noqa: F401
        self.assertEqual((desenhos, sys.meta_path), ([threading.get_ident()] * 3, antes), "tres, um e quatro")
        self.assertEqual((p.pausado, p.cena().estado), (True, "pausado"), "o clique valeu no meio dos imports")

    def test_o_sinal_fica_parado_enquanto_carrega(self):
        horas = itertools.count(100, 0.05)
        with mock.patch.object(porta, "time", NS(monotonic=lambda: next(horas))):
            p = self.abre()
            self.assertEqual(len({p.tela.prontas["regular"].sinal for _ in range(40) if not p.atende()}), 1)

    # ------------------------------------------------------------ a passagem
    def test_o_programa_assume_a_mesma_janela_sem_mudar_nada_nela(self):
        for forma, real in itertools.product(list(visual.FORMAS)[:3], (True, False)):
            self.ajustes(tamanho=forma, lugares={forma: [600, 500]})
            p = self.abre(real)
            antes, janelas_, cena = self.visiveis(p) if forma != "círculo" else p.tela.onde, list(visual.alcas), p.cena()
            popup = self.assume(p)
            self.assertIs(popup.tela, p.tela)
            self.assertEqual((self.visiveis(p) if forma != "círculo" else p.tela.onde, visual.alcas), (antes, janelas_), "nem outro lugar, nem janela nova")
            self.assertEqual(popup.cena(), cena)
            self.assertEqual(set(p.acoes), set(porta.ACOES))
            self.assertEqual((rapido.real, popup.tela.lugares is rapido.lugares, popup.tela.area), (real, True, janelas.area_do_ponto))

    def test_pausar_enquanto_carrega_deixa_o_programa_pausado(self):
        for forma, antes in itertools.product(list(visual.FORMAS)[:3], (False, True)):  # com --pausado, já começa assim
            rapido.pausado.clear()
            self.ajustes(tamanho=forma)
            p = self.abre(pausado=antes)
            for vez in range(1 if not antes else 2):  # um toque pausa, e outro volta
                self.assertEqual(p.cena().estado, "pausado" if p.pausado else "carregando")
                w = p.tela.prontas[forma]
                if forma == "círculo":
                    evento(w, "<Button-1>", 900, 900)
                    evento(w, "<ButtonRelease-1>", 900, 900)
                else:
                    clica(w, "pausar")
                p.mostra()
            self.assertEqual((p.pausado, p.cena().estado, p.cena().titulo), (True, "pausado", "Pausado"))
            popup = self.assume(p)
            self.assertTrue(rapido.pausado.is_set())
            self.assertEqual((popup.estado, popup.cena().titulo), ("pausado", "Pausado"), "nem por um instante parece que está ouvindo")
            clica(p.tela.prontas["regular"], "pausar") if forma == "regular" else None
            self.assertEqual(rapido.pausado.is_set(), forma != "regular", "agora o botão é do programa")

    def test_pausado_na_entrada_o_microfone_nunca_e_aberto(self):
        self.assume(self.abre(pausado=True))
        ciclo_, argumentos = next(f for f in self.fios if f[0] is rapido.ciclo)
        ligou, voltou = [], threading.Event()
        with mock.patch.multiple(motores, le_ordem=lambda: (["chatgpt:a"], []), prepara=lambda motor: None, comando_chatgpt=lambda: []), \
             mock.patch.object(ouvido, "carrega"), mock.patch.object(microfone, "prepara"), mock.patch.object(microfone, "ouve", lambda: ligou.append(voltou.is_set())), \
             mock.patch.object(rapido.cli, "main", lambda argv: (ligou.append(voltou.is_set()), sys.exit)[1]()):  # fmt: skip
            fio = threading.Thread(target=ciclo_, args=argumentos, daemon=True)
            fio.start()
            fio.join(0.4)
            self.assertEqual((fio.is_alive(), ligou), (True, []))
            with mock.patch.object(rapido, "tenta", lambda acao: acao()):
                voltou.set()
                rapido.pausa(False)
                fio.join(5)
        self.assertEqual(ligou, [True, True], "só depois de a pessoa voltar")

    def test_os_outros_cliques_sao_feitos_quando_o_programa_assume(self):
        p, feito = self.abre(), []
        w = p.tela.prontas["regular"]
        clica(w, "raio")
        clica(w, "engrenagem")
        clica(w, "tamanho")
        p.mostra()
        self.assertIn("tamanhos", self.visiveis(p), "a escolha do tamanho já abre")
        clica(p.tela.prontas["tamanhos"], "grande")
        self.assertEqual((rapido.ligeiro.is_set(), rapido.tamanho), (False, "regular"))
        with mock.patch.object(rapido.Ajustes, "consulta", lambda janela: feito.append(rapido.rodizio.atual)):
            popup = self.assume(p)
            popup.atualiza()
            self.assertEqual((feito, len(p.pedidos)), ([], 3), "a engrenagem mostra as assinaturas: espera saber quais são")
            rapido.rodizio = rapido.Rodizio(["chatgpt:a"], [])
            popup.atualiza()
        self.assertEqual((feito, p.pedidos, rapido.modo(), rapido.tamanho), (["chatgpt:a"], [], "rápido", "grande"))
        self.assertEqual(set(self.visiveis(p)), {"grande"})

    def test_puxar_enquanto_carrega_vale_e_fica_guardado(self):
        self.ajustes(lugares={"regular": [600, 700], "grande": [5, 900]})
        p = self.abre()
        w = p.tela.prontas["regular"]
        for qual, x, y in (("<Button-1>", 700, 690), ("<B1-Motion>", 720, 660), ("<ButtonRelease-1>", 720, 660)):
            evento(w, qual, x, y)
        p.mostra()
        antes = w.lugar
        popup = self.assume(p)
        rapido.rodizio = rapido.Rodizio(["chatgpt:a"], [])
        popup.atualiza()
        self.assertEqual((w.lugar, rapido.lugares), (antes, {"regular": (620, 670), "grande": (5, 900)}))
        self.assertEqual(json.loads((self.pasta / "ajustes.json").read_text("utf-8"))["lugares"], {"regular": [620, 670], "grande": [5, 900]})

    def test_ao_lado_do_anki_a_janela_nao_muda_de_forma(self):
        self.ajustes(tamanho="anki", antes_do_anki="círculo")
        p = self.abre()
        self.assertEqual([n for n, w in p.tela.prontas.items() if w.aparece], ["círculo"], "outro programa na frente")
        self.no_anki = True
        p = self.abre()
        self.assertEqual(self.visiveis(p), {}, "o painel, só o programa sabe montar")
        with mock.patch.object(rapido.janelas, "area_util", lambda h=0: (0, 0, 1920, 1032)):
            self.assume(p)
        self.assertEqual(set(self.visiveis(p)), {"anki"})

    # ------------------------------------------------------------- os erros
    def test_se_o_programa_nao_carrega_a_janela_diz(self):
        for no_anki, defeito in itertools.product((False, True), (None, NS(assume=lambda porta: 1 / 0))):
            self.ajustes(tamanho="anki")
            self.no_anki = no_anki
            p = self.abre()
            windows = NS(WinDLL=lambda *a, **k: NS(CreateMutexW=lambda *a: 1), get_last_error=lambda: 0)
            with mock.patch.object(abrir, "ctypes", windows), mock.patch.object(porta, "Porta", lambda *a: p), mock.patch.dict(sys.modules, rapido=defeito), \
                 mock.patch.object(abrir, "numpy_em_uma_linha"), mock.patch.object(p.raiz, "mainloop"):  # fmt: skip
                abrir.main()
                sys.stdout.close()
            self.assertRegex((self.pasta / "ultimo.log").read_text("utf-8"), "ModuleNotFoundError|ZeroDivisionError")
            self.assertEqual((set(self.visiveis(p)), p.cena().estado), ({"regular"}, "erro"))
            self.assertIn("ultimo.log", p.tela.prontas["regular"].quadro.lido())

    def test_fechar_enquanto_carrega(self):
        horas = itertools.count(100, 0.3)
        with mock.patch.object(porta, "time", NS(monotonic=lambda: next(horas))), mock.patch.object(tk.Tk, "winfo_pointerxy", lambda raiz: (900, 500)):
            for forma, onde in (("regular", "regular"), ("círculo", "gaveta")):  # no círculo, o x está na gaveta, que o mouse abre
                self.ajustes(tamanho=forma, lugares={"círculo": [900, 500]})
                p = self.abre()
                for _ in range(8):
                    p.atende()
                with mock.patch.object(os, "_exit") as sai:
                    clica(p.tela.prontas[onde], "fechar")
                sai.assert_called_once_with(0)
                self.assertEqual(self.visiveis(p), {})


if __name__ == "__main__":
    unittest.main()
