"""O que o programa oficial de cada assinatura informa: quanto já foi usado e quais
modelos ela oferece.

Cada programa responde com o login da pessoa. Nenhum modelo é chamado e nenhuma senha
ou token é lido aqui.
"""
import json
import re
import subprocess
import threading
from dataclasses import dataclass

from freefall.providers import chatgpt

import agentes
import confianca
import modelos
import motores

ESPERA_S = 25


@dataclass(frozen=True)
class Uso:
    cinco_horas: int | None = None
    semana: int | None = None

    def __str__(self) -> str:
        mostra = lambda n: "?" if n is None else f"{n}%"  # noqa: E731
        return f"{mostra(self.cinco_horas)} em 5 h  ·  {mostra(self.semana)} na semana"


def _roda(argv: list[str], pasta: str, entrada: str = "") -> str:
    onde = agentes.PASTA / pasta
    onde.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        argv, cwd=onde, env=chatgpt.child_env(argv[0]), capture_output=True, timeout=ESPERA_S, input=entrada.encode(),
        creationflags=agentes.SEM_JANELA,
    ).stdout.decode("utf-8", "replace")  # fmt: skip


def _ao_codex(pergunta: dict) -> dict:
    """A resposta do programa do ChatGPT. {} se ele fechar ou demorar."""
    argv = motores.comando_chatgpt()
    p = subprocess.Popen(
        argv, env=chatgpt.child_env(argv[0]), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=agentes.SEM_JANELA,
    )  # fmt: skip
    prazo = threading.Timer(ESPERA_S, p.kill)
    prazo.start()
    try:
        cliente = {"clientInfo": {"name": "freefall", "title": "Freefall", "version": "1"}}
        for m in ({"id": 1, "method": "initialize", "params": cliente}, {"method": "initialized"}, {"id": 2, **pergunta}):
            p.stdin.write((json.dumps(m) + "\n").encode())
        p.stdin.flush()
        for linha in p.stdout:
            if (r := json.loads(linha)).get("id") == 2:
                return r.get("result") or {}
        return {}
    finally:
        prazo.cancel()
        p.kill()


def _chatgpt() -> Uso:
    return le_chatgpt(_ao_codex({"method": "account/rateLimits/read"}))


def le_chatgpt(r: dict) -> Uso:
    janelas = [j for j in (r.get("rateLimits") or {}).values() if isinstance(j, dict) and "usedPercent" in j]
    por = {j.get("windowDurationMins"): round(j["usedPercent"]) for j in janelas}
    return Uso(por.get(300), por.get(10080))


def _claude() -> Uso:
    exe = confianca.acha("claude.exe")
    texto = _roda([exe, "-p", "/usage", "--model", "haiku", "--output-format", "json", "--setting-sources", "",
                   "--strict-mcp-config", "--tools", "", "--no-session-persistence"], "claude-workdir")  # fmt: skip
    return le_claude(json.loads(texto).get("result") or "")


def le_claude(texto: str) -> Uso:
    acha = lambda nome: (m := re.search(nome + r"[^:\n]*: *(\d+)% used", texto)) and int(m[1])  # noqa: E731
    return Uso(acha("Current session"), acha(r"Current week \(all models\)") if "all models" in texto else acha("Current week"))


def _antigravity() -> Uso:
    return le_antigravity(json.loads(_roda([confianca.acha("agy.exe"), "usage", "--json"], "antigravity-workdir")))


def le_antigravity(r: dict) -> Uso:
    grupos = ((r.get("command") or {}).get("data") or {}).get("groups") or []
    resta = {b.get("id"): b.get("remaining_fraction") for g in grupos for b in g.get("buckets") or []}
    usado = lambda b: None if resta.get(b) is None else round(100 * (1 - resta[b]))  # noqa: E731
    return Uso(usado("gemini-5h"), usado("gemini-weekly"))


FONTES = {"chatgpt": _chatgpt, "claude-code": _claude, "antigravity": _antigravity}


def consulta(empresas, ao_saber) -> None:
    """Pergunta a todas ao mesmo tempo. `ao_saber(empresa, texto)`."""

    def uma(empresa: str) -> None:
        try:
            uso = FONTES[empresa]()
            texto = str(uso) if uso != Uso() else "não informou"
        except Exception as erro:
            print(f"consumo de {empresa}: {erro!r}"[:300])
            texto = "não consegui ler"
        ao_saber(empresa, texto)

    for e in empresas:
        if e in FONTES:
            threading.Thread(target=uma, args=(e,), daemon=True).start()


# --------------------------------------------------------------- modelos
def _do_claude() -> str:
    argv = [confianca.acha("claude.exe"), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence"]  # fmt: skip
    return _roda(argv, "claude-workdir", '{"type": "control_request", "request_id": "1", "request": {"subtype": "initialize"}}\n')


MODELOS = {
    "chatgpt": lambda: modelos.le_chatgpt(_ao_codex({"method": "model/list", "params": {}})),
    "claude-code": lambda: modelos.le_claude(_do_claude()),
    "antigravity": lambda: modelos.le_antigravity(_roda([confianca.acha("agy.exe"), "models"], "antigravity-workdir")),
}


def consulta_modelos(empresas, ao_saber) -> None:
    """Uma de cada vez, para não pesar no computador. `ao_saber()` a cada lista nova."""

    def pede() -> None:
        for e in empresas:
            try:
                if modelos.guarda(e, MODELOS[e]()):
                    ao_saber()
            except Exception as erro:
                print(f"modelos de {e}: {erro!r}"[:300])

    threading.Thread(target=pede, daemon=True).start()
