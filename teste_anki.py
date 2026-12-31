"""Os botões do Anki, com um Windows e um Anki de mentira: python teste_anki.py"""
import concurrent.futures as cf
import os
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from comtypes import COMError

import anki
import olho


def _proibido(*a, **k):
    raise AssertionError(f"um teste tentou agir no computador: {a}")


# Nenhum teste vê as janelas da pessoa, nem fala com o Anki dela: cada um põe a sua `Mesa`.
anki._u32 = olho._u32 = NS()
anki.chama = _proibido

BOTAO, TEXTO, CAIXA, AREA, PAGINA, JANELA = 50000, 50020, 50025, 50026, 50030, 50032  # tipos do Windows
SUMIU = COMError(-2147220991, "o elemento não existe mais", (None, None, None, 0, None))
ANKI, NAVEGADOR = 100, 200  # números de janela


# ------------------------------------------------------------- de mentira
class Mesa:
    """As janelas abertas, da frente para trás: {número: (título, processo)}."""

    def __init__(self, janelas: dict, programas: dict, frente: int | None = None):
        self.janelas, self.programas, self.escondidas = janelas, programas, set()
        self.frente, self.percorridas, self.perguntas = frente if frente is not None else next(iter(janelas), 0), 0, 0

    def GetForegroundWindow(self):
        return self.frente or None

    def IsWindowVisible(self, h):
        return h in self.janelas and h not in self.escondidas

    def GetWindowTextW(self, h, texto, n):
        texto.value = self.janelas.get(h, ("", 0))[0]

    def GetWindowThreadProcessId(self, h, pid):
        pid._obj.value = self.janelas.get(h, ("", 0))[1]

    def EnumWindows(self, ve, _):
        for h in list(self.janelas):
            self.percorridas += 1
            if not ve(h, 0):
                break

    def VkKeyScanW(self, letra):
        return ord(letra.upper())

    def programa(self, pid):
        self.perguntas += 1
        return self.programas.get(pid, "")


class No:
    """Um pedaço da janela, como os leitores de tela o veem."""

    def __init__(self, tipo, nome="", dica="", classe="", filhos=()):
        self.tem, self.filhos, self.vivo = {30003: tipo, 30005: nome, 30159: dica, 30012: classe}, list(filhos), True

    def morre(self):
        self.vivo = False
        for f in self.filhos:
            f.morre()


class Automacao:
    """O recurso dos leitores de tela. `percorridos` conta por quantos elementos a busca passou."""

    def __init__(self, janelas: dict):
        self.janelas, self.percorridos, self.ao_passar = janelas, 0, lambda no: None

    def ElementFromHandle(self, h):
        if h not in self.janelas:
            raise SUMIU
        return Elemento(self, self.janelas[h])

    def CreatePropertyCondition(self, qual, valor):
        return lambda no: no.tem[qual] == valor

    def CreateTrueCondition(self):
        return lambda no: True

    def CreateCacheRequest(self):
        pedido = set()
        return NS(AddProperty=pedido.add, pedido=pedido)


class Elemento:
    def __init__(self, uia, no, guardado=()):
        self.uia, self.no, self.guardado = uia, no, {p: no.tem[p] for p in guardado}

    def _agora(self, propriedade):
        if not self.no.vivo:
            raise SUMIU
        return self.no.tem[propriedade]

    CurrentName = property(lambda self: self._agora(30005))
    CachedName = property(lambda self: self.guardado[30005])
    CachedControlType = property(lambda self: self.guardado[30003])
    GetCurrentPropertyValue = _agora

    def GetCachedPropertyValue(self, propriedade):
        return self.guardado[propriedade]

    def _abaixo(self, no):
        for filho in list(no.filhos):
            self.uia.percorridos += 1
            self.uia.ao_passar(filho)
            if not filho.vivo:
                raise SUMIU
            yield filho
            yield from self._abaixo(filho)

    def _busca(self, serve, guardado=()):
        if not self.no.vivo:
            raise SUMIU
        return [Elemento(self.uia, no, guardado) for no in self._abaixo(self.no) if serve(no)]

    def FindAll(self, onde, serve):
        assert onde == 4, "tudo o que está abaixo"
        achados = self._busca(serve)
        return NS(Length=len(achados), GetElement=achados.__getitem__)

    def FindAllBuildCache(self, onde, serve, pedido):
        assert onde == 4, "tudo o que está abaixo"
        achados = self._busca(serve, pedido.pedido)
        return NS(Length=len(achados), GetElement=achados.__getitem__)

    def FindFirst(self, onde, serve):
        assert onde == 4, "tudo o que está abaixo"
        return next(iter(self._busca(serve)), None)


