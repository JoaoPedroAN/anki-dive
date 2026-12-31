"""Uma linha em tempos.csv por pedido que foi para a IA: só números, horário, modelo e nomes de caminho. Nenhuma fala.

Serve para descobrir por que o programa fica lento com o uso. Só mede: nada aqui muda o que o programa faz, e um erro
ao medir nunca chega ao pedido. Desligado até `liga()`, que só abrir.pyw chama: os testes não escrevem no da pessoa.

caminho: "nota" (só texto) ou "tela" (com foto). motivo: por que a nota rápida não valeu.
ia_s: dentro da nota, quanto foi espera pela IA. mouse_s: espera porque a pessoa mexeu no mouse ou no teclado.
trocas, regras, letras: a memória da sessão. pop_mb e livre_mb: memória do pop-up e livre no computador.
"""
import contextlib
import csv
import ctypes
import os
import time
from ctypes import wintypes

COLUNAS = ("quando", "sessao", "pedido", "aberto_min", "caminho", "motivo", "modelo", "fim", "segundos", "ia_s", "mouse_s",
           "passos", "trocas", "regras", "letras", "pop_mb", "livre_mb")  # fmt: skip
GUARDA = 20  # quantos registros antigos ficam

arquivo, comeco, sessao, pedidos = None, 0.0, "", 0


def liga(pasta: str) -> None:
    global arquivo, comeco, sessao, pedidos
    arquivo, comeco, sessao, pedidos = os.path.join(pasta, "tempos.csv"), time.monotonic(), time.strftime("%Y%m%d-%H%M%S"), 0


def anota(**valores) -> None:
    global pedidos
    if arquivo is None:
        return
    try:
        pedidos += 1
        pop, livre = memoria()
        linha = dict(quando=time.strftime("%Y-%m-%d %H:%M:%S"), sessao=sessao, pedido=pedidos, aberto_min=(time.monotonic() - comeco) / 60, pop_mb=pop, livre_mb=livre) | valores
        novo = not os.path.exists(arquivo) or not os.path.getsize(arquivo)
        with open(arquivo, "a", encoding="utf-8", newline="") as f:
            c = csv.writer(f)
            if novo:
                c.writerow(COLUNAS)
            c.writerow([f"{v:.2f}" if isinstance(v, float) else v for v in (linha.get(n, "") for n in COLUNAS)])
    except Exception as erro:
        with contextlib.suppress(Exception):
            print(f"tempos: {type(erro).__name__}")


class _Processo(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS_EX
    _fields_ = [("cb", wintypes.DWORD), ("faltas", wintypes.DWORD), *((n, ctypes.c_size_t) for n in ("pico", "uso", "a", "b", "c", "d", "e", "pico_reservado", "privada"))]


class _Geral(ctypes.Structure):  # MEMORYSTATUSEX
    _fields_ = [("tamanho", wintypes.DWORD), ("carga", wintypes.DWORD), *((n, ctypes.c_uint64) for n in ("total", "livre", "a", "b", "c", "d", "e"))]


def memoria() -> tuple[int, int]:
    p, g = _Processo(ctypes.sizeof(_Processo)), _Geral(ctypes.sizeof(_Geral))
    ctypes.WinDLL("psapi").GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(p), p.cb)
    ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(g))
    return p.privada >> 20, g.livre >> 20


def guarda_registro(pasta: str) -> None:
    """O ultimo.log da vez anterior vai para registros/, com o horário em que acabou. Ficam os mais novos."""
    try:
        ultimo, antigos = os.path.join(pasta, "ultimo.log"), os.path.join(pasta, "registros")
        if not os.path.exists(ultimo) or not os.path.getsize(ultimo):
            return
        os.makedirs(antigos, exist_ok=True)
        nome = destino = os.path.join(antigos, time.strftime("%Y%m%d-%H%M%S", time.localtime(os.path.getmtime(ultimo))))
        n = 1
        while os.path.exists(destino + ".log"):
            n, destino = n + 1, f"{nome}_{n + 1}"
        os.rename(ultimo, destino + ".log")
        for velho in sorted(n for n in os.listdir(antigos) if n.endswith(".log"))[:-GUARDA]:
            with contextlib.suppress(OSError):  # um preso não impede os outros
                os.remove(os.path.join(antigos, velho))
    except OSError:
        pass  # não deu para mover: abrir.pyw continua no mesmo arquivo
