"""Pop-up do Freefall: abre já ouvindo e executa os pedidos falados.

Tecla única (um toque no Ctrl, sozinho): pausa e retoma; quando há uma pergunta
de risco na tela, autoriza; quando o computador está lendo, cala. O botão Pausar vale
sempre, até no meio de uma tarefa, de uma pergunta ou da leitura. Pedidos
simples são feitos aqui mesmo (atalhos.py, anki.py e janelas.py); os outros,
pelas assinaturas da pessoa (motores.py). Não altera o código original do
Freefall: só troca partes dele na memória.
"""
import asyncio
import collections
import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import winsound
from ctypes import wintypes
from dataclasses import dataclass, replace
from pathlib import Path

import freefall.cli as cli
import freefall.safety as safety
from freefall.act import interrupt_win as win
from freefall.audio import local_speech
from freefall.audio.utterance import is_stop
from freefall.audio.voice import VoicePipeline
from freefall.config import split_spec

import anki
import antigo
import atalhos
import avalia
import comandos
import janelas
import juizo
import leitor
import microfone
import modelos
import motores
import ouvido
import tema
import uso
import visual
from agentes import fast, ligeiro, livre
from conversa import conversa, e_combinado, pede_correcao

AQUI = Path(__file__).resolve().parent
AJUSTES = AQUI / "ajustes.json"
ESPERA_AUTORIZACAO_S = 20
OCIOSA_S = 300  # o Edge da leitura ocupa memória: fecha se ficar sem uso
CHAMADA_S = 8  # depois de "Freefall" sozinho, o que vier é pedido
FALA_MINIMA_S = 0.5  # fala solta mais curta que isso costuma ser "hum" ou barulho
TOQUE_MAX_S = 0.5
PASSA_S = 0.3  # quanto o pop-up fica fora da frente de cada clique da IA
REPETE_S = 1.2  # tecla presa: o Windows repete o aviso de "desceu" antes disso
# "Ctrl" é qualquer um dos dois: o notebook da pessoa só tem o esquerdo.
TECLAS = {"Ctrl": (0xA2, 0xA3), "Ctrl direito": (0xA3,), "Insert": (0x2D,), "Pause": (0x13,), "Scroll Lock": (0x91,), "Menu": (0x5D,)}
INJETADA = 0x10  # LLKHF_INJECTED: tecla criada por programa, não pela pessoa

cerebro = None  # Brain do pedido atual
pendente = ""  # pedido a repetir porque a assinatura falhou antes de agir
pausado = threading.Event()
perguntando = threading.Event()
autorizado = threading.Event()
trocou = threading.Event()  # a pessoa escolheu outra assinatura, modelo ou modo
real = False
chamada_ate = 0.0
nota_em = 0.0  # quando o último cartão teve a nota dada
avisos: queue.Queue = queue.Queue()  # (estado, texto) para o pop-up


def nome_tecla() -> str:
    arq = AQUI / "tecla.txt"
    escrita = arq.read_text("utf-8-sig").strip().lower() if arq.exists() else ""
    return next((nome for nome in TECLAS if nome.lower() == escrita), "Ctrl")


# ------------------------------------------------------------------ travas
def pedido_atual() -> str:
    return getattr(cerebro, "task", None) or ""


def em_portugues(comando: str) -> str:
    verbo, _, resto = comando.partition(" ")
    nomes = {"press": "apertar", "click": "clicar em", "double": "clique duplo em", "type": "digitar", "drag": "arrastar"}
    return f"{nomes.get(verbo, verbo)} {resto}".strip()


async def confirma(cmd, verdict) -> bool:
    if cerebro.liberado is cmd and motores.generico(verdict):
        return True  # o Windows disse onde a ação cai, e não há risco
    autorizado.clear()
    perguntando.set()
    avisos.put(("pergunta", cerebro.pergunta or em_portugues(safety.gate.describe_command(cmd))))
    try:
        await asyncio.to_thread(winsound.Beep, 600, 250)
        diz(f"Posso {cerebro.pergunta}? Toque no {nome_tecla()} para autorizar." if cerebro.pergunta else "")
        if autorizado.is_set():  # tocou antes de dar tempo de ler a pergunta: queria pausar
            pausa(True)
        fim = time.monotonic() + ESPERA_AUTORIZACAO_S
        while time.monotonic() < fim and not cerebro.killswitch.stopped:
            if autorizado.is_set():
                return True
            await asyncio.sleep(0.03)
        if not cerebro.killswitch.stopped:
            avisos.put(("fala", f"Não fiz: faltou autorizar com um toque no {nome_tecla()}"))
        return False
    finally:
        perguntando.clear()
        voz.para()  # já respondeu: não precisa ouvir a pergunta até o fim
        avisos.put(("fazendo", pedido_atual()))


# ------------------------------------------------------------------- tecla
def tecla_tocada() -> None:
    if perguntando.is_set():
        autorizado.set()
    elif voz.falando:
        voz.para()
    else:
        alterna_pausa()


def alterna_pausa() -> None:
    pausa(not pausado.is_set())


def pausa(sim: bool) -> None:
    """Vale a qualquer momento: corta a fala, a tarefa, a pergunta e a leitura. O que
    foi cortado é esquecido, porque podia ser conversa com outra pessoa."""
    global pendente, chamada_ate
    if not sim:
        microfone.calado.clear()
        pausado.clear()
        avisos.put(("ouvindo", ""))
        return
    pausado.set()
    microfone.cala()
    voz.para()
    pendente, chamada_ate = "", 0.0
    if cerebro is not None:
        cerebro.killswitch.trigger(motores.PAUSA)
    trocou.set()  # acorda quem espera para tentar de novo
    avisos.put(("pausado", ""))


class Toque:
    """Um toque curto e sozinho na tecla. Ctrl+C, Ctrl+clique e afins não contam."""

    def __init__(self, vks: tuple, ao_tocar):
        self.vks, self.ao_tocar = vks, ao_tocar
        self.desde = None  # quando a tecla desceu, enquanto ainda pode ser um toque
        self.vista = None  # o último aviso de "desceu"

    def evento(self, desce: bool, vk: int, flags: int, agora: float) -> None:
        if flags & INJETADA:
            return  # o agente nunca autoriza a si mesmo
        if vk not in self.vks:
            self.desde = None
        elif desce:
            if self.vista is None or agora - self.vista > REPETE_S:
                self.desde = agora
            self.vista = agora
        else:
            if self.desde is not None and agora - self.desde <= TOQUE_MAX_S:
                self.ao_tocar()
            self.desde = self.vista = None


def vigia_tecla(vks: tuple) -> None:
    user32, kernel32 = win._api()
    toque, modulo, mouse = Toque(vks, tecla_tocada), kernel32.GetModuleHandleW(None), None

    def no_mouse(n, wparam, lparam):
        # Clique ou rodinha com a tecla apertada é Ctrl+clique ou zoom. Os da própria IA não contam.
        if n >= 0 and int(wparam) != win.WM_MOUSEMOVE and win.MSLLHOOKSTRUCT.from_address(int(lparam)).dwExtraInfo != win.OUR_TAG:
            toque.desde = None
        return user32.CallNextHookEx(None, n, wparam, lparam)

    def no_teclado(n, wparam, lparam):
        nonlocal mouse
        if n >= 0:
            i = win.KBDLLHOOKSTRUCT.from_address(int(lparam))
            toque.evento(int(wparam) in (win.WM_KEYDOWN, win.WM_SYSKEYDOWN), int(i.vkCode), int(i.flags), time.monotonic())
            # O mouse só é vigiado durante o toque: o tempo todo, atrasaria o ponteiro.
            if toque.desde is not None and not mouse:
                mouse = user32.SetWindowsHookExW(win.WH_MOUSE_LL, gancho_do_mouse, modulo, 0)
            elif toque.desde is None and mouse:
                user32.UnhookWindowsHookEx(mouse)
                mouse = None
        return user32.CallNextHookEx(None, n, wparam, lparam)

    gancho, gancho_do_mouse = win.HOOKPROC(no_teclado), win.HOOKPROC(no_mouse)
    if not user32.SetWindowsHookExW(win.WH_KEYBOARD_LL, gancho, modulo, 0):
        avisos.put(("erro", "a tecla não funcionou; use os botões"))
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        pass


