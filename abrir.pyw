"""A entrada do programa, que o atalho chama: `abrir.pyw --real`. Sem --real, apenas mostra
o que faria; com --pausado, abre sem ouvir.

O programa leva segundos para carregar. A janela (porta.py) aparece antes e continua viva
enquanto isso. rapido.py é um módulo, e não a entrada, também para o Python não precisar
compilá-lo de novo a cada abertura.
"""
import ctypes
import math
import os
import re
import sys
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))


def chave_do_gemini() -> None:
    """As assinaturas usam o login de cada programa. A chave só é lida se motor.txt tiver uma
    linha "gemini:nome-do-modelo". Quem a cifrou foi configurar-chave.ps1, nesta conta do Windows."""
    try:
        with open("motor.txt", encoding="utf-8-sig") as f:
            if not re.search(r"^\s*gemini:", f.read(), re.I | re.M):
                return
        with open("chave.dat", encoding="ascii") as f:
            cifrada = bytes.fromhex(f.read())
        import win32crypt

        os.environ["GEMINI_API_KEY"] = win32crypt.CryptUnprotectData(cifrada, None, None, None, 0)[1].decode("utf-16-le")
    except FileNotFoundError:
        pass
    except Exception as erro:
        print(f"a chave do Gemini não abriu: {type(erro).__name__}")  # só o tipo: o resto do erro pode trazer um pedaço dela


def numpy_em_uma_linha() -> None:
    """A biblioteca de contas que vem com o numpy (OpenBLAS) reserva 240 MB para trabalhar em 8 linhas de
    execução, e nada aqui faz conta desse tamanho. O aviso sai do ambiente logo depois de lido: o Word, o
    Anki e o Codex abertos pelo programa herdariam."""
    nome = "OPENBLAS_NUM_THREADS"
    antes = os.environ.get(nome)
    os.environ[nome] = "1"
    try:
        import numpy  # noqa: F401
    finally:
        os.environ.pop(nome) if antes is None else os.environ.update({nome: antes})


class Atendendo:
    """Enquanto o Python importa o programa, a janela é atendida entre um módulo e outro. Em outra
    linha de execução o programa não chegaria antes: o Python só roda uma de cada vez, e elas se atrasariam."""

    PASSO_S = 0.08

    def __init__(self, porta):
        self.porta, self.dona, self.proxima = porta, threading.get_ident(), 0.0

    def __enter__(self):
        sys.meta_path.insert(0, self)

    def __exit__(self, *erro):
        sys.meta_path.remove(self)

    def find_spec(self, nome, caminho=None, alvo=None) -> None:
        """O Python pergunta aqui primeiro onde está cada módulo. Não sei: ele segue procurando."""
        if time.monotonic() >= self.proxima and threading.get_ident() == self.dona:
            self.proxima = math.inf  # o que o desenho importar não conta
            self.porta.atende()
            self.proxima = time.monotonic() + self.PASSO_S


def main() -> int:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = k32.CreateMutexW(None, False, "FreefallVozPopup")
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "O Ankidive já está aberto. Feche o pop-up antes de abrir outro.", "Ankidive", 0x40)
        return 1
    os.chdir(AQUI)
    medindo = False
    try:
        import tempos

        if medindo := tempos.ligada(AQUI):
            tempos.guarda_registro(AQUI)
            tempos.liga(AQUI)
    except Exception:
        pass  # só mede. Se o módulo estiver quebrado, o erro aparece na janela e no registro, como o de qualquer outro
    # Medindo, o anterior já foi para registros/; se não deu para mover, continua nele em vez de apagar.
    sys.stdout = sys.stderr = open("ultimo.log", "a" if medindo else "w", encoding="utf-8", errors="replace")
    from porta import Porta  # só agora: se faltar um pedaço, o erro já vai para o registro

    porta = Porta("--real" in sys.argv, "--pausado" in sys.argv)
    porta.atende()
    try:
        with Atendendo(porta):
            chave_do_gemini()
            numpy_em_uma_linha()
            import rapido
        rapido.assume(porta)
    except Exception:
        porta.falhou()
    porta.raiz.mainloop()
    return 0 if trava else 1


if __name__ == "__main__":
    raise SystemExit(main())
