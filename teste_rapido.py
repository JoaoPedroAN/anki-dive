"""Regras do pop-up, sem rede, sem tela e sem mexer no mouse: python teste_rapido.py"""
import asyncio
import concurrent.futures as cf
import ctypes
import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from comtypes import COMError

import agentes
import anki
import atalhos
import avalia
import comandos
import confianca
import janelas
import juizo
import leitor
import microfone
import modelos
import motores
import ouvido
import pintura
import rapido
import termos
import uso
import visual
from freefall.commands import parse_line
from freefall.config import Config
from olho import Alvo, Controle, Olho


def _proibido(*a, **k):
    raise AssertionError(f"um teste tentou agir no computador: {a}")


# Os testes nunca abrem, digitam, clicam nem mexem em janela de verdade.
janelas.WindowsBackend = janelas.os.startfile = janelas.abre_no_explorador = janelas.atalhos.abre = _proibido
janelas.traz = janelas._u32.PostMessageW = janelas._u32.ShowWindow = janelas._u32.keybd_event = _proibido
janelas._u32.SetWindowPos = janelas._u32.ShowWindowAsync = janelas._u32.SetWindowPlacement = _proibido


def _sem_anki(*a, **k):
    raise OSError("sem Anki nos testes")


# Nem veem o Anki da pessoa, que pode estar aberto numa revisão de verdade.
anki._u32.PostMessageW, anki.chama, anki.janela, anki.na_frente, anki.em_uso = _proibido, _sem_anki, lambda: 0, lambda: False, lambda: False
# Nem ligam o microfone de verdade.
microfone.Microfone.confere = lambda self: None

CTRL, CTRL_DIREITO, ALT_GR, LETRA_C, DELETE = 0xA2, 0xA3, 0xA5, 0x43, 0x2E  # o notebook da pessoa só tem o Ctrl esquerdo
MOVE, CLICA, SOLTA, RODA = 0x200, 0x201, 0x202, 0x20A
PEDIDOS = """Abra a calculadora.|Pesquisa aí o clima de Salvador.|Aumenta o volume.|Fecha essa janela.|Ankidive, abre o Chrome.
Anki dive, apaga a luz|O que é isso na minha tela?|Rola a página pra baixo.|Você pode abrir o Obsidian?|Então, por favor, abre o Anki.
Tá bom. Agora fecha a janela.|Manda mensagem pra Ana no WhatsApp.|Mande um e-mail para o professor.|Quero ver um vídeo no YouTube.
Escreve um resumo sobre dengue.|Apaga esse arquivo.|Que horas são?|Diminui o brilho.|Toca Legião Urbana.|Entra no site da USP
Me mostra as fotos de ontem|Dá pra abrir o Word?|Tira um print da tela|Procura uma receita de café|Clica em salvar"""
CONVERSAS = """Você vai almoçar que horas hoje?|Mãe, já tô indo.|O paciente chegou com dor torácica há duas horas.
Abre a porta pra mim, por favor.|Apaga a luz aí.|Então eu falei pra ela que não dava.|Manda um abraço pra sua família.
Fecha a janela que tá chovendo.|Boa noite, no jornal de hoje você vai ver.|Pega a água pra mim.|Tá bom, tchau.
Liga pra minha mãe depois.|Vi o filme Ankidive ontem|Passa o sal, por favor.|Vai lá e me espera.|E aí, beleza?
Eu abri o arquivo ontem e não gostei.|Aumenta o ar, tá quente.|Ele mandou mensagem pra mim no WhatsApp."""


def frases(bloco):
    return [f for f in bloco.replace("\n", "|").split("|") if f]


def alvo(nome="", tipo="botão", programa="chrome.exe", **k):
    return Alvo(nome, tipo, k.pop("senha", False), programa, **k)


def motivo(linha, onde, pedido="Abra o site", **k):
    return juizo.motivo(parse_line(linha), onde, pedido, **k)


class Fala(unittest.TestCase):
    def test_pedido_sim_conversa_nao(self):
        for f in frases(PEDIDOS):
            self.assertTrue(juizo.e_pedido(f), f)
        for f in frases(CONVERSAS):
            self.assertFalse(juizo.e_pedido(f), f)

    def test_conversa_e_frase_pela_metade_nao_viram_pedido(self):
        for texto, metade, vale in (("Resume essa página", False, 1.0), ("Resume essa página", True, 0.0), ("Já tô indo", False, 0.0)):
            self.assertEqual(asyncio.run(rapido.dirigida(None, texto, metade))[0], vale, texto)

    def test_portugues_escrito_em_ingles_pelo_reconhecedor(self):
        self.assertTrue(juizo.e_pedido("Open the calculator."))
        self.assertFalse(juizo.e_pedido("Open the door."))


class Atalhos(unittest.TestCase):
    """O que é entendido sem IA. Fora disto, o pedido vai para a assinatura."""

    def setUp(self):
        p = mock.patch.object(atalhos.programas, "lista", {})
        p.start()
        self.addCleanup(p.stop)
        nomes = "Google Chrome|Anki|Calculadora|Conectar Chrome|Desconectar Chrome|Uninstall Zoom|Zoom|Ajuda do Zoom|Obsidian"
        atalhos.programas.recebe([(n, "id " + n) for n in nomes.split("|")])

    def entende(self, casos, **k):
        for texto, esperado in casos.items():
            self.assertEqual(atalhos.entende(texto, **k), esperado, (texto, k))

    def test_anki_com_a_pergunta_na_tela(self):
        self.entende({
            "Mostrar resposta.": ("anki", "mostrar"), "Ankidive, mostra a resposta, por favor": ("anki", "mostrar"),
            "Resposta.": ("anki", "mostrar"), "Clique em bom.": ("anki", "bom"), "Bom.": None, "Errei.": None, "Fácil": None,
            "Lê a pergunta.": ("ler", "pergunta"), "Leia de novo": ("ler", ""), "Desfazer.": ("anki", "desfazer"), "Volta.": ("anki", "desfazer"),
        }, lado="pergunta", frente=True)  # fmt: skip

    def test_anki_com_a_resposta_na_tela(self):
        notas = {
            "Errei.": "errei", "Errado": "errei", "De novo.": "errei", "Clica em de novo": "errei", "Clicar em errei.": "errei",
            "Clica em Difícil, por favor.": "difícil", "Difícil": "difícil", "Clique em bom.": "bom", "Marca bom": "bom",
            "Fácil.": "fácil", "Foi fácil": "fácil",
        }  # fmt: skip
        self.entende({t: ("anki", n) for t, n in notas.items()}, lado="resposta", frente=True)
        # Como o reconhecedor às vezes escreve essas mesmas frases.
        self.entende({"Clique em \"Array\".": ("anki", "errei"), "Marca e rei.": ("anki", "errei"), "Irei": ("anki", "errei"),
                      "Fiquem bom!": ("anki", "bom"), "Explica em fácil.": ("anki", "fácil"), "Disfazer.": ("anki", "desfazer")},
                     lado="resposta", frente=True)  # fmt: skip
        fora = ("Que bom.", "É bom", "O paciente ficou bom", "Muito difícil essa vida", "Não errei", "Tá", "Bom.", "Muito bom.", "Não é fácil",
                "É raiva", "Do mundo", "Aí fica difícil")  # fmt: skip
        self.entende(dict.fromkeys(fora), lado="resposta", frente=True)
        self.entende({"Clica de novo": ("clicar", "de novo")}, lado="resposta", frente=True)  # só se houver um botão com esse nome

    def test_bom_sozinho_so_no_modo_rapido(self):
        self.entende({"Bom.": ("anki", "bom"), "Bone.": ("anki", "bom"), "Que bom": None}, lado="resposta", frente=True, solto=True)
        self.entende({"Bone.": None, "Clica em bons.": ("anki", "bom")}, lado="resposta", frente=True)

    def test_repetir_o_comando_vale_uma_vez(self):
        """Quem acha que não foi ouvido repete. Antes, ia para a IA ou não era feito."""
        self.entende({"Mostra a resposta. Mostrar resposta. Show the answer.": ("anki", "mostrar"), "mostra a resposta mostra a resposta": ("anki", "mostrar"),
                      "Mostrar resposta. Clica em bom.": None}, lado="pergunta", frente=True)  # fmt: skip
        for solto in (False, True):
            self.entende({"Click on good, click on good.": ("anki", "bom"), "Errei. Errei!": ("anki", "errei")},
                         lado="resposta", frente=True, solto=solto)  # fmt: skip
        self.entende({"Fecha a janela. Close the window.": ("janela", ("fechar", "")), "Nova aba. Nova aba.": ("tecla", ("ctrl+t", "Nova aba")),
                      "Abre o Anki. Abre o Zoom.": None, "Muito, muito bom.": None, "...": None, "": None})  # fmt: skip

    def test_anki_em_ingles(self):
        ingles = {"Click on Good.": "bom", "Click on again": "errei", "Click hard": "difícil", "Clicking on the easy": "fácil", "Hard.": "difícil"}
        self.entende({t: ("anki", n) for t, n in ingles.items()}, lado="resposta", frente=True)
        self.entende({"Good.": None, "Good morning": None, "It's hard": None}, lado="resposta", frente=True)
        self.entende({"Show the answer.": ("anki", "mostrar"), "Clica em mostrar resposta": ("anki", "mostrar")}, lado="pergunta", frente=True)

    def test_comando_emendado_na_resposta_falada(self):
        """Quem estuda responde em voz alta e já pede o próximo passo."""
        for texto, acao in {
            "Pericardite aguda. Mostrar a resposta.": "mostrar", "Não sei, mostra a resposta.": "mostrar", "Ah, é a B... Clica em errei!": "errei",
        }.items():  # fmt: skip
            self.assertEqual(atalhos.emendado(texto, "pergunta"), ("anki", acao), texto)
        for texto in ("Pericardite aguda.", "Insuficiência mitral, difícil.", "A dose é de 2 mg, fácil.", "Abre o Chrome. Mostrar a resposta.",
                      "Eu queria mostrar a resposta", "Mostrar a resposta. Pericardite aguda."):  # fmt: skip
            self.assertIsNone(atalhos.emendado(texto, "pergunta"), texto)

    def test_anki_atras_de_outra_janela_so_com_o_nome_completo(self):
        self.entende({"Clica em bom": ("anki", "bom"), "Errei": None, "Repete": None}, lado="resposta")
        self.entende({"Desfazer": None, "Desfaz isso": ("tecla", ("ctrl+z", "Desfeito"))}, lado="resposta")  # vale para a janela em uso
        self.entende({"Mostrar resposta": None, "Clica em bom": ("clicar", "bom"), "Lê a pergunta": None})  # sem revisão, vai para a IA

    def test_comandos_do_proprio_programa(self):
        self.entende({
            "Modo rápido.": ("modo", "rápido"), "Desliga o modo rápido": ("modo", "cuidadoso"), "Modo normal": ("modo", "cuidadoso"),
            "Modo permissão total": ("modo", "total"), "Liga a permissão total.": ("modo", "total"), "Modo sem travas": ("modo", "total"),
            "Desliga a permissão total": ("modo", "anterior"), "Livre": None, "Liga o Fast.": ("fast", True), "Desliga o fast do Codex": ("fast", False),
            "Esquece tudo": ("esquecer", ""),
            "Usar o Cloud.": ("empresa", "claude-code"), "Muda para o ChatGPT": ("empresa", "chatgpt"),
            "Usa o modelo mais forte": ("modelo", 2), "Modelo rápido": ("modelo", 0), "Liga a leitura": ("leitura", True),
            "Desliga a leitura.": ("leitura", False), "Aumenta o volume.": ("som", "mais"), "Tira o som": ("som", "mudo"),
        })  # fmt: skip

    def test_pausar_por_voz_so_com_frase_clara(self):
        for frase in ("Pausa a escuta.", "Ankidive, pausa.", "Ankidive pausar", "Pausa o hands free, por favor.", "Pausa o Ankidive", "Para de ouvir.",
                      "Para de me escutar", "Desliga o microfone.", "Pausa o microfone aí"):  # fmt: skip
            for lado, frente in (("", False), ("pergunta", True), ("resposta", True)):
                self.assertEqual(atalhos.entende(frase, lado, frente, True), ("pausar", ""), frase)
        self.assertEqual(atalhos.entende("Pausa a música"), ("som", "pausa"))
        for frase in ("Pausa.", "Pausa sinusal", "Para de fumar", "Para.", "Ele desligou o microfone e foi embora", "Pausa maior que três segundos"):
            self.assertNotEqual((atalhos.entende(frase, "pergunta", True, True) or ("",))[0], "pausar", frase)

    def test_abrir_programa_so_quando_ha_um_com_esse_nome(self):
        self.entende({
            "Ankidive, abre a calculadora.": ("abrir", ("Calculadora", "id Calculadora")),
            "Open the Google Chrome.": ("abrir", ("Google Chrome", "id Google Chrome")), "Abre o Zoom": ("abrir", ("Zoom", "id Zoom")),
            "Open ankey.": ("abrir", ("Anki", "id Anki")), "Abre o obsidiano": ("abrir", ("Obsidian", "id Obsidian")),
            "Abre a porta.": None, "Abre o Chrome e entra no YouTube": None, "Abre o arquivo da prova": None,
        })  # fmt: skip


