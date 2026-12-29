"""Mede o programa inteiro, sempre do mesmo jeito: python benchmarks/mede.py NOME [vezes]

Cada vez leva cerca de um minuto e abre o programa três vezes, pela linha de comando do
atalho, em uma cópia do código e em uma área de trabalho invisível (veja palco/palco.py).
As medidas ficam em benchmarks/resultados/NOME.json, uma por vez.

    python benchmarks/mede.py antes 3
    python benchmarks/mede.py --compara antes depois
"""
import json
import os
import re
import shutil
import statistics as st
import sys
import tempfile
import time
from pathlib import Path

import win32con
import win32event
import win32gui
import win32process
import win32service

CODIGO = Path(__file__).resolve().parent.parent
RESULTADOS = Path(__file__).resolve().parent / "resultados"
VENV = next(p for p in (CODIGO / ".venv", Path(sys.executable).parent.parent) if (p / "Scripts" / "python.exe").exists())
MOTOR = "chatgpt:gpt-6-luna\n"  # nunca é chamado
# medida -> (nome, unidade, casas)
MEDIDAS = {
    "janela": ("Abrir: até a janela aparecer", "s", 2), "ouvindo": ("Abrir: até ouvir", "s", 2),
    "comando": ("Da fala ao comando feito", "s", 3), "comando_pior": ("Da fala ao comando, pior caso", "s", 3),
    "perguntou": ("Cartão: da fala à pergunta para a IA", "s", 3), "virou": ("Cartão: da fala até virar", "s", 3), "nota": ("Cartão: da virada à nota", "s", 3),
    "bytes": ("Cartão: texto enviado à IA", "bytes", 0), "curta": ("Transcrever uma fala curta", "ms", 0), "longa": ("Transcrever uma fala longa", "ms", 0),
    "cpu_regular": ("Processador ouvindo, regular", "% de um núcleo", 1), "cpu_circulo": ("Processador ouvindo, círculo", "% de um núcleo", 1),
    "cpu_painel": ("Processador ouvindo, painel", "% de um núcleo", 1), "cpu_pausado": ("Processador na pausa", "% de um núcleo", 1),
    "fotos": ("Fotos da tela por segundo, só ouvindo", "", 1), "privada": ("Memória própria", "MB", 0), "uso": ("Memória em uso", "MB", 0), "modulos": ("Módulos do Python abertos", "", 0),
}  # fmt: skip


def linha_do_atalho(pasta: Path) -> str:
    """A mesma do atalho da Área de Trabalho. "Real" aqui é seguro: o palco troca as mãos do programa."""
    return f'conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{pasta / "falar.ps1"}" -Real'


def copia(pasta: Path) -> None:
    """Só o código: as escolhas, a chave e os registros da pessoa ficam de fora."""
    for f in [*CODIGO.glob("*.py"), *CODIGO.glob("*.pyw"), CODIGO / "termos.txt"]:
        shutil.copy2(f, pasta)
    for sub in ("teste_audio", "benchmarks/palco"):
        shutil.copytree(CODIGO / sub, pasta / sub, ignore=shutil.ignore_patterns("__pycache__"))
    abre = (CODIGO / "falar.ps1").read_text("utf-8-sig")
    (pasta / "falar.ps1").write_text(abre.replace("$PSScriptRoot\\.venv", str(VENV)), "utf-8-sig")
    (pasta / "motor.txt").write_text(MOTOR, "utf-8")


def abre(pasta: Path, prova: str, limite: float) -> dict:
    """Abre o programa e devolve o que ele anotou, com os tempos contados do clique no atalho."""
    saida = pasta / f"saida-{time.time_ns()}.jsonl"
    tela = win32service.CreateDesktop("medicao_freefall", 0, win32con.MAXIMUM_ALLOWED, None)
    si = win32process.STARTUPINFO()
    si.lpDesktop = "winsta0\\medicao_freefall"
    ambiente = {**os.environ, "FREEFALL_PALCO": prova, "FREEFALL_PALCO_SAIDA": str(saida), "PYTHONPATH": str(pasta / "benchmarks" / "palco"),
                "FREEFALL_DATA_DIR": str(pasta / "dados"), "FREEFALL_RUNS_DIR": str(pasta / "dados")}  # fmt: skip
    clique, janela, fim = time.time(), None, None
    processo, fio, _, _ = win32process.CreateProcess(None, linha_do_atalho(pasta), None, None, False, win32con.CREATE_NO_WINDOW, ambiente, str(pasta), si)

    def ve(h, _):
        nonlocal janela
        if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h) == "TkTopLevel":
            janela = janela or time.time()
        return True

    while win32event.WaitForSingleObject(processo, 5) == win32event.WAIT_TIMEOUT:
        if janela is None:
            try:
                win32gui.EnumDesktopWindows(int(tela), ve, None)
            except win32gui.error:
                pass
        if time.time() - clique > limite:
            win32process.TerminateProcess(processo, 1)
            raise SystemExit(f"passou de {limite:.0f} s: {saida.read_text('utf-8') if saida.exists() else 'nem abriu'}")
    notas = [json.loads(li) for li in saida.read_text("utf-8").splitlines()] if saida.exists() else []
    if erros := [n["texto"] for n in notas if n["o_que"] == "erro"]:
        raise SystemExit(erros[0])
    if not notas or notas[-1]["o_que"] != "fim":
        raise SystemExit(f"o programa fechou antes da hora: {notas}\n{(pasta / 'ultimo.log').read_text('utf-8')[-1500:]}")
    fim = {n["o_que"]: n["quando"] - clique for n in notas if n["o_que"] in ("python", "ouvindo", "entende")}
    return {"abriu": {**fim, "janela": janela and janela - clique}, "notas": notas}