# ------------------------------------------------------- comandos sem IA
tela_anki = anki.Anki()
voz = leitor.Voz(lambda texto: avisos.put(("fala", texto)))
lendo = threading.Event()  # ler cada cartão que aparecer
em_voz_alta = threading.Event()  # dizer em voz alta o que a IA responde
mexeu = threading.Event()  # o cartão deve ter mudado: olhar já
# Agem na janela em uso: no meio de uma tarefa, quem decide a hora é a IA.
DO_COMPUTADOR = {"abrir", "tecla", "rolar", "site", "pasta", "janela", "ir", "clicar", "digitar"}
JANELA = {"minimizar": "Minimizei", "maximizar": "Maximizei", "restaurar": "Restaurei", "fechar": "Fechei", "fechar isto": "Fechei",
          "fechar a aba": "Fechei a aba"}  # fmt: skip
FEITO = {"mostrar": "resposta na tela", "desfazer": "desfeito", "errei": "De novo", "difícil": "Difícil", "bom": "Bom", "fácil": "Fácil"}


def situacao() -> tuple[str, bool]:
    """O que o Anki mostra ("pergunta", "resposta" ou "") e se está na frente."""
    return (tela_anki.lado(), anki.na_frente()) if anki.janela() else ("", False)


def ouvida(texto: str) -> tuple[tuple | None, str]:
    """O que a fala quer dizer, sem fazer nada ainda: (ação que dá para fazer aqui
    ou None, destino se não houver ação ou se ela não der certo). Destinos:
    "parar"; "chamou" (só "Freefall"); "resposta" de um cartão e "pedido", que vão
    para a assinatura; "atrasada" (o fim de uma resposta que já teve nota);
    "conversa", que não era comigo; "sem nota" (parece a resposta de um cartão, mas
    a pessoa não pediu para corrigir, ou está no modo cuidadoso); e "nada"."""
    agora, fazendo = time.monotonic(), bool(pedido_atual())
    chamado = juizo.CHAMADO.match(texto)
    resto = texto[chamado.end():] if chamado else texto  # fmt: skip
    if (fazendo or voz.falando) and is_stop(resto):
        return None, "parar"
    lado, frente = situacao()
    no_cartao, chamando = bool(lado and frente), bool(chamado) or agora < chamada_ate
    acao = atalhos.entende(texto, lado, frente, ligeiro.is_set() or chamando)
    if acao is None and no_cartao and not conversa.combinados():  # com um combinado, a IA precisa ouvir a resposta
        acao = atalhos.emendado(texto, lado)
    desde = microfone.desde() or agora - ouvido.duracao - 1
    eco = voz.cobre(desde) and microfone.limpa() < 0.4 and not avalia.por_cima(resto, voz.texto)
    if acao and (acao[0] in DO_COMPUTADOR and (fazendo or eco) or eco and atalhos.limpa(texto) in atalhos.limpa(voz.texto)):
        acao = None  # "Difícil" dito pelo próprio computador não aperta o botão
    if eco or avalia.PRONTO.fullmatch(texto):
        return acao, "nada"  # pode ser o próprio computador lendo
    if chamado and not re.search(r"\w", resto):
        return acao, "chamou"
    if no_cartao:
        # Quem estuda fala a resposta em voz alta. Só é pedido se a pessoa
        # combinou algo com a IA ("quando eu responder, dê a nota").
        solta = ligeiro.is_set() and (bool(conversa.combinados()) or e_combinado(texto))
        if avalia.corrigindo and avalia.reagindo(texto):
            return acao, "nada"
        if solta and not chamando and avalia.e_resposta(texto):
            if desde < nota_em + 0.5:
                return acao, "atrasada"
            return acao, "nada" if avalia.pensando(texto) else "resposta" if lado == "pergunta" else "pedido"
    else:
        solta = ligeiro.is_set() and len(texto.split()) > 1 and ouvido.falado >= FALA_MINIMA_S
    if chamando or solta or juizo.e_pedido(texto) or pede_correcao(texto):
        return acao, "pedido"
    return acao, "sem nota" if no_cartao and lado == "pergunta" else "conversa"


def para_a_ia(texto: str) -> bool:
    """Faz aqui mesmo o que der. True se o pedido é para a assinatura."""
    global chamada_ate
    if pausado.is_set():
        return False
    acao, destino = ouvida(texto)
    if pausado.is_set():
        return False  # pausou enquanto a fala era entendida
    if acao and faz(*acao):
        chamada_ate = 0.0
        return False
    if destino in ("pedido", "resposta"):
        chamada_ate = 0.0
        voz.para()  # falou por cima da leitura
        if not pedido_atual():
            adianta(texto)
        return True
    if destino == "parar":
        voz.para()
        if pedido_atual():
            cerebro.killswitch.trigger("você mandou parar")
    elif destino == "chamou":
        chamada_ate = time.monotonic() + CHAMADA_S
        avisos.put(("fala", "Pode falar."))
    elif destino == "atrasada":
        avisos.put(("fala", f'Isto chegou depois da nota: "{texto}". Para refazer o cartão, diga "desfazer"'))
    elif destino in ("conversa", "sem nota"):
        avisos.put(("ignorado" if destino == "conversa" else "sem nota", texto))
        print(f"ignorada: {destino}, modo {modo()}, {len(conversa.combinados())} combinado(s)")  # sem o texto: pode ser conversa
    return False


# Quantos segundos de silêncio encerram a fala. Fechar sempre em 0,5 s cortava 1 em
# cada 5 respostas (medido em 28/12/2026: as pausas para lembrar do resto tinham de 0,7
# a 0,9 s, uma de 1,5 e uma de 2,3).
BREVE_S, PEDIDO_S, PELA_METADE_S = 0.5, 1.0, 3.0  # a resposta de um cartão tem ainda avalia.SEGURA_S antes de ele virar
CONTINUA = {"abrir", "site", "pasta", "ir", "digitar", "clicar"}  # "abre o YouTube... e clica no primeiro vídeo"
FALTA = re.compile(
    r"(?:[,;:]|\.\.\.|…|\w\W+(?:e|é|ou|de|do|da|dos|das|em|no|na|nos|nas|com|sem|por|pelo|pela|para|pra|que|o|a|os|as|um|uma|mais|menos|maior|menor|igual|"
    r"são|até|entre|como|tipo|hum+|ah+n?))\W*$", re.I
)  # fmt: skip


def paciencia(texto: str) -> float:
    """Quanto esperar por mais, se até aqui a fala diz isto. Quem deu um comando
    inteiro não espera; quem parou no meio de uma resposta tem tempo de lembrar."""
    if not re.search(r"\w", texto):
        return BREVE_S
    if avalia.ACABOU.search(texto):
        return 0.0
    acao, destino = ouvida(texto)
    if destino in ("parar", "chamou") or acao and acao[0] not in CONTINUA:
        return 0.0
    if avalia.pensando(texto):
        return PELA_METADE_S
    if acao or destino not in ("pedido", "resposta"):
        return BREVE_S
    avisos.put(("ouvi", texto))
    voz.para()  # começou a responder por cima da leitura
    if destino == "resposta" and avalia.cobre(texto, anki.dois_lados()[2]):
        return BREVE_S  # já disse tudo
    return PELA_METADE_S if FALTA.search(texto) else PEDIDO_S


def adianta(texto: str) -> None:
    """ "Abre o YouTube e clica no primeiro vídeo": abre já, e a IA continua."""
    inicio = comandos.comeco(atalhos.crua(texto))
    acao = atalhos.entende(inicio) if inicio else None
    if real and acao and acao[0] in ("abrir", "site", "pasta") and faz(*acao):
        conversa.anota(inicio, "done: it is already open, go on from there")