FALAS = {
    "pt": ("Mostrar resposta", "Espaço", ("De novo", "Difícil", "Bom", "Fácil"), "Tecla de atalho: \u2068{}\u2069", "Editar", "Mais ▼"),
    "en": ("Show Answer", "Space", ("Again", "Hard", "Good", "Easy"), "Shortcut key: \u2068{}\u2069", "Edit", "More ▼"),
}


class AnkiFalso:
    """A janela do Anki 26 como o Windows a mostra: título, barra de cima, cartão e rodapé."""

    def __init__(self, lingua="pt", teclas="1234", no_cartao=(), rodape="BottomWebView"):
        self.falas, self.teclas = FALAS[lingua], teclas
        dica, editar, mais = self.falas[3:]
        self.meio, self.pagina = No(CAIXA), No(PAGINA, "bottom toolbar")
        self.revisando = [No(CAIXA, editar, filhos=[No(BOTAO, editar, dica.format("E"))]), self.meio, No(CAIXA, mais, filhos=[No(BOTAO, mais, dica.format("M"))])]
        self.rodape = No(AREA, classe=rodape, filhos=[self.pagina])
        self.cartao = No(AREA, classe="MainWebView", filhos=[No(PAGINA, "main webview", filhos=[*[No(TEXTO, f"linha {i}") for i in range(40)], *no_cartao])])
        cima = No(AREA, classe="TopWebView", filhos=[No(PAGINA, "top toolbar", filhos=[No(50005, n) for n in ("Baralhos", "Adicionar", "Painel")])])
        titulo = No(50037, filhos=[No(BOTAO, n) for n in ("Minimizar", "Restaurar", "Fechar")])
        self.janela = No(JANELA, "Perfil - Anki", classe="AnkiQt", filhos=[titulo, No(AREA, classe="QWidget", filhos=[cima, self.cartao, self.rodape]), No(50010, classe="QMenuBar")])
        self.pagina.filhos = self.revisando
        self.mostra("pergunta")

    def mostra(self, lado):
        """Troca os botões do meio, como o Anki faz: os velhos deixam de existir."""
        for f in self.meio.filhos:
            f.morre()
        mostrar, espaco, notas, dica, *_ = self.falas
        prazos = ("<\u20681\u2069min(s)", "<\u20686\u2069min(s)", "<\u206810\u2069min(s)", "\u20684\u2069dia(s)")
        botoes = {
            "pergunta": [No(BOTAO, f"{mostrar} 604 + 0 + 43", dica.format(espaco))],
            "resposta": [No(BOTAO, f"{n} {p}", dica.format(t)) for n, p, t in zip(notas, prazos, self.teclas)],
        }[lado]
        self.meio.filhos = [No(CAIXA, b.tem[30005], filhos=[b]) for b in botoes]
        self.meio.tem[30005] = " ".join(b.tem[30005] for b in botoes)

    def sai_da_revisao(self):
        """A lista de baralhos: o rodapé vira outra página."""
        self.pagina.morre()
        self.rodape.filhos = [No(PAGINA, "bottom toolbar", filhos=[No(BOTAO, n) for n in ("Obter compartilhado", "Criar baralho", "Importar arquivo")])]


PERGUNTA, RESPOSTA = {"mostrar": "Espaço"}, {"errei": "1", "difícil": "2", "bom": "3", "fácil": "4"}


