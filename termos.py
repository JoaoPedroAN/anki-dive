"""Conserta a grafia dos termos médicos que o reconhecedor ouviu certo e escreveu
errado: "aloperidol" -> "haloperidol", "mobits" -> "Mobitz".

Só mexe em palavra que o corretor do Windows diz que não existe, e só quando o
som é quase o mesmo de um termo de termos.txt. Palavra que existe nunca muda: a
pessoa pode ter errado, e trocar "hiper" por "hipo" seria corrigir a resposta
dela. Na dúvida entre dois termos, também não.
"""
import collections
import ctypes
import re
import threading
import unicodedata
from pathlib import Path

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT

LISTA = Path(__file__).resolve().parent / "termos.txt"
# Quanto o som pode diferir. Medido em 28/12/2026: com 0,09, 32 de 35 grafias erradas
# são consertadas e nenhum de 153 nomes fora da lista vira outro; com 0,2, 32 viravam.
LIMITE, CURTA, LONGA = 0.09, 0.05, 0.12  # CURTA: em palavra de menos de 7 sons; LONGA: de 13 ou mais
MENOR, FOLGA = 5, 0.06  # sons de uma palavra que vale consertar; distância mínima para o segundo colocado
# Começos que invertem o sentido (hiper e hipo, macro e micro, taqui e bradi...). Se o
# oposto também é um termo, só vale som idêntico: "hipoplotassemia" pode ter sido
# "hiperpotassemia", e a palavra torta diz isso a quem corrige; a certinha, não.
OPOSTOS = (("ipir", "ipu"), ("intra", "intir"), ("intra", "istra"), ("makru", "mikru"), ("supra", "infra"), ("taki", "bradi"), ("indu", "iktu"),
           ("abdu", "adu"), ("afir", "ifir"))  # fmt: skip
SENTIDO = tuple(dict.fromkeys(p for par in OPOSTOS for p in par))

# ------------------------------------------------------------------- o som
_SONS = tuple((re.compile(p), s) for p, s in (
    (r"ç", "s"), (r"ph", "f"), (r"th", "t"), (r"rh", "r"), (r"y", "i"), (r"w", "v"), (r"ch(?=[lnrt])", "k"), (r"s?ch|sh", "X"),
    (r"ck", "k"), (r"lh", "li"), (r"nh", "ni"), (r"xc(?=[ei])|[sx]c(?=[ei])", "s"), (r"cc(?=[ei])", "ks"), (r"c(?=[ei])", "s"), (r"c", "k"),
    (r"qu(?=[ei])|q", "k"), (r"gu(?=[ei])", "g"), (r"g(?=[ei])", "j"), (r"^ex(?=[aeiou])", "ez"), (r"^exs|x(?=[ptkf])", "s"), (r"x", "ks"), (r"h", ""),
    (r"(\w)\1+", r"\1"), (r"(?<=[aeiou])s(?=[aeiou])", "z"), (r"z$", "s"), (r"m(?=[^aeiou]|$)", "n"), (r"e", "i"), (r"o", "u"),
    (r"^i(?=s[^aiu])", ""), (r"(?<=[aiu])l(?=[^aiu]|$)", "u"), (r"(\w)\1+", r"\1"),
))  # fmt: skip


def som(palavra: str) -> str:
    """Como a palavra soa, sem as diferenças que só existem na escrita."""
    t = re.sub(r"ão$", "am", palavra.lower().replace("ss", "ç"))  # "ss" entre vogais não vira "z"
    t = "".join(c for c in unicodedata.normalize("NFD", t.replace("ç", "\0")) if not unicodedata.combining(c)).replace("\0", "ç")
    t = re.sub(r"[^a-zç]", "", t)
    for i, (padrao, novo) in enumerate(_SONS):
        t = padrao.sub(novo if i else "S", t)  # o "ç" e o "ss" ficam marcados até o "s" entre vogais passar
    return t.replace("S", "s")


