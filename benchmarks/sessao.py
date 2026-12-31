"""Resume tempos.csv: onde o tempo foi gasto na última sessão e se ela ficou mais lenta. Só números, nenhuma fala.

python benchmarks/sessao.py            a última sessão, ao lado das anteriores
python benchmarks/sessao.py 20261231   as sessões que começam assim
"""
import collections
import csv
import statistics as st
import sys
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / "tempos.csv"
ETAPAS = (("antes_s", "fechar e entender a fala"), ("ia_s", "IA e internet"), ("preparo_s", "foto e botões"), ("acoes_s", "cliques, digitação e autorização"))
FALHOU = ("error", "stopped", "timeout", "interrompido")
CAMINHOS = {"local": "sem IA", "nota": "nota rápida", "tela": "pela tela"}


def n(linha: dict, coluna: str) -> float:
    return float(linha.get(coluna) or 0)


def espera(linha: dict) -> float:
    return n(linha, "antes_s") + n(linha, "segundos")


def meio(valores) -> str:
    valores = list(valores)
    return f"{st.median(valores):.1f} s" if valores else "-"


def resumo(linhas: list[dict]) -> list[str]:
    bons = [li for li in linhas if li["fim"] not in FALHOU]
    if not bons:
        return ["nenhum pedido completo"]
    dito = [f"{len(linhas)} pedidos em {n(linhas[-1], 'aberto_min'):.0f} min, {len(linhas) - len(bons)} interrompidos ou com erro", "", "Da pessoa se calar até o resultado (mediana):"]
    for caminho, nome in CAMINHOS.items():
        if meus := [li for li in bons if li["caminho"] == caminho]:
            piores = sorted(map(espera, meus))[int(len(meus) * 0.9) :]
            dito.append(f"  {nome:<12} {len(meus):>4} pedidos  {meio(map(espera, meus)):>7}  (os 10% piores: {meio(piores)})")
    total = sum(map(espera, bons)) or 1
    dito += ["", "Onde o tempo foi:"]
    partes = [(sum(n(li, c) for li in bons), nome) for c, nome in ETAPAS]
    inteiros = [li for li in bons if li["caminho"] == "tela" and not n(li, "ia_s")]  # no ChatGPT com tela, as etapas não saem
    partes.append((sum(n(li, "segundos") for li in inteiros), "pela tela, sem divisão (IA, foto e cliques juntos)"))
    for valor, nome in sorted([*partes, (max(0.0, total - sum(v for v, _ in partes)), "resto (tempo para ver a resposta, botões do Anki)")], reverse=True):
        if valor:
            dito.append(f"  {100 * valor / total:>3.0f}%  {valor:>6.0f} s  {nome}")
    if mouse := sum(n(li, "mouse_s") for li in bons):
        dito.append(f"  (dentro disso, {mouse:.0f} s esperando a pessoa largar o mouse ou o teclado)")
    motivos = collections.Counter(li["motivo"] or "sem motivo" for li in bons if li["caminho"] == "tela")
    if motivos:
        dito += ["", "Por que foi pela tela: " + ", ".join(f"{m} ({q})" for m, q in motivos.most_common())]
    dito += ["", "Ficou mais lento? Começo e fim da sessão:"]
    for caminho in ("nota", "tela"):
        meus = [li for li in bons if li["caminho"] == caminho]
        if len(meus) >= 12:
            k = len(meus) // 3
            dito.append(f"  {CAMINHOS[caminho]:<12} {meio(map(espera, meus[:k]))} -> {meio(map(espera, meus[-k:]))}")
        else:
            dito.append(f"  {CAMINHOS[caminho]:<12} poucos pedidos para comparar ({len(meus)})")
    redes = [n(li, "rede_ms") for li in linhas if li.get("rede_ms")]
    if redes:
        dito.append(f"  internet: conexão em {st.median(redes):.0f} ms (pior {max(redes):.0f}); acima de uns 150 ms ela pesa")
    dito.append(f"  memória livre: {n(linhas[0], 'livre_mb'):.0f} -> {n(linhas[-1], 'livre_mb'):.0f} MB; pop-up: {n(linhas[0], 'pop_mb'):.0f} -> {n(linhas[-1], 'pop_mb'):.0f} MB")
    dito += ["", "Os mais lentos:"]
    for li in sorted(bons, key=espera, reverse=True)[:5]:
        dito.append(f"  {li['quando'][11:16]}  {espera(li):>5.1f} s  {CAMINHOS.get(li['caminho'], li['caminho'])}  {li['motivo']}")
    return dito


def main(comeca: str = "") -> int:
    if not ARQUIVO.exists():
        print("Ainda não há tempos.csv. A medição liga com um arquivo medir.txt na pasta do programa.")
        return 1
    sessoes = collections.defaultdict(list)
    with open(ARQUIVO, encoding="utf-8", newline="") as f:
        for li in csv.DictReader(f):
            sessoes[li["sessao"]].append(li)
    escolhidas = [s for s in sessoes if s.startswith(comeca)] if comeca else list(sessoes)[-1:]
    for s in escolhidas:
        print(f"\n=== {s[6:8]}/{s[4:6]}/{s[:4]} {s[9:11]}:{s[11:13]}", *resumo(sessoes[s]), sep="\n")
    print("\nSessões (nota rápida, pela tela, quantos pela tela):")
    for s, linhas in list(sessoes.items())[-10:]:
        nota, tela = ([espera(li) for li in linhas if li["caminho"] == c and li["fim"] not in FALHOU] for c in ("nota", "tela"))
        print(f"  {s[6:8]}/{s[4:6]} {s[9:11]}:{s[11:13]}  {meio(nota):>7}  {meio(tela):>7}  {len(tela)} de {len(linhas)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(*sys.argv[1:2]))
