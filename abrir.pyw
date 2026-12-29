"""A entrada do programa, que o atalho chama: `abrir.pyw --real`. Sem --real, apenas mostra
o que faria; com --pausado, abre sem ouvir.

Aqui fica só o que vem antes de tudo: não abrir duas vezes, mandar os erros para o
ultimo.log e abrir a chave do Gemini, quando ela é usada. O resto é de rapido.py, que
vem como módulo: assim o Python não o compila de novo a cada abertura.
"""
import ctypes
import os
import re
import sys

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


def main() -> int:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = k32.CreateMutexW(None, False, "FreefallVozPopup")
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "O Freefall já está aberto. Feche o pop-up antes de abrir outro.", "Freefall", 0x40)
        return 1
    os.chdir(AQUI)
    sys.stdout = sys.stderr = open("ultimo.log", "w", encoding="utf-8", errors="replace")
    chave_do_gemini()
    import rapido

    rapido.main()
    return 0 if trava else 1


if __name__ == "__main__":
    raise SystemExit(main())
