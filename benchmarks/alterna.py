"""Compara duas versões do programa, alternadas e uma de cada vez: assim a variação do computador cai igual nas duas.

    python benchmarks/alterna.py PASTA_ANTES PASTA_DEPOIS VEZES abrir|tudo [NOME_ANTES NOME_DEPOIS]

Cada pasta é uma cópia do repositório (`git worktree add PASTA COMMIT`) e é aberta pela bancada
dela mesma, porque a linha do atalho pode ter mudado entre as duas. "abrir" mede só a abertura, uns
10 s por vez. "tudo" leva 1 minuto por vez, guarda os resultados em PASTA_DEPOIS e mostra a tabela.
"""
import importlib.util
import json
import statistics as st
import sys
import tempfile
from pathlib import Path


def bancada(pasta: Path, nome: str):
    onde = importlib.util.spec_from_file_location(nome, pasta / "benchmarks" / "mede.py")
    modulo = importlib.util.module_from_spec(onde)
    onde.loader.exec_module(modulo)
    return modulo


def faixa(v: list) -> str:
    return f"{st.median(v):.2f} s ({min(v):.2f} a {max(v):.2f})"


def main() -> None:
    versoes, vezes, parte = [Path(p).resolve() for p in sys.argv[1:3]], int(sys.argv[3]), sys.argv[4]
    nomes = sys.argv[5:7] or ["antes-alternado", "depois"]
    bancadas, feitas = [bancada(p, f"mede{i}") for i, p in enumerate(versoes)], ([], [])
    with tempfile.TemporaryDirectory(prefix="alterna-", ignore_cleanup_errors=True) as pasta:
        copias = [Path(pasta) / str(i) for i in (0, 1)]
        for b, copia in zip(bancadas, copias):
            copia.mkdir()
            b.copia(copia)
            b.abre(copia, "abrir", 60)  # aquecimento
        for vez in range(vezes):
            for i in ((0, 1), (1, 0))[vez % 2]:
                feitas[i].append(bancadas[i].abre(copias[i], "abrir", 40)["abriu"] if parte == "abrir" else bancadas[i].uma_vez(copias[i]))
                print(f"vez {vez + 1}, {nomes[i]}", flush=True)
    if parte == "abrir":
        for medida in ("python", "janela", "ouvindo", "entende"):
            print(medida, *(faixa([f[medida] for f in lado]) for lado in feitas), sep=" | ")
        return
    for nome, lado in zip(nomes, feitas):
        (bancadas[1].RESULTADOS / f"{nome}.json").write_text(json.dumps(lado, ensure_ascii=False, indent=1), "utf-8")
    bancadas[1].compara(*nomes)


if __name__ == "__main__":
    main()
