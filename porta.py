"""O pop-up enquanto o programa carrega: a janela "Carregando...", com Pausar e fechar já
valendo. Só depende de visual.py, para aparecer antes do resto. Quando rapido.py chega,
ele assume esta mesma janela (`rapido.assume`), sem ela piscar nem mudar de lugar.
"""
import functools
import json
import os
import sys
import time
import tkinter as tk
import traceback

import win32api

import tema
import visual

ACOES = ("pausar", "raio", "cadeado", "engrenagem", "tema", "fechar", "forma", "guardar", "dispensar", "ouvir", "sempre")


def le_ajustes() -> tuple[str, str, dict]:
    """O tamanho escolhido, o de antes do painel do Anki e onde a pessoa deixou cada um.
    As regras são as de `rapido.le_ajustes`. O tema já passa a valer: quem nunca escolheu fica no escuro."""
    formas = list(visual.FORMAS)
    try:
        with open("ajustes.json", encoding="utf-8") as f:
            a = json.load(f)
        tema.usa(a.get("tema"))
        tamanho, antes = a.get("tamanho"), a.get("antes do anki")
        if tamanho not in formas or antes not in formas[:3]:
            tamanho = antes = "regular"
        return tamanho, antes, {f: tuple(p) for f, p in (a.get("lugares") or {}).items() if f in formas and len(p) == 2}
    except (OSError, ValueError, TypeError, AttributeError):
        return "regular", "regular", {}


def area_do_ponto(x: int = 0, y: int = 0) -> tuple[int, int, int, int]:
    """O mesmo que `janelas.area_do_ponto`, que ainda não foi carregado."""
    return win32api.GetMonitorInfo(win32api.MonitorFromPoint((x, y), 2))["Work"]


def anki_em_uso() -> bool:
    """O mesmo que `anki.em_uso`, que ainda não foi carregado."""
    import win32gui
    import win32process

    try:
        _, pid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())
        return os.path.basename(win32process.GetModuleFileNameEx(win32api.OpenProcess(0x410, False, pid), 0)).lower() == "anki.exe"
    except win32api.error:
        return False


class Porta:
    def __init__(self, real: bool, pausado: bool):
        self.real, self.pausado, self.erro = real, pausado, ""
        self.acoes, self.pedidos = {"pausar": self.pausa, "fechar": self.fecha, "tema": self.muda_tema}, []  # os outros cliques esperam o programa
        self.raiz = tk.Tk()
        self.raiz.withdraw()
        self.raiz.title("Freefall")
        self.tamanho, antes, lugares = le_ajustes()
        # Só o programa sabe montar o painel do Anki: com o Anki na frente, a janela espera, para não mudar de forma.
        self.forma = self.tamanho if self.tamanho != "anki" else "" if anki_em_uso() else antes
        self.tela = visual.Tela(self.raiz, {nome: functools.partial(self.clique, nome) for nome in ACOES}, area_do_ponto, lugares)

    def clique(self, nome: str, *alvo) -> None:
        self.acoes[nome](*alvo) if nome in self.acoes else self.pedidos.append((nome, alvo))

    def pausa(self) -> None:
        self.pausado = not self.pausado
        self.mostra()

    def muda_tema(self) -> None:
        tema.troca()
        self.pedidos.append(("guardar", ()))  # só o programa sabe gravar as escolhas
        self.mostra()

    def fecha(self) -> None:
        self.tela.some()
        sys.stdout.flush()
        os._exit(0)

    def cena(self) -> visual.Cena:
        motor = "" if self.real else "SIMULADO  ·  "
        if self.erro:
            return visual.Cena("erro", "Problema", texto=self.erro, motor=motor)
        if self.pausado:
            return visual.Cena("pausado", "Pausado", apoio="Microfone desligado", motor=motor)
        return visual.Cena("carregando", "Carregando...", motor=motor)

    def mostra(self) -> None:
        if self.forma:
            # Em segundos inteiros, o sinal que gira fica parado: durante a carga, o tempo do Python é dos imports, e não de desenhar quadros.
            self.tela.mostra(self.forma, self.cena(), 0.0, time.monotonic() // 1, self.tamanho)

    def atende(self) -> None:
        """Um instante para a janela, no meio da carga: recebe os cliques e mostra o que mudou."""
        self.mostra()
        self.raiz.update()

    def falhou(self) -> None:
        """O programa não abriu. A janela fica, para dizer isso e poder ser fechada."""
        traceback.print_exc()
        sys.stdout.flush()
        self.erro, self.forma = "Não consegui abrir. O motivo está no arquivo ultimo.log", self.forma or "regular"
        self.fica()

    def fica(self) -> None:
        self.raiz.after(50, self.fica)
        self.mostra()