def faz(acao: str, alvo) -> bool:
    """Faz aqui mesmo. False se não deu: aí o pedido segue o caminho normal."""
    if acao == "pausar":
        pausa(True)
    elif acao == "modo":
        muda_modo(alvo)
    elif acao == "fast":
        liga_fast(alvo)
    elif acao == "esquecer":
        conversa.esquece()
        avisos.put(("fala", "Esqueci os pedidos e combinados desta sessão"))
    elif acao == "empresa":
        usa_empresa(alvo)
    elif acao == "modelo":
        usa_modelo(alvo)
    elif acao == "leitura":
        liga_leitura(alvo)
    elif acao == "falas":
        liga_falas(alvo)
    elif acao == "repetir a fala":
        repete_fala()
    elif acao == "tamanho":
        muda_tamanho(alvo)
    elif acao == "ler":
        le(alvo)
    elif not real:
        avisos.put(("fala", f"Simulado, não fiz: {acao} {alvo[0] if isinstance(alvo, tuple) else alvo}"))
    elif acao == "anki":
        no_anki(alvo)
    elif acao == "som":
        atalhos.som(alvo)
        avisos.put(("fala", {"mais": "Volume +10%", "menos": "Volume -10%"}.get(alvo, "Feito")))
    else:
        inicio = time.monotonic()
        aviso = no_computador(acao, alvo)
        print(f"sem IA, {acao}: {1000 * (time.monotonic() - inicio):.0f} ms, {'feito' if aviso else 'não deu'}")
        if aviso:
            avisos.put(("fala", aviso))
        return bool(aviso)
    return True


def no_computador(acao: str, alvo) -> str:
    """Age na janela em uso. Devolve o que mostrar no pop-up, ou "" se não deu."""
    if acao == "tecla":
        janelas.aperta(alvo[0])
        return alvo[1]
    if acao == "rolar":
        janelas.rola(*alvo)
        return "Rolei para baixo" if alvo[0] > 0 else "Rolei para cima"
    if acao == "abrir":
        return f"Abrindo {janelas.abre_programa(alvo)}"
    if acao == "site":
        janelas.abre_site(alvo[1])
        return f"Abrindo {alvo[0]}"
    if acao == "pasta":
        nome = janelas.abre_pasta(*alvo)
        return nome and f"Abrindo a pasta {nome}"
    if acao == "janela":
        verbo, nome = alvo
        return "" if janelas.janela(verbo, nome) else f"{JANELA[verbo]} {nome or 'o que estava em uso'}"
    if acao == "ir":
        nome, so_aba = alvo
        chegou = janelas.vai(nome, so_aba)
        if not chegou and (outro := atalhos.entende(f"abre {nome}")) and outro[0] in ("abrir", "site"):
            return no_computador(*outro)  # não estava aberto
        return chegou and f"Fui para {chegou}"
    if acao == "clicar":
        nome = janelas.clica(alvo, livre.is_set())
        return nome and f'Cliquei em "{nome}"'
    return "Escrevi" if janelas.digita(alvo) else ""


def deu_nota() -> None:
    """O próximo cartão está na tela: o que já vinha sendo dito era do anterior."""
    global nota_em
    nota_em = time.monotonic()
    mexeu.set()


def no_anki(o_que: str) -> None:
    inicio = time.monotonic()
    falta = anki.desfaz() if o_que == "desfazer" else tela_anki.aperta(o_que)
    texto = "Anki: " + (falta or FEITO[o_que])
    if not falta:
        deu_nota() if o_que in anki.NOTAS else mexeu.set()
        texto += '. Para voltar, diga "desfazer"' if o_que in anki.NOTAS else ""
    print(f"Anki {o_que}: {1000 * (time.monotonic() - inicio):.0f} ms, {texto}")
    avisos.put(("fala", texto))


# ------------------------------------------------- a IA e os cartões em voz alta
_ENSINA = re.compile(r'[^.!?]*\bdiga "[^"]*"[^.!?]*[.!?]?')  # dito em voz alta, o microfone ouviria o comando
_dita = None  # (pedido, fala) por último: a nota é mostrada duas vezes, antes e depois de o botão ser apertado


def fala_da_ia(texto: str) -> None:
    """Mostra o que a IA respondeu e, se a pessoa quiser, diz em voz alta."""
    global _dita
    avisos.put(("resposta", texto))
    dizer = "Bom." if texto.startswith("Bom. Igual") else _ENSINA.sub("", texto).strip()
    repetida = _dita and _dita[0] is cerebro and _dita[1] == dizer
    if repetida or not em_voz_alta.is_set():
        return
    if getattr(cerebro, "cartao", None) and cerebro._passou_do_cartao():
        return  # dita agora, sairia em cima da pergunta seguinte: fica só escrita
    if diz(dizer):
        _dita = cerebro, dizer


def diz(texto: str) -> bool:
    return bool(texto) and em_voz_alta.is_set() and not pausado.is_set() and voz.diz(texto, depois=True)


def liga_falas(sim: bool) -> None:
    if sim and not voz.abre():
        return
    (em_voz_alta.set if sim else em_voz_alta.clear)()
    if not sim:
        voz.para() if lendo.is_set() else voz.fecha()
    guarda_ajustes()
    avisos.put(("fala", f"Vou dizer em voz alta o que eu responder, com {voz.nome}" if sim else "Fico em silêncio: só escrevo"))


def le(qual: str = "") -> None:
    """Lê o lado pedido, ou o que está na tela."""
    lado = tela_anki.lado()
    if qual == "resposta" and lado == "pergunta" and real:
        no_anki("mostrar")
        if lendo.is_set():
            return  # quem acompanha os cartões já vai ler
    marca, texto = anki.cartao((qual or lado) == "resposta")
    if not marca:
        avisos.put(("fala", "Não achei cartão para ler. O Anki precisa estar em uma revisão."))
    elif not voz.diz(texto):
        avisos.put(("fala", "Este cartão não tem texto para ler."))


def liga_leitura(sim: bool) -> None:
    if sim and not voz.abre():
        return
    (lendo.set if sim else lendo.clear)()
    if sim:
        mexeu.set()
    else:
        voz.para() if em_voz_alta.is_set() else voz.fecha()
    guarda_ajustes()
    avisos.put(("fala", f"Leitura dos cartões ligada, com {voz.nome}" if sim else "Leitura dos cartões desligada"))


def troca_voz() -> None:
    """Próxima voz, com uma frase para experimentar."""
    voz.nome = leitor.VOZES[(leitor.VOZES.index(voz.nome) + 1) % len(leitor.VOZES)]
    guarda_ajustes()
    voz.diz(f"Oi, eu sou {voz.nome}. É com esta voz que eu leio os seus cartões.")


def acompanha() -> None:
    """Com a leitura ligada, lê cada cartão que aparece, por voz ou por clique."""
    visto: tuple = ()
    while True:
        pressa = mexeu.wait(0.2 if lendo.is_set() else 0.5)  # a leitura do cartão que saiu da tela para neste tempo
        mexeu.clear()
        if not lendo.is_set():
            visto = ()
            if voz.parada_ha(OCIOSA_S):
                voz.fecha()  # aberta só para ler um cartão ou dar uma amostra
        elif not pausado.is_set() and anki.na_frente():
            novo = tenta(lambda: novidade(visto, 20 if pressa else 1))
            visto = novo if isinstance(novo, tuple) else visto


def novidade(visto: tuple, vezes: int) -> tuple:
    """Lê o cartão se ele mudou. Depois de um comando, insiste até mudar. `visto`: o último
    lido, com "fora" no fim se a revisão saiu da tela depois dele."""
    lida = visto[:3]
    for _ in range(vezes):
        lado = tela_anki.lado()
        marca, texto = anki.cartao(lado == "resposta") if lado else ((), "")
        if marca and (marca == lida or lida and lida[0] and marca[1:] == lida[1:]):  # já li, ou é a pergunta do cartão que já virou
            visto = lida
        elif marca and firme(marca, visto):
            if pausado.is_set():
                return visto  # lê quando a pessoa voltar
            if not (marca[0] and marca[1:] == avalia.corrigindo):  # esta só é lida para quem errou
                voz.diz(texto)  # cala o que ainda vinha do cartão anterior
            return marca
        if not lado and visto and visto == lida and saiu_da_revisao():
            voz.para()  # acabou a revisão. O cartão fica lembrado: os botões podem ter só demorado a aparecer
            return (*lida, "fora")
        if vezes > 1:
            time.sleep(0.05)
    return visto


