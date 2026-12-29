"""O desenho e as janelas do pop-up: python teste_visual.py

As janelas são de verdade, mas nunca aparecem: a tela é da pessoa."""
import ctypes
import itertools
import re
import time
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from PIL import ImageChops, ImageStat

import teste_rapido  # as proibições de lá valem aqui: nada age no computador nem enxerga o Anki aberto
import anki
import janelas
import rapido
import visual

TELA = (0, 0, 1920, 1032)  # a do notebook, sem a barra de tarefas
MEDIA = "Difícil. Faltou a cetonemia, que fecha os três critérios."
LONGA = ("Você acertou o essencial: o infarto com supra de ST pede reperfusão imediata. Faltou dizer a janela de até 12 horas do início da dor. " * 5).strip()
FORMAS = ("círculo", "regular", "grande", "anki")
ESTADOS = ("carregando", "ouvindo", "fazendo", "pergunta", "pausado", "erro")


def contraste(a: str, b: str) -> float:
    """A conta da WCAG: 4,5 é o mínimo para texto; 7, o recomendado."""

    def luz(cor):
        c = [int(cor[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    claro, escuro = sorted((luz(a), luz(b)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)


def evento(w: tk.Misc, qual: str = "<Button-1>", x: int = 0, y: int = 0) -> None:
    """Roda o que está ligado ao evento. O Tk não entrega cliques a uma janela escondida."""
    funcao = re.search(r"\[(\S+)", w.bind(qual))[1]
    w.tk.call(funcao, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, "", 0, "", 0, str(w), 4, x, y, 0)


class Desenho(unittest.TestCase):
    def test_as_falas_tem_letra_que_se_le_de_longe(self):
        """Altura do "x" de 0,2 grau: 26 pontos a 60 cm e 37 a 85 cm nesta tela. Antes eram 12."""
        self.assertGreaterEqual(visual.BARRAS["regular"].degraus[0][0], 26)
        for degraus in (visual.BARRAS["grande"].degraus, visual.PainelAnki.DEGRAUS):
            self.assertGreaterEqual(degraus[0][0], 37)

    def test_contraste(self):
        fundos = [visual.FUNDO, visual.VINHO, visual.RELEVO, *(tinta for _, tinta, _ in visual.NOTAS.values())]
        for fundo in fundos:
            self.assertGreaterEqual(contraste(visual.TEXTO, fundo), 7, fundo)
            self.assertGreaterEqual(contraste(visual.FRACO, fundo), 4.5, fundo)
        self.assertGreaterEqual(contraste(visual.FUNDO, visual.AMARELO), 7, "a pergunta de risco")
        for cor, tinta, _ in visual.NOTAS.values():
            self.assertGreaterEqual(min(contraste(cor, f) for f in (tinta, visual.FUNDO, visual.VINHO)), 4.5, cor)
        for cor, fundo in ((visual.APAGADO, visual.FUNDO), (visual.VERMELHO, visual.VINHO), (visual.AZUL, visual.FUNDO), (visual.FUNDO, visual.VERMELHO)):
            self.assertGreaterEqual(contraste(cor, fundo), 4.5, (cor, fundo))

    def test_cada_estado_se_reconhece_sem_cor(self):
        """Em tons de cinza, cada par de sinais ainda é bem diferente."""
        cinza = {(e, n): visual.sinal(56, 88, e, nivel=n).convert("LA").convert("L") for e, n in [*((e, 0) for e in ESTADOS), ("ouvindo", 5)]}
        for a, b in itertools.combinations(cinza, 2):
            diferenca = ImageStat.Stat(ImageChops.difference(cinza[a], cinza[b])).mean[0]
            self.assertGreater(diferenca, 3, (a, b))
        barras = [visual.barrinhas(28, n).convert("L") for n in visual.NOTAS]
        self.assertTrue(all(ImageStat.Stat(ImageChops.difference(a, b)).mean[0] > 3 for a, b in itertools.combinations(barras, 2)))

    def test_texto_em_linhas_sem_perder_palavra(self):
        self.assertEqual(visual.quebra("um dois três quatro", len, 9, 3), (["um dois", "três", "quatro"], True))
        self.assertEqual(visual.quebra("um dois três quatro", len, 9, 2), (["um dois", "três q..."], False))
        self.assertEqual(visual.quebra("esofagogastroduodenoscopia", len, 12, 2), (["esofagoga..."], False), "vale tentar uma letra menor")
        self.assertEqual(visual.quebra("", len, 9, 3), ([], True))
        self.assertEqual(visual.encurta("mantém o fim da frase", len, 12, do_fim=True), "...da frase")

    def test_janelas_que_abrem_junto_nao_cobrem_nem_saem_da_tela(self):
        for de in ((1836, 882, 1896, 942), (0, 0, 60, 60), (600, 500, 1300, 564), (1860, 0, 1920, 60), (0, 980, 700, 1032)):
            for largura, altura, lado in ((500, 120, True), (238, 78, False), (720, 460, False)):
                x, y = visual.perto(de, largura, altura, TELA, ao_lado=lado)
                self.assertTrue(0 <= x <= 1920 - largura and 0 <= y <= 1032 - altura, (de, x, y))
                self.assertFalse(x < de[2] and de[0] < x + largura and y < de[3] and de[1] < y + altura, (de, x, y))

    def test_o_anki_fica_com_lugar_para_o_cartao(self):
        self.assertEqual(visual.largura_do_painel(TELA), 720)
        self.assertEqual(visual.largura_do_painel((0, 0, 1366, 728)), 440)
        self.assertEqual(visual.largura_do_painel((1920, 0, 4480, 1400)), 720, "em um monitor maior, quem ganha é o Anki")


class Janelas(unittest.TestCase):
    """O pop-up inteiro, com o mouse e o relógio de mentira."""

    @classmethod
    def setUpClass(cls):
        def aparecer(self, sim):
            self.aparece = sim

        cls.mouse, cls.desenhos, cls.telas = [(5, 5)], [], [TELA]
        tela_de = lambda x=0, y=0: min(cls.telas, key=lambda t: max(t[0] - x, x - t[2], 0))  # noqa: E731  a mais perto do ponto
        cls.trocas = [mock.patch.object(visual.Janela, "aparecer", aparecer), mock.patch.object(visual.Camada, "aparecer", aparecer),
                      mock.patch.object(visual.Camada, "desenha", lambda self, im, x, y: cls.desenhos.append((im, x, y))),
                      mock.patch.object(tk.Tk, "winfo_pointerxy", lambda self: cls.mouse[0]), mock.patch.object(janelas, "area_util", lambda h=0: tela_de()), mock.patch.object(janelas, "area_do_ponto", tela_de),
                      mock.patch.object(rapido, "guarda_ajustes", lambda: cls.guardou.append(1)), mock.patch.object(rapido.Popup, "atualiza", lambda self: None),
                      mock.patch.object(rapido.uso, "consulta", lambda *a: None)]  # fmt: skip
        for t in cls.trocas:
            t.start()
        cls.guardou, visual.alcas[:] = [], []
        cls.p = rapido.Popup(True)
        cls.antes_da_ia = rapido.motores.passagem

    @classmethod
    def tearDownClass(cls):
        cls.p.raiz.destroy()
        for t in cls.trocas:
            t.stop()

    def setUp(self):
        p = self.p
        for e in (rapido.pausado, rapido.ligeiro, rapido.livre, rapido.em_voz_alta, rapido.trocou, rapido.microfone.calado):
            e.clear()
            self.addCleanup(e.clear)
        self.addCleanup(setattr, rapido, "tamanho", "regular")
        self.addCleanup(setattr, rapido, "antes_do_anki", "regular")
        self.mouse[0], self.telas[:], p.estado, p.detalhe, p.recado_ate, p.parcial, p.passa_ate = (5, 5), [TELA], "ouvindo", "", 0.0, False, None
        rapido.diario.falas.clear()
        rapido.diario.ouvi = ""
        p.tela.lugares.clear()
        p.tela.entrou, p.tela.saiu, p.tela.escolhendo, p.tela.dica, p.tela.pega = None, -9.0, False, "", None
        if p.ajustes:
            p.ajustes.aparece = False
        while not rapido.avisos.empty():
            rapido.avisos.get()
        self.guardou.clear()

    def na(self, forma: str, *avisos, em_uso: bool = True, depois: float = 0.0):
        """Mostra o pop-up nessa forma, depois destes avisos. Devolve a janela dela."""
        rapido.tamanho = forma
        for a in avisos:
            self.p.recebe(*a)
        agora = time.monotonic() + depois
        with mock.patch.object(anki, "em_uso", lambda: em_uso), mock.patch.object(rapido, "time", NS(monotonic=lambda: agora)):
            self.p.mostra()
        self.p.raiz.update_idletasks()
        return self.p.tela.prontas[self.p.tela.forma]

    def visiveis(self) -> set:
        return {nome for nome, w in self.p.tela.prontas.items() if w.aparece}

    def lido(self, dizer) -> str:
        return " ".join(dizer.get("1.0", "end").split())

    def fala_em(self, forma: str):
        t = self.p.tela.prontas
        return t["balão" if forma == "círculo" else forma].dizer

    # ------------------------------------------------------------------ formas
    def test_cada_tamanho_e_uma_janela_e_o_circulo_so_abre_balao_para_ler(self):
        for forma in FORMAS:
            self.na(forma)
            self.assertEqual(self.visiveis(), {forma})
            self.p.recebe("fala", MEDIA)
            self.na(forma)
            self.assertEqual(self.visiveis(), {forma, "balão"} if forma == "círculo" else {forma})
            self.p.recado_ate = 0.0
        self.na("círculo", ("ouvi", "Hiperglicemia e"), ("fazendo", "Hiperglicemia e acidose"))
        self.assertEqual(self.visiveis(), {"círculo"}, "enquanto a pessoa fala, o sinal basta")

    def test_nenhuma_fala_e_cortada(self):
        """Respostas longas já sumiram no meio uma vez."""
        for forma, fala in itertools.product(FORMAS, (MEDIA, LONGA)):
            w = self.na(forma, ("fala", fala))
            lido = self.lido(self.fala_em(forma))
            esperado = fala.removeprefix("Difícil. ") if forma == "anki" else fala
            self.assertEqual(lido, esperado, forma)
            janela = self.p.tela.prontas["balão"] if forma == "círculo" else w
            x0, y0, x1, y1 = janela.lugar
            self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= 1920 and y1 <= 1032, (forma, janela.lugar))

    def test_fala_comum_sai_na_letra_maior(self):
        for forma, letra in (("círculo", 28), ("regular", 28), ("grande", 46), ("anki", 52)):
            self.na(forma, ("fala", MEDIA))
            self.assertEqual(self.fala_em(forma).usada, letra, forma)

    def test_palavra_comprida_diminui_a_letra_em_vez_de_ser_cortada(self):
        for forma in FORMAS:
            self.na(forma, ("fala", "Faltou: esofagogastroduodenoscopia e colangiopancreatografia."))
            self.assertEqual(self.lido(self.fala_em(forma)), "Faltou: esofagogastroduodenoscopia e colangiopancreatografia.", forma)

    def test_os_lugares_de_fabrica_nao_cobrem_os_botoes_do_anki(self):
        for forma in FORMAS[:3]:
            self.na(forma)
            self.assertLessEqual(self.p.tela.onde[3], 1032 - 66, forma)

    def test_pausar_funciona_em_todas_as_formas_e_estados(self):
        for forma, estado in itertools.product(FORMAS, ("carregando", "ouvindo", "fazendo", "pergunta")):
            w = self.na(forma, (estado, "clicar em Enviar"))
            if forma == "círculo":
                evento(w, "<Button-1>", 1866, 912)
                evento(w, "<ButtonRelease-1>", 1868, 912)  # a mão treme
            else:
                evento(w.pausar)
            self.assertTrue(rapido.pausado.is_set(), (forma, estado))
            rapido.pausa(False)

    def test_a_pergunta_de_risco_nao_passa_batido(self):
        for forma in FORMAS:
            w = self.na(forma, ("pergunta", "clicar em “Enviar”"))
            dizer = self.fala_em(forma)
            self.assertIn("licar em “Enviar”", self.lido(dizer))
            self.assertIn("Um toque no Ctrl = sim", self.lido(dizer))
            self.assertEqual(dizer["bg"], visual.AMARELO, forma)
            if forma == "anki":
                self.assertEqual((w.titulo["text"], self.lido(dizer).count("Autoriza?")), ("Autoriza?", 0), "uma vez só")
        rapido.livre.set()
        for forma in FORMAS[1:]:
            self.assertEqual(self.na(forma, ("ouvindo", ""))["bg"], visual.VINHO, "permissão total")

    def test_nenhuma_janela_toma_o_foco_nem_sai_nas_capturas(self):
        """E, na hora do clique da IA, todas deixam passar."""
        for forma in FORMAS:
            self.na(forma, ("fala", MEDIA))
        self.p.tela.pronta("gaveta"), self.p.tela.pronta("tamanhos")
        self.p.abre_ajustes()
        u32, captura = visual._u32, ctypes.c_ulong()
        self.assertEqual(len(visual.alcas), 8, "as 4 formas, o balão, a gaveta, os tamanhos e a engrenagem")
        for h in visual.alcas:
            u32.GetWindowDisplayAffinity(ctypes.c_void_p(h), ctypes.byref(captura))
            self.assertEqual((captura.value, u32.GetWindowLongW(h, -20) & 0x08000080), (0x11, 0x08000080))
        passa = lambda: {bool(u32.GetWindowLongW(h, -20) & 0x20) for h in visual.alcas}  # noqa: E731
        self.assertEqual(passa(), {False})
        self.p.sai_da_frente()
        self.assertEqual(passa(), {True})
        visual.atravessa_todas(False)

    # ------------------------------------------------------------------- mouse
    def test_puxar_o_circulo_muda_de_lugar_e_nao_pausa(self):
        w = self.na("círculo")
        for qual, x, y in (("<Button-1>", 1866, 912), ("<B1-Motion>", 1868, 913), ("<B1-Motion>", 1000, 500), ("<ButtonRelease-1>", 1000, 500)):
            evento(w, qual, x, y)
        self.assertFalse(rapido.pausado.is_set())
        self.assertEqual((self.p.tela.lugares["círculo"], self.guardou), ((1000, 500), [1]))
        self.na("círculo")
        self.assertEqual(self.p.tela.onde, (970, 470, 1030, 530))
        self.telas[:] = [(0, 0, 800, 600)]  # tela menor, ou o monitor de fora desligado
        self.na("círculo")
        self.assertLessEqual(self.p.tela.onde[2], 800)

    def test_puxar_a_barra(self):
        w = self.na("regular")
        for qual, x, y in (("<Button-1>", 700, 900), ("<B1-Motion>", 600, 400), ("<ButtonRelease-1>", 600, 400)):
            evento(w.titulo, qual, x, y)
        antes = w.lugar
        self.na("regular")
        self.assertEqual((w.lugar[0] - antes[0], w.lugar[1] - antes[1], self.guardou), (-100, -500, [1]))
        base = w.lugar[3]
        self.na("regular", ("fala", MEDIA))
        self.assertTrue(w.lugar[3] == base and w.lugar[1] < antes[1] - 500, "com mais linhas, cresce para cima")

    def test_so_guarda_o_lugar_que_a_pessoa_escolheu(self):
        for forma in FORMAS:
            self.na(forma)
        self.assertEqual(self.p.tela.lugares, {}, "o de fábrica acompanha a tela, se ela mudar")
        self.telas[:] = [(0, 0, 2560, 1400)]
        w = self.na("regular")
        self.assertEqual((w.lugar[0] + w.lugar[2]) // 2, 1280)

    def test_passa_para_o_outro_monitor_e_nao_gruda_na_borda(self):
        self.telas[:] = [TELA, (1920, 0, 3840, 1032)]
        for forma, solto in (("regular", lambda w: w.titulo), ("círculo", lambda w: w)):
            w = self.na(forma)
            puxa = lambda de, ate, w=solto(w): [evento(w, q, *p) for q, p in (("<Button-1>", de), ("<B1-Motion>", ate), ("<ButtonRelease-1>", ate))]  # noqa: E731
            puxa((900, 900), (2300, 900))
            self.na(forma)
            self.assertGreaterEqual(self.p.tela.onde[0], 1920, forma)
            puxa((2300, 900), (9000, 900))  # muito além da borda
            self.na(forma)
            antes = self.p.tela.onde
            self.assertLessEqual(antes[2], 3840, forma)
            puxa((3000, 900), (2940, 900))
            self.na(forma)
            self.assertEqual(self.p.tela.onde[0], antes[0] - 60, "volta logo no primeiro puxão")

    def test_o_mouse_em_cima_abre_os_outros_botoes(self):
        self.na("círculo")
        self.mouse[0] = (1866, 912)
        self.na("círculo")
        self.assertEqual(self.visiveis(), {"círculo"}, "o mouse pode estar só de passagem")
        self.na("círculo", depois=0.2)
        self.assertEqual(self.visiveis(), {"círculo", "gaveta"})
        gaveta = self.p.tela.prontas["gaveta"]
        self.mouse[0] = (gaveta.lugar[0] + 20, gaveta.lugar[1] + 20)
        self.na("círculo", depois=3)
        self.assertIn("gaveta", self.visiveis(), "o mouse foi para os botões")
        self.mouse[0] = (5, 5)
        self.na("círculo", depois=3.3)
        self.assertIn("gaveta", self.visiveis())
        self.na("círculo", depois=3.8)
        self.assertEqual(self.visiveis(), {"círculo"})

    def test_com_fala_na_barra_os_botoes_vao_para_a_gaveta(self):
        w = self.na("regular")
        self.assertTrue(w.botoes["engrenagem"].place_info(), "sem nada a dizer, os botões ficam na barra")
        self.mouse[0] = (700, 940)
        self.na("regular", depois=0.0)
        self.na("regular", depois=0.2)
        self.assertEqual(self.visiveis(), {"regular"})
        self.na("regular", ("fala", MEDIA), depois=0.3)
        self.assertFalse(w.botoes["engrenagem"].place_info())
        self.assertEqual(self.visiveis(), {"regular", "gaveta"})

    def test_escolher_o_tamanho_pelo_botao(self):
        w = self.na("regular")
        evento(w.botoes["tamanho"])
        self.na("regular")
        self.assertIn("tamanhos", self.visiveis())
        evento(self.p.tela.prontas["tamanhos"].linhas["círculo"])
        self.assertEqual(rapido.tamanho, "círculo")
        self.na("círculo")
        self.assertEqual(self.visiveis(), {"círculo"})
        self.p.tela.escolhe()
        self.na("círculo", depois=1)
        self.assertIn("tamanhos", self.visiveis())
        self.na("círculo", depois=5)
        self.assertNotIn("tamanhos", self.visiveis(), "a pessoa foi embora sem escolher")

    def test_o_nome_do_botao_some_quando_a_janela_some(self):
        w = self.na("regular")
        x, y = w.lugar[0] + 470, w.lugar[1] + 30
        self.mouse[0] = (x, y)
        evento(w.botoes["raio"], "<Enter>")
        self.na("regular")
        self.assertIn("Modo rápido", w.apoio["text"])
        self.na("círculo")  # trocou de forma com o mouse em cima do botão: o Windows não avisa que ele saiu
        self.mouse[0] = (5, 5)
        self.na("regular")
        self.assertNotIn("Modo rápido", w.apoio["text"])

    def test_clicar_no_balao_dispensa(self):
        self.na("círculo", ("fala", MEDIA))
        evento(self.p.tela.prontas["balão"])
        self.na("círculo")
        self.assertEqual(self.visiveis(), {"círculo"})

    def test_a_engrenagem_abre_em_qualquer_forma_dentro_da_tela(self):
        for forma in FORMAS:
            w = self.na(forma)
            evento((w.botoes if forma != "círculo" else self.p.tela.pronta("gaveta").botoes)["engrenagem"])
            self.na(forma)
            a = self.p.ajustes
            self.assertTrue(a.aparece, forma)
            self.assertTrue(a.lugar[0] >= 0 and a.lugar[1] >= 0 and a.lugar[2] <= 1920 and a.lugar[3] <= 1032, (forma, a.lugar))
            self.p.abre_ajustes()
        with mock.patch.object(rapido, "liga_falas") as liga:
            evento(self.p.ajustes.falas)
            liga.assert_called_once_with(True)
        evento(self.p.ajustes.tamanhos["grande"])
        self.assertEqual(rapido.tamanho, "grande")

    # ----------------------------------------------------------- painel do Anki
    def test_no_painel_a_fala_fica_ate_a_proxima(self):
        w = self.na("anki", ("fazendo", "Hiperglicemia e acidose"), ("resposta", MEDIA), ("ouvindo", ""))
        self.assertEqual((w.nota["text"], self.lido(w.dizer), self.lido(w.ouvi)), ("Difícil", "Faltou a cetonemia, que fecha os três critérios.", "“Hiperglicemia e acidose”"))
        nova = w.dizer["fg"]
        self.na("anki", depois=60)
        self.assertEqual(self.lido(w.dizer), "Faltou a cetonemia, que fecha os três critérios.")
        self.assertNotEqual(w.dizer["fg"], nova, "mais apagada: já não é novidade")
        self.na("anki", ("fazendo", "Doença de Graves"), ("resposta", "Bom. Igual à resposta do cartão."), ("ouvindo", ""))
        self.assertEqual((w.nota["text"], self.lido(w.antes[0][1])), ("Bom", MEDIA), "a anterior desce")
        self.na("anki", ("ouvi", "Pancreatite aguda"))
        self.assertEqual((w.titulo["text"], w.apoio["text"], self.lido(w.ouvi)), ("Ouvindo", rapido.CONTINUE, "“Pancreatite aguda”"), "mostra o que está ouvindo")

    def test_painel_vazio_ensina_a_comecar(self):
        w = self.na("anki")
        self.assertIn("modo rápido", self.lido(w.dizer))
        rapido.ligeiro.set()
        self.na("anki")
        self.assertIn("“avalia as minhas respostas”", self.lido(w.dizer))
        with mock.patch.object(rapido.avalia, "combinado", lambda: ["corrige"]):
            self.na("anki")
            self.assertIn("Pode responder", self.lido(w.dizer))

    def test_ouvir_esta_fala_ou_todas(self):
        w = self.na("anki", ("resposta", "Bom. Certo."), ("resposta", MEDIA))
        with mock.patch.object(rapido, "voz", NS(diz=mock.Mock(), nome="Francisca")), mock.patch.object(rapido, "liga_falas") as liga:
            evento(w.ouvir)
            rapido.voz.diz.assert_called_once_with(MEDIA)
            evento(w.sempre)
            liga.assert_called_once_with(True)

    def test_com_outro_programa_na_frente_o_painel_da_lugar_ao_tamanho_de_antes(self):
        rapido.antes_do_anki = "círculo"
        self.na("anki")
        self.assertEqual(self.visiveis(), {"anki"})
        self.na("anki", em_uso=False, depois=2)
        self.assertEqual(self.visiveis(), {"círculo"})


if __name__ == "__main__":
    unittest.main()