_PARECIDAS = {frozenset(p) for p in ("pb", "td", "kg", "fv", "sz", "sX", "sj", "zj", "Xj", "mn", "lr", "lu", "iu", "ai", "au")}


def _troca(a: str, b: str) -> float:
    return 0.0 if a == b else 0.5 if frozenset((a, b)) in _PARECIDAS else 1.0


def distancia(a: str, b: str, limite: float = 1.0) -> float:
    """0 = soam igual; 1 = nada em comum. Letras que se confundem de ouvido (p e
    b, t e d) valem meia troca, e vogal a mais ou a menos também."""
    maior = max(len(a), len(b), 1)
    if abs(len(a) - len(b)) * 0.5 > limite * maior:
        return 1.0
    custa = lambda c: 0.5 if c in "aiu" else 1.0  # noqa: E731
    linha = [0.0]
    for c in b:
        linha.append(linha[-1] + custa(c))
    for x in a:
        nova = [linha[0] + custa(x)]
        for j, y in enumerate(b):
            nova.append(min(linha[j] + _troca(x, y), linha[j + 1] + custa(x), nova[j] + custa(y)))
        if min(nova) > limite * maior:
            return 1.0
        linha = nova
    return linha[-1] / maior


# ----------------------------------------------------------- o corretor do Windows
class _Erro(comtypes.IUnknown):
    _iid_ = GUID("{B7C82D61-FBE8-4B47-9B27-6C0D2E0DE0A3}")
    _methods_ = [COMMETHOD([], HRESULT, "Inicio", (["out"], ctypes.POINTER(ctypes.c_ulong))),
                 COMMETHOD([], HRESULT, "Tamanho", (["out"], ctypes.POINTER(ctypes.c_ulong)))]  # fmt: skip


class _Erros(comtypes.IUnknown):
    _iid_ = GUID("{803E3BD4-2828-4410-8290-418D1D73C762}")
    _methods_ = [COMMETHOD([], HRESULT, "Proximo", (["out"], ctypes.POINTER(ctypes.POINTER(_Erro))))]


class _Corretor(comtypes.IUnknown):
    _iid_ = GUID("{B6FD0B71-E2BC-4653-8D05-F197E412770B}")
    _methods_ = [COMMETHOD([], HRESULT, "Idioma", (["out"], ctypes.POINTER(ctypes.c_wchar_p))),
                 COMMETHOD([], HRESULT, "Confere", (["in"], ctypes.c_wchar_p), (["out"], ctypes.POINTER(ctypes.POINTER(_Erros))))]  # fmt: skip


class _Corretores(comtypes.IUnknown):
    _iid_ = GUID("{8E018A9D-2415-4677-BF08-794EA61F94BB}")
    _methods_ = [COMMETHOD([], HRESULT, "Idiomas"), COMMETHOD([], HRESULT, "Tem", (["in"], ctypes.c_wchar_p), (["out"], ctypes.POINTER(ctypes.c_int))),
                 COMMETHOD([], HRESULT, "Abre", (["in"], ctypes.c_wchar_p), (["out"], ctypes.POINTER(ctypes.POINTER(_Corretor))))]  # fmt: skip


_trava, _corretor = threading.Lock(), []


def desconhecidas(texto: str) -> set[str]:
    """As palavras que não existem em português, segundo o Windows. Só fica
    neste computador. Vazio se ele não tiver o dicionário."""
    ctypes.windll.ole32.CoInitializeEx(None, 0)
    with _trava:
        if not _corretor:
            fabrica = comtypes.CoCreateInstance(GUID("{7AB36653-1796-484B-BDFA-E74F1DB7C1DC}"), _Corretores)
            _corretor.append(fabrica.Abre("pt-BR") if fabrica.Tem("pt-BR") else None)
        if _corretor[0] is None:
            return set()
        erros, achadas = _corretor[0].Confere(texto), set()
        while erro := erros.Proximo():
            achadas.add(texto[erro.Inicio() : erro.Inicio() + erro.Tamanho()].lower())
    return achadas