def saiu_da_revisao() -> bool:
    """Os botões sumiram mesmo? Com imagem grande, eles podem só demorar a aparecer."""
    for _ in range(3):
        time.sleep(0.1)
        if tela_anki.lado():
            return False
    return True


def firme(marca: tuple, visto: tuple) -> bool:
    """Todo cartão começa pela pergunta. Ver a resposta de um cartão novo quer
    dizer, quase sempre, que os botões ainda são os do anterior: espera, para
    não ler a resposta antes da hora."""
    if marca[0] and marca[1:] != visto[1:3]:
        for _ in range(8):
            time.sleep(0.05)
            if tela_anki.lado() != "resposta":
                return False
    return True


# ------------------------------------------------- o que foi dito, para o painel do Anki
_NOTA = re.compile(r"(?:Anki: )?(De novo|Difícil|Bom|Fácil)\.\s*")


def separa_nota(texto: str) -> tuple[str, str]:
    """ "Difícil. Faltou a cetonemia." -> ("Difícil", "Faltou a cetonemia.")"""
    nota = _NOTA.match(texto)
    return (nota[1], texto[nota.end() :].strip()) if nota else ("", texto)


@dataclass
class Fala:
    nota: str  # a do cartão, se a fala trouxe uma
    texto: str
    ouvi: str  # o que a pessoa tinha dito


class Diario:
    """As últimas falas da IA, cada uma com a nota e com o que ela ouviu."""

    def __init__(self):
        self.falas, self.ouvi, self.nova = collections.deque(maxlen=20), "", True

    def ouviu(self, texto: str) -> None:
        self.ouvi, self.nova = texto, True

    def disse(self, texto: str) -> None:
        nota, resto = separa_nota(texto)
        fala = Fala(nota, _ENSINA.sub("", resto).strip(), self.ouvi)
        # A nota é mostrada antes e depois de o botão ser apertado: é a mesma fala.
        if not self.nova and self.falas and (self.falas[-1].nota, self.falas[-1].texto) == (fala.nota, fala.texto):
            return
        self.falas.append(fala)
        self.nova = False


diario = Diario()


def repete_fala() -> None:
    """Diz em voz alta a última fala, com as falas ligadas ou não."""
    if not diario.falas:
        avisos.put(("fala", "Ainda não falei nada nesta sessão"))
        return
    f = diario.falas[-1]
    voz.diz(f"{f.nota}. {f.texto}" if f.nota else f.texto)


# ------------------------------------------------------------------ ajustes
TAMANHOS = ("círculo", "regular", "grande", "anki")
tamanho = antes_do_anki = "regular"
lugares: dict = {}  # onde a pessoa deixou cada tamanho na tela


def muda_tamanho(novo: str) -> None:
    """O pop-up vira círculo, barra, barra grande ou painel ao lado do Anki."""
    global tamanho, antes_do_anki
    if novo == "anterior":
        novo = antes_do_anki if tamanho == "anki" else tamanho
    if tamanho != "anki":
        antes_do_anki = tamanho
    tamanho = novo
    guarda_ajustes()
    if novo == "anki" and not (h := anki.janela()):
        avisos.put(("fala", "O Anki não está aberto. Quando ele abrir, eu fico ao lado dele"))
    elif novo == "anki" and real:
        threading.Thread(target=lambda: tenta(lambda: janelas.traz(h)), daemon=True).start()


SOME_S = 1.0  # quanto o painel espera, com outro programa na frente, antes de encolher


class Forma:
    """Qual forma aparece agora. O painel do Anki só vale com o Anki na frente: sobre
    outro programa ele taparia a tela, então o pop-up volta ao tamanho de antes."""

    def __init__(self):
        self.visto, self.encosto = 0.0, janelas.Encosto()

    def agora(self) -> str:
        if tamanho != "anki":
            return tamanho
        if anki.em_uso():
            self.visto = time.monotonic()
        return "anki" if time.monotonic() - self.visto < SOME_S else antes_do_anki

    def arruma_o_anki(self) -> None:
        """O Anki fica com o resto da tela enquanto o modo durar, e depois volta como estava."""
        if tamanho != "anki":
            self.encosto.devolve()
        elif (h := anki.janela()) and h != self.encosto.h:
            area = janelas.area_util(h)
            self.encosto.encosta(h, area[2] - visual.largura_do_painel(area))


def guarda_ajustes() -> None:
    a = {"voz": voz.nome, "ler": lendo.is_set(), "falar": em_voz_alta.is_set(), "tamanho": tamanho, "antes do anki": antes_do_anki, "lugares": lugares, "tema": tema.atual.nome}
    AJUSTES.write_text(json.dumps(a, ensure_ascii=False), "utf-8")


def le_ajustes() -> None:
    """Menos o tema: porta.py já o leu, e a pessoa pode ter trocado enquanto o programa carregava."""
    global tamanho, antes_do_anki
    try:
        a = json.loads(AJUSTES.read_text("utf-8"))
    except (OSError, ValueError):
        return
    if a.get("voz") in leitor.VOZES:
        voz.nome = a["voz"]
    if a.get("tamanho") in TAMANHOS and a.get("antes do anki") in TAMANHOS[:3]:
        tamanho, antes_do_anki = a["tamanho"], a["antes do anki"]
    lugares.update({f: tuple(p) for f, p in (a.get("lugares") or {}).items() if f in TAMANHOS and len(p) == 2})
    for qual, chave in ((lendo, "ler"), (em_voz_alta, "falar")):
        if a.get(chave) and voz.abre():
            qual.set()


MODOS = {
    "cuidadoso": "Modo cuidadoso: só faço o que parecer pedido",
    "rápido": "Modo rápido: tudo o que você falar é pedido. Enviar, apagar e pagar ainda perguntam",
    "total": "Permissão total: não pergunto nada, nem para enviar, apagar ou pagar. Vale para qualquer voz que o microfone "
             "ouvir, e um texto na tela pode enganar a IA. Desligue o cadeado quando terminar",
}  # fmt: skip


def modo() -> str:
    return "total" if livre.is_set() else "rápido" if ligeiro.is_set() else "cuidadoso"


antes_do_total = "rápido"  # para onde volta quem desliga a permissão total


def muda_modo(novo: str) -> None:
    global antes_do_total
    if novo == "anterior":
        novo = antes_do_total if modo() == "total" else modo()
    if novo == "total" and modo() != "total":
        antes_do_total = modo()
    (livre.set if novo == "total" else livre.clear)()
    (ligeiro.clear if novo == "cuidadoso" else ligeiro.set)()
    avisos.put(("fala", MODOS[novo]))
    if rodizio is not None and not rodizio.atual.startswith("chatgpt:"):
        trocou.set()  # reabre o Claude ou o Antigravity já com as novas instruções


def liga_fast(sim: bool) -> None:
    """A fila "Fast" do ChatGPT. Nunca liga sozinha: nem em outro modo, nem ao abrir."""
    (fast.set if sim else fast.clear)()
    avisos.put(("fala", "Fast do ChatGPT ligado: responde antes e gasta mais do plano" if sim else "Fast do ChatGPT desligado"))


# --------------------------------------------------------------------- voz
_voz_original = cli._voice_start


def espera(texto: str) -> float:
    """`paciencia`, sem que um erro prenda a escuta."""
    segundos = BREVE_S if pausado.is_set() else tenta(lambda: paciencia(texto))
    return segundos if isinstance(segundos, float) else PEDIDO_S


async def dirigida(self, texto: str, partial: bool = False):
    """É comigo? Decidido neste computador: conversa não é enviada a ninguém."""
    vai = False if partial else await asyncio.to_thread(tenta, lambda: para_a_ia(texto))
    if isinstance(vai, BaseException):
        avisos.put(("fala", "Não consegui fazer isso (veja ultimo.log)"))
    return (1.0 if vai is True else 0.0), 0.0


