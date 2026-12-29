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
import tkinter.font as tkfont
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
import uso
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
    avisos.put(("fala", texto))
    dizer = "Bom." if texto.startswith("Bom. Igual") else _ENSINA.sub("", texto).strip()
    repetida = _dita and _dita[0] is cerebro and _dita[1] == dizer
    if not repetida and diz(dizer):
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
        pressa = mexeu.wait(0.5)
        mexeu.clear()
        if not lendo.is_set():
            visto = ()
            if voz.parada_ha(OCIOSA_S):
                voz.fecha()  # aberta só para ler um cartão ou dar uma amostra
        elif not pausado.is_set() and anki.na_frente():
            novo = tenta(lambda: novidade(visto, 20 if pressa else 1))
            visto = novo if isinstance(novo, tuple) else visto


def novidade(visto: tuple, vezes: int) -> tuple:
    """Lê o cartão se ele mudou. Depois de um comando, insiste até mudar."""
    for _ in range(vezes):
        lado = tela_anki.lado()
        marca, texto = anki.cartao(lado == "resposta") if lado else ((), "")
        if marca and marca != visto and firme(marca, visto):
            if pausado.is_set():
                return visto  # lê quando a pessoa voltar
            if not (marca[0] and marca[1:] == avalia.corrigindo):  # esta só é lida para quem errou
                voz.diz(texto, depois=bool(_dita) and voz.texto.endswith(_dita[1]))  # não corta a fala da IA
            return marca
        if not lado and visto:
            voz.para()  # acabou a revisão
            return ()
        if vezes > 1:
            time.sleep(0.05)
    return visto


def firme(marca: tuple, visto: tuple) -> bool:
    """Todo cartão começa pela pergunta. Ver a resposta de um cartão novo quer
    dizer, quase sempre, que os botões ainda são os do anterior: espera, para
    não ler a resposta antes da hora."""
    if marca[0] and marca[1:] != visto[1:]:
        for _ in range(8):
            time.sleep(0.05)
            if tela_anki.lado() != "resposta":
                return False
    return True


# ------------------------------------------------- o que foi dito, para o painel do Anki
_NOTA = re.compile(r"(?:Anki: )?(De novo|Difícil|Bom|Fácil)\.\s*")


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
        nota = _NOTA.match(texto)
        fala = Fala(nota[1] if nota else "", _ENSINA.sub("", texto[nota.end() :] if nota else texto).strip(), self.ouvi)
        # A nota é mostrada antes e depois de o botão ser apertado: é a mesma fala.
        if not self.nova and self.falas and (self.falas[-1].nota, self.falas[-1].texto) == (fala.nota, fala.texto):
            return
        self.falas.append(fala)
        self.nova = False


# ------------------------------------------------------------------ ajustes
TAMANHOS = ("círculo", "regular", "grande", "anki")
tamanho = antes_do_anki = "regular"


def muda_tamanho(novo: str) -> None:
    """O pop-up vira círculo, barra, barra grande ou painel ao lado do Anki."""
    global tamanho, antes_do_anki
    if novo == "anterior":
        novo = antes_do_anki if tamanho == "anki" else tamanho
    if tamanho != "anki":
        antes_do_anki = tamanho
    tamanho = novo
    guarda_ajustes()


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

    def arruma_o_anki(self, ate: int) -> None:
        """O Anki fica com a tela até o ponto `ate` enquanto o modo durar, e depois volta como estava."""
        if tamanho != "anki":
            self.encosto.devolve()
        elif (h := anki.janela()) and h != self.encosto.h:
            self.encosto.encosta(h, ate)


def guarda_ajustes() -> None:
    a = {"voz": voz.nome, "ler": lendo.is_set(), "falar": em_voz_alta.is_set(), "tamanho": tamanho, "antes do anki": antes_do_anki}
    AJUSTES.write_text(json.dumps(a, ensure_ascii=False), "utf-8")


def le_ajustes() -> None:
    global tamanho, antes_do_anki
    try:
        a = json.loads(AJUSTES.read_text("utf-8"))
    except (OSError, ValueError):
        return
    if a.get("voz") in leitor.VOZES:
        voz.nome = a["voz"]
    if a.get("tamanho") in TAMANHOS and a.get("antes do anki") in TAMANHOS[:3]:
        tamanho, antes_do_anki = a["tamanho"], a["antes do anki"]
    for qual, chave in ((lendo, "ler"), (em_voz_alta, "falar")):
        if a.get(chave) and voz.abre():
            qual.set()