class Comandos(unittest.TestCase):
    """O que é feito na hora, sem IA. Ideia e lista vindas do BUA Dive."""

    TECLAS = """ctrl+t: Nova aba. | Abre uma nova aba | New tab
ctrl+w: Fecha essa aba | Close tab
ctrl+shift+t: Reabre a última aba
ctrl+tab: Próxima aba | Vai para a próxima aba
alt+left: Volta a página | Go back
f5: Atualiza a página | Refresh
ctrl+c: Copia isso | Copy that
ctrl+v: Cola aqui | Paste
ctrl+z: Desfaz | Undo
ctrl+a: Seleciona tudo
ctrl+s: Salva o documento
ctrl+=: Aumenta o zoom
win+d: Minimiza tudo | Mostra a área de trabalho
alt+tab: Troca de janela
ctrl+end: Vai para o final da página
ctrl+home: Volta para o topo
return: Aperta enter | Dá um enter
escape: Aperta a tecla esc
win+print: Tira um print"""

    def setUp(self):
        p = mock.patch.object(atalhos.programas, "lista", {})
        p.start()
        self.addCleanup(p.stop)
        atalhos.programas.recebe([(n, "id " + n) for n in ("Google Chrome", "WhatsApp", "Word", "Anki", "Configurações")])

    def test_teclas(self):
        for li in self.TECLAS.splitlines():
            teclas, _, frases_ = li.partition(": ")
            for f in frases_.split(" | "):
                self.assertEqual((atalhos.entende(f, solto=" " not in f) or ("", ("",)))[1][0], teclas, f)

    def test_conversa_nao_vira_ordem(self):
        """ "Fechou!" fechava a janela em uso e "Salve!" salvava."""
        for solto in (False, True):
            for f in ("Fechou!", "Fechado.", "Fechou a aba?", "Encerrou.", "Sobre a página", "Atualizou a página", "Copiou isso?", "Voltou a página",
                      "Google Chrome", "Toque retal", "Vou fechar a aba depois", "Minimizou tudo"):  # fmt: skip
                self.assertIsNone(atalhos.entende(f, solto=solto), f)
        for f in ("Vai para o hospital", "Volta para a escola", "Pesquisa clínica", "Cola.", "Copia", "Salve!", "Desfaz", "Voltar", "Fechar", "Vai dar certo", "Volta aqui", "Passa a bola", "Traz a água", "Fecha a conta",
                  "Type 2 diabetes", "Escolhe o filme"):  # fmt: skip
            self.assertIsNone(atalhos.entende(f), f)
        for f in ("Cola.", "Salve!", "Fecha", "Enter", "Desce"):
            self.assertIsNone(atalhos.entende(f, "resposta", True, True), f"{f}: respondendo a um cartão")
        self.assertFalse(juizo.e_pedido("Type 2 diabetes"))

    def test_permissao_total_so_com_ordem_clara(self):
        """ "Sem restrição" pode ser a resposta de um cartão."""
        for f in ("Sem restrição", "Acesso total", "Irrestrito", "Livre", "Sem travas", "Total"):
            self.assertIsNone(atalhos.entende(f, solto=True), f)
        for f in ("Permissão total", "Modo sem restrição", "Modo total", "Tira todas as travas", "Muda para o modo sem travas"):
            self.assertEqual(atalhos.entende(f), ("modo", "total"), f)
        for f in ("Muda para o modo rápido", "Vai para o modo rápido"):
            self.assertEqual(atalhos.entende(f), ("modo", "rápido"), f)
        for f in ("Tira a permissão total", "Coloca as travas de volta"):
            self.assertEqual(atalhos.entende(f), ("modo", "anterior"), f)
        self.assertEqual(atalhos.entende("Volta para o modo cuidadoso"), ("modo", "cuidadoso"))

    def test_fechar_pelo_nome(self):
        for f, nome in {"Fecha o WhatsApp": "whatsapp", "Fecha o YouTube": "youtube", "Fecha o navegador": "navegador"}.items():
            self.assertEqual(atalhos.entende(f), ("janela", ("fechar", nome)), f)
        self.assertEqual(atalhos.entende("Fecha a aba do YouTube"), ("janela", ("fechar a aba", "youtube")))
        self.assertEqual(atalhos.entende("Fecha a janela da prova final"), ("janela", ("fechar", "prova final")))
        for f in ("Encerra o caso", "Fecha o canal arterial", "Fecha a boca"):
            self.assertIsNone(atalhos.entende(f, solto=True), f"{f}: poderia fechar uma janela com essa palavra no título")

    def fecha(self, nome, abertas, acao="fechar", titulo="YouTube - Google Chrome"):
        """O que `janela` faz com as janelas `abertas`: (mensagens, teclas)."""
        fechadas, teclas = [], []
        frente = NS(GetForegroundWindow=lambda: abertas[0][0], PostMessageW=lambda h, m, *_: fechadas.append((h, m)), ShowWindow=None)
        aba = lambda h, serve: any(serve(t) for t in ("Prova", "Aula de ECG - YouTube"))  # noqa: E731
        with mock.patch.object(janelas, "lista", lambda: abertas), mock.patch.object(janelas, "_u32", frente), \
             mock.patch.object(janelas, "aperta", teclas.append), mock.patch.object(janelas, "traz", lambda h: True), \
             mock.patch.object(janelas, "olho", NS(aba=aba)), mock.patch.object(janelas, "_titulo", lambda h: titulo):  # fmt: skip
            motivo = janelas.janela(acao, nome)
        return motivo, fechadas, teclas

    def test_fechar_um_site_fecha_so_a_aba(self):
        """ "Fecha o YouTube" fechava o navegador com todas as abas."""
        chrome, word = (7, "YouTube - Google Chrome", "chrome.exe"), (9, "Prova.docx - Word", "winword.exe")
        self.assertEqual(self.fecha("youtube", [chrome, word]), ("", [], ["ctrl+w"]))
        self.assertEqual(self.fecha("chrome", [chrome, word]), ("", [(7, 0x10)], []))
        self.assertEqual(self.fecha("word", [chrome, word]), ("", [(9, 0x10)], []))
        self.assertEqual(self.fecha("", [chrome, word]), ("", [(7, 0x10)], []))
        self.assertEqual(self.fecha("prova", [word]), ("", [(9, 0x10)], []))
        self.assertEqual(self.fecha("google", [chrome, word])[1:], ([], []), "nenhuma aba do Google aberta: não fecha o Chrome")
        atras = (7, "Prova - Google Chrome", "chrome.exe")
        self.assertEqual(self.fecha("youtube", [atras], titulo="Aula de ECG - YouTube - Google Chrome"), ("", [], ["ctrl+w"]))
        with mock.patch.object(janelas.time, "sleep"), mock.patch.object(janelas.time, "monotonic", iter(range(99)).__next__):
            motivo, fechadas, teclas = self.fecha("youtube", [atras], titulo="Prova - Google Chrome")
        self.assertTrue(motivo, "a aba não chegou a aparecer: não fecha outra no lugar")
        self.assertEqual((fechadas, teclas), ([], []))

    def test_o_guia_so_promete_o_que_funciona(self):
        guia = (Path(__file__).parent / "LEIA-ME.md").read_text("utf-8")
        tabela = guia[guia.index("## O que é feito sem IA") : guia.index("- O que não se encaixa")].splitlines()[3:]
        ditas = [(f, "Anki." in li or "cartão" in li) for li in tabela if li.startswith("|") for f in re.findall(r'"([^"]+)"', li.split("|")[1])]
        self.assertGreater(len(ditas), 40)
        for f, no_anki in ditas:
            self.assertTrue(any(atalhos.entende(f, lado, no_anki) for lado in (("pergunta", "resposta") if no_anki else ("",))), f)

    def test_nome_da_pagina_sem_o_do_navegador(self):
        for titulo, pagina in {
            "sepse - Pesquisa Google - Google Chrome": "sepse - Pesquisa Google", "YouTube - Google Chrome": "YouTube", "Prova.docx - Word": "Prova.docx - Word",
            "Ensaio Beta e mais 2 páginas - Pessoal — Microsoft\u200b Edge": "Ensaio Beta", "Nova guia - Google Chrome – Ana (Casa)": "Nova guia",
        }.items():  # fmt: skip
            self.assertEqual(janelas._pagina(titulo), pagina)

    def test_fecha_essa_no_navegador_fecha_so_a_aba(self):
        """ "Fecha essa aba" às vezes chega como "Fecha essa": fecharia tudo."""
        chrome, word = (7, "YouTube - Google Chrome", "chrome.exe"), (9, "Prova.docx - Word", "winword.exe")
        for f in ("Fecha essa.", "Fecha isso"):
            self.assertEqual(atalhos.entende(f), ("janela", ("fechar isto", "")), f)
        self.assertEqual(atalhos.entende("Fecha essa janela"), ("janela", ("fechar", "")))
        self.assertEqual(self.fecha("", [chrome, word], "fechar isto"), ("", [], ["ctrl+w"]))
        self.assertEqual(self.fecha("", [word, chrome], "fechar isto"), ("", [(9, 0x10)], []))

    def test_como_o_reconhecedor_escreve_as_ordens(self):
        """Medido com cinco vozes, com e sem ruído de sala."""
        for ouvi, dito in {
            "Fecham a janela.": "Fecha a janela", "Fashion Youtube": "Fecha o YouTube", "Abriu o YouTube.": "Abre o YouTube", "Próxima água.": "Próxima aba",
            "Abre uma nova reba.": "Abre uma nova aba", "Pula a página para baixo.": "Rola a página para baixo", "Se abre a última aba.": "Reabre a última aba",
            "Aperta em ter.": "Aperta enter", "Modo Rápidos": "Modo rápido", "Moro cuidadoso.": "Modo cuidadoso", "Legal Fast": "Liga o Fast",
            "Desliga o fasto.": "Desliga o Fast", "Pesquisa a sepse no Clube Med.": "Pesquisa sepse no PubMed", "Abre o worst.": "Abre o Word",
        }.items():  # fmt: skip
            self.assertIsNotNone(atalhos.entende(dito, solto=True), dito)
            self.assertEqual(atalhos.entende(ouvi, solto=True), atalhos.entende(dito, solto=True), ouvi)
        for f in ("Fecham a janela.", "Abriu o YouTube.", "Fecha essa água"):
            self.assertIsNone(atalhos.entende(f), f"{f}: no modo cuidadoso pode ser conversa")

    def test_area_de_trabalho_nao_e_janela_para_fechar(self):
        """Fechar a área de trabalho abre a tela de desligar o computador."""
        with mock.patch.object(janelas, "lista", lambda: []):
            self.assertEqual(janelas.acha(""), 0)

    def test_toda_tecla_existe(self):
        """Uma combinação escrita errado só apareceria na hora de usar."""
        for _, teclas, _ in comandos._TECLAS:
            for t in teclas.split(" "):
                self.assertTrue(t in janelas.CRUAS or parse_line(f"press {t}").verb == "press", t)
        for t in comandos._NOMES_DE_TECLA.values():
            self.assertEqual(parse_line(f"press {t}").verb, "press", t)

    def test_rolagem(self):
        for f, esperado in {"Rola a página para baixo": (1, 7), "Rola pra cima": (-1, 7), "Desce a página um pouco": (1, 3), "Scroll down": (1, 7),
                            "Sobe bastante a tela": (-1, 14), "Rola para baixo bastante": (1, 14), "Desce": None, "Sobe aqui": None}.items():  # fmt: skip
            self.assertEqual((atalhos.entende(f) or ("", None))[1], esperado, f)
        self.assertEqual(atalhos.entende("Desce", solto=True), ("rolar", (1, 7)))

    def test_sites_pastas_e_buscas(self):
        for f, esperado in {
            "Abre o YouTube": "https://www.youtube.com/", "Acessa o GitHub": "https://github.com/", "Open github": "https://github.com/",
            "Entra no PubMed.": "https://pubmed.ncbi.nlm.nih.gov/", "Abre uol.com.br": "https://uol.com.br",
            "Abre uol ponto com ponto br": "https://uol.com.br", "Abre a pasta Downloads": "shell:Downloads", "Abre a lixeira": "shell:RecycleBinFolder",
            "Abre a pasta aulas de cardio": "", "Pesquisa critério de Duke no Google": "https://www.google.com/search?q=crit%C3%A9rio+de+Duke",
            "Pesquisa sepse no PubMed": "https://pubmed.ncbi.nlm.nih.gov/?term=sepse",
            "Abre o YouTube e procura por ausculta": "https://www.youtube.com/results?search_query=ausculta",
            "Pesquisa no YouTube aula de ECG": "https://www.youtube.com/results?search_query=aula+de+ECG",
            "Procura no Google por critério de Duke": "https://www.google.com/search?q=crit%C3%A9rio+de+Duke",
            "Pesquisa hipertensão arterial": "https://www.google.com/search?q=hipertens%C3%A3o+arterial",
        }.items():  # fmt: skip
            acao = atalhos.entende(f)
            self.assertTrue(acao and acao[0] in ("site", "pasta"), f)
            self.assertEqual(acao[1][1], esperado, f)
        self.assertEqual(atalhos.entende("Abre o WhatsApp"), ("abrir", ("WhatsApp", "id WhatsApp")), "instalado vale mais que o site")

    def test_janelas_cliques_e_ditado(self):
        for f, esperado in {
            "Minimiza o Chrome": ("janela", ("minimizar", "chrome")), "Fecha a janela": ("janela", ("fechar", "")), "Fecha": None,
            "Vai para o WhatsApp": ("ir", ("whatsapp", False)), "Vai para a janela da prova": ("ir", ("prova", False)), "Vai para a aba do YouTube": ("ir", ("youtube", True)),
            "Clica no botão novo repositório": ("clicar", "novo repositorio"), "Digita bom dia, doutora.": ("digitar", "bom dia, doutora"),
        }.items():  # fmt: skip
            self.assertEqual(atalhos.entende(f), esperado, f)

    def test_na_duvida_vai_para_a_ia(self):
        for f in ("Procura o arquivo da prova", "Pesquisa aqui no site", "Digita oi e aperta enter", "Escreve um resumo", "Abre o Chrome e entra no YouTube",
                  "Abre o arquivo da prova", "Copia o texto e manda pra Ana", "Cola o papel na parede", "Aperta delete", "Envia"):  # fmt: skip
            self.assertIsNone(atalhos.entende(f), f)

    def test_botao_so_se_houver_um_com_esse_nome(self):
        tela = [Controle("Entrar", "botão", 10, 10, 60, 20), Controle("Entrar com Google", "botão", 10, 60, 60, 20), Controle("Salvar", "botão", 10, 100, 60, 20),
                Controle("Salvar", "botão", 300, 100, 60, 20), Controle("Continuar (2)", "link", 10, 200, 60, 20), Controle("Sair", "botão", 0, 0, 9, 9, False)]  # fmt: skip
        for dito, achado in {"entrar": "Entrar", "entrar com google": "Entrar com Google", "salvar": None, "continuar": "Continuar (2)", "sair": None, "voltar": None}.items():
            c = janelas.botao(dito, tela)
            self.assertEqual(c and c.nome, achado, dito)

    def test_clique_perigoso_fica_com_quem_pergunta(self):
        cliques = []
        maos = lambda: NS(post=lambda e: cliques.append(e.kind))  # noqa: E731
        with mock.patch.object(janelas, "olho", NS(controles=lambda: [Controle("Enviar", "botão", 10, 10, 60, 20)])), \
             mock.patch.object(janelas, "WindowsBackend", maos), mock.patch.object(janelas, "coberto", lambda x, y: False):  # fmt: skip
            self.assertEqual((janelas.clica("enviar"), cliques), ("", []))
            self.assertEqual((janelas.clica("enviar", livre=True), cliques), ("Enviar", ["mouse_move", "mouse_down", "mouse_up"]))
            with mock.patch.object(janelas, "coberto", lambda x, y: True):
                self.assertEqual((janelas.clica("enviar", livre=True), len(cliques)), ("", 3), "o pop-up está em cima do botão")

    def test_ia_nao_abre_pasta_de_outro_computador(self):
        """Só olhar um endereço de rede já entrega dados de login do Windows."""
        olhou = []
        with mock.patch.object(janelas.os.path, "isdir", lambda p: olhou.append(p) or False), mock.patch.object(janelas, "vai", lambda n: ""), \
             mock.patch.object(janelas, "abre_pasta", lambda n, a="": ""):  # fmt: skip
            self.assertEqual(janelas.abre(r"\\servidor\pasta"), "")
            self.assertEqual(olhou, [])
            janelas.abre(r"C:\Users")
            self.assertEqual(olhou, [r"C:\Users"])

    def test_ditado_so_em_campo_de_texto_que_nao_seja_senha(self):
        escrito = []
        for onde, foi in ((alvo("Nome", "campo"), True), (alvo("Senha", "campo", senha=True), False), (alvo("Enviar"), False), (None, False),
                          (alvo("PowerShell", "documento", "windowsterminal.exe"), False)):  # fmt: skip
            with mock.patch.object(janelas, "olho", NS(foco=lambda: onde)), \
                 mock.patch.object(janelas, "WindowsBackend", lambda: NS(post=lambda e: escrito.append(e.text))):  # fmt: skip
                self.assertEqual(janelas.digita("bom dia"), foi, onde)
        self.assertEqual(escrito, ["bom dia"])

    def test_windows_que_recusa_a_primeira_consulta(self):
        """Logo depois de a janela mudar, a primeira consulta às vezes dá erro:
        "fecha a aba X" falhava, e um clique comum virava pergunta."""
        o, vezes = Olho.__new__(Olho), []
        o.fila = cf.ThreadPoolExecutor(1)

        def instavel(resposta, erros):
            vezes.clear()

            def responde(*_):
                vezes.append(1)
                if len(vezes) <= erros:
                    raise COMError(-2147220991, "Um evento não pôde chamar assinantes", (None,) * 5)
                return resposta

            return responde

        o.uia, aba = mock.MagicMock(), [("el", "nome", 50019)]
        for metodo, pede, certo, vazio in (("_controles", lambda: o.controles(1), "certo", []), ("_alvo", lambda: o._pergunta(None), "certo", None),
                                           ("_lista", lambda: o.abas(1), aba, [])):  # fmt: skip
            with mock.patch.object(o, metodo, instavel(certo, 1), create=True), mock.patch("builtins.print"):
                self.assertEqual(pede(), certo if certo is not aba else [("el", "nome")], metodo)
            with mock.patch.object(o, metodo, instavel("certo", 99), create=True), mock.patch("builtins.print"):
                self.assertEqual((pede(), len(vezes)), (vazio, 3), metodo)
        with mock.patch.object(o, "abas", lambda h: [("el", "YouTube")]), mock.patch.object(o, "_mostra", instavel(None, 99)):
            self.assertTrue(o.aba(1, lambda n: n == "YouTube"), "ele reclama e troca do mesmo jeito: quem confere é o título")
            self.assertFalse(o.aba(1, lambda n: n == "Gmail"))

    def test_nome_da_janela(self):
        for nome, titulo, programa, nota in (
            ("chrome", "Prova - Google Chrome", "chrome.exe", 2), ("anki", "Residência - Anki", "anki.exe", 2), ("word", "Aula.docx - Word", "winword.exe", 2),
            ("calculadora", "Calculadora", "applicationframehost.exe", 1), ("youtube", "Aula de ECG - YouTube - Google Chrome", "chrome.exe", 1),
            ("porta", "Residência - Anki", "anki.exe", 0), ("", "Anki", "anki.exe", 0),
        ):  # fmt: skip
            self.assertEqual(janelas.combina(nome, titulo, programa), nota, (nome, titulo))

    def test_memoria_da_sessao_esquece_sozinha_e_guarda_os_combinados(self):
        c = rapido.conversa.__class__()
        c.anota("Sempre que eu errar, explica em uma frase", "Combinado")
        for n in range(20):
            c.anota(f"pedido {n}", "feito")
        self.assertIn("Sempre que eu errar", c.texto())
        self.assertNotIn('"pedido 3"', c.texto())
        c.ultima -= 3600
        self.assertEqual((c.texto(), c.combinados()), ("", []))


