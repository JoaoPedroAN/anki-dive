"""Transforma a fala em texto neste computador: nenhum som sai daqui.

Motor: Cohere Transcribe 2 Nano (licença Apache 2.0) na transcribe.cpp (MIT),
os mesmos arquivos que o BUA Dive baixa. Com ruído de sala errou 15% das
palavras, contra 25% do Parakeet, que fica de reserva se eles faltarem. O
idioma vai fixo em português: no automático, uma palavra solta pode virar
japonês. Frases em inglês continuam saindo em inglês.
"""
import ctypes as C
import hashlib
import os
import re
import shutil
import threading
import unicodedata
from pathlib import Path

import numpy as np

from freefall.audio import local_speech

import termos

RATE, FIOS = 16_000, 4
RESERVA = "parakeet:v3"
MODELO = "cohere-transcribe-2.0-nano-Q4_K_M.gguf"
ORIGEM = Path(os.environ.get("LOCALAPPDATA", "")) / "BUADive-Computer" / "voice-0.6"
PASTA = local_speech.models_root() / "cohere-transcribe-2-nano"
# Conferidos uma vez, ao trazer os arquivos: só estes, byte a byte.
ARQUIVOS = {
    MODELO: "96685bb54510d43e6cd7c729d02931a232466721cc4de3cec5d5d4f3438bcf81",
    "transcribe.dll": "5b6e946a852b995b1e2454c105bc418a5af30628e203d83e57ab4e6a55b852e7",
    "ggml.dll": "c2e0953c4ec01f71a0dfb991382d8c2d240a63ade24ec390d36dfb3319fe495a",
    "ggml-base.dll": "1b654f23ed4e0a931966564eae842cbc592baa99ff186abf3c1f79faa472ba9c",
    "ggml-cpu-alderlake.dll": "7f403f19221aec401ac729d56b92a2e81ed349dc5cd85e155dd07b1fe5f7f269",
    "ggml-cpu-haswell.dll": "45b56ae5547a86bb27ac4298fae6cb1a9444be6975fe99198192636b0ecd201e",
    "ggml-cpu-icelake.dll": "1c085e030e136b525521b595f98219a2704f9e93526b67de673016e2d40ae3ba",
    "ggml-cpu-x64.dll": "c636957d6b10291e8af897e33328534d5ae39fef4abbf5629da22143aa8de3eb",
}
# Nomes que o reconhecedor costuma escrever de outro jeito.
NOMES = tuple((re.compile(rf"\b(?:{p})\b", re.I), nome) for p, nome in (
    (r"cl(?:ou|o|au)de? cod(?:es?)?|claude coo\w+|cl[aá]udio code", "Claude Code"),
    (r"g[ie]t ?h[au]b|git rub", "GitHub"),
    (r"ankey|anky|anke|enki|anquis?|anquista|unki", "Anki"),
    (r"what'?s ?app|wat+s ?app", "WhatsApp"),
    (r"you tube", "YouTube"),
    (r"chat g\.? ?p\.? ?t|chat de pt", "ChatGPT"),
    (r"google (?:crom[eio]|chrom(?:es|ie|ing))", "Google Chrome"),
    (r"(?:b\. ?u\. ?a\.?|bu a|buy a|booyah|pui) dive", "BUA Dive"),
))  # fmt: skip

# Uma palavra solta e comprida às vezes sai com letras gregas no meio: "Hiperποτασimmία".
GREGAS = str.maketrans("αβγδεζηθικλμνξοπρσςτυφχψω", "abgdezitiklmnxoprsstifkso")
MISTURADA = re.compile(r"[Α-ώ]{2}|[a-zà-ÿ][Α-ώ]")  # "β" sozinho, "μg", "γGT" e "TNFα" ficam

# Em uma resposta longa, uma pausa já fez transcrever o começo. Na seguinte, o modelo refaz só os últimos VOLTA_S segundos
# dele e o trecho novo, e os dois textos se juntam em uma palavra igual nos dois. Sem voltar, erraria a palavra do corte.
PARTE_S, VOLTA_S, PERTO_S = 8.0, 4.0, 0.25

duracao = 0.0  # segundos da última gravação
falado = 0.0  # segundos em que havia mesmo voz nela
_vez, _motor = threading.Lock(), None
_comeco: tuple[bytes, list] = (b"", [])  # da última fala longa: o som até uma pausa, e as palavras dele (de, até, palavra)
_pausas = 0  # quantas vezes a pessoa mandou esquecer


class Carga(C.Structure):
    _fields_ = [("tamanho", C.c_uint64), ("onde", C.c_int), ("placa", C.c_void_p), ("sem_mapa", C.c_bool), ("so_dados", C.c_bool)]


class Sessao(C.Structure):
    _fields_ = [("tamanho", C.c_uint64), ("fios", C.c_int), ("tipo", C.c_int), ("contexto", C.c_int32)]


class Palavra(C.Structure):
    _fields_ = [("tamanho", C.c_uint64), ("de", C.c_int64), ("ate", C.c_int64), ("_1", C.c_int64), ("_2", C.c_int64), ("texto", C.c_char_p)]