async def transcreve(self, pcm: bytes, rate: int) -> str:
    """No lugar da transcrição do Freefall."""
    inicio = time.monotonic()
    texto = await asyncio.to_thread(ouvido.transcreve, pcm, rate)
    print(f"transcrita em {time.monotonic() - inicio:.2f} s")
    return texto


async def voz_continua(args, cfg, decider, brain, out):
    """Ouve até chegar um pedido, uma pausa, uma troca ou Esc duas vezes."""
    global cerebro, pendente
    cerebro, brain._voice_task = brain, None
    if pausado.is_set():  # pausou enquanto este pedido se preparava
        pendente = ""
        return None
    # Enquanto só ouve, usar o mouse ou o teclado não interrompe nada.
    brain.interrupt = lambda *a, **k: None
    brain.aquece()
    texto, pendente = pendente, ""
    # Sem transcrever a fala pela metade: aqui isso era descartado e só
    # atrasava a transcrição final.
    cfg = replace(cfg, partial_every_s=1e9)
    tarefa = asyncio.create_task(_voz_original(args, cfg, decider, brain, out))
    try:
        if texto:
            await asyncio.sleep(0)  # liga o microfone: "para" vale também aqui
        else:
            avisos.put(("ouvindo", ""))
            while not tarefa.done():
                if pausado.is_set() or trocou.is_set() or brain.killswitch.stopped:
                    tarefa.cancel()
                    await asyncio.gather(tarefa, return_exceptions=True)
                    return None
                await asyncio.wait({tarefa}, timeout=0.1)
            texto = tarefa.result()
        if texto:
            avisos.put(("fazendo", texto))
        return texto
    finally:
        del brain.interrupt
        if not texto:
            await brain.esfria()


def instala() -> None:
    motores.instala()
    microfone.instala()
    motores.ao_falar = fala_da_ia
    motores.atalho = lambda cerebro, pedido: avalia.corrige(cerebro, pedido, tela_anki, deu_nota, voz, lendo.is_set())
    microfone.paciencia = espera
    microfone.tocando = lambda: voz.soando()
    voz.ja_falam = lambda: pausado.is_set() or microfone.falando() and microfone.volume() >= avalia.PERTO_DB
    microfone.ao_trocar = lambda nome: avisos.put(("fala", f"Agora ouço por: {nome}"))
    safety.terminal_confirm = confirma
    cli._voice_start = voz_continua
    VoicePipeline._addressed = dirigida
    local_speech.LocalTranscription.transcribe = transcreve


# -------------------------------------------------------------- assinaturas
class Rodizio:
    """Usa uma assinatura até ela falhar e então passa à próxima."""

    def __init__(self, ordem: list[str], fora: list[str]):
        self.ordem, self.fora, self.i, self.falhas = ordem, fora, 0, 0

    @property
    def atual(self) -> str:
        return self.ordem[self.i]

    @property
    def fila(self) -> list[str]:
        """A que está em uso e as reservas, na ordem em que assumem."""
        return self.ordem[self.i :] + self.ordem[: self.i]

    def de(self, empresa: str) -> str:
        """O modelo escolhido para esta assinatura, ligada ou não. "" se ela não está instalada."""
        return next((m for m in self.fila + self.fora if split_spec(m)[0] == empresa), "")

    def deu_certo(self) -> None:
        self.falhas = 0

    def passa(self) -> None:
        self.i = (self.i + 1) % len(self.ordem)

    def falhou(self) -> bool:
        """Passa à próxima. True quando todas falharam em seguida."""
        self.passa()
        self.falhas += 1
        if self.falhas >= len(self.ordem):
            self.falhas = 0
            return True
        return False


rodizio = None


def nome_do_motor(espec: str) -> str:
    return f"{motores.nome(espec)} {modelos.nome(espec)}"


def usa_empresa(empresa: str) -> None:
    """Passa para esta assinatura e lembra da escolha. A que estava em uso vira a 1ª reserva."""
    if rodizio is None:
        return
    if m := rodizio.de(empresa):
        _usa([m, *(x for x in rodizio.fila if x != m)], [x for x in rodizio.fora if x != m], m)
    else:
        avisos.put(("fala", f"{motores.NOMES[empresa]} não está instalado neste computador"))


def usa_modelo(n: int) -> None:
    """Por voz: um dos três modelos da assinatura em uso, do mais leve ao mais forte."""
    empresa = split_spec(rodizio.atual)[0] if rodizio else ""
    if empresa in modelos.MODELOS:
        escolhe(empresa, modelos.separa(f"{empresa}:{modelos.MODELOS[empresa][n][1]}")[1])


def escolhe(empresa: str, id: str = "", nivel: str = "") -> None:
    """Outro modelo para esta assinatura, ou mais ou menos tempo pensando. O que não
    for dito fica como está."""
    if rodizio is None or not (antes := rodizio.de(empresa)):
        return
    _, id_antes, nivel_antes = modelos.separa(antes)
    novo = modelos.junta(empresa, id or id_antes, nivel or nivel_antes)
    _usa(*([novo if m == antes else m for m in lista] for lista in (rodizio.fila, rodizio.fora)), novo)


def muda_reserva(empresa: str) -> None:
    """1ª reserva -> 2ª reserva -> desligada -> 1ª reserva. A que está em uso só sai
    quando outra entra no lugar."""
    if rodizio is None or (m := rodizio.de(empresa)) in ("", rodizio.atual):
        return
    fila, fora = [x for x in rodizio.fila if x != m], [x for x in rodizio.fora if x != m]
    lugar = rodizio.fila.index(m) + 1 if m in rodizio.fila else 1
    (fila if lugar <= len(fila) else fora).insert(lugar, m)
    _usa(fila, fora, "")
    avisos.put(("fala", f"{motores.NOMES[empresa]}: {reserva(empresa)}. " + (
        "Assume se a anterior falhar ou chegar no limite" if m in fila else "Não é usada nem se as outras falharem")))  # fmt: skip


def reserva(empresa: str) -> str:
    if rodizio is None:
        return ""
    lugar = next((i for i, m in enumerate(rodizio.fila) if split_spec(m)[0] == empresa), None)
    if lugar is None:
        return "desligada" if rodizio.de(empresa) else "não está instalado"
    return f"{lugar}ª reserva" if lugar else "em uso agora"


def _usa(fila: list[str], fora: list[str], escolhida: str) -> None:
    """A primeira da fila passa a ser a que está em uso. Troca o rodízio inteiro de uma
    vez, porque o ciclo pode estar lendo."""
    global rodizio
    antes, rodizio = rodizio.atual, Rodizio(fila, fora)
    motores.salva_ordem(fila, fora)
    avisos.put(("motor", nome_do_motor(rodizio.atual)))
    if rodizio.atual != antes:
        avisos.put(("fala", f"Agora uso {nome_do_motor(rodizio.atual)}"))
        trocou.set()
    elif escolhida == antes:
        avisos.put(("fala", f"Já estou usando {nome_do_motor(antes)}"))
    elif escolhida:
        avisos.put(("fala", f"Guardei: {nome_do_motor(escolhida)}. Para usar agora, clique em {motores.nome(escolhida)}"))


def porque(erro: str) -> str:
    for padrao, texto in (
        (r"model\b.*(?:not supported|may not exist)|unknown model", "não aceita mais este modelo (escolha outro na engrenagem)"),
        (r"limit|quota|429|exhaust", "chegou no limite do plano"),
        (r"sign\w*.?in|log\w*.?in|auth|401|403|credential", "precisa entrar na conta de novo"),
        (r"longer than|time.?out|timed out", "demorou demais"),
    ):
        if re.search(padrao, erro, re.I):
            return texto
    return "falhou"


def argumentos(motor: str, real: bool) -> list[str]:
    return [
        "run", "--voice", "--stt", ouvido.RESERVA, "--stt-language", "pt-BR",
        "--provider", motor, "--decider", "local", "--quiet",
        *(["--live", "--yes-live"] if real else ["--dry-run"]),
    ]  # fmt: skip


