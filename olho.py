"""Pergunta ao Windows o que está sob o clique e onde está o cursor de texto.

Usa a Automação da Interface, o recurso que os leitores de tela usam. É local
e leva milissegundos: nada sai do computador.
"""
import concurrent.futures as cf
import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass

import comtypes
import comtypes.client

ESPERA_S = 0.8  # programa travado não pode segurar o Freefall
LISTA_S = 0.7  # ler todos os botões de uma página grande demora mais
TIPOS = {
    50000: "botão", 50002: "caixa de seleção", 50003: "lista suspensa", 50004: "campo", 50005: "link",
    50006: "imagem", 50007: "item de lista", 50008: "lista", 50011: "item de menu", 50013: "opção",
    50018: "abas", 50019: "aba", 50020: "texto", 50024: "item", 50025: "personalizado", 50026: "grupo",
    50029: "item de dados", 50030: "documento", 50031: "botão", 50032: "janela", 50033: "painel",
}  # fmt: skip


# Como o Freefall chama os tipos que as travas dele conhecem.
PAPEIS = {
    "botão": "button", "campo": "field", "documento": "document", "lista suspensa": "combobox", "link": "link",
    "aba": "tab", "item de menu": "menuitem", "item de lista": "listitem", "item": "treeitem", "texto": "text",
    "imagem": "image", "item de dados": "cell",
}  # fmt: skip


# O que vale mostrar na lista de botões e campos. Texto e áreas ficam de fora.
CLICAVEIS = {50000, 50002, 50003, 50004, 50005, 50007, 50011, 50013, 50019, 50024, 50029, 50031, 50035}
_NOME, _TIPO, _AREA, _VALE, _FORA, _SENHA = 30005, 30003, 30001, 30010, 30022, 30019  # propriedades do Windows


@dataclass(frozen=True)
class Controle:
    """Um botão, link ou campo visível, com a posição na tela."""

    nome: str
    tipo: str
    x: int
    y: int
    w: int
    h: int
    ativo: bool = True
    senha: bool = False

    @property
    def meio(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2


@dataclass(frozen=True)
class Alvo:
    nome: str
    tipo: str
    senha: bool = False
    programa: str = ""
    grande: bool = False  # ocupa mais de um quarto da tela: é uma área, não um botão

    @property
    def texto(self) -> bool:
        return self.senha or self.tipo in ("campo", "documento", "lista suspensa")

    def elemento(self) -> dict:
        """No formato das travas do Freefall."""
        return {"role": PAPEIS.get(self.tipo, "group"), "title": self.nome, "secure": self.senha}


_k32 = ctypes.WinDLL("kernel32")  # uma vez só: abrir e declarar a cada pergunta custava mais que a pergunta
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, wintypes.LPDWORD]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_u32 = ctypes.WinDLL("user32")
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]


def programa(pid: int) -> str:
    h = _k32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        texto, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return os.path.basename(texto.value).lower() if _k32.QueryFullProcessImageNameW(h, 0, texto, ctypes.byref(n)) else ""
    finally:
        _k32.CloseHandle(h)


DONO_S = 5
_dono = (None, 0, "", 0.0)  # a última resposta: janela, processo, programa e até quando ela vale


def da_janela(h) -> str:
    """O programa dono da janela. O pop-up pergunta 20 vezes por segundo, quase sempre
    da mesma. O Windows dá o número de um processo que fechou a outro: por isso a
    resposta lembrada só serve para o mesmo par de janela e processo, e vence."""
    global _dono
    pid, agora = wintypes.DWORD(), time.monotonic()
    _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    janela, processo, nome, vale = _dono
    if (janela, processo) != (h, pid.value) or agora > vale:
        nome = programa(pid.value)
        if nome:
            _dono = h, pid.value, nome, agora + DONO_S
    return nome


