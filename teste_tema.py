"""Testes das cores: os dois modos completos, e o contraste de cada letra, ícone e sinal no desenho pronto. python teste_tema.py"""
import dataclasses
import itertools
import unittest
from unittest import mock

import barra
import circulo
import painel
import pintura
import pranchas
import tamanhos
import tema
import visual
from teste_visual import contraste


def cor(hexa: str) -> tuple:
    return tuple(int(hexa[i : i + 2], 16) for i in (1, 3, 5))


def tom(ponto: tuple) -> str:
    return "#%02x%02x%02x" % tuple(ponto[:3])


class Tema(unittest.TestCase):
    def setUp(self):
        self.addCleanup(tema.usa, "escuro")

    def test_os_dois_modos_tem_as_mesmas_pecas(self):
        """Uma nota, um estado ou um modo que só existisse em um deles derrubaria o pop-up ao trocar."""
        for campo in dataclasses.fields(tema.Tema):
            a, b = (getattr(t, campo.name) for t in (tema.ESCURO, tema.CLARO))
            self.assertIs(type(a), type(b), campo.name)
            if isinstance(a, dict):
                self.assertEqual(list(a), list(b), campo.name)
            if isinstance(a, tuple):
                self.assertEqual(len(a), len(b), campo.name)
        for t in tema.TEMAS.values():
            self.assertEqual(set(t.grandes), {"carregando", "ouvindo", "fazendo", "pausado", "erro"})
            self.assertTrue(set(t.cartoes) == set(t.cartoes_no_vinho) == {"", *t.notas})

    def test_trocar_e_nome_que_nao_existe(self):
        for nome in (None, "", "azul", 3, ["claro"], {"a": 1}):
            tema.usa("claro")
            tema.usa(nome)
            self.assertIs(tema.atual, tema.ESCURO, nome)
        tema.troca()
        self.assertIs(tema.atual, tema.CLARO)
        tema.troca()
        self.assertIs(tema.atual, tema.ESCURO)

    def test_cada_letra_e_cada_icone_se_destaca_do_fundo(self):
        """Mede no desenho pronto, sobre o ponto mais desfavorável embaixo de cada um. Texto de ler: 7 para 1. As outras letras: 4,5. Ícones: 3."""
        piores = {}

        def mede(im, letras):
            rgb = im.convert("RGB")
            for x, y, texto, familia, px, c in letras:
                caixa = max(0, x), max(0, y), min(im.width, x + pintura.mede(texto, familia, px)), min(im.height, y + pintura.alto(familia, px))
                pontos = rgb.crop(caixa).getextrema()
                t = tema.atual
                minimo = 3 if familia == pintura.ICONES else 7 if c in (t.texto, t.no_vinho, t.tinta) else 4.5
                chave = t.nome, "ícone" if familia == pintura.ICONES else "letra", c, minimo
                valor = min((contraste(c, tom([p[i] for p in pontos])), tom([p[i] for p in pontos])) for i in (0, 1))
                piores[chave] = min(piores.get(chave, (99, "", "")), (*valor, texto[:30]))

        with mock.patch.object(pintura, "escreve", mede):
            for nome in tema.TEMAS:
                tema.usa(nome)
                for desenha in pranchas.PRANCHAS.values():
                    desenha()
                for (c, *_), mouse in itertools.product(pranchas.CENAS.values(), visual.SECUNDARIOS):
                    if not c.texto:
                        for m in barra.BARRAS.values():
                            barra.desenha(c, m, mouse)
                        circulo.gaveta(c, mouse)
                        painel.desenha(c, 720, 500, mouse)
                for forma in visual.FORMAS:
                    tamanhos.desenha("regular", forma)
        self.piores = piores
        ruins = {chave: valor for chave, valor in piores.items() if valor[0] < chave[3]}
        self.assertEqual(ruins, {})
        self.assertGreater(len(piores), 40, "mediu de verdade")

    def test_cada_sinal_se_destaca_do_fundo(self):
        """Desenho que diz alguma coisa: 3 para 1, no vidro de cada janela em que aparece."""
        for t in tema.TEMAS.values():
            comuns = [t.regular, *t.grandes.values(), t.painel, t.disco]
            no_vinho = [t.total, t.painel_total]
            pares = {
                "ouvindo": (t.anel, comuns + no_vinho), "fazendo": (t.giro[:1], comuns + no_vinho), "carregando": (t.espera[:1], comuns + no_vinho),
                "pausado": ([t.mudo], comuns + no_vinho), "microfone": ([t.microfone], comuns + no_vinho), "aro da permissão total": ([t.aro_do_perigo], [*no_vinho, t.disco]),
                "lâmpada": (t.anel[1:], [t.botao, t.botao_no_vinho]), "placa": ([t.placa], [t.regular, t.grandes["erro"], t.painel, *no_vinho]),
                "miniatura": (t.miniatura[:2] + t.miniatura_escolhida[:1], [t.janela, t.realce]),
            }  # fmt: skip
            for nome, (cores, vidros) in pares.items():
                for c, v in itertools.product(cores, vidros):
                    self.assertGreaterEqual(contraste(c, v.corpo), 3, (t.nome, nome, c, v.corpo))
            _, miolo, fundo = t.miniatura_escolhida
            for dentro, fora in ((miolo, fundo or t.janela.corpo), *((t.na_voz, c) for c in t.voz), *((t.tinta, c) for c in t.ambar), ("#ffffff", t.placa), (t.no_selo, t.selo), (t.no_perigo, t.perigo)):
                self.assertGreaterEqual(contraste(dentro, fora), 3, (t.nome, dentro, fora))


if __name__ == "__main__":
    unittest.main()