class Base(unittest.TestCase):
    def poe(self, falso: AnkiFalso | None = None, **k) -> anki.Anki:
        """Abre um Anki de mentira, na frente de um navegador, e devolve quem lê os botões dele."""
        self.anki = falso or AnkiFalso(**k)
        self.uia = Automacao({ANKI: self.anki.janela})
        self.mesa = Mesa({ANKI: ("Perfil - Anki", 1), NAVEGADOR: ("Aula - Google Chrome", 2)}, {1: "anki.exe", 2: "chrome.exe"})
        self.poe_mesa()
        fila = cf.ThreadPoolExecutor(1)
        self.addCleanup(fila.shutdown)
        return anki.Anki(NS(fila=fila, uia=self.uia))

    def aperta(self, tela, botao, obedece=True):
        """(o que impediu, teclas entregues), com o Anki trocando a tela logo depois da tecla."""
        teclas = []

        def tecla(h, vk):
            teclas.append((h, vk))
            if obedece:
                self.anki.mostra("resposta" if vk == anki.ENTER else "pergunta")

        with mock.patch.multiple(anki, _tecla=tecla, ESPERA_S=0.1):
            return tela.aperta(botao), teclas

    def poe_mesa(self):
        for modulo, nome, valor in ((anki, "_u32", self.mesa), (olho, "_u32", self.mesa), (olho, "programa", self.mesa.programa), (olho, "_dono", (None, 0, "", 0.0))):
            p = mock.patch.object(modulo, nome, valor)
            p.start()
            self.addCleanup(p.stop)


class LerBotoes(Base):
    def test_cada_botao_com_a_tecla_que_ele_anuncia(self):
        for lingua, teclas, pergunta, resposta in (
            ("pt", "1234", PERGUNTA, RESPOSTA), ("en", "1234", {"mostrar": "Space"}, RESPOSTA),
            ("pt", "jkl;", PERGUNTA, {"errei": "j", "difícil": "k", "bom": "l", "fácil": ""}), ("en", "hjkl", {"mostrar": "Space"}, dict(zip(RESPOSTA, "hjkl"))),
        ):  # fmt: skip
            tela = self.poe(lingua=lingua, teclas=teclas)
            self.assertEqual((tela.botoes(), tela.lado()), (pergunta, "pergunta"), (lingua, teclas))
            self.anki.mostra("resposta")
            self.assertEqual((tela.botoes(), tela.lado()), (resposta, "resposta"), (lingua, teclas))
            self.anki.mostra("pergunta")
            self.assertEqual(tela.botoes(), pergunta, "de volta à pergunta, nada do cartão anterior")

    def test_fora_da_revisao_ou_sem_anki_nao_ha_botoes(self):
        tela = self.poe()
        self.anki.sai_da_revisao()
        self.assertEqual((tela.botoes(), tela.lado()), ({}, ""))
        self.mesa.janelas.pop(ANKI)
        self.assertEqual((tela.botoes(), tela.lado()), ({}, ""))

    def test_anki_que_fecha_no_meio_nao_derruba_o_programa(self):
        tela = self.poe()
        self.uia.janelas.clear()
        with mock.patch("builtins.print") as avisou:
            self.assertEqual(tela.botoes(), {})
        self.assertIn("Anki", avisou.call_args[0][0])