class Olho:
    def __init__(self):
        self.fila = cf.ThreadPoolExecutor(1, thread_name_prefix="olho", initializer=self._abre)

    def _abre(self) -> None:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as u

        self.u, self.uia = u, comtypes.client.CreateObject(u.CUIAutomation, interface=u.IUIAutomation)

    def _alvo(self, busca) -> Alvo | None:
        el = busca()
        if not el:
            return None
        r, m = el.CurrentBoundingRectangle, ctypes.windll.user32.GetSystemMetrics
        return Alvo(
            " ".join((el.CurrentName or "").split())[:120],
            TIPOS.get(el.CurrentControlType, "outro"),
            bool(el.CurrentIsPassword),
            programa(el.CurrentProcessId),
            (r.right - r.left) * (r.bottom - r.top) * 4 > m(0) * m(1),
        )

    def _insiste(self, acao, *args):
        """Logo depois de a janela mudar, o Windows às vezes recusa a primeira
        consulta. A segunda, um instante depois, funciona."""
        for vez in range(3):
            try:
                return acao(*args)
            except comtypes.COMError:
                if vez == 2:
                    raise
                time.sleep(0.06)

    def _pergunta(self, busca) -> Alvo | None:
        """None quando o Windows não sabe, dá erro ou demora."""
        try:
            return self.fila.submit(self._insiste, self._alvo, busca).result(ESPERA_S)
        except Exception:
            return None

    def _lista(self, h: int, tipos: set[int], filtro=None) -> list[tuple]:
        """(elemento, nome, tipo, área, vale, senha) do que está visível na
        janela. As propriedades vêm todas em uma viagem só: é o que torna rápido."""
        filtro = filtro or self.uia.CreatePropertyCondition(_FORA, False)
        pedido = self.uia.CreateCacheRequest()
        for p in (_NOME, _TIPO, _AREA, _VALE, _SENHA):
            pedido.AddProperty(p)
        achados = self.uia.ElementFromHandle(h).FindAllBuildCache(4, filtro, pedido)
        lista = []
        for el in (achados.GetElement(i) for i in range(achados.Length)):
            if (tipo := el.CachedControlType) in tipos:
                nome = " ".join((el.CachedName or "").split())[:80]
                lista.append((el, nome, tipo, el.CachedBoundingRectangle, bool(el.CachedIsEnabled), bool(el.CachedIsPassword)))
        return lista

    def _controles(self, h: int) -> list[Controle]:
        janela, vistos, lista = self.uia.ElementFromHandle(h).CurrentBoundingRectangle, set(), []
        for _, nome, tipo, r, vale, senha in self._lista(h, CLICAVEIS):
            x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
            dentro = janela.left <= x < janela.right and janela.top <= y < janela.bottom and r.right - r.left > 3 and r.bottom - r.top > 3
            marca = (nome, x // 12, y // 12)  # o link e o item de lista em volta dele são o mesmo botão
            if dentro and (nome or tipo == 50004) and marca not in vistos:
                vistos.add(marca)
                lista.append(Controle("" if senha else nome, TIPOS.get(tipo, "item"), r.left, r.top, r.right - r.left, r.bottom - r.top, vale, senha))
        return lista

    def controles(self, h: int = 0) -> list[Controle]:
        """Botões, links e campos visíveis da janela `h`, ou da que está em uso."""
        try:
            return self.fila.submit(self._insiste, self._controles, h or _u32.GetForegroundWindow()).result(LISTA_S)
        except Exception:
            return []

    def abas(self, h: int) -> list[tuple]:
        """(elemento, nome) das abas da janela `h`, mesmo minimizada."""
        todas = lambda: self._lista(h, {50019}, self.uia.CreatePropertyCondition(_TIPO, 50019))  # noqa: E731
        try:
            return [(el, nome) for el, nome, *_ in self.fila.submit(self._insiste, todas).result(2)]
        except Exception as erro:
            print(f"abas: {erro!r}")
            return []

    def _mostra(self, el) -> None:
        el.GetCurrentPattern(10010).QueryInterface(self.u.IUIAutomationSelectionItemPattern).Select()

    def aba(self, h: int, serve) -> bool:
        """Pede ao navegador a primeira aba da janela `h` cujo nome passa em
        `serve`. Ele às vezes demora ou reclama e troca do mesmo jeito: quem
        chama confere pelo título da janela."""
        el = next((el for el, nome in self.abas(h) if serve(nome)), None)
        if el is None:
            return False
        cf.wait([self.fila.submit(self._insiste, self._mostra, el)], 0.5)
        return True

    def sob(self, x: float, y: float) -> Alvo | None:
        return self._pergunta(lambda: self.uia.ElementFromPoint(self.u.tagPOINT(int(x), int(y))))

    def frente(self) -> str:
        """O programa da janela em uso."""
        return da_janela(_u32.GetForegroundWindow())

    def foco(self) -> Alvo | None:
        return self._pergunta(lambda: self.uia.GetFocusedElement())