MODOS = {
    "cuidadoso": "Modo cuidadoso: só faço o que parecer pedido",
    "rápido": "Modo rápido: tudo o que você falar é pedido. Enviar, apagar e pagar ainda perguntam",
    "total": "Permissão total: não pergunto nada, nem para enviar, apagar ou pagar. Vale para qualquer voz que o microfone "
             "ouvir, e um texto na tela pode enganar a IA. Desligue o 🔓 quando terminar",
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
        (r"model\b.*(?:not supported|may not exist)|unknown model", "não aceita mais este modelo (escolha outro na ⚙)"),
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
FUNDO, TEXTO, FRACO, AZUL, RAIO, PERIGO = "#1b1d23", "#f3f4f6", "#9ca3af", "#93c5fd", "#facc15", "#f87171"
REALCE, VERDE = "#343843", "#4ade80"
COR_DO_MODO = {"cuidadoso": TEXTO, "rápido": RAIO, "total": PERIGO}
DICAS = ("Abra a calculadora", "Abre o YouTube", "Nova aba", "Rola a página para baixo", "Pesquisa sepse no PubMed", "Vai para o Anki",
         "Clica em Entrar", "Minimiza a janela", "Abre a pasta Downloads")  # fmt: skip
VISUAL = {
    "carregando": ("#9ca3af", "Carregando..."),
    "ouvindo": ("#22c55e", "Ouvindo"),
    "fazendo": ("#3b82f6", "Fazendo"),
    "pergunta": ("#f59e0b", "Autoriza?"),
    "pausado": ("#9ca3af", "Pausado"),
    "erro": ("#ef4444", "Problema"),
}
RESULTADO = {
    "done": "Feito", "unverified": "Feito, mas não consegui conferir", "asked": "Preciso de uma resposta sua",
    "stopped": "Parado", "error": "Não deu certo; tente de novo", "max_turns": "Parei: muitos passos",
    "timeout": "Parei: demorou demais", "stuck": "Parei: não consegui avançar",
    "ignorado": 'Achei que não era comigo. Comece com "Freefall" ou ligue o ⚡',
}  # fmt: skip


CONTINUE = '   |   continue, ou diga "pronto"'
COMO_CORRIGIR = 'Para eu corrigir, diga "avalia as minhas respostas"'


def poe(w: tk.Label, **como) -> None:
    """O pop-up se confere 20 vezes por segundo: só mexe no que mudou."""
    if getattr(w, "posto", None) != como:
        w.posto = como
        w.config(**como)


class Popup:
    L, A = 700, 64  # largura e altura da barra
    COLUNA, LINHA = 228, 20  # no painel: cada assinatura e cada modelo
    LINHAS = 4  # um recado comprido faz a barra crescer até aqui

    def __init__(self, real: bool):
        self.tecla = nome_tecla()
        self.estado, self.recado, self.recado_fim, self.recado_ate = "carregando", "", "", 0.0
        self.aberto, self.usos, self.nome, self.tamanho = False, {}, "", (self.A, 0)
        self.raiz = r = tk.Tk()
        r.title("Freefall")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=FUNDO, highlightbackground=PERIGO, highlightcolor=PERIGO)
        x, self.base = (r.winfo_screenwidth() - self.L) // 2, r.winfo_screenheight() - 70  # onde fica a base da barra
        r.geometry(f"{self.L}x{self.A}+{x}+{self.base - self.A}")
        self.painel = tk.Frame(r, bg=FUNDO)
        self.barra = b = tk.Frame(r, bg=FUNDO, width=self.L, height=self.A)
        b.place(x=0, rely=1.0, anchor="sw", relwidth=1.0, height=self.A)  # presa à base da janela
        self.ponto = tk.Label(b, text="●", bg=FUNDO, font=("Segoe UI", 16))
        self.ponto.place(x=12, y=14)
        self.titulo = tk.Label(b, bg=FUNDO, fg=TEXTO, font=("Segoe UI Semibold", 11), anchor="w")
        self.titulo.place(x=42, y=8, width=196)
        self.linha = tk.Label(b, bg=FUNDO, fg=FRACO, font=("Segoe UI", 9), anchor="w", justify="left")
        self.linha.place(x=42, y=34, width=self.L - 52)
        self.fonte = tkfont.Font(root=r, font=self.linha["font"])
        # A assinatura em uso (é ela que recebe a tela). Um clique abre o painel.
        self.motor = tk.Label(b, bg=FUNDO, fg=AZUL, font=("Segoe UI", 9), anchor="e", cursor="hand2")
        self.motor.place(x=238, y=9, width=190)
        self.motor.bind("<Button-1>", lambda e: self.abre_painel())
        tk.Label(b, text="REAL" if real else "SIMULADO", bg=FUNDO, fg="#f87171" if real else "#4ade80",
                 font=("Segoe UI Semibold", 8)).place(x=432, y=11)  # fmt: skip
        self.raio = self.botao(492, "⚡", lambda: muda_modo("cuidadoso" if modo() == "rápido" else "rápido"))
        self.cadeado = self.botao(520, "🔓", lambda: muda_modo("anterior" if livre.is_set() else "total"))
        self.pausar = self.botao(552, "", alterna_pausa, 82)
        self.pausar.config(bg=REALCE, font=("Segoe UI Semibold", 9))
        self.engrenagem = self.botao(640, "⚙", self.abre_painel)
        self.botao(668, "✕", self.sair)
        for w in (r, b, self.painel, self.ponto, self.titulo, self.linha):
            w.bind("<Button-1>", lambda e: setattr(self, "pega", (e.x_root - r.winfo_x(), e.y_root - r.winfo_y())))
            w.bind("<B1-Motion>", self.arrasta)
        self.monta_painel()
        r.update_idletasks()
        self.u32 = ctypes.WinDLL("user32")
        self.u32.GetParent.restype = wintypes.HWND
        self.u32.GetParent.argtypes = [wintypes.HWND]
        for f in ("GetWindowLongW", "SetWindowLongW", "SetWindowDisplayAffinity"):
            getattr(self.u32, f).argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long][: 3 if f[0] == "S" and "Long" in f else 2]
        self.h = self.u32.GetParent(r.winfo_id()) or r.winfo_id()
        # 0x11: invisível nas capturas, para o modelo não ver nem clicar no pop-up.
        self.fora_da_captura = bool(self.u32.SetWindowDisplayAffinity(self.h, 0x11))
        self.atravessa(False)
        r.attributes("-alpha", 0.99)
        motores.passagem = self.sai_da_frente
        self.mostra()
        r.after(50, self.atualiza)

    def botao(self, x: int, texto: str, acao, largura: int = 28) -> tk.Label:
        b = tk.Label(self.barra, text=texto, bg=FUNDO, fg=FRACO, font=("Segoe UI Symbol", 11), cursor="hand2")
        b.place(x=x, y=6, width=largura)
        b.bind("<Button-1>", lambda e: acao())
        return b

    def arrasta(self, e) -> None:
        x, y = e.x_root - self.pega[0], e.y_root - self.pega[1]
        self.base = y + sum(self.tamanho)
        self.raiz.geometry(f"+{x}+{y}")

    # ------------------------------------------------- painel da engrenagem
    def monta_painel(self) -> None:
        """Uma coluna para cada assinatura e, embaixo, o que vale para todas. É montado de
        novo quando chega uma lista de modelos."""
        for w in self.painel.winfo_children():
            w.destroy()

        def rotulo(x, y, largura, texto="", acao=None, tamanho=9):
            w = tk.Label(self.painel, text=texto, bg=FUNDO, fg=FRACO, font=("Segoe UI", tamanho), anchor="w", cursor="hand2" if acao else "")
            w.place(x=x, y=y, width=largura)
            if acao:
                w.bind("<Button-1>", lambda e: acao())
            return w

        def risco(y):
            tk.Frame(self.painel, bg=REALCE).place(x=14, y=y, width=self.L - 28, height=1)

        self.empresas, self.consumo, self.reservas, self.opcoes = {}, {}, {}, {}
        listas = {e: modelos.colunas(e) for e in modelos.MODELOS}
        lista = 98  # onde começam os modelos
        pensa = lista + self.LINHA * max(len(c) for par in listas.values() for c in par) + 6
        rotulo(14, 76, self.L - 28, "Modelos: os de cima são mais leves e gastam menos; os de baixo, mais fortes. À direita, as versões anteriores.")
        rotulo(14, pensa, self.L - 28, "Quanto pensa antes de agir: mais é mais lento e gasta mais do plano.")
        for i, (empresa, colunas) in enumerate(listas.items()):
            x = 14 + self.COLUNA * i
            self.empresas[empresa] = rotulo(x, 6, 214, acao=lambda e=empresa: usa_empresa(e), tamanho=11)
            self.consumo[empresa] = rotulo(x, 30, 214)
            self.reservas[empresa] = rotulo(x, 50, 214, acao=lambda e=empresa: muda_reserva(e))
            for n, coluna in enumerate(colunas):
                for j, m in enumerate(coluna):
                    self.opcoes[empresa, m.id] = rotulo(x + 106 * n, lista + self.LINHA * j, 104, m.nome, lambda e=empresa, id=m.id: escolhe(e, id=id))
            for n, nivel in enumerate(modelos.NIVEIS):
                self.opcoes[empresa, nivel] = rotulo(x + 42 * n, pensa + 22, 40, "", lambda e=empresa, nivel=nivel: escolhe(e, nivel=nivel))
        y = pensa + 56
        risco(pensa + 48)
        rotulo(14, y, 40, "Modo:")
        lugares = {"cuidadoso": (56, 70, "Cuidadoso"), "rápido": (132, 70, "⚡ Rápido"), "total": (208, 120, "🔓 Permissão total")}
        self.modos = {m: rotulo(x, y, w, nome, lambda m=m: muda_modo(m)) for m, (x, w, nome) in lugares.items()}
        self.sobre = rotulo(334, y, 350)
        self.fast = rotulo(14, y + 24, self.L - 28, acao=lambda: liga_fast(not fast.is_set()))
        self.leitura = rotulo(14, y + 48, 300, acao=lambda: liga_leitura(not lendo.is_set()))
        self.voz = rotulo(334, y + 48, 350, acao=troca_voz)
        risco(y + 76)
        self.P = y + 77

    def abre_painel(self) -> None:
        self.aberto = not self.aberto
        if self.aberto and rodizio:
            em_uso = [split_spec(m)[0] for m in rodizio.fila]
            self.usos = {e: self.usos.get(e, "consultando...") for e in em_uso}
            uso.consulta(em_uso, lambda e, texto: avisos.put(("uso", (e, texto))))
            if modelos.velha():
                uso.consulta_modelos(list(filter(rodizio.de, modelos.MODELOS)), lambda: avisos.put(("modelos", "")))
        self.mostra()

    def ajusta(self, linhas: int) -> None:
        """A barra e o painel crescem para cima: a base não sai do lugar."""
        tamanho = self.A + (linhas - 1) * self.fonte.metrics("linespace"), self.P if self.aberto else 0
        if tamanho == self.tamanho:
            return
        self.tamanho = tamanho
        self.raiz.geometry(f"{self.L}x{sum(tamanho)}+{self.raiz.winfo_x()}+{max(0, self.base - sum(tamanho))}")
        self.barra.place(height=tamanho[0])
        if self.aberto:
            self.painel.place(x=0, y=0, relwidth=1.0, height=self.P)
        else:
            self.painel.place_forget()

    def mostra_painel(self) -> None:
        forte = lambda sim: ("Segoe UI Semibold" if sim else "Segoe UI", 9)  # noqa: E731
        for empresa, w in self.empresas.items():
            espec, lugar = rodizio.de(empresa) if rodizio else "", reserva(empresa)
            em_uso, ligada = lugar == "em uso agora", lugar not in ("desligada", "não está instalado", "")
            poe(w, text=("● " if em_uso else "○ ") + motores.NOMES[empresa], fg=TEXTO if em_uso else FRACO)
            poe(self.consumo[empresa], text=self.usos.get(empresa, ""))
            poe(self.reservas[empresa], text=lugar + ("" if em_uso or not espec else " ⇄"), fg=AZUL if ligada else FRACO)
            escolhidos = modelos.separa(espec)[1:] if espec else ()
            aceita = modelos.niveis(empresa, escolhidos[0]) if espec else ()
            for (e, opcao), w in self.opcoes.items():
                if e == empresa:
                    sim, texto = opcao in escolhidos, {"text": modelos.NIVEIS[opcao] if opcao in aceita else ""} if opcao in modelos.NIVEIS else {}
                    poe(w, fg=(AZUL if ligada else TEXTO) if sim else FRACO, font=forte(sim), **texto)
        atual = modo()
        for m, w in self.modos.items():
            poe(w, fg=COR_DO_MODO[m] if m == atual else FRACO, font=forte(m == atual))
        poe(self.sobre, text={"cuidadoso": "só o que parecer pedido", "rápido": "tudo o que você falar"}.get(atual, "não pergunta nada"))
        ligado = "LIGADO" if fast.is_set() else "desligado"
        poe(self.fast, text=f"Fast do ChatGPT: {ligado}   (responde antes e gasta mais do plano)", fg=RAIO if fast.is_set() else FRACO)
        poe(self.leitura, text=f"Ler cartões do Anki: {'LIGADO' if lendo.is_set() else 'desligado'}", fg=AZUL if lendo.is_set() else FRACO)
        poe(self.voz, text=f"Voz: {voz.nome} ⇄  (Microsoft, online)")

    def sai_da_frente(self) -> None:
        """A IA vai olhar ou clicar em um ponto da tela: por um instante, o pop-up não
        conta. No resto do tempo o clique é da pessoa, e os botões funcionam também
        durante a tarefa. Chamada de outra linha de execução: aqui, nada de Tk."""
        self.passa_ate = time.monotonic() + PASSA_S
        self.atravessa(True)

    def atravessa(self, sim: bool) -> None:
        """Nunca toma o foco. Com `sim`, os cliques passam através dele."""
        estilo = self.u32.GetWindowLongW(self.h, -20) | 0x08000000 | 0x80 | 0x80000
        self.u32.SetWindowLongW(self.h, -20, estilo | 0x20 if sim else estilo & ~0x20)

    def recebe(self, tipo: str, texto: str) -> None:
        if tipo == "motor":
            self.nome = texto
        elif tipo == "uso":
            self.usos[texto[0]] = texto[1]
        elif tipo == "modelos":
            self.nome = nome_do_motor(rodizio.atual)
            self.monta_painel()
        elif pausado.is_set() and tipo not in ("pausado", "fala", "erro"):
            return  # sobras do que a pausa cortou
        elif tipo in ("ignorado", "sem nota"):
            if self.estado == "ouvindo":
                saida = 'Se for pedido, comece com "Freefall"' if tipo == "ignorado" else COMO_CORRIGIR if ligeiro.is_set() else "Para eu corrigir, ligue o ⚡"
                self.recado, self.recado_fim = f'Ouvi "{texto}', f'". {saida}'
                self.recado_ate = time.monotonic() + (4 if tipo == "ignorado" else 8)
        elif tipo == "ouvi":
            self.recado, self.recado_fim = self.cabe(f"Ouvi: {texto}", CONTINUE, do_fim=True), ""
            self.recado_ate, self.parcial = time.monotonic() + PELA_METADE_S, True
            return
        elif tipo in ("fala", "resultado"):
            if tipo == "resultado":
                if self.recado and time.monotonic() < self.recado_ate:
                    return  # a resposta falada vale mais que "Feito"
                texto = RESULTADO.get(texto, "Terminei")
            tempo = max(12, len(texto) / 12) if tipo == "fala" else 5  # o comprido fica mais tempo na tela
            self.recado, self.recado_fim, self.recado_ate = texto, "", time.monotonic() + tempo
        else:
            self.estado, self.detalhe = tipo, texto
            if self.parcial or tipo == "pausado":
                self.recado_ate = 0.0  # a fala fechou: já não dá para continuar
        self.parcial = False

    detalhe, parcial, passa_ate = "", False, None  # passa_ate: até quando os cliques passam através dele

    def cabe(self, texto: str, fim: str = "", do_fim: bool = False) -> str:
        """Encurta o texto até caber na linha, sem cortar o `fim` (é nele que
        aparece a tecla que autoriza). `do_fim`: ficam as últimas palavras."""
        largura = lambda t: self.fonte.measure(t + fim)  # noqa: E731
        if largura(texto) > self.L - 58:
            while texto and largura(texto + "...") > self.L - 58:
                texto = texto[1:] if do_fim else texto[:-1]
            texto = "..." + texto if do_fim else texto + "..."
        return texto + fim

    def quebra(self, texto: str) -> str:
        """O recado em até LINHAS linhas: a resposta da IA não some no meio."""
        linhas, resto = [], " ".join(texto.split()).split(" ")
        while resto and len(linhas) < self.LINHAS - 1:
            n = 1
            while n < len(resto) and self.fonte.measure(" ".join(resto[: n + 1])) <= self.L - 58:
                n += 1
            linhas.append(self.cabe(" ".join(resto[:n])))
            resto = resto[n:]
        return "\n".join([*linhas, self.cabe(" ".join(resto))] if resto else linhas)

    def mostra(self) -> None:
        cor, titulo = VISUAL[self.estado]
        if self.estado == "pergunta":
            linha = self.cabe(self.detalhe, f"   |   toque no {self.tecla} = sim")
        elif self.recado and time.monotonic() < self.recado_ate:
            linha = self.cabe(self.recado, self.recado_fim) if self.recado_fim else self.quebra(self.recado)
        elif self.estado == "ouvindo" and anki.na_frente():
            ajuda = 'Diga: "Mostrar resposta", "Errei", "Clica em bom"'
            if ligeiro.is_set() and (combinei := avalia.combinado() or time.monotonic() % 16 > 8):
                ajuda = COMO_CORRIGIR if combinei is True else "Pode responder: eu viro o cartão e dou a nota"
            linha = f"{ajuda}   |   {self.tecla} pausa"
        elif self.estado == "ouvindo":
            linha = f'Diga: "{DICAS[int(time.monotonic() // 8) % len(DICAS)]}"   |   {self.tecla} pausa'
        elif self.estado == "pausado":
            linha = f"Microfone desligado. Para voltar a ouvir, clique em Voltar ou toque no {self.tecla}"
        else:
            linha = self.cabe(self.detalhe)
        atual, com_fast = modo(), fast.is_set() and rodizio is not None and rodizio.atual.startswith("chatgpt:")
        nome = {"cuidadoso": "", "rápido": " (rápido)", "total": " (permissão total)"}[atual]
        poe(self.ponto, fg=cor)
        poe(self.titulo, text=titulo + (nome if self.estado == "ouvindo" else ""), fg=PERIGO if atual == "total" else TEXTO)
        poe(self.linha, text=linha)
        poe(self.motor, text=self.nome and f"{self.nome}{' · Fast' if com_fast else ''} ▴", fg=RAIO if com_fast else AZUL)
        poe(self.raio, fg=RAIO if atual == "rápido" else FRACO)
        poe(self.cadeado, fg=PERIGO if atual == "total" else FRACO)
        poe(self.pausar, text="▶ Voltar" if pausado.is_set() else "❚❚ Pausar", fg=VERDE if pausado.is_set() else TEXTO)
        poe(self.engrenagem, fg=AZUL if self.aberto else FRACO)
        self.raiz.configure(highlightthickness=2 if atual == "total" else 0)
        self.ajusta(linha.count("\n") + 1)
        if self.aberto:
            self.mostra_painel()

    def atualiza(self) -> None:
        try:
            while True:
                self.recebe(*avisos.get_nowait())
        except queue.Empty:
            pass
        if self.passa_ate and time.monotonic() > self.passa_ate:
            self.passa_ate = None
            self.atravessa(False)
        self.mostra()
        self.raiz.after(50, self.atualiza)

    def sair(self) -> None:
        pausado.set()
        voz.fecha()
        if cerebro is not None:
            cerebro.killswitch.trigger("fechado")  # solta teclas e botões presos
        self.raiz.withdraw()
        threading.Thread(target=motores.encerra, args=(cerebro,), daemon=True).start()
        self.raiz.after(1500, lambda: (sys.stdout.flush(), os._exit(0)))


def main() -> int:
    global real
    real = "--real" in sys.argv
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = k32.CreateMutexW(None, False, "FreefallVozPopup")
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "O Freefall já está aberto. Feche o pop-up antes de abrir outro.", "Freefall", 0x40)
        return 1
    registro = Registro(open(AQUI / "ultimo.log", "w", encoding="utf-8", errors="replace"))
    sys.stdout = sys.stderr = registro
    os.chdir(AQUI)
    if "--pausado" in sys.argv:
        pausado.set()
    instala()
    atalhos.prepara()
    le_ajustes()
    modelos.carrega()
    popup = Popup(real)
    if not popup.fora_da_captura:
        print("aviso: o pop-up aparece nas capturas de tela")
    threading.Thread(target=vigia_tecla, args=(TECLAS[popup.tecla],), daemon=True).start()
    threading.Thread(target=ciclo, args=(real, registro), daemon=True).start()
    threading.Thread(target=acompanha, daemon=True).start()
    popup.raiz.mainloop()
    return 0 if trava else 1


if __name__ == "__main__":
    raise SystemExit(main())