class SoORodape(Base):
    """A janela inteira tem dezenas de elementos, e o cartão pode ter centenas: ler só o rodapé leva um sexto do tempo."""

    def le(self, tela):
        """(botões, por quantos elementos a busca passou), sem reclamar de nada."""
        self.uia.percorridos = 0
        with mock.patch("builtins.print", _proibido):
            return tela.botoes(), self.uia.percorridos

    def test_so_a_primeira_leitura_passa_pelo_cartao(self):
        tela = self.poe()
        self.assertEqual(self.le(tela)[0], PERGUNTA)
        for lado, botoes in (("pergunta", PERGUNTA), ("resposta", RESPOSTA)):
            self.anki.mostra(lado)
            lidos, passou = self.le(tela)
            self.assertEqual(lidos, botoes)
            self.assertLess(passou, 16)

    def test_botao_do_proprio_cartao_nao_engana(self):
        """Um "Mostrar resposta" no modelo do cartão fazia a resposta parecer pergunta, e o Enter dava a nota Bom."""
        tela = self.poe(no_cartao=[No(BOTAO, "Mostrar resposta"), No(BOTAO, "Bom", "Tecla de atalho: 9")])
        self.assertEqual(self.le(tela)[0], PERGUNTA)
        self.anki.mostra("resposta")
        self.assertEqual(self.le(tela)[0], RESPOSTA)
        self.assertEqual(self.aperta(tela, "mostrar"), ("a resposta já está na tela", []))

    def test_cartao_que_troca_no_meio_da_leitura(self):
        """A leitura dava erro e parecia que não havia cartão na tela. Agora lê de novo, e só o rodapé."""
        tela = self.poe()
        self.anki.mostra("resposta")
        self.le(tela)

        def troca(no):
            if no.tem[30005].startswith("Difícil"):
                self.uia.ao_passar = lambda no: None
                self.anki.mostra("pergunta")

        self.uia.ao_passar = troca
        lidos, passou = self.le(tela)
        self.assertEqual(lidos, PERGUNTA)
        self.assertLess(passou, 25)

    def test_botoes_fora_do_rodape_continuam_valendo(self):
        """Outra versão do Anki, sem esse rodapé, ou um complemento que mude os botões de lugar."""
        outra_versao, mudados = AnkiFalso(rodape="AnkiWebView"), AnkiFalso()
        mudados.revisando.remove(mudados.meio)
        mudados.cartao.filhos.append(mudados.meio)
        for falso in (outra_versao, mudados):
            tela = self.poe(falso)
            for lado, botoes in (("pergunta", PERGUNTA), ("resposta", RESPOSTA)):
                falso.mostra(lado)
                self.assertEqual(self.le(tela)[0], botoes)
            self.uia.percorridos = 0
            self.uia.ElementFromHandle(ANKI).FindAll(4, lambda no: False)
            inteira = self.uia.percorridos
            self.assertLess(self.le(tela)[1], inteira + 16, "não procura o rodapé outra vez a cada leitura")

    def test_com_dois_ankis_abertos_vale_o_que_esta_na_frente(self):
        """O rodapé guardado de um não pode responder pelo outro: a tecla iria para o cartão errado."""
        tela, outro = self.poe(), AnkiFalso(teclas="jklm")
        outro.mostra("resposta")
        self.uia.janelas[101] = outro.janela
        self.mesa.janelas[101], self.mesa.programas[3] = ("Outro - Anki", 3), "anki.exe"
        for frente, botoes in ((ANKI, PERGUNTA), (101, dict(zip(RESPOSTA, "jklm"))), (ANKI, PERGUNTA)):
            self.mesa.frente = frente
            self.assertEqual(self.le(tela)[0], botoes)

    def test_anki_fechado_e_aberto_de_novo(self):
        tela = self.poe()
        self.assertEqual(self.le(tela)[0], PERGUNTA)
        self.anki.janela.morre()
        outro = AnkiFalso(lingua="en")
        self.uia.janelas, self.mesa.janelas, self.mesa.frente = {150: outro.janela}, {150: ("Perfil - Anki", 9)}, 150
        self.mesa.programas[9] = "anki.exe"
        self.assertEqual(self.le(tela)[0], {"mostrar": "Space"})

    def test_rodape_refeito_na_mesma_janela(self):
        """O guardado não serve mais: a mesma leitura já acha os botões, e a seguinte volta a ser rápida."""
        tela = self.poe()
        self.assertEqual(self.le(tela)[0], PERGUNTA)
        self.anki.rodape.morre()
        self.uia.janelas[ANKI] = AnkiFalso(teclas="jklm").janela
        self.assertEqual(self.le(tela)[0], PERGUNTA)
        self.assertEqual(self.le(tela)[0], PERGUNTA)
        self.assertLess(self.le(tela)[1], 16)

    def test_anki_travado_nao_e_perguntado_duas_vezes(self):
        """Cada pergunta a um programa travado segura a fila por até 20 s."""
        tela, vezes = self.poe(), []
        self.le(tela)

        def trava(no):
            vezes.append(no)
            raise COMError(-2146233083, "demorou demais", (None, None, None, 0, None))

        self.uia.ao_passar = trava
        with mock.patch("builtins.print"):
            self.assertEqual((tela.botoes(), len(vezes)), ({}, 1))
        self.uia.ao_passar = lambda no: None
        self.assertEqual(self.le(tela)[0], PERGUNTA, "voltou a responder")