def uma_vez(pasta: Path) -> dict:
    voltas = [abre(pasta, "abrir", 40), abre(pasta, "abrir", 40), abre(pasta, "tudo", 110)]
    notas = voltas[-1]["notas"]
    de = lambda o: [n for n in notas if n["o_que"] == o]  # noqa: E731
    comandos, cartoes, parado = de("comando"), de("cartao"), {n["estado"]: n for n in de("parado")}
    mem, fala = de("memoria")[0], de("transcricao")[0]
    demoras = [n["demora"] for n in comandos if n["demora"]]
    med = lambda v: st.median(v) if v else None  # noqa: E731
    return {
        "janela": med([v["abriu"]["janela"] for v in voltas if v["abriu"]["janela"]]), "ouvindo": med([max(v["abriu"]["ouvindo"], v["abriu"]["entende"]) for v in voltas]),
        "comando": med(demoras), "comando_pior": max(demoras, default=None),
        "perguntou": med([n["perguntou"] for n in cartoes if n["perguntou"]]), "virou": med([n["virou"] for n in cartoes if n["virou"]]), "nota": med([n["nota"] for n in cartoes if n["nota"]]),
        "bytes": max((n["bytes"] for n in cartoes), default=0), "curta": 1000 * st.median(fala["curtas"]), "longa": 1000 * st.median(fala["longa"]),
        "cpu_regular": parado["ouvindo, regular"]["processador"], "cpu_circulo": parado["ouvindo, círculo"]["processador"],
        "cpu_painel": parado["ouvindo, painel"]["processador"], "cpu_pausado": parado["pausado"]["processador"],
        "fotos": parado["ouvindo, regular"]["fotos_por_s"], "privada": mem["privada_mb"], "uso": mem["uso_mb"], "modulos": mem["modulos"],
        # Conferência: se algo vier vazio ou errado, a velocidade não vale nada.
        "certo": {"comandos": f"{sum(n['certo'] for n in comandos)}/{len(comandos)}", "cartoes": f"{sum(n['certo'] for n in cartoes)}/{len(cartoes)}",
                  "idas_a_ia": sum(n["idas"] for n in cartoes), "palavras": fala["palavras"], "palavras_longa": fala["palavras_longa"], "textos": fala["textos"]},
        "partes": [v["abriu"] for v in voltas],
    }  # fmt: skip


def mostra(nome: str) -> dict:
    vezes = json.loads((RESULTADOS / f"{nome}.json").read_text("utf-8"))
    return {k: [v[k] for v in vezes if v.get(k) is not None] for k in MEDIDAS} | {"certo": [v["certo"] for v in vezes]}


def faixa(v: list, casas: int) -> str:
    return f"{st.median(v):.{casas}f} ({min(v):.{casas}f} a {max(v):.{casas}f})" if v else "-"


def compara(antes: str, depois: str) -> None:
    a, d = mostra(antes), mostra(depois)
    print(f"| Medida | {antes} ({len(a['certo'])} vezes) | {depois} ({len(d['certo'])} vezes) | Ganho |\n|---|---|---|---|")
    for k, (nome, unidade, casas) in MEDIDAS.items():
        if not a[k] or not d[k]:
            continue
        x, y = st.median(a[k]), st.median(d[k])
        separadas = max(d[k]) < min(a[k]) or min(d[k]) > max(a[k])
        ganho = "sem diferença" if x == y else (f"{x / y:.1f} vezes menos" if y and x / y >= 1.5 else f"{100 * (y - x) / x:+.0f}%" if x else "-") + ("" if separadas else " (dentro da variação)")
        print(f"| {nome}{', ' + unidade if unidade else ''} | {faixa(a[k], casas)} | {faixa(d[k], casas)} | {ganho} |")
    igual = {json.dumps({k: v for k, v in c.items()}, ensure_ascii=False) for c in [*a["certo"], *d["certo"]]}
    print("\nResultados iguais nas duas versões (comandos, notas e textos):", "sim" if len(igual) == 1 else "NÃO")
    if len(igual) > 1:
        print("\n".join(sorted(igual)))


def main() -> None:
    if sys.argv[1:2] == ["--compara"]:
        return compara(*sys.argv[2:4])
    nome, vezes = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
    RESULTADOS.mkdir(exist_ok=True)
    arquivo = RESULTADOS / f"{nome}.json"
    feitas = json.loads(arquivo.read_text("utf-8")) if arquivo.exists() else []
    with tempfile.TemporaryDirectory(prefix="medicao-", ignore_cleanup_errors=True) as pasta:
        copia(Path(pasta))
        abre(Path(pasta), "abrir", 60)  # aquecimento: compila o código e traz os arquivos para a memória
        for _ in range(vezes):
            inicio = time.time()
            feitas.append(uma_vez(Path(pasta)))
            arquivo.write_text(json.dumps(feitas, ensure_ascii=False, indent=1), "utf-8")
            r = feitas[-1]
            print(f"vez {len(feitas)}, {time.time() - inicio:.0f} s:", ", ".join(f"{k} {r[k]:.{MEDIDAS[k][2]}f}" for k in MEDIDAS if r.get(k) is not None), "|", {k: v for k, v in r["certo"].items() if k != "textos"}, flush=True)


if __name__ == "__main__":
    main()