# ------------------------------------------------------------------- ciclo
def sobra() -> str:
    """O que a pessoa pediu no fim da tarefa e o modelo não chegou a ouvir. O
    que dá para fazer sem IA já é feito aqui."""
    if cerebro is None or cerebro.killswitch.stopped or pausado.is_set():
        return ""
    texto = " ".join(cerebro.novas_falas())
    if texto and (acao := atalhos.entende(texto, *situacao(), ligeiro.is_set())) and faz(*acao):
        return ""
    return texto


class Registro:
    """Recebe o texto do Freefall: grava em ultimo.log e avisa o pop-up."""

    encoding = "utf-8"

    def __init__(self, arquivo):
        self.arquivo, self.resto, self.erro = arquivo, "", ""

    def write(self, s: str) -> int:
        self.arquivo.write(s)
        self.resto += s
        *linhas, self.resto = self.resto.split("\n")
        for linha in linhas:
            self.linha(linha)
        return len(s)

    def linha(self, linha: str) -> None:
        if m := re.search(r"\] result: (\w+)(.*)", linha):
            if m[1] == "error":
                self.erro = m[2]
            avisos.put(("resultado", "ignorado" if motores.agentes.IGNORADO in m[2] else m[1]))

    def flush(self) -> None:
        self.arquivo.flush()

    def isatty(self) -> bool:
        return False


def ciclo(real: bool, registro: Registro) -> None:
    global rodizio, cerebro, pendente
    avisos.put(("carregando", ""))
    ordem, fora = motores.le_ordem()
    if not ordem:
        avisos.put(("erro", "não achei Codex, Claude nem Antigravity instalados"))
        return
    rodizio = Rodizio(ordem, fora)
    avisos.put(("motor", nome_do_motor(rodizio.atual)))
    if rodizio.atual.startswith("chatgpt:"):  # adianta enquanto a voz carrega
        threading.Thread(target=lambda: tenta(motores.comando_chatgpt), daemon=True).start()
    elif split_spec(rodizio.atual)[0] in motores.agentes.TIPOS:
        tenta(motores.ponte)  # o servidor das ferramentas também abre enquanto a voz carrega
    detector = threading.Thread(target=microfone.prepara, daemon=True)
    detector.start()
    ouvido.carrega()
    detector.join()
    if pausado.is_set():
        avisos.put(("pausado", ""))
    while True:
        if pausado.is_set():
            microfone.fecha()
            while pausado.is_set():
                time.sleep(0.05)
            tenta(microfone.ouve)  # a pessoa já fala assim que volta: não espera a assinatura abrir
        trocou.clear()
        motor, inicio, codigo = rodizio.atual, time.monotonic(), 0
        cerebro, registro.erro = None, ""
        avisos.put(("motor", nome_do_motor(motor)))
        if (erro := tenta(lambda: motores.prepara(motor))) is None:
            erro = tenta(lambda: cli.main(argumentos(motor, real)))
            codigo = 2 if isinstance(erro, BaseException) else erro
            erro = registro.erro
        registro.flush()
        if pausado.is_set() or cerebro is not None and cerebro.killswitch.reason == motores.PAUSA:
            pendente = ""
            continue  # foi a pessoa que parou: não é falha da assinatura
        if not erro:
            rodizio.deu_certo()
            pendente = sobra()
            if codigo == 2 and time.monotonic() - inicio < 5:
                avisos.put(("erro", "microfone ou tela indisponível (veja ultimo.log)"))
                time.sleep(5)
            continue
        motivo = f"{motores.nome(motor)} {porque(str(erro))}"
        # Só repete sozinho se nada foi feito ainda.
        pendente = "" if cerebro is None or cerebro.confirmed else getattr(cerebro, "task", None) or ""
        if motor == rodizio.atual and rodizio.falhou():  # se a pessoa trocou durante a tarefa, vale a escolha dela
            pendente = ""
            avisos.put(("erro", f"{motivo}; tento de novo em 30 s"))
            trocou.wait(30)
        else:
            avisos.put(("fala", f"{motivo}. Agora uso: {motores.nome(rodizio.atual)}." + ("" if pendente else " Repita.")))


def tenta(acao):
    """O resultado da ação ou, se falhar, o erro (que vai para o ultimo.log)."""
    try:
        return acao()
    except (Exception, SystemExit) as erro:
        print(f"Erro: {erro!r}")
        return erro


# ------------------------------------------------------------------ pop-up
RAIO, FRACO, TEXTO = antigo.AMARELO, antigo.FRACO, antigo.TEXTO
COR_DO_MODO = {"cuidadoso": TEXTO, "rápido": RAIO, "total": antigo.VERMELHO}
DICAS = ("Abra a calculadora", "Abre o YouTube", "Nova aba", "Rola a página para baixo", "Pesquisa sepse no PubMed", "Vai para o Anki",
         "Clica em Entrar", "Minimiza a janela", "Abre a pasta Downloads", "Vira uma bolinha", "Fica do lado do Anki")  # fmt: skip
DICA_S = 20  # de quanto em quanto tempo a dica muda
TITULO = {"carregando": "Carregando...", "ouvindo": "Ouvindo", "fazendo": "Fazendo", "pergunta": "Autoriza?", "pausado": "Pausado", "erro": "Problema"}
RESULTADO = {
    "done": "Feito", "unverified": "Feito, mas não consegui conferir", "asked": "Preciso de uma resposta sua",
    "stopped": "Parado", "error": "Não deu certo; tente de novo", "max_turns": "Parei: muitos passos",
    "timeout": "Parei: demorou demais", "stuck": "Parei: não consegui avançar",
    "ignorado": 'Achei que não era comigo. Comece com "Freefall" ou ligue o modo rápido',
}  # fmt: skip


CONTINUE = "Continue, ou diga “pronto”"
COMO_CORRIGIR = "Para eu corrigir, diga “avalia as minhas respostas”"
poe = antigo.poe