class Apertar(Base):
    def test_vira_o_cartao_e_da_a_nota_so_na_janela_do_anki(self):
        for teclas, vk in (("1234", ord("3")), ("jklm", ord("L"))):
            tela = self.poe(teclas=teclas)
            for _ in range(2):
                self.assertEqual(self.aperta(tela, "mostrar"), ("", [(ANKI, anki.ENTER)]))
                self.assertEqual(self.aperta(tela, "bom"), ("", [(ANKI, vk)]), "a tecla que o botão anuncia")

    def test_o_que_nao_cabe_agora_nao_e_apertado(self):
        tela = self.poe()
        self.assertEqual(self.aperta(tela, "bom"), ('diga "mostrar resposta" antes da nota', []))
        self.anki.mostra("resposta")
        self.assertEqual(self.aperta(tela, "mostrar"), ("a resposta já está na tela", []), "Enter agora daria a nota Bom")
        self.mesa.frente = NAVEGADOR
        self.assertEqual(self.aperta(tela, "bom")[1], [], "atrás do navegador")
        self.mesa.frente = ANKI
        self.anki.sai_da_revisao()
        self.assertEqual(self.aperta(tela, "bom"), ("não há cartão na tela", []))

    def test_avisa_se_o_anki_nao_obedece(self):
        tela = self.poe()
        self.assertEqual(self.aperta(tela, "mostrar", obedece=False), ("não respondeu", [(ANKI, anki.ENTER)]))

    def test_no_ultimo_cartao_a_revisao_acaba(self):
        tela = self.poe()
        self.anki.mostra("resposta")
        with mock.patch.multiple(anki, _tecla=lambda h, vk: self.anki.sai_da_revisao(), ESPERA_S=0.1):
            self.assertEqual(tela.aperta("bom"), "")


class QualJanela(Base):
    def test_so_a_janela_principal_do_anki_conta(self):
        self.poe()
        for frente, titulo, pid, na_frente, em_uso, motivo in (
            (ANKI, "Perfil - Anki", 1, True, True, "revisando"), (ANKI, "Adicionar", 1, False, True, "outra janela do Anki"),
            (ANKI, "Dicas - Anki", 2, False, False, "uma página com esse nome no navegador"), (ANKI, "Perfil - Anki", 0, False, False, "o programa acabou de fechar"),
            (0, "Perfil - Anki", 1, False, False, "nenhuma janela em uso"),
        ):  # fmt: skip
            self.mesa.janelas, self.mesa.frente = {ANKI: (titulo, pid)}, frente
            self.assertEqual((anki.na_frente(), anki.em_uso()), (na_frente, em_uso), motivo)

    def test_acha_o_anki_na_frente_ou_atras_de_outras(self):
        self.poe()
        self.assertEqual(anki.janela(), ANKI)
        self.mesa.janelas, self.mesa.frente = {NAVEGADOR: ("Aula - Google Chrome", 2), 201: ("Dicas - Anki", 2), ANKI: ("Perfil - Anki", 1)}, NAVEGADOR
        self.assertEqual(anki.janela(), ANKI, "atrás do navegador")
        self.mesa.escondidas = {ANKI}
        self.assertEqual(anki.janela(), 0, "abrindo, ainda escondido")
        self.mesa.frente = ANKI
        self.assertEqual(anki.janela(), 0)
        self.mesa.janelas.pop(ANKI)
        self.assertEqual(anki.janela(), 0, "fechado")

    def test_com_a_janela_de_adicionar_na_frente_vale_a_principal(self):
        self.poe()
        self.mesa.janelas, self.mesa.frente = {101: ("Adicionar", 1), ANKI: ("Perfil - Anki", 1)}, 101
        self.assertEqual((anki.janela(), anki.na_frente(), anki.em_uso()), (ANKI, False, True))


    def test_com_o_anki_na_frente_nao_percorre_as_outras_janelas(self):
        """O painel pergunta 20 vezes por segundo, e há centenas de janelas abertas."""
        self.poe()
        self.assertEqual((anki.janela(), self.mesa.percorridas), (ANKI, 0))

    def test_com_dois_ankis_abertos_a_tecla_vai_para_o_que_esta_na_frente(self):
        self.poe()
        self.mesa.janelas = {101: ("Outro - Anki", 3), ANKI: ("Perfil - Anki", 1)}  # o outro está sempre visível, por cima
        self.mesa.programas[3], self.mesa.frente = "anki.exe", ANKI
        self.assertEqual((anki.janela(), anki.na_frente()), (ANKI, True))


