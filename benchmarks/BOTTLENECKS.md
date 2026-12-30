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

## Antes e depois
`python benchmarks/alterna.py PASTA_ANTES PASTA_DEPOIS 3 tudo antes-alternado depois`, em 29/12/2026 às 22h55: 3 voltas de cada versão, alternadas, com o computador quieto. Mediana e faixa. Comandos (6 de 6), notas (3 de 3) e textos iguais nas duas.

| Medida | Antes | Depois | Ganho |
|---|---|---|---|
| Do clique até a janela aparecer | 2,90 s (2,87 a 2,95) | 0,65 s (0,64 a 0,67) | 4,5 vezes menos |
| Do clique até ouvir | 3,59 s (3,49 a 3,74) | 2,27 s (2,23 a 2,32) | 1,6 vez menos |
| Da fala ao comando feito | 0,401 s (0,386 a 0,402) | 0,258 s (0,257 a 0,258) | 1,6 vez menos |
| Da fala ao comando, pior caso | 0,449 s (0,448 a 0,481) | 0,290 s (0,258 a 0,290) | 1,6 vez menos |
| Processador ouvindo, regular | 19,8% de um núcleo (18,7 a 20,3) | 3,6% (3,1 a 8,3) | 5,4 vezes menos |
| Processador ouvindo, círculo | 18,2% (15,6 a 20,8) | 4,7% (4,2 a 5,7) | 3,9 vezes menos |
| Processador ouvindo, painel do Anki | 21,9% (20,3 a 22,4) | 6,8% (5,7 a 7,3) | 3,2 vezes menos |
| Fotos da tela por segundo, só ouvindo | 4 | 0 | |
| Memória própria (reservada) | 373 MB (373 a 374) | 110 MB (110 a 111) | 3,4 vezes menos |
| Memória em uso | 530 MB (530 a 531) | 501 MB (500 a 502) | 6% menos |
| Módulos do Python abertos | 926 | 578 | 1,6 vez menos |

- **Sem diferença:** cartões (0,96 s até perguntar à IA, 1,5 s até virar, 2,0 s da virada à nota), processador na pausa (0,5%), texto enviado à IA e tempo da transcrição em si (o código dela não mudou).
- **Não houve ganho de 10 vezes.** O maior foi o do processador. Na tela de verdade ele deve ser maior do que aqui, porque a foto de mentira custa bem menos que os 103 ms da real; isso é conta, não medida.
- **O que custa:** a primeira foto de um pedido agora é tirada na hora. Na tela de verdade, 77 ms (mediana de 9; a primeira de todas, 354), enquanto a lista de botões é lida.
- O que sobra na abertura são os módulos (o Python só carrega um por vez) e o modelo de voz.

## Depois do desenho novo
`python benchmarks/alterna.py PASTA_ANTES PASTA_DEPOIS 3 tudo antes-redesenho depois-redesenho`, em 30/12/2026 às 18h59, na tomada, com o navegador aberto. Comandos, notas e textos iguais nas duas.

| Medida | antes-redesenho (3 vezes) | depois-redesenho (3 vezes) | Ganho |
|---|---|---|---|
| Abrir: até a janela aparecer, s | 0.75 (0.74 a 0.99) | 0.80 (0.59 a 0.82) | +6% (dentro da variação) |
| Abrir: até ouvir, s | 2.88 (2.87 a 3.38) | 3.01 (2.83 a 3.16) | +4% (dentro da variação) |
| Da fala ao comando feito, s | 0.290 (0.289 a 0.321) | 0.306 (0.289 a 0.402) | +6% (dentro da variação) |
| Da fala ao comando, pior caso, s | 0.353 (0.353 a 0.419) | 0.417 (0.291 a 1.954) | +18% (dentro da variação) |
| Cartão: da fala à pergunta para a IA, s | 0.965 (0.964 a 0.969) | 0.966 (0.964 a 0.970) | +0% (dentro da variação) |
| Cartão: da fala até virar, s | 1.520 (1.519 a 1.520) | 1.528 (1.505 a 1.529) | +1% (dentro da variação) |
| Cartão: da virada à nota, s | 2.017 (2.002 a 2.026) | 2.017 (2.011 a 2.018) | -0% (dentro da variação) |
| Cartão: texto enviado à IA, bytes | 1498 (1498 a 1500) | 1498 (1498 a 1500) | sem diferença |
| Transcrever uma fala curta, ms | 264 (202 a 269) | 215 (207 a 275) | -19% (dentro da variação) |
| Transcrever uma fala longa, ms | 2007 (1754 a 2636) | 1999 (1743 a 3082) | -0% (dentro da variação) |
| Processador ouvindo, regular, % de um núcleo | 3.6 (3.1 a 6.2) | 4.2 (3.1 a 5.2) | +14% (dentro da variação) |
| Processador ouvindo, círculo, % de um núcleo | 5.2 (3.6 a 6.2) | 5.2 (2.6 a 5.7) | +0% (dentro da variação) |
| Processador ouvindo, painel, % de um núcleo | 5.2 (4.7 a 5.7) | 5.7 (5.7 a 6.8) | +10% (dentro da variação) |
| Processador na pausa, % de um núcleo | 0.5 (0.5 a 1.0) | 0.5 (0.5 a 2.1) | -0% (dentro da variação) |
| Fotos da tela por segundo, só ouvindo | 0.0 (0.0 a 0.0) | 0.0 (0.0 a 0.0) | sem diferença |
| Memória própria, MB | 111 (111 a 111) | 115 (115 a 116) | +4% |
| Memória em uso, MB | 501 (500 a 501) | 509 (509 a 511) | +2% |
| Módulos do Python abertos | 578 (578 a 578) | 582 (582 a 582) | +1% |