class Ajustes(antigo.Janela):
    """A janela da engrenagem: o que vale para tudo e, embaixo, uma coluna para cada assinatura."""

    L, COLUNA, LINHA = 720, 234, 23

    def __init__(self, raiz: tk.Tk, fecha):
        super().__init__(raiz)
        self.usos, self.fecha = {}, fecha
        self.monta()

    def monta(self) -> None:
        """É montada de novo quando chega uma lista de modelos."""
        for w in self.winfo_children():
            w.destroy()

        def rotulo(x, y, largura, texto="", acao=None, tamanho=14):
            w = antigo.rotulo(self, tamanho, acao=acao, text=texto, anchor="w")
            w.place(x=x, y=y, width=largura)
            return w

        def escolhas(y, nome, opcoes, acao):
            rotulo(16, y, 76, nome)
            x, saida = 92, {}
            for chave, texto, largura in opcoes:
                saida[chave] = rotulo(x, y, largura, texto, lambda chave=chave: acao(chave))
                x += largura + 10
            return saida, x

        def risco(y):
            tk.Frame(self, bg=antigo.TRACO).place(x=16, y=y, width=self.L - 32, height=1)

        self.tamanhos, _ = escolhas(14, "Tamanho", [(f, n, w) for (f, n), w in zip(visual.FORMAS.items(), (58, 58, 56, 124))], muda_tamanho)
        self.modos, x = escolhas(42, "Modo", (("cuidadoso", "Cuidadoso", 74), ("rápido", "Rápido", 52), ("total", "Permissão total", 112)), muda_modo)
        self.sobre = rotulo(x + 6, 42, self.L - x - 22)
        antigo.rotulo(self, 14, antigo.ICONES, self.fecha, text=antigo.ICONE["fechar"]).place(x=self.L - 40, y=6, width=34, height=34)
        self.falas = rotulo(16, 70, 350, acao=lambda: liga_falas(not em_voz_alta.is_set()))
        self.leitura = rotulo(16, 98, 350, acao=lambda: liga_leitura(not lendo.is_set()))
        self.voz = rotulo(366, 70, 338, acao=troca_voz)
        self.fast = rotulo(366, 98, 338, acao=lambda: liga_fast(not fast.is_set()))
        risco(128)
        self.empresas, self.consumo, self.reservas, self.opcoes = {}, {}, {}, {}
        listas = {e: modelos.colunas(e) for e in modelos.MODELOS}
        lista = 232  # onde começam os modelos
        pensa = lista + self.LINHA * max(len(c) for par in listas.values() for c in par) + 8
        rotulo(16, 208, self.L - 32, "Modelos: os de cima são mais leves e gastam menos; os de baixo, mais fortes. À direita, as versões anteriores.", tamanho=13)
        rotulo(16, pensa, self.L - 32, "Quanto pensa antes de agir: mais é mais lento e gasta mais do plano.", tamanho=13)
        for i, (empresa, colunas) in enumerate(listas.items()):
            x = 16 + self.COLUNA * i
            self.empresas[empresa] = rotulo(x, 138, 220, acao=lambda e=empresa: usa_empresa(e), tamanho=18)
            self.consumo[empresa] = rotulo(x, 164, 222, tamanho=13)
            self.reservas[empresa] = rotulo(x, 184, 220, acao=lambda e=empresa: muda_reserva(e))
            for n, coluna in enumerate(colunas):
                for j, m in enumerate(coluna):
                    self.opcoes[empresa, m.id] = rotulo(x + 110 * n, lista + self.LINHA * j, 108, m.nome, lambda e=empresa, id=m.id: escolhe(e, id=id))
            for n, nivel in enumerate(modelos.NIVEIS):
                self.opcoes[empresa, nivel] = rotulo(x + 44 * n, pensa + 24, 43, "", lambda e=empresa, nivel=nivel: escolhe(e, nivel=nivel))
        self.A = pensa + 58

    def consulta(self) -> None:
        """Pede o consumo e, uma vez por dia, a lista de modelos."""
        if not rodizio:
            return
        em_uso = [split_spec(m)[0] for m in rodizio.fila]
        self.usos = {e: self.usos.get(e, "consultando...") for e in em_uso}
        uso.consulta(em_uso, lambda e, texto: avisos.put(("uso", (e, texto))))
        if modelos.velha():
            uso.consulta_modelos(list(filter(rodizio.de, modelos.MODELOS)), lambda: avisos.put(("modelos", "")))

    def mostra(self) -> None:
        letra = lambda sim, px=14: (antigo.FORTE_MIUDA if sim else antigo.NORMAL, -px)  # noqa: E731
        azul, sim_nao = antigo.AZUL, lambda evento: "LIGADO" if evento.is_set() else "desligado"
        atual = modo()
        for forma, w in self.tamanhos.items():
            poe(w, fg=antigo.VERDE if forma == tamanho else FRACO, font=letra(forma == tamanho))
        for m, w in self.modos.items():
            poe(w, fg=COR_DO_MODO[m] if m == atual else FRACO, font=letra(m == atual))
        poe(self.sobre, text={"cuidadoso": "só faço o que parecer pedido", "rápido": "tudo o que você falar é pedido"}.get(atual, "não pergunto nada"))
        poe(self.falas, text=f"Ouvir as minhas falas: {sim_nao(em_voz_alta)}", fg=azul if em_voz_alta.is_set() else FRACO)
        poe(self.leitura, text=f"Ler os cartões do Anki: {sim_nao(lendo)}", fg=azul if lendo.is_set() else FRACO)
        poe(self.voz, text=f"Voz: {voz.nome} ⇄  (Microsoft, online)")
        poe(self.fast, text=f"Fast do ChatGPT: {sim_nao(fast)}  (gasta mais do plano)", fg=RAIO if fast.is_set() else FRACO)
        for empresa, w in self.empresas.items():
            espec, lugar = rodizio.de(empresa) if rodizio else "", reserva(empresa)
            em_uso, ligada = lugar == "em uso agora", lugar not in ("desligada", "não está instalado", "")
            poe(w, text=("● " if em_uso else "○ ") + motores.NOMES[empresa], fg=TEXTO if em_uso else FRACO, font=letra(em_uso, 18))
            poe(self.consumo[empresa], text=self.usos.get(empresa, ""))
            poe(self.reservas[empresa], text=lugar + ("" if em_uso or not espec else " ⇄"), fg=azul if ligada else FRACO)
            escolhidos = modelos.separa(espec)[1:] if espec else ()
            aceita = modelos.niveis(empresa, escolhidos[0]) if espec else ()
            for (e, opcao), w in self.opcoes.items():
                if e == empresa:
                    sim, texto = opcao in escolhidos, {"text": modelos.NIVEIS[opcao] if opcao in aceita else ""} if opcao in modelos.NIVEIS else {}
                    poe(w, fg=(azul if ligada else TEXTO) if sim else FRACO, font=letra(sim), **texto)