# ------------------------------------------------------------------ o conserto
class Termos:
    def __init__(self, palavras):
        self.certas = {p.lower() for p in palavras}
        self.sons = collections.defaultdict(list)  # som -> palavras
        self.pares = collections.defaultdict(set)  # duas letras seguidas do som -> sons que as têm
        for p in palavras:
            self.sons[som(p)].append(p)
        for s in self.sons:
            for i in range(len(s) - 1):
                self.pares[s[i : i + 2]].add(s)

    def acha(self, ouvido: str) -> tuple[str, float]:
        """O termo que soa como o que foi ouvido, ou ("", 1.0)."""
        s = som(ouvido)
        if len(s) < MENOR:
            return "", 1.0
        limite = CURTA if len(s) < 7 else LIMITE if len(s) < 13 else LONGA
        votos = collections.Counter(t for i in range(len(s) - 1) for t in self.pares.get(s[i : i + 2], ()))
        perto = sorted((distancia(s, t, limite), t) for t, n in votos.most_common(40) if n * 3 >= len(s) - 1)
        perto = [(d, t) for d, t in perto if d <= limite]
        if not perto or any(perto[0][1].startswith(c) and not s.startswith(c) for c in SENTIDO) or perto[0][0] and self._tem_oposto(perto[0][1]):
            return "", 1.0
        # Dois termos quase empatados e diferentes de verdade: não dá para saber.
        if perto[0][0] and any(d < perto[0][0] + FOLGA and t[:5] != perto[0][1][:5] for d, t in perto[1:]):
            return "", 1.0
        return self.sons[perto[0][1]][0], perto[0][0]

    def _tem_oposto(self, s: str) -> bool:
        return any(s.startswith(a) and b + s[len(a) :] in self.sons for par in OPOSTOS for a, b in (par, par[::-1]))


_termos: list[Termos] = []
_PALAVRA = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


def carrega() -> Termos:
    if not _termos:
        linhas = LISTA.read_text("utf-8-sig").splitlines() if LISTA.exists() else []
        _termos.append(Termos(dict.fromkeys(p for li in linhas if not li.startswith("#") for p in li.split())))
    return _termos[0]


def corrige(texto: str) -> str:
    """O texto com os termos médicos escritos do jeito certo."""
    termos, achados = carrega(), list(_PALAVRA.finditer(texto))
    # Sigla toda em maiúsculas o corretor deixa passar: "MOBITS" precisa ir em minúsculas.
    ruins = {p for p in desconhecidas(texto.lower()) if p not in termos.certas} if achados else set()
    trocas, livre = [], 0  # livre: a primeira palavra que ainda não entrou em nenhuma troca
    for k in (k for k, m in enumerate(achados) if m[0].lower() in ruins):
        opcoes = []
        for n in range(1, 5):  # "é sudativo" era uma palavra só
            for i in range(max(livre, k - n + 1), min(k, len(achados) - n) + 1):
                grupo = achados[i : i + n]
                if texto[grupo[0].start() : grupo[-1].end()].split() == [m[0] for m in grupo]:  # nada além de espaço entre elas
                    termo, d = termos.acha("".join(m[0] for m in grupo))
                    # "E cita a Loprão" no começo da frase é escitalopram, e não "e citalopram".
                    junto = n > 1 and som(grupo[0][0]) == "i" and texto[: grupo[0].start()].rstrip()[-1:] in ("", ".", "!", "?")
                    opcoes += [(d + 0.005 * n - 0.01 * junto, termo, grupo, i + n)] if termo else []
        if opcoes:
            _, termo, grupo, livre = min(opcoes, key=lambda o: o[0])
            inicio = grupo[0].start()
            maiuscula = termo[0].isupper() or grupo[0][0][0].isupper() and (not inicio or texto[:inicio].rstrip()[-1:] in ".!?")
            trocas.append((inicio, grupo[-1].end(), termo[0].upper() + termo[1:] if maiuscula else termo))
    for inicio, fim, termo in reversed(trocas):
        texto = texto[:inicio] + termo + texto[fim:]
    return texto