class DonoDaJanela(Base):
    """Perguntar ao Windows de quem é a janela leva 0,1 ms, e o pop-up pergunta 20 vezes por segundo."""

    def test_pergunta_uma_vez_enquanto_a_janela_e_a_mesma(self):
        self.poe()
        self.assertTrue(all(anki.em_uso() and anki.na_frente() and anki.janela() for _ in range(20)))
        self.assertEqual(self.mesa.perguntas, 1)

    def test_anki_fechou_e_outro_programa_ganhou_o_numero_do_processo(self):
        self.poe()
        self.assertTrue(anki.em_uso())
        self.mesa.janelas, self.mesa.programas[1] = {300: ("Dicas - Anki", 1)}, "word.exe"
        self.mesa.frente = 300
        self.assertEqual((anki.em_uso(), anki.na_frente(), anki.janela()), (False, False, 0), "a janela é outra: pergunta de novo")
        self.mesa.janelas, self.mesa.frente, self.mesa.programas[4] = {300: ("Dicas - Anki", 4)}, 300, "anki.exe"
        self.assertTrue(anki.em_uso(), "o processo é outro: pergunta de novo")

    def test_a_resposta_vence(self):
        self.poe()
        with mock.patch.object(olho, "time", NS(monotonic=lambda: self.agora)):
            self.agora = 1000.0
            self.assertTrue(anki.em_uso())
            self.mesa.programas[1] = "word.exe"  # nem a janela nem o processo mudaram de número: só o tempo salva
            self.agora += olho.DONO_S + 0.1
            self.assertFalse(anki.em_uso())

    def test_se_o_windows_nao_disse_pergunta_na_proxima(self):
        self.poe()
        self.mesa.programas.clear()
        self.assertFalse(anki.na_frente())
        self.mesa.programas[1] = "anki.exe"
        self.assertTrue(anki.na_frente())


class Programa(unittest.TestCase):
    def test_diz_o_programa_pelo_numero_do_processo(self):
        self.assertRegex(olho.programa(os.getpid()), r"^python\w*\.exe$")
        self.assertEqual(olho.programa(0), "", "processo que não existe")