class Pedido(C.Structure):
    _fields_ = [
        ("tamanho", C.c_uint64), ("tarefa", C.c_int), ("tempos", C.c_int), ("pontuacao", C.c_int), ("numeros", C.c_int),
        ("pessoas", C.c_int), ("idioma", C.c_char_p), ("idioma_final", C.c_char_p), ("marcas", C.c_bool), ("familia", C.c_void_p),
        ("rascunho", C.c_int32), ("vocabulario", C.c_void_p), ("n_vocabulario", C.c_int32), ("contexto", C.c_char_p),
        ("comeco", C.c_char_p), ("estilo", C.c_int),
    ]  # fmt: skip


def traz(origem: Path, pasta: Path, arquivos: dict[str, str]) -> None:
    """Põe na pasta os arquivos que faltam. São um segundo nome para os do BUA
    Dive: não ocupam mais espaço e continuam aqui se ele for desinstalado."""
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, certo in arquivos.items():
        if (pasta / nome).exists():
            continue
        with open(origem / nome, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != certo:
                raise OSError(f"{nome} não é o arquivo esperado")
        try:
            os.link(origem / nome, pasta / nome)
        except OSError:  # em outro disco
            shutil.copy2(origem / nome, pasta / nome)


class Cohere:
    def __init__(self, pasta: Path = PASTA):
        traz(ORIGEM, pasta, ARQUIVOS)
        self.dll = d = C.CDLL(str(pasta / "transcribe.dll"))
        d.transcribe_abi_struct_size.restype = C.c_size_t
        for i, tipo in enumerate((Carga, Sessao, Pedido)):
            if d.transcribe_abi_struct_size(i) != C.sizeof(tipo):
                raise OSError("esta versão da transcribe.dll não é a que eu conheço")
        self._calado = C.CFUNCTYPE(None, C.c_int, C.c_char_p, C.c_void_p)(lambda *a: None)
        d.transcribe_log_set.argtypes = [C.c_void_p, C.c_void_p]
        d.transcribe_log_set(C.cast(self._calado, C.c_void_p), None)
        d.transcribe_init_backends(os.fsencode(pasta))
        carga, sessao, self.h = Carga(), Sessao(), C.c_void_p()
        d.transcribe_model_load_params_init(C.byref(carga))
        d.transcribe_session_params_init(C.byref(sessao))
        carga.onde, sessao.fios = 1, FIOS  # processador: aqui, a placa de vídeo leva 4 vezes mais
        self._certo(d.transcribe_open(str(pasta / MODELO).encode(), C.byref(carga), C.byref(sessao), C.byref(self.h)))
        d.transcribe_full_text.restype = C.c_char_p
        d.transcribe_full_text.argtypes = [C.c_void_p]
        d.transcribe_run.argtypes = [C.c_void_p, C.c_void_p, C.c_int, C.c_void_p]
        d.transcribe_n_words.argtypes, d.transcribe_word_init.argtypes = [C.c_void_p], [C.c_void_p]
        d.transcribe_get_word.argtypes = [C.c_void_p, C.c_int, C.c_void_p]
        d.transcribe_word_init(C.byref(palavra := Palavra()))
        if palavra.tamanho != C.sizeof(Palavra):
            raise OSError("esta versão da transcribe.dll não é a que eu conheço")

    def _certo(self, codigo: int) -> None:
        if codigo:
            self.dll.transcribe_status_string.restype = C.c_char_p
            raise OSError(f"transcribe.dll: {self.dll.transcribe_status_string(codigo).decode()}")

    def ouve(self, onda: np.ndarray) -> str:
        pedido, onda = Pedido(), np.ascontiguousarray(onda, np.float32)
        self.dll.transcribe_run_params_init(C.byref(pedido))
        pedido.idioma = b"pt"
        self._certo(self.dll.transcribe_run(self.h, onda.ctypes.data, len(onda), C.byref(pedido)))
        return (self.dll.transcribe_full_text(self.h) or b"").decode("utf-8", "replace")


    def palavras(self) -> list[tuple[float, float, str]]:
        """As palavras do que ele acabou de ouvir: (segundo em que começa, em que acaba, palavra)."""
        achadas = []
        for i in range(self.dll.transcribe_n_words(self.h)):
            self.dll.transcribe_word_init(C.byref(p := Palavra()))
            self._certo(self.dll.transcribe_get_word(self.h, i, C.byref(p)))
            achadas.append((p.de / 1000, p.ate / 1000, p.texto.decode("utf-8", "replace")))
        return achadas


class Reserva:
    """O reconhecedor que já vem com o Freefall."""

    palavras = staticmethod(list)  # não diz quando cada uma foi dita: com ele a fala vai sempre inteira

    def __init__(self):
        local_speech._run(RESERVA, None)

    def ouve(self, onda: np.ndarray) -> str:
        return local_speech._run(RESERVA, (np.clip(onda, -1, 1) * 32767).astype(np.int16).tobytes(), RATE, "pt-BR")


def carrega() -> None:
    """Abre o motor de voz. Leva cerca de 1 s."""
    global _motor
    with _vez:
        if _motor is None:
            try:
                _motor = Cohere()
            except (OSError, AttributeError) as erro:
                print(f"ouvido: sem o Cohere ({erro!r}); uso o Parakeet")
                _motor = Reserva()
            grafia("pronto")  # abre a lista de termos e o corretor do Windows


def com_voz(onda: np.ndarray) -> float:
    """Quantos segundos têm som de voz, e não o silêncio das pontas."""
    quadros = onda[: len(onda) // 160 * 160].reshape(-1, 160)
    if not len(quadros):
        return 0.0
    forca = np.sqrt((quadros**2).mean(1))
    return 0.01 * int((forca > max(0.004, 0.08 * forca.max())).sum())


def emenda(velhas: list, novas: list, de: float, corte: float) -> list:
    """As palavras dos dois trechos, que se sobrepõem de `de` até `corte`: passa de um para o outro em uma palavra igual,
    dita no mesmo instante, o mais longe possível das duas beiradas. Vazio se não há nenhuma."""
    iguais = [(min(a - de, corte - b), i, j) for i, (a, b, velha) in enumerate(velhas) for j, (c, d, nova) in enumerate(novas)
              if abs(a - c) < PERTO_S and abs(b - d) < PERTO_S and b >= de and (letras := _so_letras(velha)) and letras == _so_letras(nova)]
    _, i, j = max(iguais, default=(0, 0, len(novas)))
    return velhas[:i] + novas[j:]


def _so_letras(palavra: str) -> str:
    return re.sub(r"\W", "", palavra).lower()


def _continua(pcm: bytes, onda: np.ndarray) -> list:
    """As palavras da fala, se ela é a continuação da que a última pausa fez transcrever. Vazio: tem de ir inteira."""
    som, velhas = _comeco
    if not velhas or not pcm.startswith(som):
        return []
    corte = len(som) // 2
    de = corte - int(VOLTA_S * RATE)
    _motor.ouve(onda[de:])
    return emenda(velhas, [(a + de / RATE, b + de / RATE, p) for a, b, p in _motor.palavras()], de / RATE, corte / RATE)


def esquece() -> None:
    """A pessoa pausou: nada do que ela disse fica guardado, nem o que o modelo ainda está ouvindo."""
    global _comeco, _pausas
    _pausas += 1
    _comeco = b"", []


def _latina(palavra: re.Match) -> str:
    if not MISTURADA.search(p := palavra[0]):
        return p
    solta = lambda c: unicodedata.normalize("NFD", c)[0] if "GREEK" in unicodedata.name(c, "") else c  # noqa: E731
    p = "".join(map(solta, p))
    return p.translate(GREGAS) if p[0] == p[0].lower() else p.lower().translate(GREGAS).capitalize()


def arruma(texto: str) -> str:
    """Sem aspas e parênteses em volta. "" se veio em outro alfabeto: é ruído."""
    texto = re.sub(r"[^\W\d_]+", _latina, " ".join(texto.split()).strip("\"'()[]«»“”‘’ "))
    nossas = lambda c: any(a in unicodedata.name(c, "") for a in ("LATIN", "GREEK", "MICRO", "ORDINAL"))  # noqa: E731
    if any(c.isalpha() and not nossas(c) for c in texto):
        return ""
    for errado, nome in NOMES:
        texto = errado.sub(nome, texto)
    return texto


def grafia(texto: str) -> str:
    """Os termos médicos escritos do jeito certo. Se o corretor falhar, fica como veio."""
    try:
        return termos.corrige(texto)
    except Exception as erro:
        print(f"ouvido: sem o corretor de termos ({erro!r})")
        return texto


def transcreve(pcm: bytes, rate: int = RATE) -> str:
    """O texto da fala, ou "" se foi só ruído."""
    global duracao, falado, _comeco
    carrega()
    onda = np.frombuffer(pcm[: len(pcm) // 2 * 2], np.int16).astype(np.float32) / 32768
    if rate != RATE and len(onda):
        onde = np.arange(int(len(onda) * RATE / rate)) * rate / RATE
        onda = np.interp(onde, np.arange(len(onda)), onda).astype(np.float32)
    if len(onda) < RATE // 10:
        return ""
    with _vez:
        duracao, falado, pausas = len(onda) / RATE, com_voz(onda), _pausas
        palavras = _continua(pcm, onda) if rate == RATE else []
        texto = " ".join(p for *_, p in palavras) or _motor.ouve(onda)
        novo = len(pcm) - (len(_comeco[0]) if palavras else 0)
        if rate == RATE and novo >= 2 * PARTE_S * RATE:
            _comeco = pcm, palavras or _motor.palavras()
        if pausas != _pausas:  # pausou enquanto o modelo ouvia
            _comeco = b"", []
    return grafia(arruma(texto))
