"""Os modelos de cada assinatura e quanto cada um pode pensar antes de agir.

Aqui só há nomes e regras. Quem pede a lista aos programas oficiais é uso.py; a última
resposta fica em modelos.json, para o painel abrir na hora.

A escolha é um texto só, guardado em motor.txt: "chatgpt:gpt-6.2-sol@high" é o Sol 6.2
pensando muito. Sem "@", ele pensa pouco. No Antigravity isso já faz parte do nome do
modelo: "antigravity:gemini-4-neon-high".
"""
import json
import re
import time
from dataclasses import astuple, dataclass
from pathlib import Path

from freefall.config import split_spec

ARQUIVO = Path(__file__).resolve().parent / "modelos.json"
UM_DIA_S = 86400
# Três de cada empresa, do mais leve ao mais forte: os que atendem por voz ("modelo
# mais forte") e os que aparecem enquanto não há lista. O primeiro é o padrão.
MODELOS = {
    "chatgpt": (("Luna", "gpt-6-luna"), ("Terra", "gpt-6.1-terra"), ("Astra", "gpt-6.3-astra")),
    "claude-code": (("Haiku", "haiku"), ("Sonnet", "sonnet"), ("Opus", "opus")),
    "antigravity": (("Hydrogen", "gemini-4-hydrogen-low"), ("Neon", "gemini-4-neon-low"), ("Carbon", "gemini-4-carbon-low")),
}  # fmt: skip
PADRAO = [f"{e}:{m[0][1]}" for e, m in MODELOS.items()]
# Quanto o modelo pensa antes de agir, do mais rápido ao mais demorado.
NIVEIS = {"low": "pouco", "medium": "médio", "high": "muito", "xhigh": "extra", "max": "máx."}
DEMORA = {"medium": 2, "high": 3, "xhigh": 4, "max": 4}  # quantas vezes mais esperar por ele
# As famílias, da mais leve à mais forte. A ordem das do Google é deduzida: ele não publica uma.
FORCA = {
    "chatgpt": ("luna", "terra", "sol", "astra"),
    "claude-code": ("haiku", "sonnet", "opus"),
    "antigravity": ("hydrogen", "helium", "neon", "carbon", "sonnet", "opus"),
}
# Fable: não vem no plano, o Claude cobra créditos à parte (visto em 29/12/2026).
# Orchestrator: divide a tarefa entre vários agentes; levou 10 s para uma frase.
FORA = re.compile(r"fable|orchestrator", re.I)


@dataclass(frozen=True)
class Modelo:
    id: str
    nome: str
    niveis: tuple[str, ...] = ("low",)


# ------------------------------------------------------------ a escolha
def separa(espec: str) -> tuple[str, str, str]:
    """(empresa, modelo, quanto pensa)."""
    empresa, id = split_spec(espec)
    if empresa == "antigravity":
        m = re.fullmatch(rf"(.+)-({'|'.join(NIVEIS)})", id)
        return (empresa, m[1], m[2]) if m else (empresa, id, "low")
    id, _, nivel = id.partition("@")
    return empresa, id, nivel if nivel in NIVEIS else "low"


def niveis(empresa: str, id: str) -> tuple[str, ...]:
    return next((m.niveis for m in lista[empresa] if m.id == id), tuple(NIVEIS))


def junta(empresa: str, id: str, nivel: str) -> str:
    """O contrário de `separa`. Se este modelo não pensa tanto, vale o mais próximo que ele tem."""
    ordem, tem = list(NIVEIS), niveis(empresa, id)
    nivel = next((n for n in reversed(ordem[: ordem.index(nivel) + 1]) if n in tem), tem[0])
    if empresa == "antigravity":
        return f"{empresa}:{id}-{nivel}"
    return f"{empresa}:{id}" + ("" if nivel == "low" else f"@{nivel}")


def demora(espec: str) -> int:
    """Quantas vezes mais tempo dar a este modelo, pelo quanto ele pensa."""
    return DEMORA.get(separa(espec)[2], 1)


def folga(espec: str) -> int:
    """O mesmo, contando que os mais fortes que o padrão também demoram mais."""
    empresa, id, _ = separa(espec)
    return demora(espec) * (1 if (empresa, id) in [separa(p)[:2] for p in PADRAO] else 3)


