"""Uma linha em tempos.csv por pedido: só números, horário, modelo e nomes de caminho. Nenhuma fala.

Serve para achar onde o tempo é gasto; `python benchmarks/sessao.py` resume. Só mede: nada aqui muda o que o programa
faz, e um erro ao medir nunca chega ao pedido. Desligado para todo mundo: só liga com um arquivo medir.txt (vazio) na
pasta do programa, e só por abrir.pyw. Os testes não escrevem no da pessoa.

caminho: "nota" (só texto), "tela" (com foto) ou "local" (sem IA). motivo: por que a nota rápida não valeu, ou o tipo da ação local.
silencio_s: a espera que fechou a fala. transcrita_s: a transcrição (parte dela corre durante o silêncio).
antes_s: de a pessoa se calar até o pedido começar. segundos: do começo ao fim do pedido. Os dois juntos são o que ela espera.
ia_s: espera pela IA. preparo_s: na tela, foto e botões antes de a IA começar. acoes_s: na tela, cliques, digitação e a espera por uma autorização.
No ChatGPT com tela, as três ficam em zero: quem conduz é o Freefall. mouse_s: espera porque a pessoa mexeu no mouse ou no teclado.
rede_ms: abrir uma conexão com a empresa da assinatura, sem mandar nada, enquanto o pedido corre. Vazio: não deu ou não terminou.
trocas, regras, letras: a memória da sessão. pop_mb e livre_mb: memória do pop-up e livre no computador.
"""
import contextlib
import csv
import ctypes
import os
import socket
import threading
import time
from ctypes import wintypes

COLUNAS = ("quando", "sessao", "pedido", "aberto_min", "caminho", "motivo", "modelo", "fim", "silencio_s", "transcrita_s", "antes_s",
           "segundos", "ia_s", "preparo_s", "acoes_s", "mouse_s", "rede_ms", "passos", "trocas", "regras", "letras", "pop_mb", "livre_mb")  # fmt: skip
GUARDA = 20  # quantos registros antigos ficam

LUGARES = {"claude-code": "api.anthropic.com", "chatgpt": "chatgpt.com", "antigravity": "www.google.com"}

arquivo, comeco, sessao, pedidos = None, 0.0, "", 0
acabou = 0.0  # quando terminou o último pedido
fala: dict = {}  # a última fala fechada, até um pedido ficar com ela


def ligada(pasta: str) -> bool:
    return os.path.exists(os.path.join(pasta, "medir.txt"))


def liga(pasta: str) -> None:
    global arquivo, comeco, sessao, pedidos
    arquivo, comeco, sessao, pedidos = os.path.join(pasta, "tempos.csv"), time.monotonic(), time.strftime("%Y%m%d-%H%M%S"), 0
    fala.clear()
    antigo = False
    try:
        with open(arquivo, encoding="utf-8") as f:
            antigo = f.readline().strip() != ",".join(COLUNAS)
        if antigo:  # colunas de uma versão anterior: guarda e começa outro
            os.makedirs(os.path.join(pasta, "registros"), exist_ok=True)
            os.rename(arquivo, os.path.join(pasta, "registros", f"tempos-ate-{sessao}.csv"))
    except OSError:
        if antigo:
            arquivo = None  # aberto em outro programa: melhor não medir desta vez do que misturar as colunas


def calou(silencio: float) -> None:
    """A fala fechou agora, depois de `silencio` segundos sem voz."""
    if arquivo is not None:
        fala.update(silencio_s=silencio, calou=time.monotonic() - silencio)


def transcreveu(segundos: float) -> None:
    if arquivo is not None:
        fala["transcrita_s"] = segundos


def da_fala(inicio: float) -> dict:
    """O que veio antes do pedido que começou em `inicio`. Cada fala conta para um pedido só."""
    f = dict(fala)
    fala.clear()
    if "calou" in f:
        f["antes_s"] = max(0.0, inicio - max(f.pop("calou"), acabou))  # dita durante outro pedido: só conta depois dele
    return f


def rede(modelo: str) -> dict:
    """Mede a conexão em paralelo; o pedido não espera por ela."""
    r: dict = {}
    lugar = LUGARES.get(modelo.split(":")[0])
    if arquivo is None or not lugar:
        return r

    def mede():
        with contextlib.suppress(Exception):
            inicio = time.monotonic()
            socket.create_connection((lugar, 443), timeout=5).close()
            r["rede_ms"] = round(1000 * (time.monotonic() - inicio))

    with contextlib.suppress(Exception):
        threading.Thread(target=mede, daemon=True).start()
    return r


def anota(**valores) -> None:
    global pedidos, acabou
    if arquivo is None:
        return
    acabou = time.monotonic()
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