class Popup:
    """Junta os avisos do programa e decide o que mostrar. O desenho é com visual.py."""

    estado, detalhe, recado, recado_fim, recado_ate = "carregando", "", "", "", 0.0
    parcial = False  # o recado é o começo de uma fala que ainda não acabou
    passa_ate = None  # até quando os cliques passam através dele
    nome, ajustes, porta = "", None, None
    diario = diario

    def __init__(self, real: bool, porta=None):
        """`porta`: a janela que já está na tela desde que o programa começou a carregar. Sem ela, faz uma."""
        self.tecla, self.forma, self.porta = nome_tecla(), Forma(), porta
        acoes = {
            "pausar": alterna_pausa, "raio": lambda: muda_modo("cuidadoso" if modo() == "rápido" else "rápido"),
            "cadeado": lambda: muda_modo("anterior" if livre.is_set() else "total"), "engrenagem": self.abre_ajustes, "fechar": self.sair,
            "forma": muda_tamanho, "guardar": guarda_ajustes, "dispensar": self.dispensa, "ouvir": repete_fala, "tema": self.muda_tema,
            "sempre": lambda: liga_falas(not em_voz_alta.is_set()),
        }  # fmt: skip
        if porta:
            self.raiz, self.tela, porta.acoes = porta.raiz, porta.tela, acoes
            lugares.update(self.tela.lugares)  # pode ter sido puxada enquanto carregava
            self.tela.area, self.tela.lugares = janelas.area_do_ponto, lugares
        else:
            self.raiz = tk.Tk()
            self.raiz.withdraw()
            self.raiz.title("Freefall")
            self.tela = visual.Tela(self.raiz, acoes, janelas.area_do_ponto, lugares)
        if pausado.is_set():
            self.estado = "pausado"
        motores.passagem = self.sai_da_frente
        self.mostra()
        self.raiz.after(50, self.atualiza)

    def abre_ajustes(self) -> None:
        if self.ajustes is None:
            self.ajustes = Ajustes(self.raiz, self.abre_ajustes)
        self.ajustes.aparecer(not self.ajustes.aparece)
        if self.ajustes.aparece:
            self.ajustes.consulta()
        self.mostra()

    def muda_tema(self) -> None:
        """Vale na hora em todas as janelas: cada uma vê que o tema mudou e se desenha de novo."""
        tema.troca()
        guarda_ajustes()
        self.mostra()

    def dispensa(self) -> None:
        """Um clique no balão: já li."""
        self.recado_ate = 0.0

    def sai_da_frente(self) -> None:
        """A IA vai olhar ou clicar em um ponto da tela: por um instante, o pop-up não
        conta. No resto do tempo o clique é da pessoa, e os botões funcionam também
        durante a tarefa. Chamada de outra linha de execução: aqui, nada de Tk."""
        self.passa_ate = time.monotonic() + PASSA_S
        visual.atravessa_todas(True)

    def recebe(self, tipo: str, texto: str) -> None:
        if tipo == "motor":
            self.nome = texto
        elif tipo == "uso":
            if self.ajustes:
                self.ajustes.usos[texto[0]] = texto[1]
        elif tipo == "modelos":
            self.nome = nome_do_motor(rodizio.atual)
            if self.ajustes:
                self.ajustes.monta()
        elif pausado.is_set() and tipo not in ("pausado", "fala", "erro"):
            return  # sobras do que a pausa cortou
        elif tipo in ("ignorado", "sem nota"):
            if self.estado == "ouvindo":
                saida = 'Se for pedido, comece com "Freefall"' if tipo == "ignorado" else COMO_CORRIGIR if ligeiro.is_set() else "Para eu corrigir, ligue o modo rápido"
                self.recado, self.recado_fim = f"Ouvi “{texto}”", saida
                self.recado_ate = time.monotonic() + (4 if tipo == "ignorado" else 8)
        elif tipo == "ouvi":
            self.recado, self.recado_fim, self.recado_ate, self.parcial = texto, "", time.monotonic() + PELA_METADE_S, True
            return
        elif tipo in ("fala", "resposta", "resultado"):
            if tipo == "resposta":
                self.diario.disse(texto)
            if tipo == "resultado":
                if self.recado and time.monotonic() < self.recado_ate and not self.parcial:
                    return  # a resposta falada vale mais que "Feito"
                texto = RESULTADO.get(texto, "Terminei")
            tempo = max(12, len(texto) / 12) if tipo != "resultado" else 5  # o comprido fica mais tempo na tela
            self.recado, self.recado_fim, self.recado_ate = texto, "", time.monotonic() + tempo
        else:
            if tipo == "fazendo" and texto:
                self.diario.ouviu(texto)
            self.estado, self.detalhe = tipo, texto
            if self.parcial or tipo == "pausado":
                self.recado_ate = 0.0  # a fala fechou: já não dá para continuar
        self.parcial = False

    def cena(self, forma: str = "regular") -> visual.Cena:
        """O que há para mostrar agora."""
        agora, atual, titulo = time.monotonic(), modo(), TITULO[self.estado]
        nota = texto = fim = apoio = ""
        ha_recado = bool(self.recado) and agora < self.recado_ate
        if self.estado == "pergunta":
            texto, fim = f"Autoriza? {self.detalhe[:1].upper()}{self.detalhe[1:]}", f"Um toque no {self.tecla} = sim"
        elif ha_recado and self.parcial:
            titulo, apoio = CONTINUE, f"“{self.recado}”"
        elif ha_recado:
            nota, texto = separa_nota(self.recado)
            fim = self.recado_fim
        elif self.estado == "erro":
            texto = self.detalhe[:1].upper() + self.detalhe[1:]
        elif self.estado == "ouvindo":
            apoio = self.dica(agora, atual)
        elif self.estado == "pausado":
            apoio = f"Microfone desligado. {self.tecla} volta a ouvir"
        else:
            apoio = self.detalhe and f"“{self.detalhe}”"
        com_fast = fast.is_set() and rodizio is not None and rodizio.atual.startswith("chatgpt:")
        c = visual.Cena(self.estado, titulo, atual, nota, texto, fim, apoio, ha_recado and self.parcial, ("" if real else "SIMULADO  ·  ") + self.nome + " · Fast" * com_fast,
                        com_fast, bool(self.ajustes and self.ajustes.aparece), em_voz_alta.is_set())  # fmt: skip
        return self.no_painel(c, ha_recado and self.parcial) if forma == "anki" else c

    def no_painel(self, c: visual.Cena, falando: bool) -> visual.Cena:
        """No painel do Anki há lugar para mais: a última fala continua na tela, com o que foi ouvido e as anteriores."""
        falas = list(self.diario.falas)
        ultima = falas[-1] if falas else None
        ouvi = self.recado if falando else self.diario.ouvi if self.estado == "fazendo" else ultima.ouvi if ultima else ""
        if self.estado == "pergunta":
            c = replace(c, texto=c.texto.removeprefix("Autoriza? "))  # já está no título
        elif not (c.texto or c.nota):  # nada mais importante para mostrar
            nota, texto = (ultima.nota, ultima.texto) if ultima else ("", self.como_comecar())
            c = replace(c, nota=nota, texto=texto, velha=True)
        if ultima and (c.nota, c.texto) == (ultima.nota, ultima.texto):
            falas.pop()
        if falando:
            c = replace(c, titulo=TITULO[self.estado], apoio=CONTINUE, do_fim=False)
        return replace(c, ouvi=ouvi, antes=tuple((f.nota, f.texto) for f in reversed(falas))[:5])

    def como_comecar(self) -> str:
        if ligeiro.is_set() and avalia.combinado():
            return "Pode responder em voz alta. Eu viro o cartão, dou a nota e escrevo aqui o que faltou."
        return ("Diga" if ligeiro.is_set() else "Ligue o modo rápido, no raio aqui embaixo, e diga") + " “avalia as minhas respostas”. Depois é só responder em voz alta."

    def dica(self, agora: float, atual: str) -> str:
        if atual == "total":
            return "Permissão total: não pergunto nada"
        if anki.na_frente():
            if ligeiro.is_set() and avalia.combinado():
                return "Pode responder: eu dou a nota"
            dicas = ("Mostrar resposta", "Errei", "Clica em bom") + (("Avalia as minhas respostas",) * 3 if ligeiro.is_set() else ())
        else:
            dicas = DICAS
        n = int(agora // DICA_S)
        return f"Um toque no {self.tecla} também pausa" if n % 6 == 5 else f"Diga “{dicas[n % len(dicas)]}”"

    def mostra(self) -> None:
        forma = self.forma.agora()
        area = janelas.area_util(anki.janela()) if forma == "anki" else ()
        self.tela.mostra(forma, self.cena(forma), microfone.nivel(), time.monotonic(), tamanho, area)
        if self.ajustes and self.ajustes.aparece:
            self.ajustes.mostra()
            onde = self.tela.onde if forma != "anki" else (area[2] - 10, area[3] - 80, area[2], area[3])
            self.ajustes.coloca(*visual.perto(onde, self.ajustes.L, self.ajustes.A, self.tela.util), self.ajustes.L, self.ajustes.A)

    def atualiza(self) -> None:
        try:
            while True:
                self.recebe(*avisos.get_nowait())
        except queue.Empty:
            pass
        if self.passa_ate and time.monotonic() > self.passa_ate:
            self.passa_ate = None
            visual.atravessa_todas(False)
        while self.porta and self.porta.pedidos and (rodizio or self.estado == "erro"):  # a engrenagem precisa saber das assinaturas
            nome, alvo = self.porta.pedidos.pop(0)
            self.porta.acoes[nome](*alvo)
        self.mostra()
        self.raiz.after(50, self.atualiza)

    def cuida_do_anki(self) -> None:
        """No modo Anki, abre lugar ao lado dele. Fora da linha do Tk, porque a janela pode demorar a responder."""
        while not self.fechando.wait(0.25):
            tenta(self.forma.arruma_o_anki)

    fechando = threading.Event()

    def sair(self) -> None:
        self.fechando.set()
        pausado.set()
        voz.fecha()
        if cerebro is not None:
            cerebro.killswitch.trigger("fechado")  # solta teclas e botões presos
        self.tela.some()
        if self.ajustes:
            self.ajustes.aparecer(False)
        threading.Thread(target=lambda: (tenta(self.forma.encosto.devolve), motores.encerra(cerebro)), daemon=True).start()
        self.raiz.after(1500, lambda: (sys.stdout.flush(), os._exit(0)))


def assume(porta) -> None:
    """A janela que porta.py mostrou enquanto tudo carregava passa a ser do programa."""
    global real
    real = porta.real
    sys.stdout = sys.stderr = registro = Registro(sys.stdout)
    if porta.pausado:
        pausado.set()
    instala()
    atalhos.prepara()
    le_ajustes()
    modelos.carrega()
    popup = Popup(real, porta)
    if not all(w.escondida_da_ia for w in popup.tela.prontas.values()):
        print("aviso: o pop-up aparece nas capturas de tela")
    threading.Thread(target=vigia_tecla, args=(TECLAS[popup.tecla],), daemon=True).start()
    threading.Thread(target=ciclo, args=(real, registro), daemon=True).start()
    threading.Thread(target=acompanha, daemon=True).start()
    threading.Thread(target=popup.cuida_do_anki, daemon=True).start()