# ------------------------------------------------------------- os nomes
def apelido(oficial: str) -> str:
    """ "GPT-6.2-Sol" -> "Sol 6.2"; "Gemini Neon" -> "Neon"; "haiku" -> "Haiku"."""
    curto = re.sub(r"^(?:gpt|gemini|claude)[\s-]+", "", oficial, flags=re.I)
    m = re.fullmatch(r"(\d[\d.]*)[\s-]+(\D.*)", curto)
    curto = (f"{m[2]} {m[1]}" if m else curto).replace("-", " ")
    return curto[:1].upper() + curto[1:]


def nome(espec: str) -> str:
    """ "claude-code:opus@high" -> "Opus 5.6 (muito)" """
    empresa, id, nivel = separa(espec)
    curto = next((m.nome for m in lista.get(empresa, ()) if m.id == id), "") or apelido(id)
    return curto + ("" if nivel == "low" else f" ({NIVEIS[nivel]})")


def _partes(nome: str) -> tuple[str, list[int]]:
    """ "Opus 5.6" -> ("opus", [5, 6])"""
    familia, versao = re.fullmatch(r"(.*?)\s*([\d.]*)", nome).groups()
    return familia.lower(), [int(n) for n in versao.split(".") if n]


def colunas(empresa: str) -> tuple[list[Modelo], list[Modelo]]:
    """(atuais, anteriores), do mais leve ao mais forte. Atual é o mais novo de cada
    família. Família que não conheço vai para o fim, na ordem em que a empresa deu."""
    forca = list(dict.fromkeys([*FORCA[empresa], *(_partes(m.nome)[0] for m in lista[empresa])]))

    def ordem(m: Modelo):
        familia, versao = _partes(m.nome)
        return forca.index(familia), [*(-n for n in versao), 1]  # o 1 põe o 6.2 antes do 6

    atuais, anteriores, vistas = [], [], set()
    for m in sorted(lista[empresa], key=ordem):
        familia = _partes(m.nome)[0]
        (anteriores if familia in vistas else atuais).append(m)
        vistas.add(familia)
    return atuais, anteriores


# ------------------------------------------- o que cada programa responde
def _modelo(id: str, oficial: str, aceita) -> Modelo:
    return Modelo(id, apelido(oficial), tuple(n for n in NIVEIS if n in aceita) or ("low",))


def le_chatgpt(r: dict) -> list[Modelo]:
    """Só os que veem a tela. Os escondidos são de uso interno do Codex."""
    return [
        _modelo(m["model"], m.get("displayName") or m["model"], [n.get("reasoningEffort") for n in m.get("supportedReasoningEfforts") or []])
        for m in r.get("data") or []
        if not m.get("hidden") and "image" in m.get("inputModalities", ["image"])
    ]


def le_claude(texto: str) -> list[Modelo]:
    respostas = [json.loads(li) for li in texto.splitlines() if li.startswith("{")]
    achados = next((r["response"]["response"]["models"] for r in respostas if r.get("type") == "control_response"), [])
    return [
        _modelo(m["value"], m.get("displayName") or m["value"], m.get("supportedEffortLevels") or [])
        for m in achados
        if m["value"] != "default"  # é um dos outros, com outro nome
    ]


def le_antigravity(texto: str) -> list[Modelo]:
    achados: dict[str, tuple[str, list]] = {}
    for id, nivel, oficial in re.findall(rf"^(\S+)-({'|'.join(NIVEIS)})\t(.+?) \(", texto, re.M):
        achados.setdefault(id, (oficial, []))[1].append(nivel)
    return [_modelo(id, *dados) for id, dados in achados.items()]


# --------------------------------------------------------------- a lista
def de_fabrica() -> dict[str, list[Modelo]]:
    return {e: [Modelo(separa(f"{e}:{id}")[1], nome) for nome, id in m] for e, m in MODELOS.items()}


lista = de_fabrica()


def carrega() -> None:
    """A lista da última vez. Se o arquivo faltar ou estiver estragado, ficam os três de cada empresa."""
    try:
        guardada = json.loads(ARQUIVO.read_text("utf-8"))
        lista.update({e: [Modelo(id, nome, tuple(tem)) for id, nome, tem in guardada[e]] for e in lista if guardada.get(e)})
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def guarda(empresa: str, achados: list[Modelo]) -> bool:
    """A lista nova desta empresa. False se veio vazia: fica a que havia."""
    if achados := [m for m in achados if not FORA.search(m.nome)]:
        lista[empresa] = achados
        ARQUIVO.write_text(json.dumps({e: [astuple(m) for m in ms] for e, ms in lista.items()}, ensure_ascii=False, indent=1), "utf-8")
    return bool(achados)


def velha() -> bool:
    return not ARQUIVO.exists() or time.time() - ARQUIVO.stat().st_mtime > UM_DIA_S