class Escuta(unittest.TestCase):
    """Base: Anki na frente, voz e computador falsos."""

    def setUp(self):
        self.apertou, self.disse = [], []
        self.lado = ""
        self.voz = NS(falando=False, nome="Francisca", soou=False, texto="", para=lambda: self.voz.falando and self.disse.append("parou"),
                      diz=lambda t, depois=False: self.disse.append(t) or True, abre=lambda: True, fecha=lambda: self.disse.append("fechou"))  # fmt: skip
        self.voz.cobre = lambda inicio: self.voz.soou
        tela = NS(lado=lambda: self.lado, aperta=lambda b: self.apertou.append(b) or "")
        self.feitas, self.deu = [], True  # o que faria no computador, e se daria certo
        no_computador = lambda *a: self.feitas.append(a) or ("Feito" if self.deu else "")  # noqa: E731
        for nome, valor in (("voz", self.voz), ("tela_anki", tela), ("real", True), ("cerebro", None), ("rodizio", None), ("chamada_ate", 0.0),
                            ("no_computador", no_computador), ("nota_em", 0.0)):  # fmt: skip
            p = mock.patch.object(rapido, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        for nome, valor in (("janela", lambda: 1), ("na_frente", lambda: True), ("desfaz", lambda: "")):
            p = mock.patch.object(anki, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        for limpa in (rapido.ligeiro.clear, rapido.livre.clear, rapido.fast.clear, rapido.conversa.esquece):
            limpa()
            self.addCleanup(limpa)
        p = mock.patch.object(rapido.ouvido, "falado", 1.0)
        p.start()
        self.addCleanup(p.stop)
        self.avisos()

    avisos = lambda self: [rapido.avisos.get() for _ in range(rapido.avisos.qsize())]  # noqa: E731


class SemIA(Escuta):
    """O caminho de cada fala: feita aqui, mandada à assinatura ou ignorada."""

    def test_anki_nao_passa_pela_ia(self):
        self.lado = "pergunta"
        self.assertFalse(rapido.para_a_ia("Mostrar resposta."))
        self.lado = "resposta"
        self.assertFalse(rapido.para_a_ia("Errei."))
        self.assertEqual(self.apertou, ["mostrar", "errei"])
        self.assertIn('diga "desfazer"', self.avisos()[-1][1])

    def test_erro_num_comando_avisa_e_nao_derruba_a_escuta(self):
        self.lado = "resposta"
        with mock.patch.object(rapido, "no_anki", side_effect=OSError("travou")), mock.patch("builtins.print"):
            self.assertEqual(asyncio.run(rapido.dirigida(None, "Errei."))[0], 0.0)
        self.assertIn("Não consegui", self.avisos()[-1][1])

    def test_simulado_nao_aperta_nada(self):
        self.lado = "resposta"
        with mock.patch.object(rapido, "real", False), mock.patch.object(atalhos, "som") as som:
            self.assertFalse(rapido.para_a_ia("Clica em bom"))
            self.assertFalse(rapido.para_a_ia("Aumenta o volume"))
        som.assert_not_called()
        self.assertEqual(self.apertou, [])

    def test_o_nome_do_jeito_que_o_reconhecedor_escreve(self):
        """Escritas medidas com o reconhecedor de verdade. O nome antigo não chama mais."""
        for nome in ("Ankidive", "Anki Dive", "AnkiDive", "Ankidiv", "Ankediv", "Ank Dive", "Anki-dive", "Anqui dáivi", "Anki, dive", "Oi, Ankidive", "Oi Ankidive"):
            with self.subTest(nome):
                self.assertTrue(juizo.CHAMADO.fullmatch(nome + "."))
                self.assertEqual(atalhos.entende(f"{nome}, mostra a resposta."), atalhos.entende("Mostra a resposta."))
                self.assertEqual(atalhos.entende(f"{nome}, pausa."), ("pausar", ""))
                self.assertTrue(juizo.e_pedido(f"{nome}, aquele outro baralho"))
        for outra in ("Anki", "Anki, mostra a resposta", "Anki dividido em baralhos", "Anki, dívida externa", "Anki, divide em dois", "Anki, diva", "Anquilose", "BUA Dive", "Freefall, aquele outro baralho", "Vi o Ankidive ontem"):
            with self.subTest(outra):
                self.assertIsNone(juizo.CHAMADO.match(outra))
        self.assertEqual(ouvido.arruma("Anke dive, abre o Ankey e o bu a dive"), "Ankidive, abre o Anki e o BUA Dive")

    def test_o_nome_sozinho_chama_e_o_proximo_vale(self):
        """Antes, "Ankidive" sozinho ia para a IA como se fosse um pedido."""
        self.assertEqual(asyncio.run(rapido.dirigida(None, "Ankidive."))[0], 0.0)
        self.assertIn(("fala", "Pode falar."), self.avisos())
        self.assertTrue(rapido.para_a_ia("Aquela página da semana passada"))
        self.assertFalse(rapido.para_a_ia("Aquela página da semana passada"), "só o primeiro")

    def test_modo_rapido_aceita_fala_solta(self):
        solta = "Aquele site de questões lá"
        self.assertFalse(rapido.para_a_ia(solta))
        self.assertIn(("ignorado", solta), self.avisos())
        rapido.para_a_ia("Modo rápido")
        self.assertTrue(rapido.para_a_ia(solta))
        self.assertFalse(rapido.para_a_ia("Hum."), "uma palavra solta não é pedido")
        with mock.patch.object(rapido.ouvido, "falado", 0.4):
            self.assertFalse(rapido.para_a_ia("Do mundo."), 'um "hum" que o reconhecedor escreveu assim')
            self.assertTrue(rapido.para_a_ia("Manda e-mail"), "pedido claro vale mesmo curto")

    def test_resposta_falada_em_voz_alta_no_anki_nao_vira_pedido(self):
        rapido.ligeiro.set()
        self.lado = "pergunta"
        self.assertFalse(rapido.para_a_ia("Infarto agudo do miocárdio"))
        self.assertTrue(rapido.para_a_ia("Resume o critério de Duke pra mim"))
        self.assertTrue(rapido.para_a_ia("Ankidive, aquele outro baralho"))
        self.assertFalse(rapido.para_a_ia("Pericardite aguda. Mostrar a resposta."), "o comando no fim é feito na hora")
        self.assertEqual(self.apertou, ["mostrar"])

    def test_combinado_faz_a_resposta_falada_valer_como_pedido(self):
        """Como no BUA Dive: a pessoa explica a regra por voz e depois só responde."""
        self.lado = "pergunta"
        regra = "Quando eu responder, mostra a resposta e dá a nota"
        rapido.muda_modo("total")
        self.assertFalse(rapido.para_a_ia("Quando eu vejo um paciente com dor, penso em infarto"), "explicar em voz alta não é combinado")
        self.assertTrue(rapido.para_a_ia(regra), "o combinado em si é um pedido")
        rapido.conversa.anota("Abre o site que eu uso quando eu estudo", "Feito")
        self.assertEqual(rapido.conversa.combinados(), [])
        rapido.conversa.anota(regra, "Combinado")
        rapido.muda_modo("cuidadoso")
        self.assertFalse(rapido.para_a_ia("Infarto agudo do miocárdio"), "no modo cuidadoso, não")
        rapido.muda_modo("total")
        self.assertTrue(rapido.para_a_ia("Levotiroxina."))
        self.assertFalse(rapido.para_a_ia("Mostrar resposta"), "o comando do Anki continua sendo na hora")
        self.assertTrue(rapido.para_a_ia("Infarto. Mostrar a resposta."), "aqui a IA precisa saber o que foi respondido")
        rapido.para_a_ia("Esquece tudo")
        self.assertFalse(rapido.para_a_ia("Infarto agudo do miocárdio"))

    def espera(self, **casos):
        """Quantos segundos de silêncio encerram cada fala, com um cartão cuja resposta é "Ceftriaxona + azitromicina"."""
        with mock.patch.object(anki, "dois_lados", lambda: ((1, 0), "Qual o antibiótico?", "Ceftriaxona + azitromicina")):
            for segundos, falas in casos.items():
                for fala in frases(falas):
                    self.assertEqual(rapido.paciencia(fala), {"ja": 0.0, "breve": 0.5, "pedido": 1.0, "metade": 3.0}[segundos], fala)

    def test_quem_para_no_meio_da_resposta_tem_tempo_de_lembrar(self):
        """Fechar sempre em 0,5 s cortava 1 em cada 5 respostas."""
        self.lado = "pergunta"
        rapido.muda_modo("total")
        rapido.conversa.anota("Quando eu responder, mostra a resposta e dá a nota", "Combinado")
        self.espera(
            ja="Mostrar resposta.|Ceftriaxona, pronto.|Só ceftriaxona. É isso.|Ceftriaxona. Pode corrigir.|Ankidive.|Modo rápido",
            breve="Ceftriaxona e azitromicina.|Ceftriaxona mais azitromicina|Abre o YouTube",
            metade="Ceftriaxona e...|Ceftriaxona e.|Menor que...|Ceftriaxona,|Hum...|Deixa eu pensar.|É... peraí",
            pedido="Ceftriaxona.|Menor que sete.|Não sei.|Doença de Graves|Repetir a dose em cinco minutos|Ankidive, explica esse cartão|Eu falei ceftriaxona",
        )
        self.lado = "resposta"
        self.espera(ja="Errei.|Bom", pedido="Quase acertei essa")
        self.assertEqual({t for t, _ in self.avisos()} - {"fala"}, {"ouvi"}, "mostra o que ouviu até aqui")

    def test_pedido_espera_um_pouco_e_conversa_nao(self):
        self.espera(ja="Nova aba|Aumenta o volume|Rola a página para baixo", breve="Abre o YouTube|Ontem eu fui ao cinema.|...", pedido="Manda mensagem pra Ana no WhatsApp",
                    metade="Manda mensagem pra Ana no WhatsApp dizendo que")  # fmt: skip
        self.assertEqual([t for t, _ in self.avisos()], ["ouvi", "ouvi"], "a conversa em volta não aparece")
        rapido.cerebro = NS(task="Abra o Chrome", killswitch=rapido.safety.KillSwitch())
        self.espera(ja="Para.")
        self.voz.falando, rapido.cerebro = True, None
        self.espera(ja="Para.")
        with mock.patch.object(rapido, "paciencia", side_effect=OSError("travou")), mock.patch("builtins.print"):
            self.assertEqual(rapido.espera("Oi"), 1.0, "um erro não prende a escuta")

    def test_pronto_e_hum_nao_viram_resposta(self):
        self.lado = "pergunta"
        rapido.muda_modo("total")
        rapido.conversa.anota("Quando eu responder, mostra a resposta e dá a nota", "Combinado")
        for fala in ("Pronto.", "É isso aí.", "Hum...", "Deixa eu ver."):
            self.assertFalse(rapido.para_a_ia(fala), fala)
        self.assertTrue(rapido.para_a_ia("Ceftriaxona, pronto."))

    def test_pedir_a_correcao_vira_combinado_dito_de_qualquer_jeito(self):
        """O defeito de 28/12/2026: a pessoa pediu três vezes, a IA disse "pode responder"
        e as respostas foram todas ignoradas. Só "quando eu X, faça Y" era reconhecido."""
        self.lado = "pergunta"
        rapido.muda_modo("total")
        for pedido in frases("Vamos estudar no Anki e você vai corrigir as respostas quando eu falar.|Você vai ouvir o Anki, corrigir e classificar as respostas."
                             "|Avalie as minhas respostas e marque no Anki.|Eu respondo e você corrige.|Vou responder em voz alta, me dá a nota de cada um."
                             "|Eu falo a resposta e você marca se eu acertei.|Vamos fazer os flashcards, eu falo e você avalia.|Me avalia enquanto eu respondo."
                             "|Corrija as respostas que eu falar.|Confere as minhas respostas.|Avalie as respostas e classifique no Anki.|Dá nota para as minhas respostas."):  # fmt: skip
            rapido.conversa.esquece()
            self.assertFalse(rapido.para_a_ia("Ceftriaxona."), "sem combinado, não")
            self.assertTrue(rapido.para_a_ia(pedido), pedido)
            rapido.conversa.anota(pedido, "ok")
            self.assertTrue(avalia.combinado(), pedido)
            self.assertTrue(rapido.para_a_ia("Ceftriaxona."), pedido)

    def test_resposta_que_fala_em_corrigir_ou_avaliar_nao_e_combinado(self):
        for fala in frases("Corrigir a hipocalemia antes da insulina|Avaliar a resposta ao tratamento em 48 horas|Avaliar as respostas motora, verbal e ocular|Dá a nota"
                           "|Vamos fazer uma tomografia e avaliar|Você corrige o potássio primeiro|Eu respondo doença de Graves|Classifica em leve, moderada ou grave"
                           "|Vou fazer adrenalina e avaliar o ritmo|Corrige esse texto|Avalia esse cartão|Eu falei certo, por que marcou errei?|Vou dizer tamponamento cardíaco"):  # fmt: skip
            self.assertFalse(rapido.e_combinado(fala), fala)

    def test_regra_que_so_a_ia_reconheceu_tambem_vale(self):
        self.addCleanup(rapido.conversa.esquece)
        rapido.conversa.anota("Faz de conta que é uma prova oral dos meus cartões", "Combinado, pode responder.")
        self.assertEqual(len(rapido.conversa.combinados()), 1)
        rapido.conversa.anota("Abre o bloco de notas", "Abri o Bloco de Notas.")
        rapido.conversa.anota("Valeu", "Combinado!")
        self.assertEqual(len(rapido.conversa.combinados()), 1)

    def test_resposta_sem_nota_diz_o_que_falta(self):
        self.lado = "pergunta"
        for modo, combinou in (("total", False), ("cuidadoso", True)):
            rapido.muda_modo(modo)
            if combinou:
                rapido.conversa.anota("Avalia as minhas respostas", "Combinado")
            self.avisos()
            self.assertFalse(rapido.para_a_ia("Ceftriaxona."))
            self.assertEqual(self.avisos(), [("sem nota", "Ceftriaxona.")])
        self.lado = ""
        rapido.para_a_ia("Ontem eu fui ao cinema")
        self.assertEqual([t for t, _ in self.avisos()], ["ignorado"])

    def test_o_fim_de_uma_resposta_nao_vale_para_o_cartao_seguinte(self):
        self.lado = "resposta"
        rapido.muda_modo("total")
        rapido.conversa.anota("Quando eu responder, mostra a resposta e dá a nota", "Combinado")
        rapido.para_a_ia("Errei.")
        self.lado = "pergunta"
        self.avisos()
        with mock.patch.object(microfone, "desde", lambda: rapido.nota_em - 1):
            self.assertFalse(rapido.para_a_ia("e azitromicina"))
            self.assertIn('diga "desfazer"', self.avisos()[-1][1])
            self.assertFalse(rapido.para_a_ia("Desfazer"), "o comando continua valendo")
        with mock.patch.object(microfone, "desde", lambda: rapido.nota_em + 2):
            self.assertTrue(rapido.para_a_ia("Doença de Graves"))

    def test_comando_simples_e_feito_sem_ia(self):
        for texto in ("Nova aba", "Rola a página para baixo", "Abre o YouTube", "Pesquisa sepse no PubMed", "Clica em Entrar", "Fecha a janela"):
            self.assertFalse(rapido.para_a_ia(texto), texto)
        self.assertEqual([a for a, _ in self.feitas], ["tecla", "rolar", "site", "site", "clicar", "janela"])

    def test_o_que_nao_deu_para_fazer_aqui_segue_para_a_ia(self):
        self.deu = False
        self.assertTrue(rapido.para_a_ia("Clica em Entrar"), "não achei o botão: a IA procura")
        self.assertFalse(rapido.para_a_ia("Vai lá e me espera"), "conversa continua sendo conversa")
        self.assertFalse(rapido.para_a_ia("Fecha a porta"))

    def test_no_meio_da_tarefa_quem_mexe_na_janela_e_a_ia(self):
        rapido.cerebro = NS(task="Abra o Chrome", killswitch=rapido.safety.KillSwitch())
        self.assertTrue(rapido.para_a_ia("Rola a página para baixo"))
        self.assertEqual(self.feitas, [])

    def test_pedido_em_duas_partes_comeca_na_hora(self):
        self.assertTrue(rapido.para_a_ia("Abre o YouTube e clica no primeiro vídeo"))
        self.assertEqual(self.feitas, [("site", ("YouTube", "https://www.youtube.com/"))])
        self.assertIn("already open", rapido.conversa.texto())
        self.assertTrue(rapido.para_a_ia("Resume essa página e manda pra Ana"))
        self.assertEqual(len(self.feitas), 1)
        rapido.conversa.esquece()
        with mock.patch.object(rapido, "real", False):
            self.assertTrue(rapido.para_a_ia("Abre o YouTube e clica no primeiro vídeo"))
        self.assertEqual(rapido.conversa.texto(), "", "no simulado nada abriu, e a IA não pode achar que sim")

    def test_chamar_pelo_nome_vale_como_modo_rapido(self):
        self.assertTrue(rapido.para_a_ia("Cola"), "uma palavra só, sem chamar: a IA decide")
        self.assertFalse(rapido.para_a_ia("Ankidive, cola"))
        self.assertEqual(self.feitas, [("tecla", ("ctrl+v", "Colado"))])

    def test_modos_e_fast_sao_independentes(self):
        """Ligar um modo ligava o Fast do ChatGPT, que gasta mais do plano."""
        for frase, modo in (("Modo rápido", "rápido"), ("Permissão total", "total"), ("Desliga a permissão total", "rápido"), ("Modo cuidadoso", "cuidadoso")):
            self.assertFalse(rapido.para_a_ia(frase))
            self.assertEqual((rapido.modo(), rapido.fast.is_set()), (modo, False), frase)
        for f in ("Permissão total", "Permissão total", "Desliga a permissão total"):
            rapido.para_a_ia(f)
        self.assertEqual(rapido.modo(), "cuidadoso", "volta para o modo em que estava")
        rapido.para_a_ia("Permissão total")
        self.assertIn("enviar, apagar ou pagar", self.avisos()[-1][1], "diz o que fica exposto")
        rapido.para_a_ia("Liga o Fast")
        rapido.para_a_ia("Modo cuidadoso")
        self.assertTrue(rapido.fast.is_set(), "só a pessoa liga e desliga")

    def test_para_interrompe_a_tarefa_e_nao_vira_pedido(self):
        rapido.cerebro = NS(task="Abra o Chrome", killswitch=rapido.safety.KillSwitch())
        self.assertFalse(rapido.para_a_ia("Para."))
        self.assertTrue(rapido.cerebro.killswitch.stopped)

    def test_pedido_simples_no_fim_da_tarefa_e_feito_aqui(self):
        novas = ["abre a calculadora"]
        rapido.cerebro = NS(task="x", killswitch=rapido.safety.KillSwitch(), novas_falas=lambda: novas)
        with mock.patch.object(atalhos.programas, "lista", {"calculadora": ("Calculadora", "calc")}):
            self.assertEqual(rapido.sobra(), "")
            self.assertEqual(self.feitas, [("abrir", ("Calculadora", "calc"))])
            novas[:] = ["agora manda isso pra Ana"]
            self.assertEqual(rapido.sobra(), "agora manda isso pra Ana")

    def test_pausou_antes_de_fazer_nada_e_feito(self):
        """A fala fechou, e a pessoa pausou enquanto ela ainda era entendida."""
        self.lado = "pergunta"
        self.addCleanup(rapido.pausado.clear)
        rapido.pausado.set()
        for frase in ("Mostrar a resposta.", "Ankidive, abre o Word.", "Modo rápido.", "Ankidive, resume essa página", "Avalia as minhas respostas"):
            self.assertFalse(rapido.para_a_ia(frase), frase)
        self.assertEqual((self.apertou, self.feitas, self.avisos(), rapido.modo()), ([], [], [], "cuidadoso"))
        rapido.pausado.clear()
        self.lado, lados = "", iter([""])  # pausou no meio da decisão, enquanto o Anki respondia
        with mock.patch.object(rapido, "situacao", lambda: (rapido.pausado.set(), (next(lados), False))[1]):
            self.assertFalse(rapido.para_a_ia("Ankidive, abre o Word."))
        self.assertEqual(self.feitas, [])

    def test_pausar_por_voz_desliga_a_escuta(self):
        self.addCleanup(rapido.pausa, False)
        self.assertFalse(rapido.para_a_ia("Pausa a escuta."))
        self.assertTrue(rapido.pausado.is_set() and microfone.calado.is_set())
        self.assertEqual(self.avisos(), [("pausado", "")])

    def test_a_propria_leitura_nao_vira_pedido(self):
        self.lado, self.voz.falando, self.voz.soou = "pergunta", True, True
        self.assertFalse(rapido.para_a_ia("Abra a calculadora"), "não se sabe o que a voz lia")
        self.voz.texto = "Abra a calculadora, pesquise a dose de adrenalina e abra uma nova aba"
        self.assertFalse(rapido.para_a_ia("Abra a calculadora e pesquise a dose de adrenalina"))
        self.assertFalse(rapido.para_a_ia("Nova aba"))
        self.assertEqual(self.feitas, [], "pode ser o próprio computador lendo")
        self.assertFalse(rapido.para_a_ia("Para."))
        self.assertEqual(self.disse, ["parou"])
        self.assertFalse(rapido.para_a_ia("Mostrar resposta"))
        self.assertEqual(self.apertou, ["mostrar"])

    def test_quem_responde_por_cima_da_leitura_e_ouvido(self):
        """Com a leitura ligada, tudo o que era dito enquanto a voz lia se perdia, sem aviso."""
        rapido.muda_modo("total")
        rapido.conversa.anota("Quando eu responder, mostra a resposta e dá a nota", "Combinado")
        self.voz.texto = "Qual o antibiótico da pneumonia comunitária em enfermaria?"
        for dito, volume, e_ela in (
            ("Ceftriaxona e azitromicina.", -17, True), ("Doença de Graves.", -24, True),
            ("Qual o antibiótico da pneumonia comunitária em enfermaria?", -17, False), ("Antibiótico da pneumonia comunitária", -20, False),
            ("Cual antibiótico da peneumonia comunitaria em infermaria", -20, False), ("Obrigado.", -41, False), ("Hum.", -17, False),
        ):  # fmt: skip
            self.lado, self.voz.falando, self.voz.soou, self.disse[:] = "pergunta", True, True, []
            with mock.patch.object(microfone, "volume", lambda: volume):
                self.assertEqual(rapido.para_a_ia(dito), e_ela, dito)
            self.assertEqual(self.disse, ["parou"] if e_ela else [], "e a voz se cala para ela responder")
        with mock.patch.object(microfone, "limpa", lambda: 0.6):
            self.assertTrue(rapido.para_a_ia("Pneumonia comunitária."), "repete a pergunta, mas foi dito depois de a voz acabar")

    def test_reagir_a_resposta_certa_nao_e_continuar_respondendo(self):
        self.lado = "resposta"
        rapido.muda_modo("total")
        rapido.conversa.anota("Quando eu responder, mostra a resposta e dá a nota", "Combinado")
        with mock.patch.object(avalia, "corrigindo", (7, 0)):
            for reacao in frases("Ah, é mesmo.|Putz, esqueci disso.|Entendi.|Ok, pode passar.|Verdade"):
                self.assertFalse(rapido.para_a_ia(reacao), reacao)
            self.assertTrue(rapido.para_a_ia("E azitromicina também."))

    def test_leitura_le_cada_cartao_uma_vez_e_nunca_adianta_a_resposta(self):
        cartoes = {"pergunta": ((False, 7, 0), "Qual a dose?"), "resposta": ((True, 7, 0), "Um miligrama")}
        with mock.patch.object(anki, "cartao", lambda resposta: cartoes["resposta" if resposta else "pergunta"]), \
             mock.patch.object(rapido.time, "sleep"):  # fmt: skip
            self.lado, visto = "pergunta", ()
            for _ in range(3):
                visto = rapido.novidade(visto, 1)
            self.lado = "resposta"
            for _ in range(3):
                visto = rapido.novidade(visto, 1)
            self.assertEqual(self.disse, ["Qual a dose?", "Um miligrama"])
            with mock.patch.object(avalia, "corrigindo", (7, 0)):
                self.assertEqual(rapido.novidade((False, 7, 0), 1), (True, 7, 0))
            self.assertEqual(len(self.disse), 2, "quem corrige é que lê a resposta, e só para quem errou")
            # O cartão já trocou, mas os botões na tela ainda são os do anterior.
            cartoes["resposta"] = ((True, 8, 1), "Resposta do próximo")
            lados = iter(["resposta", "resposta", "pergunta"])
            with mock.patch.object(rapido.tela_anki, "lado", lambda: next(lados)):
                self.assertEqual(rapido.novidade(visto, 1), visto)
            self.assertNotIn("Resposta do próximo", self.disse)
            self.lado = ""
            self.voz.falando = True
            self.assertEqual(rapido.novidade(visto, 1), (*visto, "fora"))
            self.assertEqual(self.disse[-1], "parou")


    def test_o_mesmo_cartao_nao_e_lido_de_novo_se_os_botoes_somem_por_um_instante(self):
        cartoes = {False: ((False, 7, 0), "Qual a dose?"), True: ((True, 7, 0), "Um miligrama")}
        with mock.patch.object(anki, "cartao", lambda resposta: cartoes[resposta]), mock.patch.object(rapido.time, "sleep"):
            visto = ()
            for lados in (["pergunta"], ["", "pergunta"], ["resposta"], [""] * 9, ["resposta"], ["pergunta"], ["resposta"]):
                lados = iter(lados)
                with mock.patch.object(rapido.tela_anki, "lado", lambda: next(lados, "")):  # noqa: B023
                    visto = rapido.novidade(visto, 1)
            self.assertEqual(self.disse, ["Qual a dose?", "Um miligrama"])
            cartoes[False], self.lado = ((False, 8, 1), "Outra"), "pergunta"
            rapido.novidade(visto, 1)
        self.assertEqual(self.disse[-1], "Outra")

    def test_o_cartao_novo_cala_a_fala_do_anterior(self):
        fila = []
        self.voz.diz = lambda t, depois=False: fila.append(depois) or True
        self.voz.texto, self.voz.falando, self.lado = "Bom.", True, "pergunta"
        with mock.patch.object(anki, "cartao", lambda resposta: ((False, 8, 1), "Outra")), mock.patch.object(rapido, "_dita", (None, "Bom.")):
            rapido.novidade((True, 7, 0), 1)
        self.assertEqual(fila, [False])


class BotoesDoAnki(unittest.TestCase):
    PERGUNTA = {"mostrar": "Espaço"}
    RESPOSTA = {"errei": "1", "difícil": "2", "bom": "3", "fácil": "4"}

    def aperta(self, botao, antes, depois=None, frente=True):
        """(resultado, teclas entregues ao Anki)"""
        a, teclas = anki.Anki(), []
        a.botoes = lambda: (depois or {}) if teclas else antes
        with mock.patch.multiple(anki, janela=lambda: 5, na_frente=lambda: frente, _tecla=lambda h, vk: teclas.append(vk), ESPERA_S=0.05):
            return a.aperta(botao), teclas

    def test_nomes_dos_botoes(self):
        for nome, botao in (("Mostrar resposta 604 + 0 + 43", "mostrar"), ("De novo <\u20681\u2069min(s)", "errei"), ("Difícil <\u20686\u2069min(s)", "difícil"),
                            ("Bom 5 dias", "bom"), ("Again <1m", "errei"), ("Editar", ""), ("Mais ▼", ""), ("Adicionar", "")):  # fmt: skip
            self.assertEqual(anki.qual(nome), botao, nome)

    def test_usa_a_tecla_que_o_anki_anuncia(self):
        self.assertEqual(self.aperta("mostrar", self.PERGUNTA, self.RESPOSTA), ("", [anki.ENTER]))
        self.assertEqual(self.aperta("bom", self.RESPOSTA, self.PERGUNTA), ("", [ord("3")]))
        self.assertEqual(self.aperta("errei", {**self.RESPOSTA, "errei": "J"}, self.PERGUNTA), ("", [ord("J")]))
        self.assertEqual(self.aperta("fácil", self.RESPOSTA), ("", [ord("4")]), "último cartão: a revisão acaba")

    def test_na_duvida_nao_aperta(self):
        """Enter com a resposta na tela daria a nota "Bom"."""
        for botao, antes, frente in (("mostrar", self.RESPOSTA, True), ("bom", self.PERGUNTA, True), ("bom", {}, True), ("mostrar", {}, True),
                                     ("bom", {**self.RESPOSTA, "bom": ""}, True), ("bom", self.RESPOSTA, False)):  # fmt: skip
            falta, teclas = self.aperta(botao, antes, {}, frente)
            self.assertTrue(falta and not teclas, (botao, antes, frente))

    def test_avisa_se_a_tela_nao_mudou(self):
        self.assertEqual(self.aperta("bom", self.RESPOSTA, self.RESPOSTA)[0], "não respondeu")


class NotaDoCartao(unittest.TestCase):
    """O que é decidido neste computador, antes e depois de a IA dar a nota."""

    def test_so_vale_para_regra_que_cabe_em_uma_ida(self):
        self.addCleanup(rapido.conversa.esquece)
        for regra, cabe in (("Quando eu responder, mostra a resposta e dá a nota", True), ("Sempre que eu falar a resposta, você avalia", True),
                            ("Quando eu responder, clica em bom ou errei", True), ("Quando eu responder, dá a nota e anota no Word", False),
                            ("Quando eu terminar um cartão, me fala uma curiosidade", False)):  # fmt: skip
            rapido.conversa.esquece()
            rapido.conversa.anota(regra, "Combinado")
            self.assertEqual(bool(avalia.combinado()), cabe, regra)

    def test_resposta_ou_conversa_com_a_ia(self):
        for texto in frases("Ceftriaxona e azitromicina.|Abrir a via aérea.|Repetir a dose em 5 minutos|Suspender a heparina|Não sei.|Você faz adrenalina"):
            self.assertTrue(avalia.e_resposta(texto), texto)
        for texto in frases("Ankidive, abre o Google|Eu falei certo|Moço, não foi isso|Explica esse cartão|Abre a janela do navegador|Quando eu errar, dá a nota"):
            self.assertFalse(avalia.e_resposta(texto), texto)

    def test_ja_disse_tudo(self):
        for dito, certa, tudo in (
            ("Ceftriaxona e azitromicina.", "Ceftriaxona + azitromicina", True), ("Ceftriaxona.", "Ceftriaxona + azitromicina", False),
            ("Menor que sete.", "< 7 g/dL", True), ("Menor que", "< 7 g/dL", False), ("Hiperglicemia, acidose e cetonúria", "Hiperglicemia, acidose e cetonemia/cetonúria", True),
            ("Doença de Graves", "Doença de Graves (bócio difuso tóxico)", True), ("1 miligrama a cada 3 a 5 minutos", "1 mg a cada 3-5 min", True), ("Não sei", "", False),
        ):  # fmt: skip
            self.assertEqual(avalia.cobre(dito, certa), tudo, dito)

    def test_igual_a_do_cartao_na_menor_diferenca_quem_decide_e_a_ia(self):
        for dito, certa, igual in (
            ("Ceftriaxona e azitromicina.", "Ceftriaxona + azitromicina", True), ("A doença de Graves", "Doença de Graves", True), ("Quatro a seis horas", "4-6 h", True),
            ("Azitromicina e ceftriaxona", "Ceftriaxona + azitromicina", False), ("Ceftriaxona ou azitromicina", "Ceftriaxona e azitromicina", False),
            ("Com febre", "Sem febre", False), ("Hipernatremia", "Hiponatremia", False), ("Não é doença de Graves", "Doença de Graves", False),
            ("Menor que sete", "> 7", False), ("Até quatro horas", "4 horas", False), ("", "", False),
        ):  # fmt: skip
            self.assertEqual(avalia.igual(dito, certa), igual, (dito, certa))

    def test_le_a_nota_da_ia(self):
        for texto, esperado in (
            ('NOTA: "Difícil"\nFRASE: Faltou a azitromicina.', ("difícil", "Faltou a azitromicina.")), ("**NOTA:** De novo\n**FRASE:** Era o contrário.", ("errei", "Era o contrário.")),
            ("NOTA: nenhuma\nFRASE: ok", ("nenhuma", "ok")), ("NOTA: tela", ("tela", "")), ("Nota: Facil", ("fácil", "")), ("Não sei avaliar.", ("", "")), ("NOTA: 7", ("", "")),
        ):  # fmt: skip
            self.assertEqual(avalia.le(texto), esperado, texto)


class Termos(unittest.TestCase):
    def test_conserta_a_grafia_do_que_foi_ouvido_certo(self):
        for ouvido, certo in (
            ("Septriaxona e azitromicina.", "Ceftriaxona e azitromicina."), ("Aloperidol.", "Haloperidol."), ("Segundo grau, MOBITS 2.", "Segundo grau, Mobitz 2."),
            ("E cita a Loprão por seis meses.", "Escitalopram por seis meses."), ("Sertralina e cita a Loprão.", "Sertralina e citalopram."),
            ("Pesquisa hipzarritmia no PubMed", "Pesquisa hipsarritmia no PubMed"), ("Estenose do pyloro", "Estenose do piloro"),
        ):  # fmt: skip
            self.assertEqual(termos.corrige(ouvido), certo)

    def test_nunca_troca_o_que_a_pessoa_pode_ter_dito(self):
        """Hiper por hipo seria corrigir a resposta dela. Palavra que existe, nome e programa também ficam."""
        for texto in frases("Hipernatremia.|Hipenatremia grave.|Hipoplotassemia.|Hipapotasmia|Metformina ou glibenclamida|Abre o Google Chrome e o Reddit|Manda mensagem para a Raíssa e o Wesley"
                            "|Click on good.|Mostrar resposta.|Ele tomou o remédio ontem à noite.|"):  # fmt: skip
            self.assertEqual(termos.corrige(texto), texto)

    def test_nenhum_termo_da_lista_vira_outro(self):
        lista = termos.carrega()
        trocadas = [(p, lista.acha(p)[0]) for p in lista.certas if lista.acha(p)[0].lower() not in (p, "") and termos.som(lista.acha(p)[0]) != termos.som(p)]
        self.assertEqual(trocadas, [])

    def test_sem_o_corretor_do_windows_o_texto_passa_como_veio(self):
        with mock.patch.object(termos, "_corretor", [None]):
            self.assertEqual(termos.corrige("Septriaxona"), "Septriaxona")
        with mock.patch.object(termos, "desconhecidas", side_effect=OSError("sem corretor")), mock.patch("builtins.print"):
            self.assertEqual(rapido.ouvido.grafia("Septriaxona"), "Septriaxona")


class Tamanhos(Escuta):
    def test_por_voz(self):
        for texto, qual in (
            ("Modo círculo", "círculo"), ("Vira uma bolinha", "círculo"), ("Tamanho pequeno.", "círculo"), ("Tamanho normal", "regular"), ("Volta para o tamanho regular", "regular"),
            ("Tamanho grande, por favor", "grande"), ("Modo Anki.", "anki"), ("Liga o modo Anki", "anki"), ("Coloca no modo Anki", "anki"), ("Fica do lado do Anki", "anki"),
            ("Sai do modo Anki", "anterior"), ("Desliga o modo Anki", "anterior"),
        ):  # fmt: skip
            self.assertEqual(atalhos.entende(texto), ("tamanho", qual), texto)
        for texto in ("Modo normal", "Abre o Anki", "Vai para o Anki", "Fica pequeno", "Modo rápido", "Aumenta o zoom", "Vira a carta", "Edema de tamanho grande"):
            self.assertNotEqual((atalhos.entende(texto, "pergunta", True) or ("",))[0], "tamanho", texto)

    def test_sair_do_modo_anki_volta_para_o_tamanho_de_antes(self):
        with mock.patch.object(rapido, "tamanho", "círculo"), mock.patch.object(rapido, "antes_do_anki", "regular"), mock.patch.object(rapido, "guarda_ajustes", lambda: None):
            for novo, fica in (("anki", "anki"), ("anki", "anki"), ("anterior", "círculo"), ("anterior", "círculo"), ("grande", "grande"), ("anki", "anki"), ("anterior", "grande")):
                rapido.para_a_ia({"anki": "Modo Anki", "anterior": "Sai do modo Anki", "grande": "Tamanho grande"}[novo])
                self.assertEqual(rapido.tamanho, fica)


    def test_o_painel_so_aparece_com_o_anki_na_frente(self):
        relogio, frente = [100.0], [True]
        with mock.patch.object(rapido, "time", NS(monotonic=lambda: relogio[0])), mock.patch.object(anki, "em_uso", lambda: frente[0]), \
             mock.patch.multiple(rapido, tamanho="anki", antes_do_anki="círculo"):  # fmt: skip
            f = rapido.Forma()
            self.assertEqual(f.agora(), "anki")
            frente[0] = False
            relogio[0] += 0.5
            self.assertEqual(f.agora(), "anki", "uma janela que pisca não troca a forma")
            relogio[0] += 0.6
            self.assertEqual(f.agora(), "círculo", "o painel taparia o outro programa")
            frente[0] = True
            self.assertEqual(f.agora(), "anki")
            rapido.tamanho = "grande"
            self.assertEqual(f.agora(), "grande")

    def test_o_anki_encosta_uma_vez_e_volta_quando_o_modo_acaba(self):
        f, feito, aberta = rapido.Forma(), [], [0]
        f.encosto = NS(h=0, encosta=lambda h, ate: feito.append((h, ate)) or setattr(f.encosto, "h", h), devolve=lambda: feito.append("volta"))
        with mock.patch.object(anki, "janela", lambda: aberta[0]), mock.patch.object(rapido, "tamanho", "anki"), \
             mock.patch.object(janelas, "area_util", lambda h: (0, 0, 1920, 1032)):  # fmt: skip
            f.arruma_o_anki()
            self.assertEqual(feito, [], "o Anki ainda não está aberto")
            aberta[0] = 7
            f.arruma_o_anki()
            f.arruma_o_anki()
            self.assertEqual(feito, [(7, 1200)], "se a pessoa mudar a janela depois, fica como ela quer")
            aberta[0] = 9  # fechou e abriu de novo
            f.arruma_o_anki()
            rapido.tamanho = "regular"
            f.arruma_o_anki()
        self.assertEqual(feito, [(7, 1200), (9, 1200), "volta"])


class FalaAlto(Escuta):
    """As falas da IA em voz alta, para quem não está olhando a tela."""

    def setUp(self):
        super().setUp()
        self.addCleanup(rapido.em_voz_alta.clear)
        self.addCleanup(rapido.pausado.clear)
        p = mock.patch.object(rapido, "guarda_ajustes", lambda: None)
        p.start()
        self.addCleanup(p.stop)

    def ouvidas(self, *falas):
        self.disse.clear()
        for f in falas:
            rapido.fala_da_ia(f)
        return list(self.disse)

    def test_so_fala_se_a_pessoa_ligar_e_sempre_mostra(self):
        self.assertEqual(self.ouvidas("Abri o PubMed."), [])
        self.assertEqual(self.avisos(), [("resposta", "Abri o PubMed.")])
        rapido.liga_falas(True)
        self.assertEqual(self.ouvidas("Abri o PubMed."), ["Abri o PubMed."])
        rapido.pausado.set()
        self.assertEqual(self.ouvidas("Outra coisa."), [], "pausado: silêncio")
        rapido.pausado.clear()
        rapido.liga_falas(False)
        self.assertEqual(self.ouvidas("Abri o PubMed."), [])

    def test_a_nota_e_dita_uma_vez_por_cartao_e_sem_ensinar_comando(self):
        rapido.em_voz_alta.set()
        rapido.cerebro = NS(task="Ceftriaxona")
        nota = "Difícil. Faltou a azitromicina."
        self.assertEqual(self.ouvidas(nota, nota + ' Se ouvi errado, diga "desfazer"'), [nota], "o microfone ouviria o comando")
        rapido.cerebro = NS(task="Ceftriaxona")  # outro cartão, a mesma fala
        self.assertEqual(self.ouvidas(nota), [nota])
        self.assertEqual(self.ouvidas("Bom. Igual à resposta do cartão."), ["Bom."], "quem acertou já vai para o próximo")

    def test_o_painel_guarda_as_falas_com_a_nota_e_sem_repetir(self):
        d = rapido.Diario()
        d.ouviu("Ceftriaxona")
        d.disse("Difícil. Faltou a azitromicina.")
        d.disse('Difícil. Faltou a azitromicina. Se ouvi errado, diga "desfazer"')  # a mesma, depois de apertar o botão
        self.assertEqual([(f.nota, f.texto, f.ouvi) for f in d.falas], [("Difícil", "Faltou a azitromicina.", "Ceftriaxona")])
        d.ouviu("Doença de Graves")
        d.disse("Bom. Igual à resposta do cartão.")
        d.disse("Anki: De novo. Para voltar, diga \"desfazer\"")  # nota dada por comando de voz
        d.disse("Abri o PubMed.")
        self.assertEqual([(f.nota, f.texto) for f in d.falas], [("Difícil", "Faltou a azitromicina."), ("Bom", "Igual à resposta do cartão."), ("De novo", ""), ("", "Abri o PubMed.")])
        d.ouviu("Doença de Graves")
        d.disse("Bom. Igual à resposta do cartão.")
        self.assertEqual(len(d.falas), 5, "outro cartão com a mesma fala é outra linha")
        d.ouviu("Pancreatite")
        self.assertEqual((d.ouvi, d.falas[-1].ouvi), ("Pancreatite", "Doença de Graves"))
        for n in range(40):
            d.disse(f"fala {n}")
        self.assertLess(len(d.falas), 21)

    def test_a_propria_voz_nao_aperta_a_nota(self):
        """O microfone ouve o computador dizer "Difícil", com a resposta na tela."""
        self.lado, self.voz.soou, self.voz.falando, self.voz.texto = "resposta", True, True, "Difícil. Faltou a cetonemia."
        with mock.patch.object(microfone, "limpa", lambda: 0.1), mock.patch.object(avalia, "por_cima", lambda dito, lido: False):
            self.assertFalse(rapido.para_a_ia("Difícil."))
            self.assertEqual(self.apertou, [])
            rapido.para_a_ia("Errei.")  # isto o computador não disse: é a pessoa
            self.assertEqual(self.apertou, ["errei"])

    def test_depois_que_o_cartao_passou_a_fala_dele_so_aparece_escrita(self):
        rapido.em_voz_alta.set()
        for passou in (False, True):
            rapido.cerebro = NS(task="Ceftriaxona", cartao=(7, 0), _passou_do_cartao=lambda: passou)  # noqa: B023
            self.assertEqual(self.ouvidas(f"Bom. Certo {passou}."), [] if passou else ["Bom. Certo False."])
            self.assertEqual(self.avisos()[-1], ("resposta", f"Bom. Certo {passou}."))

    def test_a_pergunta_de_risco_tambem_e_dita(self):
        rapido.em_voz_alta.set()
        rapido.cerebro = NS(task="Mande mensagem", pergunta='clicar em "Enviar"', liberado=None, killswitch=rapido.safety.KillSwitch())
        with mock.patch.object(rapido.winsound, "Beep"), mock.patch.object(rapido, "ESPERA_AUTORIZACAO_S", 0.1):
            asyncio.run(rapido.confirma("cmd", NS(reason="risk 1.00", action="confirm", force=False)))
        self.assertEqual(self.disse[0], 'Posso clicar em "Enviar"? Toque no Ctrl para autorizar.')

    def test_repete_a_ultima_fala_mesmo_com_as_falas_desligadas(self):
        rapido.diario.falas.clear()
        rapido.para_a_ia("Repete o que você disse")
        self.assertEqual((self.disse, self.avisos()[-1][1]), ([], "Ainda não falei nada nesta sessão"))
        rapido.diario.disse("Difícil. Faltou a cetonemia.")
        for n, texto in enumerate(("Repete o que você disse", "Lê a sua última resposta", "O que você falou?", "Fala de novo o que você disse", "Repita a última fala"), 1):
            rapido.para_a_ia(texto)
            self.assertEqual(self.disse, ["Difícil. Faltou a cetonemia."] * n, texto)
        self.assertEqual(atalhos.entende("Repete", "pergunta", True), ("ler", ""), "sozinho, continua sendo o cartão")
        self.assertEqual(atalhos.entende("Lê a resposta", "resposta", True), ("ler", "resposta"))
        rapido.diario.falas.clear()

    def test_liga_e_desliga_por_voz(self):
        for texto, sim in (("Fala em voz alta", True), ("Para de falar", False), ("Quero ouvir as suas falas", True), ("Desliga a sua voz", False), ("Liga a sua voz", True), ("Fica quieto", False)):
            rapido.para_a_ia(texto)
            self.assertEqual(rapido.em_voz_alta.is_set(), sim, texto)
        self.assertEqual(atalhos.entende("Liga a leitura"), ("leitura", True), "ler os cartões é outra coisa")


class AoLadoDoAnki(unittest.TestCase):
    """O Anki encolhe para caber ao lado do painel e volta como estava."""

    def setUp(self):
        self.onde, self.maxima, self.minima, self.minimizada = (-8, -8, 1928, 1040), True, 400, False
        u = NS(IsZoomed=lambda h: self.maxima, IsIconic=lambda h: self.minimizada, GetForegroundWindow=lambda: 7, GetWindowPlacement=lambda h, p: 1,
               ShowWindowAsync=self.mostra, SetWindowPlacement=lambda h, p: self.muda((-8, -8, 1928, 1040), True))  # fmt: skip
        for nome, valor in (("_u32", u), ("_dwm", NS(DwmGetWindowAttribute=self.visivel)), ("_onde", lambda h: self.onde), ("area_util", lambda h=0: (0, 0, 1920, 1032)),
                            ("_move", lambda h, e, t, d, b: self.muda((e, t, max(d, e + self.minima), b), False))):  # fmt: skip
            p = mock.patch.object(janelas, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.e = janelas.Encosto()

    def muda(self, onde, maxima):
        self.onde, self.maxima, self.minimizada = onde, maxima, False

    def mostra(self, h, como):
        self.muda((100, 100, 900, 700), False)

    def visivel(self, h, qual, r, n):
        r._obj.left, r._obj.top, r._obj.right, r._obj.bottom = self.onde[0] + 7, self.onde[1], self.onde[2] - 7, self.onde[3] - 7

    def test_encosta_sem_frestas_e_volta_a_ficar_maximizado(self):
        self.e.encosta(7, 1160)
        self.assertEqual((self.onde, self.maxima), ((-7, 0, 1167, 1039), False), "7 pontos de borda invisível de cada lado")
        self.e.encosta(7, 1100)  # o painel mudou de largura
        self.assertEqual(self.onde[2], 1107)
        self.e.devolve()
        self.assertEqual((self.onde, self.maxima), ((-8, -8, 1928, 1040), True))

    def test_janela_que_nao_estava_maximizada_volta_para_onde_estava(self):
        self.muda((200, 50, 1200, 800), False)
        self.e.encosta(7, 1160)
        self.e.devolve()
        self.assertEqual((self.onde, self.maxima), ((200, 50, 1200, 800), False))

    def test_se_a_pessoa_mexeu_na_janela_fica_como_ela_deixou(self):
        self.e.encosta(7, 1160)
        self.muda((300, 300, 900, 900), False)
        self.e.devolve()
        self.assertEqual(self.onde, (300, 300, 900, 900))
        self.e.devolve()  # nada a devolver

    def test_janela_que_nao_encolhe_tanto_tambem_volta(self):
        self.minima = 1500
        self.e.encosta(7, 1160)
        self.assertEqual(self.onde[2], 1493)
        self.e.devolve()
        self.assertTrue(self.maxima)


class TextoDoCartao(unittest.TestCase):
    def test_oclusao_o_verso_que_repete_a_frente_le_so_a_resposta(self):
        """O modelo de oclusão não marca onde a resposta começa: a frente era lida outra vez, com o nome do botão dela."""
        frente = '<div class="badge">Oclusão</div><div class="prompt-text">Qual a estrutura?<br>Dica: arco.</div><img src="a.png">'
        verso = (frente.replace("a.png", "b.png") + '<div style="display: none;"><img src="c.png">Todas</div><button onclick="x">Mostrar todas</button>'
                 '<div class="answer-box">Artéria subclávia</div><div class="extra-box">Extra</div>')  # fmt: skip
        self.assertEqual(anki.texto(verso, True, frente), "Artéria subclávia")
        self.assertEqual(anki.texto(frente + "<div>Dica: arco.</div>", True, frente), "Dica: arco.", "só o começo repetido sai")
        self.assertEqual(anki.texto(frente, True, frente), "(imagem)", "a resposta é a própria imagem")
        self.assertEqual(anki.texto("Tabela<br>A | [...]", True, "Tabela<br>A | [?]"), "A | [...]")
        for ler in (lambda: anki.cartao(True)[1], lambda: anki.dois_lados()[2]):
            with mock.patch.object(anki, "chama", lambda *a, **k: {"cardInfo": {"cardId": 1, "question": frente, "answer": verso}, "answered_count": 0}):
                self.assertEqual(ler(), "Artéria subclávia")

    def test_so_o_que_interessa_ouvir(self):
        frente = ('<style>.a{color:red}</style><div class="badge x">Residência</div><div>Homem, 62 anos.</div>'
                  '<div class="prompt-text">Qual a <b>conduta</b>?</div><img src="a.png">[sound:a.mp3]')  # fmt: skip
        verso = frente + ('<hr id="answer"><div>Eletrocardiograma<br>em 10 min</div><div class="extra-box"><div class="section-label">Extra</div>'
                          'não ler</div><div class="source-line">Fonte: livro</div>')  # fmt: skip
        self.assertEqual(anki.texto(frente), "Homem, 62 anos.\nQual a conduta?\n(imagem)")
        self.assertEqual(anki.texto(verso, True), "Eletrocardiograma\nem 10 min")

    def test_lacunas(self):
        self.assertEqual(anki.texto('A dose é <span class="cloze">[...]</span> EV.'), "A dose é [...] EV.")
        verso = 'A dose é <span class="cloze">1 <b>mg</b></span> a cada <span class="cloze">3 a 5 min</span>.'
        self.assertEqual(anki.texto(verso, True), "1 mg\n3 a 5 min")

    def test_simbolos_viram_palavras(self):
        for escrito, falado in (
            ("PA ≥ 140 mmHg", "PA maior ou igual a 140 milímetros de mercúrio"), ("PA > 90", "PA maior que 90"), ("2-4 h", "2 a 4 horas"),
            ("1 mg/kg", "1 miligramas por quilo"), ("A dose é [...] EV", "A dose é lacuna EV"), ("7 dias → alta", "7 dias, alta"),
        ):  # fmt: skip
            self.assertEqual(leitor.pronuncia(escrito), falado)

    def test_texto_longo_vai_em_partes_sem_perder_nada(self):
        texto = "Primeira frase. " + "palavra " * 80 + "fim? Última."
        p = leitor.partes(texto)
        self.assertTrue(len(p) > 1 and all(len(x) <= 221 for x in p), p)
        self.assertEqual(" ".join(p).split(), texto.split())
        self.assertEqual(leitor.partes(" \n ... "), [])

    def test_frases_curtas_vao_juntas(self):
        """Cada parte é um pedido à Microsoft: separadas, "Difícil. Faltou a cetonemia." levava 4,3 s, e não 2,9."""
        self.assertEqual(leitor.partes("Difícil. Faltou a cetonemia."), ["Difícil. Faltou a cetonemia."])
        self.assertEqual(leitor.partes("Hiperglicemia\nAcidose metabólica\nCetonemia"), ["Hiperglicemia. Acidose metabólica. Cetonemia"], "a linha vira uma pausa")

    def test_a_primeira_fala_que_falha_tenta_de_novo_sozinha(self):
        """Com o Edge recém-aberto, a primeira às vezes volta com "synthesis-failed", e a seguinte sai."""
        avisou = []
        v = leitor.Voz(avisou.append)
        with mock.patch.object(v, "abre", return_value=True), mock.patch.object(leitor.threading, "Timer"), mock.patch("builtins.print"):
            v.diz("Bom.")
            v.recebe({"id": v.id, "erro": "synthesis-failed"})
            self.assertEqual((v.ordens.qsize(), v.falando, avisou), (2, True, []))
            v.recebe({"id": v.id, "erro": "synthesis-failed"})
            self.assertEqual((v.falando, len(avisou)), (False, 1), "sem internet: avisa em vez de insistir")

    def test_voz_sabe_quando_o_microfone_pode_ter_ouvido_ela(self):
        v = leitor.Voz()
        with mock.patch.object(v, "abre", return_value=True), mock.patch.object(leitor.threading, "Timer"), mock.patch("builtins.print"):
            self.assertFalse(v.cobre(leitor.time.monotonic()))
            v.diz("Oi")
            self.assertTrue(v.cobre(leitor.time.monotonic()))
            self.assertFalse(v.soando(), "pediu, mas ainda não sai som")
            v.recebe({"id": v.id, "comecou": 1})
            self.assertTrue(v.soando())
            v.recebe({"id": v.id, "acabou": 1})
            self.assertTrue(v.cobre(leitor.time.monotonic()), "acabou agora mesmo")
            self.assertFalse(v.cobre(leitor.time.monotonic() + 1))
            self.assertFalse(v.parada_ha(0), "nem abriu")
            v.edge = object()
            self.assertEqual((v.parada_ha(-1), v.parada_ha(300)), (True, False))
            v.ja_falam = lambda: True
            v.diz("Qual a dose?")
            v.recebe({"id": v.id, "comecou": 1})
            self.assertFalse(v.falando, "a pessoa já respondia: não falo por cima")

    def test_uma_fala_espera_a_outra_acabar(self):
        v, pedidas = leitor.Voz(), lambda: [(o["partes"], o["depois"]) for o in (v.ordens.get() for _ in range(v.ordens.qsize())) if o]
        with mock.patch.object(v, "abre", return_value=True), mock.patch.object(leitor.threading, "Timer"), mock.patch("builtins.print"):
            v.diz("Difícil. Faltou a dose.")
            v.diz("1 grama", depois=True)
            self.assertEqual(pedidas(), [(["Difícil. Faltou a dose."], False), (["1 grama"], True)])
            self.assertEqual(v.texto, "Difícil. Faltou a dose. 1 grama", "é isto que o microfone pode ouvir")
            v.recebe({"id": v.id, "comecou": 1})
            v.diz("Próxima pergunta", depois=True)
            self.assertEqual((v.pedida, v.falando), (0.0, True), "já sai som: a que espera a vez não está atrasada")
            v.recebe({"id": v.id, "acabou": 1})
            v.diz("Outra", depois=True)
            self.assertEqual(pedidas()[-1], (["Outra"], False), "não havia o que esperar")


class Consumo(unittest.TestCase):
    def test_le_o_que_cada_programa_responde(self):
        gpt = {"rateLimits": {"planType": "x", "primary": {"usedPercent": 3.2, "windowDurationMins": 300}, "secondary": {"usedPercent": 1, "windowDurationMins": 10080}}}
        self.assertEqual(str(uso.le_chatgpt(gpt)), "3% em 5 h  ·  1% na semana")
        claude = "Current session: 23% used · resets 5pm\nCurrent week (all models): 7% used · resets Fri\nCurrent week (Opus): 90% used"
        self.assertEqual(uso.le_claude(claude), uso.Uso(23, 7))
        agy = {"command": {"data": {"groups": [{"buckets": [{"id": "gemini-5h", "remaining_fraction": 1.0}, {"id": "gemini-weekly", "remaining_fraction": 0.991}]}]}}}
        self.assertEqual(uso.le_antigravity(agy), uso.Uso(0, 1))
        self.assertEqual([uso.le_chatgpt({}), uso.le_claude(""), uso.le_antigravity({})], [uso.Uso()] * 3)


class Autorizacao(unittest.TestCase):
    MENSAGEM = alvo("Digite uma mensagem", "campo", "whatsapp.exe")
    BUSCA = alvo("Caixa de pesquisa", "campo", "searchhost.exe")
    ARQUIVO = alvo("prova.docx", "item de lista", "explorer.exe")

    def test_abrir_programa_e_navegar_nao_pergunta(self):
        for linha, onde in (
            ("press return", self.BUSCA), ('type "calculadora"', self.BUSCA), ("press win", None), ("press return", None),
            ("click 5 5", alvo("Cancelar")), ("double 5 5", self.ARQUIVO), ("click 5 5", alvo("Como remover manchas", "link")),
            ("press return", alvo("Barra de endereço e de pesquisa", "campo")), ('type "bom dia, Ana"', self.MENSAGEM),
            ("press return", alvo("Editor de texto", "documento", "notepad.exe", grande=True)),
            ("press del", alvo("Editor de texto", "documento", "notepad.exe", grande=True)),
        ):  # fmt: skip
            self.assertEqual(motivo(linha, onde), "", (linha, onde))

    def test_enviar_apagar_pagar_e_senha_perguntam_em_qualquer_pedido(self):
        for linha, onde in (
            ("click 5 5", alvo("Enviar")), ("click 5 5", alvo("Enviar", "texto")), ("click 5 5", alvo("Excluir conversa")),
            ("click 5 5", alvo("Excluir", "item de menu", "explorer.exe")), ("click 5 5", alvo("Pagar agora")),
            ("press return", self.MENSAGEM), ("press return", alvo("Enviar")), ('type "oi\\n"', self.MENSAGEM),
            ("press return", alvo("Nome", "campo")), ("press space", alvo("Excluir")), ("press ctrl+return", alvo("Texto", "campo")),
            ("press del", self.ARQUIVO), ("press shift+del", self.ARQUIVO), ("press del", None), ("drag 1 1 5 5", alvo("Lixeira", "item de lista")),
            ("press return", alvo("PowerShell", "documento", "windowsterminal.exe")), ('type "x"', alvo("Senha", "campo", senha=True)),
        ):  # fmt: skip
            self.assertTrue(motivo(linha, onde), (linha, onde))

    def test_sem_saber_onde_so_pergunta_em_pedido_sensivel_ou_depois_de_escrever(self):
        pagina = alvo("WhatsApp Web", "documento", grande=True)
        for onde in (None, pagina, alvo("", "painel")):
            self.assertEqual(motivo("click 5 5", onde), "", onde)
            self.assertTrue(motivo("click 5 5", onde, "Mande mensagem para a Ana"), onde)
            self.assertTrue(motivo("click 5 5", onde, digitou=True), onde)
        self.assertTrue(motivo('type "#"', pagina, "Apague esse e-mail"))

    def test_janela_executar_so_aceita_nome_simples(self):
        executar = alvo("Abrir:", "campo", "explorer.exe")
        self.assertEqual(motivo("press return", executar, digitado="calc"), "")
        self.assertTrue(motivo("press return", executar, digitado="cmd /c del /q C:\\x"))


class Popup(unittest.TestCase):
    def setUp(self):
        for e in (rapido.pausado, rapido.autorizado, rapido.trocou, microfone.calado):
            e.clear()
            self.addCleanup(e.clear)
        self.addCleanup(setattr, rapido, "cerebro", None)
        self.addCleanup(setattr, rapido, "pendente", "")
        self.avisos()

    def avisos(self):
        lista = []
        while not rapido.avisos.empty():
            lista.append(rapido.avisos.get())
        return lista

    def cerebro(self, task=None, **k):
        async def nada():
            pass

        base = dict(task=task, novas_falas=lambda: [], confirmed=[], killswitch=rapido.safety.KillSwitch(), liberado=None, pergunta="",
                    agente=None, aquece=lambda: None, esfria=nada)  # fmt: skip
        return NS(**{**base, **k})

    def pergunta(self, durante=None, junto=lambda *a: None, **k):
        rapido.cerebro = self.cerebro("Mande mensagem", pergunta='clicar em "Enviar"', **k)

        async def roda():
            t = asyncio.create_task(rapido.confirma("cmd", NS(reason="risk 1.00", action="confirm", force=False)))
            await asyncio.sleep(0.1)
            if durante:
                durante()
            return await t

        with mock.patch.object(rapido.winsound, "Beep", junto), mock.patch.object(rapido, "ESPERA_AUTORIZACAO_S", 0.3):
            return asyncio.run(roda())

    def test_resposta_sem_nota_ensina_a_pedir_a_correcao(self):
        p = rapido.Popup.__new__(rapido.Popup)
        p.estado, p.atravessa = "ouvindo", lambda sim: None
        self.addCleanup(rapido.muda_modo, "cuidadoso")
        for modo, falta in (("total", rapido.COMO_CORRIGIR), ("cuidadoso", "ligue o modo rápido")):
            rapido.muda_modo(modo)
            p.recebe("sem nota", "Ceftriaxona")
            self.assertIn("Ceftriaxona", p.recado)
            self.assertIn(falta, p.recado_fim)

    def test_mostra_o_fim_do_que_ouviu_enquanto_espera_o_resto(self):
        p = rapido.Popup.__new__(rapido.Popup)
        p.estado, p.diario = "ouvindo", rapido.Diario()
        p.recebe("ouvi", "Ceftriaxona com azitromicina por sete dias e depois reavaliar com radiografia")
        c = p.cena()
        self.assertEqual((c.titulo, c.texto, c.do_fim), (rapido.CONTINUE, "", True))
        cortado = pintura.encurta(c.apoio, len, 40, c.do_fim)
        self.assertTrue(cortado.startswith("...") and cortado.endswith("com radiografia”"), cortado)
        self.assertGreater(p.recado_ate, rapido.time.monotonic())
        p.recebe("fazendo", "Ceftriaxona")
        self.assertEqual(p.recado_ate, 0.0, "a fala fechou: já não dá para continuar")
        p.recebe("fala", "Bom. Certo.")
        p.recebe("ouvindo", "")
        self.assertGreater(p.recado_ate, rapido.time.monotonic(), "a frase da IA continua na tela")

    def test_tecla_autoriza_e_silencio_recusa(self):
        self.assertTrue(self.pergunta(rapido.tecla_tocada))
        self.assertIn(("pergunta", 'clicar em "Enviar"'), self.avisos())
        self.assertFalse(rapido.pausado.is_set())
        rapido.autorizado.set()  # toque antigo não vale
        self.assertFalse(self.pergunta())

    def test_acao_conferida_nao_pergunta(self):
        self.assertTrue(self.pergunta(liberado="cmd"))
        self.assertFalse(self.pergunta(liberado="outro comando"))

    def test_toque_junto_com_a_pergunta_nao_autoriza(self):
        """Ninguém leu a pergunta ainda: era o Ctrl de quem queria pausar."""
        self.assertFalse(self.pergunta(junto=lambda *a: rapido.tecla_tocada()))
        self.assertTrue(rapido.pausado.is_set() and rapido.cerebro.killswitch.stopped)

    def test_pausar_na_pergunta_recusa_na_hora_e_sem_reclamar(self):
        inicio = rapido.time.monotonic()
        self.assertFalse(self.pergunta(rapido.alterna_pausa))
        self.assertLess(rapido.time.monotonic() - inicio, 0.25)
        self.assertNotIn("fala", [tipo for tipo, _ in self.avisos()], "a pessoa pausou: não é falta de autorização")

    def test_pausa_esquece_o_pedido_que_ia_ser_repetido(self):
        """Podia ser conversa com outra pessoa: não pode voltar sozinho depois."""
        rapido.pendente, ligou = "Abra o Chrome", []
        rapido.alterna_pausa()
        self.assertEqual(rapido.pendente, "")
        rapido.pendente = "Abra o Chrome"  # a assinatura falhou no instante da pausa
        self.assertIsNone(self.ouve(lambda: None, ligou)[1])
        self.assertEqual((rapido.pendente, ligou), ("", []), "nem liga o microfone")

    def test_pausa_no_meio_da_tarefa_nao_repete_nem_troca_de_assinatura(self):
        def pausa_e_volta():
            rapido.pausa(True)
            threading.Timer(0.2, rapido.pausa, (False,)).start()

        self.assertEqual(self.ciclos(("connection closed", [], pausa_e_volta), ("", [])), [("chatgpt:a", "")] * 3)
        self.assertEqual([texto for tipo, texto in self.avisos() if tipo == "fala"], [])

    def test_voltar_da_pausa_liga_o_microfone_antes_do_resto(self):
        """A pessoa já fala assim que volta, e a assinatura leva 1 s ou mais para abrir."""
        ordem = []
        rapido.pausa(True)
        threading.Timer(0.2, rapido.pausa, (False,)).start()
        with mock.patch.object(microfone.mic, "confere", lambda: ordem.append("microfone")), \
             mock.patch.object(rapido, "argumentos", lambda *a: ordem.append("assinatura") or ["--provider", a[0]]):  # fmt: skip
            self.ciclos(("", []))
        self.assertEqual(ordem[:2], ["microfone", "assinatura"])

    def test_pausado_so_mostra_que_esta_pausado(self):
        p = rapido.Popup.__new__(rapido.Popup)
        p.diario, p.estado, p.recado, p.recado_ate = rapido.Diario(), "fazendo", "Abri", rapido.time.monotonic() + 9
        rapido.pausado.set()
        p.recebe("pausado", "")
        self.assertLess(p.recado_ate, rapido.time.monotonic(), "sai o que estava escrito antes")
        for tipo, texto in (("pergunta", "clicar em Enviar"), ("fazendo", "x"), ("ouvindo", ""), ("resultado", "stopped"), ("ouvi", "x"), ("ignorado", "x"), ("sem nota", "x")):
            p.recebe(tipo, texto)
            self.assertEqual((p.estado, p.recado_ate < rapido.time.monotonic()), ("pausado", True), tipo)
        p.recebe("fala", "Agora uso Claude Haiku")  # escolhido no painel, com a escuta parada
        self.assertGreater(p.recado_ate, rapido.time.monotonic())

    def test_durante_a_tarefa_o_popup_aceita_o_clique_da_pessoa_e_nao_o_da_ia(self):
        """O botão de pausa ficava lá, mas durante a tarefa o clique passava através dele."""
        p, estilos = rapido.Popup.__new__(rapido.Popup), {1: 0, 2: 0}  # duas janelas: o círculo e o balão
        for nome, valor in (("alcas", [1, 2]), ("_u32", NS(GetWindowLongW=lambda h, n: estilos[h], SetWindowLongW=lambda h, n, v: estilos.__setitem__(h, v)))):
            troca = mock.patch.object(visual, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        p.diario, p.raiz, p.mostra = rapido.Diario(), NS(after=lambda *a: None), lambda: None

        def passa():
            um, outro = (bool(e & 0x20) for e in estilos.values())
            self.assertEqual(um, outro, "vale para todas as janelas do pop-up")
            return um

        visual.atravessa_todas(False)
        for estado in ("ouvindo", "fazendo", "pergunta", "pausado"):
            rapido.avisos.put((estado, "x"))
            p.atualiza()
            self.assertEqual((p.estado, passa()), (estado, False))
        p.sai_da_frente()
        p.atualiza()
        self.assertTrue(passa(), "a IA vai clicar")
        with mock.patch.object(rapido.time, "monotonic", lambda agora=rapido.time.monotonic() + rapido.PASSA_S: agora + 0.01):
            p.atualiza()
        self.assertFalse(passa(), "já clicou")

    def toques(self, *eventos, flags=0, marca=0):
        """Quantos toques o vigia conta, com um Windows falso no lugar do
        teclado e do mouse. Evento: (instante, tecla, desce) ou (instante, mensagem do mouse)."""
        ganchos, n, agora = {}, [], [0.0]

        def instala(tipo, proc, *_):
            ganchos[tipo] = proc
            return tipo

        def mensagens(*_):
            for agora[0], qual, *desce in eventos:
                if desce:
                    info = rapido.win.KBDLLHOOKSTRUCT(qual, 0, flags, 0, 0)
                    ganchos[rapido.win.WH_KEYBOARD_LL](0, 0x100 if desce[0] else 0x101, ctypes.addressof(info))
                elif rapido.win.WH_MOUSE_LL in ganchos:
                    info = rapido.win.MSLLHOOKSTRUCT(dwExtraInfo=marca)
                    ganchos[rapido.win.WH_MOUSE_LL](0, qual, ctypes.addressof(info))
            return 0

        user32 = NS(SetWindowsHookExW=instala, UnhookWindowsHookEx=ganchos.pop, CallNextHookEx=lambda *a: 0, GetMessageW=mensagens)
        with mock.patch.object(rapido.win, "_api", lambda: (user32, NS(GetModuleHandleW=lambda _: 0))), \
             mock.patch.object(rapido, "tecla_tocada", lambda: n.append(1)), mock.patch.object(rapido.time, "monotonic", lambda: agora[0]):  # fmt: skip
            rapido.vigia_tecla(rapido.TECLAS[rapido.nome_tecla()])
        self.assertEqual(list(ganchos), [rapido.win.WH_KEYBOARD_LL], "fora do toque, o mouse não é vigiado: atrasaria o ponteiro")
        return len(n)

    def test_o_ctrl_do_notebook_serve(self):
        """O pop-up pedia o Ctrl direito, e o teclado da pessoa só tem o esquerdo."""
        self.assertEqual(rapido.nome_tecla(), "Ctrl")
        self.assertEqual(self.toques((0, CTRL, True), (0.1, CTRL, False)), 1)
        self.assertEqual(self.toques((0, CTRL_DIREITO, True), (0.1, CTRL_DIREITO, False)), 1, "um teclado com os dois também serve")

    def test_so_toque_curto_e_sozinho_conta(self):
        desce, sobe = (0, CTRL, True), (0.3, CTRL, False)
        self.assertEqual(self.toques(desce, (0.2, CTRL, True), sobe), 1, "a tecla presa se repete")
        self.assertEqual(self.toques(desce, (0.1, LETRA_C, True), (0.2, LETRA_C, False), sobe), 0, "Ctrl+C")
        self.assertEqual(self.toques(desce, (0, ALT_GR, True), sobe, (0.3, ALT_GR, False)), 0, "o Alt Gr manda um Ctrl junto")
        self.assertEqual(self.toques(desce, (0.9, CTRL, False)), 0, "segurou e desistiu do atalho")

    def test_ctrl_com_o_mouse_nao_e_toque(self):
        """Ctrl+clique abre aba nova e marca vários; Ctrl+rodinha é zoom."""
        desce, repete, sobe = (0, CTRL, True), (0.2, CTRL, True), (0.3, CTRL, False)
        for mouse in (CLICA, RODA, SOLTA):
            self.assertEqual(self.toques(desce, (0.1, mouse), repete, sobe), 0, hex(mouse))
        self.assertEqual(self.toques(desce, (0.1, MOVE), sobe), 1, "encostar no touchpad não atrapalha")
        self.assertEqual(self.toques(desce, (0.1, CLICA), sobe, marca=rapido.win.OUR_TAG), 1, "clique da própria IA: a pessoa quer pausar")

    def test_depois_de_um_toque_que_o_windows_escondeu(self):
        """Em Ctrl+Alt+Del e nas telas de administrador, o Windows não avisa que a tecla subiu."""
        self.assertEqual(self.toques((0, CTRL, True), (0.1, DELETE, True), (9, CTRL, True), (9.1, CTRL, False)), 1)

    def test_agente_nao_autoriza_a_si_mesmo(self):
        self.assertEqual(self.toques((0, CTRL, True), (0.1, CTRL, False), flags=0x10), 0)

    def ouve(self, durante, ligou=None):
        async def nunca(*a):
            ligou is None or ligou.append(1)
            await asyncio.sleep(60)

        b = self.cerebro()

        async def roda():
            t = asyncio.create_task(rapido.voz_continua(None, Config(), None, b, None))
            await asyncio.sleep(0.1)
            durante()
            return await asyncio.wait_for(t, 1)

        with mock.patch.object(rapido, "_voz_original", nunca):
            return b, asyncio.run(roda())

    def test_pausa_e_troca_param_de_ouvir(self):
        b, texto = self.ouve(rapido.tecla_tocada)
        self.assertTrue(texto is None and rapido.pausado.is_set() and b.killswitch.stopped)
        rapido.pausado.clear()
        self.assertIsNone(self.ouve(rapido.trocou.set)[1])

    def test_pedido_pendente_nao_precisa_ser_repetido(self):
        rapido.pendente, ligou = "Abra o Chrome", []
        self.assertEqual(self.ouve(lambda: None, ligou)[1], "Abra o Chrome")
        self.assertEqual((rapido.pendente, ligou), ("", [1]), "o microfone fica ligado, para poder mandar parar")

    def ciclos(self, *rodadas, ordem=("chatgpt:a", "claude-code:b")):
        """Cada rodada: (erro, ações já feitas). Devolve (motor, pendente) de cada uma."""
        vistos, registro = [], rapido.Registro(io.StringIO())

        def main(argv):
            vistos.append((argv[argv.index("--provider") + 1], rapido.pendente))
            if len(vistos) > len(rodadas):
                raise KeyboardInterrupt
            erro, feitas, *no_meio = rodadas[len(vistos) - 1]
            rapido.cerebro = self.cerebro("Abra o Chrome", confirmed=feitas)
            for acontece in no_meio:
                acontece()
            registro.write(f"[ 1.0] result: error after 1 turn(s) [{erro}]\n" if erro else "[ 1.0] result: done after 1 turn(s)\n")
            return 1 if erro else 0

        with mock.patch.multiple(rapido.motores, prepara=lambda m: None, le_ordem=lambda: (list(ordem), []), comando_chatgpt=lambda: []), \
             mock.patch.object(rapido.cli, "main", main), mock.patch.object(rapido.ouvido, "carrega"), mock.patch.object(microfone, "prepara"), \
             mock.patch.object(rapido.trocou, "wait"), self.assertRaises(KeyboardInterrupt):  # fmt: skip
            rapido.ciclo(True, registro)
        return vistos

    def test_na_pausa_o_microfone_e_desligado(self):
        rapido.pausado.set()
        volta = threading.Timer(0.3, rapido.pausado.clear)
        volta.start()
        with mock.patch.object(microfone, "fecha") as fecha:
            self.ciclos(("", []))
        fecha.assert_called_once_with()

    def test_falhou_antes_de_agir_repete_com_a_proxima(self):
        self.assertEqual(self.ciclos(("usage limit", [])), [("chatgpt:a", ""), ("claude-code:b", "Abra o Chrome")])
        self.assertIn(("fala", "ChatGPT chegou no limite do plano. Agora uso: Claude."), self.avisos())

    def test_falhou_no_meio_nao_repete_sozinho(self):
        self.assertEqual(self.ciclos(("caiu", ["press win (ok)"])), [("chatgpt:a", ""), ("claude-code:b", "")])

    def test_sem_falha_fica_na_mesma_e_todas_falhando_nao_insiste(self):
        self.assertEqual([m for m, _ in self.ciclos(("", []), ("", []))], ["chatgpt:a"] * 3)
        self.assertEqual(self.ciclos(("x", []), ("x", []))[-1], ("chatgpt:a", ""))
        self.assertIn("erro", [a for a, _ in self.avisos()])

    def test_trocar_de_assinatura_no_meio_de_uma_tarefa_que_falha(self):
        """A pessoa clicou em Claude porque o ChatGPT travou. A falha chegava depois e devolvia para o ChatGPT."""
        with mock.patch.object(rapido.motores, "salva_ordem"):
            vistos = self.ciclos(("usage limit", [], lambda: rapido.usa_empresa("claude-code")), ("", []))
        self.assertEqual(vistos[:2], [("chatgpt:a", ""), ("claude-code:b", "Abra o Chrome")])

    # ----------------------------------------------------- a engrenagem
    def escolhas(self, *ordem, fora=()):
        """Um rodízio pronto. O que for guardado em motor.txt fica em `self.guardado`."""
        rapido.rodizio, self.guardado = rapido.Rodizio(list(ordem), list(fora)), None
        self.addCleanup(setattr, rapido, "rodizio", None)
        for p in (mock.patch.dict(modelos.lista, LISTA), mock.patch.object(motores, "salva_ordem", lambda *a: setattr(self, "guardado", a))):
            p.start()
            self.addCleanup(p.stop)

    def disse(self):
        """O último recado no pop-up."""
        return [texto for tipo, texto in self.avisos() if tipo == "fala"][-1]

    def test_escolher_a_assinatura_vale_na_hora_e_fica_guardado(self):
        self.escolhas("chatgpt:gpt-6-luna", "claude-code:haiku", "antigravity:gemini-4-neon-low")
        rapido.usa_empresa("antigravity")
        self.assertEqual(self.guardado, (["antigravity:gemini-4-neon-low", "chatgpt:gpt-6-luna", "claude-code:haiku"], []), "a que saiu é a 1ª reserva")
        self.assertTrue(rapido.trocou.is_set())
        self.assertEqual(self.disse(), "Agora uso Antigravity Neon")
        rapido.trocou.clear()
        rapido.usa_empresa("antigravity")
        self.assertEqual((self.disse(), rapido.trocou.is_set()), ("Já estou usando Antigravity Neon", False), "não reabre à toa")

    def test_escolher_o_modelo_de_uma_reserva_nao_interrompe(self):
        self.escolhas("chatgpt:gpt-6-luna", "claude-code:haiku")
        rapido.escolhe("claude-code", id="claude-opus-4-8")
        self.assertEqual(self.guardado, (["chatgpt:gpt-6-luna", "claude-code:claude-opus-4-8"], []))
        self.assertEqual((self.disse(), rapido.trocou.is_set()), ("Guardei: Claude Opus 4.8. Para usar agora, clique em Claude", False))
        rapido.escolhe("chatgpt", id="gpt-6.2-sol")
        self.assertEqual((self.disse(), rapido.trocou.is_set()), ("Agora uso ChatGPT Sol 6.2", True))
        rapido.escolhe("antigravity", id="gemini-4-neon")  # não está instalado
        self.assertEqual(self.guardado[0], ["chatgpt:gpt-6.2-sol", "claude-code:claude-opus-4-8"])

    def test_quanto_pensa_e_de_cada_assinatura_e_continua_ao_trocar_de_modelo(self):
        self.escolhas("chatgpt:gpt-6-luna", "claude-code:haiku", fora=["antigravity:gemini-4-neon-low"])
        rapido.escolhe("chatgpt", nivel="max")
        self.assertEqual(self.disse(), "Agora uso ChatGPT Luna 6 (máx.)")
        rapido.escolhe("chatgpt", id="gpt-6.2-sol")
        rapido.escolhe("antigravity", nivel="high")  # desligada: guarda, e continua desligada
        self.assertEqual(self.guardado, (["chatgpt:gpt-6.2-sol@max", "claude-code:haiku"], ["antigravity:gemini-4-neon-high"]))
        rapido.escolhe("chatgpt", nivel="low")
        self.assertEqual(rapido.rodizio.atual, "chatgpt:gpt-6.2-sol")

    def test_lista_nova_refaz_o_painel_e_o_nome_na_barra(self):
        """Antes de a lista chegar, a barra dizia só "Claude Haiku"."""
        self.escolhas("claude-code:haiku")
        p, montou = rapido.Popup.__new__(rapido.Popup), []
        p.nome = "Claude Haiku"
        p.recebe("modelos", "")  # com a engrenagem ainda fechada
        self.assertEqual(p.nome, "Claude Haiku 5.5")
        p.ajustes = NS(monta=lambda: montou.append(1))
        p.recebe("modelos", "")
        self.assertEqual(montou, [1])

    def test_modelo_por_voz_e_da_assinatura_em_uso(self):
        self.escolhas("antigravity:gemini-4-hydrogen-high", "claude-code:haiku")
        rapido.faz("modelo", 2)
        self.assertEqual(rapido.rodizio.fila, ["antigravity:gemini-4-carbon-high", "claude-code:haiku"])
        rapido.usa_empresa("claude-code")
        rapido.faz("modelo", 1)
        self.assertEqual(rapido.rodizio.atual, "claude-code:sonnet")

    def test_reserva_muda_de_lugar_desliga_e_volta(self):
        a, b, c = "chatgpt:gpt-6-luna", "claude-code:haiku", "antigravity:gemini-4-neon-low"
        self.escolhas(a, b, c)
        for fila, fora, lugar in (([a, c, b], [], "2ª reserva"), ([a, c], [b], "desligada"), ([a, b, c], [], "1ª reserva")):
            rapido.muda_reserva("claude-code")
            self.assertEqual((rapido.rodizio.fila, self.guardado, rapido.reserva("claude-code")), (fila, (fila, fora), lugar))
            self.assertIn(lugar, self.disse())
        rapido.muda_reserva("chatgpt")
        self.assertEqual((rapido.rodizio.fila, rapido.reserva("chatgpt")), ([a, b, c], "em uso agora"), "alguma tem de ficar")
        self.assertFalse(rapido.trocou.is_set(), "nada disso mexe no que está em uso")

    def test_desligada_nao_assume_mas_pode_ser_chamada(self):
        self.escolhas("chatgpt:gpt-6-luna", fora=["claude-code:haiku"])
        self.assertTrue(rapido.rodizio.falhou(), "não há reserva")
        self.assertEqual(rapido.rodizio.atual, "chatgpt:gpt-6-luna")
        rapido.usa_empresa("claude-code")
        self.assertEqual(self.guardado, (["claude-code:haiku", "chatgpt:gpt-6-luna"], []))
        rapido.usa_empresa("antigravity")
        self.assertEqual(self.disse(), "Antigravity não está instalado neste computador")

    def test_depois_de_uma_falha_as_reservas_contam_da_que_esta_em_uso(self):
        a, b, c = "chatgpt:gpt-6-luna", "claude-code:haiku", "antigravity:gemini-4-neon-low"
        self.escolhas(a, b, c)
        rapido.rodizio.falhou()
        self.assertEqual([rapido.reserva(e) for e in ("chatgpt", "claude-code", "antigravity")], ["2ª reserva", "em uso agora", "1ª reserva"])
        rapido.muda_reserva("chatgpt")
        self.assertEqual((rapido.rodizio.atual, self.guardado), (b, ([b, c], [a])))

    def test_modo_rapido_comeca_desligado_e_ajustes_voltam(self):
        self.assertFalse(rapido.ligeiro.is_set())
        self.addCleanup(rapido.lendo.clear)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rapido, "AJUSTES", Path(d) / "a.json"), \
             mock.patch.object(rapido, "voz", NS(nome="Thalita", abre=lambda: True)):  # fmt: skip
            rapido.lendo.set()
            rapido.em_voz_alta.set()
            self.addCleanup(rapido.em_voz_alta.clear)
            self.addCleanup(setattr, rapido, "tamanho", rapido.tamanho)
            rapido.tamanho = "grande"
            rapido.guarda_ajustes()
            rapido.tamanho = "regular"
            rapido.voz.nome = "Francisca"
            rapido.lendo.clear()
            rapido.em_voz_alta.clear()
            rapido.le_ajustes()
            self.assertEqual((rapido.voz.nome, rapido.lendo.is_set(), rapido.em_voz_alta.is_set(), rapido.tamanho), ("Thalita", True, True, "grande"))
            rapido.AJUSTES.write_text("estragado", "utf-8")
            rapido.le_ajustes()

    def test_explica_por_que_falhou(self):
        for erro, texto in (
            ("You've hit your session limit", "chegou no limite do plano"), ("RESOURCE_EXHAUSTED: quota", "chegou no limite do plano"),
            ("the Codex CLI is not signed in", "precisa entrar na conta de novo"), ("Not logged in · Please run /login", "precisa entrar na conta de novo"),
            ("the Codex turn took longer than 20 s", "demorou demais"), ("caiu", "falhou"),
            ("Codex error: The 'gpt-5' model is not supported when using Codex with a ChatGPT account.", "não aceita mais este modelo (escolha outro na engrenagem)"),
            ("There's an issue with the selected model (claude-opus-3). It may not exist or you may not have access to it.", "não aceita mais este modelo (escolha outro na engrenagem)"),
            ("Unknown model ID: gemini-2-low", "não aceita mais este modelo (escolha outro na engrenagem)"),
        ):  # fmt: skip
            self.assertEqual(rapido.porque(erro), texto, erro)

    def test_registro_le_resultado(self):
        r = rapido.Registro(io.StringIO())
        r.write("[ 2.0] result: done after 1 turn(s): IGNORADO\n[ 2.0] resu")
        r.write("lt: stopped after 1 turn(s)\n")
        self.assertEqual(self.avisos(), [("resultado", "ignorado"), ("resultado", "stopped")])
        self.assertEqual(r.erro, "")


TUDO = "low medium high xhigh max"
CODEX = {"data": [
    {"model": m, "displayName": n, "hidden": h, "inputModalities": v.split(), "supportedReasoningEfforts": [{"reasoningEffort": e} for e in TUDO.split() + ["ultra"]]}
    for m, n, h, v in (
        ("gpt-7-zeta", "GPT-7-Zeta", False, "text image"), ("gpt-6-sol", "GPT-6-Sol", False, "text image"), ("gpt-6.2-sol", "GPT-6.2-Sol", False, "text image"),
        ("gpt-6-luna", "GPT-6-Luna", False, "text image"), ("gpt-6-review", "GPT-6-Review", True, "text image"), ("gpt-6-cega", "GPT-6-Cega", False, "text"))
]}  # fmt: skip
CLAUDE = '{"type": "system", "subtype": "init"}\n' + json.dumps({"type": "control_response", "response": {"response": {"models": [
    {"value": v, "displayName": n, "supportedEffortLevels": e.split()} if e else {"value": v, "displayName": n}
    for v, n, e in (("default", "Default (recommended)", TUDO), ("opus", "Opus 5.6", TUDO), ("sonnet", "Sonnet 5.6", TUDO), ("haiku", "Haiku 5.5", TUDO),
                    ("claude-fable-5-2", "Fable 5.2", TUDO), ("claude-opus-4-8", "Opus 4.8", TUDO), ("claude-opus-4-6", "Opus 4.6", "low medium high max"),
                    ("claude-haiku-4-5-20251001", "Haiku 4.5", ""))
]}}}) + "\n"  # fmt: skip
AGY = "Available models:\n" + "".join(
    f"{id}-{e}\t{nome} ({e.title()}) - x\n"
    for id, nome, niveis in (("gemini-4-carbon", "Gemini Carbon", "low medium high"), ("gemini-4-hydrogen", "Gemini Hydrogen", "low medium high xhigh"),
                             ("gemini-4-neon", "Gemini Neon", "low medium high xhigh"), ("claude-opus-5-5", "Claude Opus 5.5", "low medium high"),
                             ("gemini-4-orchestrator", "Gemini Orchestrator", "low"))
    for e in niveis.split()
)  # fmt: skip
LISTA = {
    e: [m for m in achados if not modelos.FORA.search(m.nome)]
    for e, achados in (("chatgpt", modelos.le_chatgpt(CODEX)), ("claude-code", modelos.le_claude(CLAUDE)), ("antigravity", modelos.le_antigravity(AGY)))
}


class Modelos(unittest.TestCase):
    """O que cada assinatura oferece e como a escolha é guardada."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        arquivo = lambda nome: Path(self.pasta.name) / nome  # noqa: E731
        for p in (mock.patch.dict(modelos.lista, LISTA), mock.patch.object(modelos, "ARQUIVO", arquivo("modelos.json")),
                  mock.patch.object(motores, "ORDEM", arquivo("motor.txt")), mock.patch.object(motores.confianca, "acha", lambda p: p)):  # fmt: skip
            p.start()
            self.addCleanup(p.stop)

    def colunas(self, empresa):
        return [[m.nome for m in coluna] for coluna in modelos.colunas(empresa)]

    def test_do_mais_leve_ao_mais_forte_com_o_mais_novo_de_cada_familia_na_frente(self):
        self.assertEqual(self.colunas("chatgpt"), [["Luna 6", "Sol 6.2", "Zeta 7"], ["Sol 6"]], "escondido e o que não vê a tela ficam fora; família nova vai para o fim")
        self.assertEqual(self.colunas("claude-code"), [["Haiku 5.5", "Sonnet 5.6", "Opus 5.6"], ["Haiku 4.5", "Opus 4.8", "Opus 4.6"]], "sem o Fable, que cobra à parte")
        self.assertEqual(self.colunas("antigravity"), [["Hydrogen", "Neon", "Carbon", "Opus 5.5"], []])

    def test_quanto_cada_um_pode_pensar(self):
        self.assertEqual(modelos.niveis("chatgpt", "gpt-6-luna"), tuple(TUDO.split()), "sem o ultra, que chama vários agentes")
        self.assertEqual(modelos.niveis("claude-code", "claude-haiku-4-5-20251001"), ("low",))
        self.assertEqual(modelos.niveis("antigravity", "gemini-4-carbon"), ("low", "medium", "high"))

    def test_a_escolha_vai_e_volta(self):
        for espec in ("chatgpt:gpt-6-luna", "chatgpt:gpt-6.2-sol@high", "claude-code:opus@max", "antigravity:gemini-4-neon-xhigh", "antigravity:claude-opus-5-5-low"):
            self.assertEqual(modelos.junta(*modelos.separa(espec)), espec)
        self.assertEqual(modelos.separa("antigravity:gemini-4-neon-xhigh"), ("antigravity", "gemini-4-neon", "xhigh"))
        self.assertEqual(modelos.separa("claude-code:opus@tudo"), ("claude-code", "opus", "low"), "escrito errado em motor.txt")

    def test_nivel_que_o_modelo_nao_tem_vira_o_mais_proximo(self):
        for empresa, id, pedido, fica in (("antigravity", "gemini-4-carbon", "max", "-high"), ("claude-code", "claude-opus-4-6", "xhigh", "@high"),
                                          ("claude-code", "claude-haiku-4-5-20251001", "max", ""), ("chatgpt", "modelo-que-nao-conheco", "max", "@max")):  # fmt: skip
            self.assertEqual(modelos.junta(empresa, id, pedido), f"{empresa}:{id}{fica}")

    def test_nomes_curtos(self):
        for espec, nome in (("chatgpt:gpt-6.2-sol@high", "Sol 6.2 (muito)"), ("claude-code:haiku", "Haiku 5.5"), ("antigravity:gemini-4-neon-low", "Neon"),
                            ("chatgpt:gpt-9-nova", "Nova 9"), ("gemini:gemini-3-flash-preview", "Flash preview 3")):  # fmt: skip
            self.assertEqual(modelos.nome(espec), nome)

    def test_quem_pensa_mais_ou_e_mais_forte_tem_mais_tempo(self):
        for espec, demora, folga in (("chatgpt:gpt-6-luna", 1, 1), ("chatgpt:gpt-6.2-sol", 1, 3), ("chatgpt:gpt-6-luna@high", 3, 3), ("claude-code:opus@max", 4, 12),
                                     ("antigravity:gemini-4-hydrogen-low", 1, 1), ("antigravity:gemini-4-hydrogen-medium", 2, 2)):  # fmt: skip
            self.assertEqual((modelos.demora(espec), modelos.folga(espec)), (demora, folga), espec)

    def test_a_lista_fica_guardada_e_resposta_vazia_nao_apaga_a_que_havia(self):
        self.assertTrue(modelos.velha())
        self.assertTrue(modelos.guarda("chatgpt", modelos.le_chatgpt(CODEX)))
        self.assertFalse(modelos.velha())
        self.assertFalse(modelos.guarda("claude-code", []))
        antes = dict(modelos.lista)
        modelos.lista.update(modelos.de_fabrica())
        self.assertEqual(self.colunas("claude-code"), [["Haiku", "Sonnet", "Opus"], []])
        modelos.carrega()
        self.assertEqual(modelos.lista, antes)
        for ruim in ("estragado", "[]", '{"chatgpt": [["so-id"]]}'):
            modelos.ARQUIVO.write_text(ruim, "utf-8")
            modelos.carrega()
            self.assertEqual(modelos.lista, antes)
        ontem = rapido.time.time() - modelos.UM_DIA_S - 9
        rapido.os.utime(modelos.ARQUIVO, (ontem, ontem))
        self.assertTrue(modelos.velha())

    def test_uma_empresa_que_nao_responde_nao_atrapalha_as_outras(self):
        def caiu():
            raise OSError("sem internet")

        chegou = threading.Semaphore(0)
        with mock.patch.dict(uso.MODELOS, {"chatgpt": caiu, "claude-code": lambda: LISTA["claude-code"][:1]}):
            uso.consulta_modelos(["chatgpt", "claude-code"], chegou.release)
            self.assertTrue(chegou.acquire(timeout=5))
        self.assertEqual((modelos.lista["chatgpt"], modelos.lista["claude-code"]), (LISTA["chatgpt"], LISTA["claude-code"][:1]))

    def test_motor_txt(self):
        luna, haiku, hydrogen = modelos.PADRAO
        self.assertEqual(motores.le_ordem(), (modelos.PADRAO, []), "sem o arquivo")
        for texto, ordem, fora in (
            (f"{hydrogen}\n{luna}\n{haiku}\n", [hydrogen, luna, haiku], []),
            (f"{luna}\n- claude-code:opus@high\n\nrabisco\n", [luna], ["claude-code:opus@high", hydrogen]),
            ("gemini:gemini-3-flash-preview\n", ["gemini:gemini-3-flash-preview"], modelos.PADRAO),
        ):
            motores.ORDEM.write_text(texto, "utf-8")
            self.assertEqual(motores.le_ordem(), (ordem, fora), texto)
        motores.salva_ordem(["claude-code:opus@high", hydrogen], [luna])
        self.assertEqual(motores.le_ordem(), (["claude-code:opus@high", hydrogen], [luna]))
        with mock.patch.object(motores.confianca, "acha", lambda p: p != "agy.exe" and p):
            self.assertEqual(motores.le_ordem(), (["claude-code:opus@high"], [luna]), "sem o Antigravity instalado")


class Contencao(unittest.TestCase):
    """O que Claude e Antigravity podem fazer fora das duas ferramentas: nada."""

    def test_antigravity_so_usa_as_duas_ferramentas_e_as_proprias_imagens(self):
        g = agentes.GUARDADOS / "sessao1"
        mcp = lambda s, f: {"name": "call_mcp_tool", "args": {"ServerName": s, "ToolName": f}}  # noqa: E731
        le = lambda c: {"name": "read_file", "args": {"AbsolutePath": str(c)}}  # noqa: E731
        for c in (mcp("computador", "executar"), mcp("computador_9f2c", "ver_tela"), le(g / ".system_generated" / "media_0.jpg")):
            self.assertTrue(agentes.permitida(c, g), c)
        for c in (mcp("anki", "delete_notes"), mcp("computador", "outra"), mcp("computadores", "executar"), {"name": "run_command"},
                  {"name": "write_file", "args": {"Path": str(g / "x")}}, le(Path.home() / "Documents" / "x.txt"), le(g / ".." / "outra" / "x.jpg"),
                  {"name": "read_file", "args": {}}, {}):  # fmt: skip
            self.assertFalse(agentes.permitida(c, g), c)
        opcoes = [{"optionId": "s", "kind": "allow_once"}, {"optionId": "sempre", "kind": "allow_always"}, {"optionId": "n", "kind": "reject_once"}]
        for c, escolha in ((mcp("computador", "executar"), "s"), ({"name": "run_command"}, "n")):
            self.assertEqual(agentes.permissao({"toolCall": c, "options": opcoes}, g)["optionId"], escolha)

    def test_claude_sem_ferramentas_proprias_e_sem_senha_exposta(self):
        with tempfile.TemporaryDirectory() as d:
            c = agentes.Claude("haiku", NS(endereco="http://127.0.0.1:1/mcp", senha="SEGREDO"), "claude.exe")
            c.pasta = Path(d)
            argv, extra = c.comando()
            self.assertEqual(argv[argv.index("--tools") + 1], "")
            self.assertIn("--strict-mcp-config", argv)
            self.assertFalse([a for a in argv if "skip-permissions" in a])
            self.assertNotIn("SEGREDO", " ".join(argv) + "".join(f.read_text("utf-8") for f in c.pasta.iterdir()))
            self.assertEqual(extra, {"FREEFALL_PONTE": "SEGREDO"})
            for modelo, esperado in (("haiku", ["haiku", "low"]), ("claude-opus-4-8@max", ["claude-opus-4-8", "max"])):
                c.modelo = modelo
                argv = c.comando()[0]
                self.assertEqual([argv[argv.index(o) + 1] for o in ("--model", "--effort")], esperado)

    def test_ponte_exige_senha_e_so_age_durante_a_tarefa(self):
        p = agentes.Ponte()

        def chama(senha):
            corpo = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "executar", "arguments": {"commands": ["press win"]}}}
            cabecas = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": f"Bearer {senha}"}
            for _ in range(50):
                try:
                    return urllib.request.urlopen(urllib.request.Request(p.endereco, json.dumps(corpo).encode(), cabecas), timeout=5).read().decode()
                except urllib.error.HTTPError as e:
                    return e.code
                except OSError:
                    asyncio.run(asyncio.sleep(0.1))

        self.assertEqual(chama("errada" * 11), 401)
        self.assertIn("Nenhuma tarefa em andamento", chama(p.senha))


class Confianca(unittest.TestCase):
    """O programa só roda se ninguém além da pessoa puder trocá-lo."""

    def test_permissoes_do_arquivo_e_da_pasta(self):
        confianca.instala()
        d = Path(tempfile.mkdtemp(dir=rapido.AQUI))
        self.addCleanup(shutil.rmtree, d)
        f = d / "x.exe"
        icacls = lambda alvo, *a: subprocess.run(["icacls", str(alvo), *a], capture_output=True, check=True)  # noqa: E731
        icacls(d, "/inheritance:r", "/grant:r", f"*{confianca._eu()}:(OI)(CI)(F)", "*S-1-5-18:(OI)(CI)(F)")
        f.write_bytes(b"MZ")
        aceita = lambda: bool(confianca.chatgpt.trusted_executable(f))  # noqa: E731
        self.assertTrue(aceita())
        icacls(f, "/grant", "*S-1-1-0:(RX)")
        self.assertTrue(aceita(), "todos podem ler")
        icacls(f, "/grant", "*S-1-1-0:(M)")
        self.assertFalse(aceita(), "todos podem alterar o arquivo")
        icacls(f, "/remove", "*S-1-1-0")
        self.assertTrue(aceita())
        icacls(d, "/grant", "*S-1-5-32-545:(M)")
        self.assertFalse(aceita(), "outros usuários podem alterar a pasta")


if __name__ == "__main__":
    unittest.main()
