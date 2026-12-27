"""Pergunta ao Windows o que está sob o clique e onde está o cursor de texto.

Usa a Automação da Interface, o recurso que os leitores de tela usam. É local
e leva milissegundos: nada sai do computador.
"""
import concurrent.futures as cf
import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

import comtypes
import comtypes.client

ESPERA_S = 0.8  # programa travado não pode segurar o Freefall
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


def _programa(pid: int) -> str:
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, wintypes.LPDWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        texto, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return os.path.basename(texto.value).lower() if k.QueryFullProcessImageNameW(h, 0, texto, ctypes.byref(n)) else ""
    finally:
        k.CloseHandle(h)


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
            _programa(el.CurrentProcessId),
            (r.right - r.left) * (r.bottom - r.top) * 4 > m(0) * m(1),
        )

    def _pergunta(self, busca) -> Alvo | None:
        """None quando o Windows não sabe, dá erro ou demora."""
        try:
            return self.fila.submit(self._alvo, busca).result(ESPERA_S)
        except Exception:
            return None

    def sob(self, x: float, y: float) -> Alvo | None:
        return self._pergunta(lambda: self.uia.ElementFromPoint(self.u.tagPOINT(int(x), int(y))))

    def foco(self) -> Alvo | None:
        return self._pergunta(lambda: self.uia.GetFocusedElement())
