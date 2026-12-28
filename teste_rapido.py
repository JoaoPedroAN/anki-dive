"""Regras do pop-up, sem rede, sem tela e sem mexer no mouse: python teste_rapido.py"""
import asyncio
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import agentes
import anki
import atalhos
import confianca
import juizo
import leitor
import rapido
import uso
from freefall.commands import parse_line
from freefall.config import Config
from olho import Alvo

CTRL = rapido.TECLAS["ctrl direito"]
PEDIDOS = """Abra a calculadora.|Pesquisa aí o clima de Salvador.|Aumenta o volume.|Fecha essa janela.|Freefall, abre o Chrome.
Free fall, apaga a luz|O que é isso na minha tela?|Rola a página pra baixo.|Você pode abrir o Obsidian?|Então, por favor, abre o Anki.
Tá bom. Agora fecha a janela.|Manda mensagem pra Ana no WhatsApp.|Mande um e-mail para o professor.|Quero ver um vídeo no YouTube.
Escreve um resumo sobre dengue.|Apaga esse arquivo.|Que horas são?|Diminui o brilho.|Toca Legião Urbana.|Entra no site da USP
Me mostra as fotos de ontem|Dá pra abrir o Word?|Tira um print da tela|Procura uma receita de café|Clica em salvar"""
CONVERSAS = """Você vai almoçar que horas hoje?|Mãe, já tô indo.|O paciente chegou com dor torácica há duas horas.
Abre a porta pra mim, por favor.|Apaga a luz aí.|Então eu falei pra ela que não dava.|Manda um abraço pra sua família.
Fecha a janela que tá chovendo.|Boa noite, no jornal de hoje você vai ver.|Pega a água pra mim.|Tá bom, tchau.
Liga pra minha mãe depois.|Vi o filme Freefall ontem|Passa o sal, por favor.|Vai lá e me espera.|E aí, beleza?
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
        for texto, metade, vale in (("Rola a página", False, 1.0), ("Rola a página", True, 0.0), ("Já tô indo", False, 0.0)):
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
            "Mostrar resposta.": ("anki", "mostrar"), "Freefall, mostra a resposta, por favor": ("anki", "mostrar"),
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
        fora = ("Clica de novo", "Que bom.", "É bom", "O paciente ficou bom", "Muito difícil essa vida", "Não errei", "Tá", "Bom.")
        self.entende(dict.fromkeys(fora), lado="resposta", frente=True)

    def test_bom_sozinho_so_no_modo_rapido(self):
        self.entende({"Bom.": ("anki", "bom"), "Bone.": ("anki", "bom"), "Que bom": None}, lado="resposta", frente=True, solto=True)
        self.entende({"Bone.": None, "Clica em bons.": ("anki", "bom")}, lado="resposta", frente=True)

    def test_anki_atras_de_outra_janela_so_com_o_nome_completo(self):
        self.entende({"Clica em bom": ("anki", "bom"), "Errei": None, "Repete": None, "Desfazer": None}, lado="resposta")
        self.entende({"Mostrar resposta": None, "Clica em bom": None, "Lê a pergunta": None})  # sem revisão, vai para a IA

    def test_comandos_do_proprio_freefall(self):
        self.entende({
            "Modo rápido.": ("modo", "rápido"), "Desliga o modo rápido": ("modo", "cuidadoso"), "Modo normal": ("modo", "cuidadoso"),
            "Usar o Cloud.": ("empresa", "claude-code"), "Muda para o ChatGPT": ("empresa", "chatgpt"),
            "Usa o modelo mais forte": ("modelo", 2), "Modelo rápido": ("modelo", 0), "Liga a leitura": ("leitura", True),
            "Desliga a leitura.": ("leitura", False), "Aumenta o volume.": ("som", "mais"), "Tira o som": ("som", "mudo"),
        })  # fmt: skip

    def test_abrir_programa_so_quando_ha_um_com_esse_nome(self):
        self.entende({
            "Freefall, abre a calculadora.": ("abrir", ("Calculadora", "id Calculadora")),
            "Open the Google Chrome.": ("abrir", ("Google Chrome", "id Google Chrome")), "Abre o Zoom": ("abrir", ("Zoom", "id Zoom")),
            "Open ankey.": ("abrir", ("Anki", "id Anki")), "Abre o obsidiano": ("abrir", ("Obsidian", "id Obsidian")),
            "Abre a porta.": None, "Abre o Chrome e entra no YouTube": None, "Abre o arquivo da prova": None,
        })  # fmt: skip


class SemIA(unittest.TestCase):
    """O caminho de cada fala: feita aqui, mandada à assinatura ou ignorada."""

    def setUp(self):
        self.apertou, self.disse = [], []
        self.lado = ""
        self.voz = NS(falando=False, nome="Francisca", soou=False, para=lambda: self.disse.append("parou"),
                      diz=lambda t: self.disse.append(t) or True)  # fmt: skip
        self.voz.cobre = lambda inicio: self.voz.soou
        tela = NS(lado=lambda: self.lado, aperta=lambda b: self.apertou.append(b) or "")
        for nome, valor in (("voz", self.voz), ("tela_anki", tela), ("real", True), ("cerebro", None), ("rodizio", None), ("chamada_ate", 0.0)):
            p = mock.patch.object(rapido, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        for nome, valor in (("janela", lambda: 1), ("na_frente", lambda: True), ("desfaz", lambda: "")):
            p = mock.patch.object(anki, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(rapido.ligeiro.clear)
        rapido.ligeiro.clear()
        self.avisos()

    avisos = lambda self: [rapido.avisos.get() for _ in range(rapido.avisos.qsize())]  # noqa: E731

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

    def test_freefall_sozinho_chama_e_o_proximo_vale(self):
        """Antes, "Freefall" sozinho ia para a IA como se fosse um pedido."""
        self.assertEqual(asyncio.run(rapido.dirigida(None, "Freefall."))[0], 0.0)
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

    def test_resposta_falada_em_voz_alta_no_anki_nao_vira_pedido(self):
        rapido.ligeiro.set()
        self.lado = "pergunta"
        self.assertFalse(rapido.para_a_ia("Infarto agudo do miocárdio"))
        self.assertTrue(rapido.para_a_ia("Pesquisa o critério de Duke no Google"))
        self.assertTrue(rapido.para_a_ia("Freefall, aquele outro baralho"))

    def test_para_interrompe_a_tarefa_e_nao_vira_pedido(self):
        rapido.cerebro = NS(task="Abra o Chrome", killswitch=rapido.safety.KillSwitch())
        self.assertFalse(rapido.para_a_ia("Para."))
        self.assertTrue(rapido.cerebro.killswitch.stopped)

    def test_pedido_simples_no_fim_da_tarefa_e_feito_aqui(self):
        novas = ["abre a calculadora"]
        rapido.cerebro = NS(task="x", killswitch=rapido.safety.KillSwitch(), novas_falas=lambda: novas)
        with mock.patch.object(atalhos.programas, "lista", {"calculadora": ("Calculadora", "calc")}), mock.patch.object(atalhos, "abre") as abre:
            self.assertEqual(rapido.sobra(), "")
            abre.assert_called_once_with(("Calculadora", "calc"))
            novas[:] = ["agora manda isso pra Ana"]
            self.assertEqual(rapido.sobra(), "agora manda isso pra Ana")

    def test_a_propria_leitura_nao_vira_pedido(self):
        self.lado, self.voz.falando, self.voz.soou = "pergunta", True, True
        self.assertFalse(rapido.para_a_ia("Abra a calculadora e pesquise a dose de adrenalina"))
        self.assertEqual(rapido.frases_agora(), {})
        self.assertFalse(rapido.para_a_ia("Para."))
        self.assertEqual(self.disse, ["parou"])
        self.assertFalse(rapido.para_a_ia("Mostrar resposta"))
        self.assertEqual(self.apertou, ["mostrar"])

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
            # O cartão já trocou, mas os botões na tela ainda são os do anterior.
            cartoes["resposta"] = ((True, 8, 1), "Resposta do próximo")
            lados = iter(["resposta", "resposta", "pergunta"])
            with mock.patch.object(rapido.tela_anki, "lado", lambda: next(lados)):
                self.assertEqual(rapido.novidade(visto, 1), visto)
            self.assertNotIn("Resposta do próximo", self.disse)
            self.lado = ""
            self.assertEqual(rapido.novidade(visto, 1), ())
            self.assertEqual(self.disse[-1], "parou")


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


class TextoDoCartao(unittest.TestCase):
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
        self.assertEqual((p[0], p[-1]), ("Primeira frase.", "Última."))
        self.assertTrue(all(len(x) <= 221 for x in p))
        self.assertEqual(" ".join(p).split(), texto.split())
        self.assertEqual(leitor.partes(" \n ... "), [])

    def test_voz_sabe_quando_o_microfone_pode_ter_ouvido_ela(self):
        v = leitor.Voz()
        with mock.patch.object(v, "abre", return_value=True), mock.patch.object(leitor.threading, "Timer"), mock.patch("builtins.print"):
            self.assertFalse(v.cobre(leitor.time.monotonic()))
            v.diz("Oi")
            self.assertTrue(v.cobre(leitor.time.monotonic()))
            v.recebe({"id": v.id, "comecou": 1})
            v.recebe({"id": v.id, "acabou": 1})
            self.assertTrue(v.cobre(leitor.time.monotonic()), "acabou agora mesmo")
            self.assertFalse(v.cobre(leitor.time.monotonic() + 1))
            self.assertFalse(v.parada_ha(0), "nem abriu")
            v.edge = object()
            self.assertEqual((v.parada_ha(-1), v.parada_ha(300)), (True, False))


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
        for e in (rapido.pausado, rapido.autorizado, rapido.trocou):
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

    def pergunta(self, durante=None, **k):
        rapido.cerebro = self.cerebro("Mande mensagem", pergunta='clicar em "Enviar"', **k)

        async def roda():
            t = asyncio.create_task(rapido.confirma("cmd", NS(reason="risk 1.00", action="confirm", force=False)))
            await asyncio.sleep(0.1)
            if durante:
                durante()
            return await t

        with mock.patch.object(rapido.winsound, "Beep"), mock.patch.object(rapido, "ESPERA_AUTORIZACAO_S", 0.3):
            return asyncio.run(roda())

    def test_tecla_autoriza_e_silencio_recusa(self):
        self.assertTrue(self.pergunta(rapido.tecla_tocada))
        self.assertIn(("pergunta", 'clicar em "Enviar"'), self.avisos())
        self.assertFalse(rapido.pausado.is_set())
        rapido.autorizado.set()  # toque antigo não vale
        self.assertFalse(self.pergunta())

    def test_acao_conferida_nao_pergunta(self):
        self.assertTrue(self.pergunta(liberado="cmd"))
        self.assertFalse(self.pergunta(liberado="outro comando"))

    def test_agente_nao_autoriza_a_si_mesmo(self):
        t = rapido.Toque(CTRL, rapido.tecla_tocada)
        self.assertFalse(self.pergunta(lambda: (t.evento(True, CTRL, 0x10, 0), t.evento(False, CTRL, 0x10, 0.1))))

    def test_so_toque_curto_e_sozinho_conta(self):
        n = []
        t = rapido.Toque(CTRL, lambda: n.append(1))
        t.evento(True, CTRL, 0, 0), t.evento(True, CTRL, 0, 0.3), t.evento(False, CTRL, 0, 0.4)
        self.assertEqual(len(n), 1)
        t.evento(True, CTRL, 0, 1), t.evento(True, 0x43, 0, 1.1), t.evento(False, 0x43, 0, 1.2), t.evento(False, CTRL, 0, 1.3)
        t.evento(True, CTRL, 0, 2), t.evento(False, CTRL, 0, 4)
        self.assertEqual(len(n), 1)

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
            erro, feitas = rodadas[len(vistos) - 1]
            rapido.cerebro = self.cerebro("Abra o Chrome", confirmed=feitas)
            registro.write(f"[ 1.0] result: error after 1 turn(s) [{erro}]\n" if erro else "[ 1.0] result: done after 1 turn(s)\n")
            return 1 if erro else 0

        with mock.patch.multiple(rapido.motores, prepara=lambda m: None, le_ordem=lambda: list(ordem), comando_chatgpt=lambda: []), \
             mock.patch.object(rapido.cli, "main", main), mock.patch.object(rapido.ouvido, "transcreve"), \
             mock.patch.object(rapido.trocou, "wait"), self.assertRaises(KeyboardInterrupt):  # fmt: skip
            rapido.ciclo(True, registro)
        return vistos

    def test_falhou_antes_de_agir_repete_com_a_proxima(self):
        self.assertEqual(self.ciclos(("usage limit", [])), [("chatgpt:a", ""), ("claude-code:b", "Abra o Chrome")])
        self.assertIn(("fala", "ChatGPT chegou no limite do plano. Agora uso: Claude."), self.avisos())

    def test_falhou_no_meio_nao_repete_sozinho(self):
        self.assertEqual(self.ciclos(("caiu", ["press win (ok)"])), [("chatgpt:a", ""), ("claude-code:b", "")])

    def test_sem_falha_fica_na_mesma_e_todas_falhando_nao_insiste(self):
        self.assertEqual([m for m, _ in self.ciclos(("", []), ("", []))], ["chatgpt:a"] * 3)
        self.assertEqual(self.ciclos(("x", []), ("x", []))[-1], ("chatgpt:a", ""))
        self.assertIn("erro", [a for a, _ in self.avisos()])

    def test_escolher_empresa_e_modelo_vale_na_hora_e_fica_guardado(self):
        rapido.rodizio = rapido.Rodizio(["chatgpt:a", "claude-code:haiku", "antigravity:c"])
        self.addCleanup(setattr, rapido, "rodizio", None)
        with mock.patch.object(rapido.motores, "salva_ordem") as salva:
            rapido.usa_empresa("claude-code")
            salva.assert_called_once_with(["claude-code:haiku", "antigravity:c", "chatgpt:a"])
            self.assertTrue(rapido.trocou.is_set())
            rapido.usa_modelo("claude-code", 2)
            self.assertEqual(rapido.rodizio.atual, "claude-code:opus")
            rapido.trocou.clear()
            rapido.usa_modelo("chatgpt", 1)  # outra empresa: guarda, sem interromper
            salva.assert_called_with(["claude-code:opus", "antigravity:c", "chatgpt:gpt-6.1-terra"])
        self.assertFalse(rapido.trocou.is_set())

    def test_modo_rapido_comeca_desligado_e_ajustes_voltam(self):
        self.assertFalse(rapido.ligeiro.is_set())
        self.addCleanup(rapido.lendo.clear)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rapido, "AJUSTES", Path(d) / "a.json"), \
             mock.patch.object(rapido, "voz", NS(nome="Thalita", abre=lambda: True)):  # fmt: skip
            rapido.lendo.set()
            rapido.guarda_ajustes()
            rapido.voz.nome = "Francisca"
            rapido.lendo.clear()
            rapido.le_ajustes()
            self.assertEqual((rapido.voz.nome, rapido.lendo.is_set()), ("Thalita", True))
            rapido.AJUSTES.write_text("estragado", "utf-8")
            rapido.le_ajustes()

    def test_explica_por_que_falhou(self):
        for erro, texto in (
            ("You've hit your session limit", "chegou no limite do plano"), ("RESOURCE_EXHAUSTED: quota", "chegou no limite do plano"),
            ("the Codex CLI is not signed in", "precisa entrar na conta de novo"), ("Not logged in · Please run /login", "precisa entrar na conta de novo"),
            ("the Codex turn took longer than 20 s", "demorou demais"), ("caiu", "falhou"),
        ):  # fmt: skip
            self.assertEqual(rapido.porque(erro), texto, erro)

    def test_registro_le_resultado(self):
        r = rapido.Registro(io.StringIO())
        r.write("[ 2.0] result: done after 1 turn(s): IGNORADO\n[ 2.0] resu")
        r.write("lt: stopped after 1 turn(s)\n")
        self.assertEqual(self.avisos(), [("resultado", "ignorado"), ("resultado", "stopped")])
        self.assertEqual(r.erro, "")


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