- Tempos e processador ficaram dentro da variação. A memória própria subiu 4 MB, porque cada janela guarda a própria imagem, e há 4 módulos a mais, os arquivos novos.
- Foi a terceira rodada. A primeira, às 18h01, não vale: a bateria estava no fim e o notebook hibernou logo depois (painel ouvindo: 7,3% para 10,4%). A segunda deu a janela em 0,82 s contra 0,74. Os arquivos das outras formas passaram então a ser importados só no uso, e 40 aberturas alternadas, em duas séries, não confirmaram piora: diferença mediana de +0,06 s na primeira, metade dela no arranque do Python, e de -0,02 s na segunda.

## O que foi feito (29/12/2026)
Cada linha é um commit, com todos os testes passando nele. As medidas desta tabela são de uma mudança por vez, alternando a versão de antes e a de depois, com o computador ocupado por outros testes: valem pela comparação, não pelo número absoluto. A medida do programa inteiro, com o computador quieto, está em "Antes e depois".

| # | Mudança | Medida própria (mediana e faixa) |
|---|---|---|
| 1 | A tela só é fotografada quando um pedido vai para a IA | só ouvindo: 34,4% de um núcleo (24,2 a 49,6) para 7,0% (3,9 a 8,6); de 4 para 0 fotos por segundo |
| 1 | Os botões da janela são lidos junto com a primeira foto | do pedido até a IA: 154 ms antes de tudo, 245 só com a mudança de cima, 161 com as duas |
| 2 | A janela aparece antes de o programa carregar | janela: 3,21 s (3,06 a 4,50) para 1,29 (1,17 a 4,01); "Ouvindo" empata |
| 3 | O servidor das ferramentas só é importado com o Claude ou o Antigravity | "Ouvindo": 5,74 s (4,39 a 7,81) para 4,74 (3,45 a 6,39) |
| 4 | O atalho chama o programa sem passar pelo PowerShell | do clique ao Python: 0,53 s (0,48 a 0,63) para 0,11 (0,09 a 0,13) |
| 6 | O numpy deixa de reservar memória para 8 linhas de execução | memória própria do import: 246 para 11 MB (reservada, não ocupada) |
| 7 | Em fala de até 2,5 s, a transcrição começa com 0,1 s de silêncio | do fim da fala ao comando entendido: 0,46 s (0,37 a 0,57) para 0,33 (0,25 a 0,47). Ações certas em 300 falas: 263 para 264 |
| 8 | O dono da janela é perguntado ao Windows uma vez, e não a cada olhada | 283 para 18 µs, 20 vezes por segundo |
| 8 | Os botões do Anki são lidos só no rodapé da janela | leitura: 23,5 para 5,5 ms; apertar "bom": 132 para 95 ms |
| 9 | O movimento do mouse não acorda o programa enquanto ele só ouve | com o mouse andando: 6,1% de um núcleo (5,5 a 9,0) para 1,8% (1,8 a 2,5) |

## O que foi tentado e não entrou
- **Fala longa transcrita em partes** (a espera no fim cairia de 2,74 para 1,17 s em falas de mais de 20 s): em 115 falas errou 211 palavras, contra 197 da fala inteira. Com as partes sobrepostas e emendadas por uma palavra igual, 145 contra 138 em 74 falas. Mais rápido e menos certo não serve.
- **Modelo de voz carregado ao mesmo tempo que os módulos** (gargalo 5): "Ouvindo" foi de 4,20 para 4,47 s em 7 voltas. A leitura do arquivo e os imports disputam o mesmo computador.
- **Detector de fala adiantado e carga em outra linha de execução:** pareceram piores, em poucas voltas. Indício, não prova.
- **`pythonw` no atalho:** 0,04 s mais rápido, mas os comandos do Codex abririam janelas pretas.
- **Mais ou menos linhas de execução na transcrição:** 4 continua o melhor número para falas curtas.
- **Vigiar a troca do cartão depois da tecla:** uns 40 ms a menos em um fluxo de quase 2 s. Não paga a complexidade em volta do botão que dá a nota.
- **Reaproveitar a conexão com o AnkiMCP:** 2 ms, e uma conexão que morre no meio poderia repetir o "desfazer".
