# Gargalos, do maior para o menor (medidos em 29/12/2026, antes de mudar qualquer coisa)

Como foi medido: `python benchmarks/mede.py antes 3`, no notebook em uso (i5-1135G7, 8 GB, cerca de 0,7 GB livres), o programa aberto pela linha do atalho, em uma área de trabalho invisível, com microfone, tela, IA e Anki de mentira. Medianas de 3 voltas; entre parênteses, a faixa. O que tem "real" veio do uso de verdade, só dos números dos registros.

| # | Local no código | Custo medido | Causa provável | Ganho estimado | Risco |
|---|---|---|---|---|---|
| 1 | `Capturer` do Freefall, ligado por `cli.main` a cada escuta | 19% de um núcleo só ouvindo (17 a 23). Na tela de verdade, 103 ms de processador por foto, 4 por segundo: perto de 40% | a tela é fotografada sem parar, mesmo sem pedido nenhum | quase tudo | médio: a primeira foto de um pedido precisa existir e ser nova |
| 2 | `rapido.py`: tudo é importado antes de a janela existir | janela em 3,39 s (3,16 a 3,56), dos quais 2,4 s são importar 926 módulos | a janela só depende de `tkinter` e `PIL`, mas espera o resto | janela em cerca de 1 s | médio: ordem de abertura |
| 3 | `agentes.py`: `mcp.server`, `uvicorn`, `pydantic` | 1,04 s da abertura, 371 módulos, 24 MB | servidor que só o Claude e o Antigravity usam | 1 s a menos | baixo |
| 4 | Atalho: `conhost` + PowerShell | 0,75 s até o Python começar (0,68 a 1,02) e um PowerShell aberto o tempo todo (real: 57 MB) | só serve para abrir a chave do Gemini, quando ela é usada | 0,6 s e 57 MB | baixo: muda o atalho |
| 5 | Modelo de voz e Silero abertos depois da janela | 1 s entre a janela e "Ouvindo" | esperam os módulos, embora sejam código nativo, que roda em paralelo | até 1 s | baixo |
| 6 | `numpy` (biblioteca OpenBLAS) | 247 dos 374 MB de memória própria | reserva espaço para cálculos pesados em 8 linhas de execução; nada aqui usa | 220 MB (reservados, não ocupados: a folga real é menor) | baixo |
| 7 | `ouvido.py`: transcrição | 200 ms em fala curta (193 a 241); 1,76 s em 17 s de fala. Real: mediana de 0,21 s em 249 falas | o modelo em si | pequeno: número de linhas de execução, sobras de silêncio | baixo |
| 8 | `anki.py`: ler e apertar os botões | real: de 80 a 470 ms por botão | uma consulta ao Anki por propriedade de cada botão, várias vezes | metade | médio: é o que dá a nota |
| 9 | Vigia do mouse do Freefall | um aviso ao programa a cada movimento do mouse, também quando só ouve | serve para interromper tarefas, mas fica ligado sempre | pequeno | baixo |

## O que não vale mexer
- Da fala ao comando: 0,40 s. São 0,2 s de silêncio para saber que a fala parou, 0,18 s de transcrição e 0,02 s do resto. Só sobra o modelo de voz.
- Cartões: as esperas (1 s de silêncio, 0,6 s antes de virar, 1 a 2 s com a resposta na tela) são escolhas de uso, não lentidão.
- Resposta da IA (real, 29/12: mediana de 3,4 s por passo, 6,7 s no pior décimo) é da empresa. As etapas daqui somam 2 ms por comando.
- Pausado: 0,5% de um núcleo.