class Lacuna(unittest.TestCase):
    """O modelo que repete a frase com a lacuna aberta e só põe extra e fonte abaixo da linha: a resposta
    saía vazia, e todo cartão dele ia pela tela (9 s em vez de 3, na sessão de 31/12/2026)."""

    FRENTE = '<style>.cloze {color: blue}</style><div class="badge">Cloze</div><div class="prompt-text">A capital da França é <span class="cloze" data-ordinal="1">[...]</span>, e a da Itália é <span class="cloze-inactive">Roma</span>.</div>'
    LINHA = '<hr id="answer">'
    EXTRA = '<div class="extra-box"><div class="section-label">Extra</div>Fica no Sena</div><div class="source-line">Fonte: Atlas (2020)</div>'

    def verso(self, abaixo="", lacuna="Paris"):
        return anki.texto(self.FRENTE.replace("[...]", lacuna) + self.LINHA + abaixo, True, self.FRENTE)

    def test_a_resposta_e_a_lacuna_da_frase_de_cima(self):
        for abaixo in ("", self.EXTRA, '<img src="mapa.png">', self.EXTRA + '<img src="mapa.png">'):
            self.assertEqual(self.verso(abaixo), "Paris", abaixo)
        self.assertEqual(self.verso(self.EXTRA, "<b>Paris</b>, no <i>norte</i>"), "Paris, no norte")

    def test_duas_lacunas_do_mesmo_cartao(self):
        frente = self.FRENTE.replace("cloze-inactive", "cloze")
        verso = frente.replace("[...]", "Paris") + self.LINHA + self.EXTRA
        self.assertEqual(anki.texto(verso, True, frente), "Paris\nRoma")

    def test_o_que_esta_abaixo_da_linha_continua_valendo(self):
        self.assertEqual(self.verso("<div>Paris, desde 987</div>"), "Paris, desde 987")

    def test_sem_lacuna_ou_com_ela_so_de_imagem_continua_vazio(self):
        self.assertEqual(anki.texto("<div>Capital?</div>" + self.LINHA + self.EXTRA, True, "<div>Capital?</div>"), "")
        self.assertEqual(self.verso(self.EXTRA, '<img src="x.png">'), "(imagem)")

    def test_imagem_em_qualquer_lacuna_manda_olhar_a_tela(self):
        """Só o texto seria meia resposta, e "Paris" daria "bom"."""
        for linha in (self.LINHA, ""):
            for lacuna in ('Paris <img src="x.png">', 'Paris</span> e <span class="cloze"><img src="x.png">'):
                self.assertEqual(anki.texto(self.FRENTE.replace("[...]", lacuna) + linha, True, self.FRENTE), "(imagem)", (linha, lacuna))

    def test_linhas_da_lacuna_nao_se_colam(self):
        for linha in (self.LINHA, ""):
            for lacuna in ("10<br>20", "<div>10</div><div>20</div>", "<ul><li>10</li><li>20</li></ul>"):
                self.assertEqual(anki.texto(self.FRENTE.replace("[...]", lacuna) + linha, True, self.FRENTE), "10\n20", (linha, lacuna))
            self.assertEqual(anki.texto(self.FRENTE.replace("[...]", "<table><tr><td>10</td><td>20</td></tr></table>") + linha, True, self.FRENTE), "10 20")

    def test_lacuna_igual_a_uma_linha_da_pergunta_nao_some(self):
        frente = '<div>Febre</div><div>Sinais: <span class="cloze">[...]</span> e <span class="cloze">[...]</span></div>'
        verso = frente.replace("[...]", "Febre", 1).replace("[...]", "Dor")
        for linha in (self.LINHA, ""):
            self.assertEqual(anki.texto(verso + linha, True, frente), "Febre\nDor")

    def test_som_ou_desenho_em_uma_das_lacunas_manda_olhar_a_tela(self):
        for linha in (self.LINHA, ""):
            for outra in ("[sound:a.mp3]", "<svg></svg>", '<span style="display:none">x</span>'):
                verso = self.FRENTE.replace("[...]", 'Paris</span> e <span class="cloze">' + outra) + linha
                self.assertEqual(anki.texto(verso, True, self.FRENTE), "(imagem)", (linha, outra))

    def test_outros_blocos_nao_colam_e_quebra_do_codigo_nao_e_linha(self):
        for linha in (self.LINHA, ""):
            for lacuna in ("10<hr>20", "10<blockquote>20</blockquote>", "10<h5>20</h5>", "10<section>20</section>", "<dl><dt>10</dt><dd>20</dd></dl>", "10\n20"):
                self.assertEqual(anki.texto(self.FRENTE.replace("[...]", lacuna) + linha, True, self.FRENTE), "10 20", (linha, lacuna))

    def test_lacuna_vazia_nao_faz_a_frase_virar_resposta(self):
        for linha in (self.LINHA, ""):
            self.assertEqual(anki.texto(self.FRENTE.replace("[...]", " ") + linha, True, self.FRENTE), "", linha)

    def test_a_dica_nao_vira_resposta(self):
        frente = self.FRENTE.replace("[...]", "[país europeu]")
        self.assertEqual(anki.texto(frente + self.LINHA + '<img src="x.png">', True, frente), "(imagem)")
        self.assertEqual(anki.texto(frente + self.LINHA + self.EXTRA, True, frente), "")

    def test_simbolo_abaixo_da_linha_e_lacuna_sem_fim(self):
        self.assertEqual(self.verso("<div>↑</div>"), "↑")
        self.assertEqual(anki.texto('a <span class="cloze">b' + self.LINHA + "resposta", True, "a"), "resposta")


if __name__ == "__main__":
    unittest.main()
