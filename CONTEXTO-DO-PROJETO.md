# Contexto do projeto

> Para quem for continuar, pessoa ou IA. O que o programa faz e como usar está em `LEIA-ME.md`; aqui ficam o caminho até aqui, as decisões e os cuidados. Atualizado em 29/12/2026.

## Estado
- Instalado e em uso todos os dias, em um notebook com Windows 11, 8 GB de memória (costuma ter perto de 1 GB livre) e tela de 1920 x 1080.
- 211 testes automáticos passando (134 + 44 + 27 + 6).
- Repositório privado no GitHub: `freefall-voz`. As cinco primeiras versões do histórico foram reconstruídas de cópias zip, porque o Git só entrou em 29/12/2026.

## Linha do tempo
| Data | O que entrou | O que motivou |
|---|---|---|
| 27/12 | Freefall 0.3.2 no Windows, voz, pop-up que já abre ouvindo, assinaturas no lugar da API | queria falar com o computador, sem confirmar cada comando e sem chave paga |
| 27/12 | modo rápido, comandos do Anki sem IA, leitura em voz alta, escolha de modelo, consumo do plano | queria mais velocidade e controle |
| 28/12 | motor de voz do BUA Dive, comandos sem IA para o Windows, permissão total, Fast separado, qualquer Ctrl | o reconhecimento errava muito, as confirmações atrapalhavam e o notebook só tem o Ctrl esquerdo |
| 28/12 | detector de fala para o microfone sem fio | o ruído amplificado prendia a gravação por até 20 s |
| 28/12 | espera das pausas, corretor de termos médicos, nota do cartão em uma ida à IA | respostas longas eram cortadas e a nota demorava |
| 29/12 | Pausar a qualquer momento e engrenagem com 26 modelos | o programa ouvia conversas com outras pessoas e já agia |

## Decisões da pessoa (não mudar sem perguntar)
- Usar as assinaturas (ChatGPT, Claude, Antigravity), não API paga.
- Nada que gaste mais do plano liga sozinho. O Fast do ChatGPT é chave separada, desligada em toda abertura, e nenhum modo mexe nele.
- O modo cuidadoso, que separa conversa de pedido, fica como está. A permissão total não pergunta nada, e nenhuma confirmação nova entra nela.
- Tecla única, sem combinação: Ctrl. Nada de Ctrl direito nem de teclas F, que pedem Fn no notebook.
- A pausa vale em qualquer estado, e o que ela cortou não volta sozinho nem vai para a IA depois.
- Voz de leitura natural (as do Edge); as antigas do Windows, não. A leitura começa desligada.
- Fala ignorada precisa dizer no pop-up o que faltou.

## Decisões técnicas
- O código do Freefall em `.venv` nunca é editado: as trocas são feitas na memória (`instala()` em `rapido.py`, `motores.py` e `microfone.py`). Se ele for atualizado, rodar todos os testes.
- Claude e Antigravity conduzem a tarefa pelo programa oficial, com duas ferramentas locais. Nenhum login ou token é lido ou copiado.
- Pedido simples não passa por IA (`atalhos.py`, `comandos.py`). Na dúvida, vai para a IA.
- A janela do pop-up nunca toma o foco, não aparece nas capturas de tela e só deixa o clique passar nos 0,3 s em volta de cada clique da IA.
- Claude em modo de tarefa usa pixels da captura de 1280; Gemini, uma grade de 0 a 1000.

## Como mexer sem atrapalhar
- O pop-up pode estar aberto e em uso. Não encerrar: trabalhar em outra cópia (`git worktree`), testar e só então trazer para esta pasta. A versão nova vale quando a pessoa fecha e abre.
- Nunca sobrescrever `motor.txt`, `ajustes.json` nem `chave.dat`: são as escolhas dela.
- Testes: `teste_rapido.py`, `teste_motores.py`, `teste_microfone.py` e `teste_voz.py`, cada um com `.venv\Scripts\python.exe`. Podem rodar juntos (uns 20 s).
- Teste nenhum pode ligar o microfone, clicar, digitar, abrir janela ou mexer no Anki de verdade. As travas estão no começo de cada arquivo de teste.
- Ensaio com IA de verdade: tela e mouse falsos, frases e cartões inventados, `agentes.PASTA` em outra pasta (senão troca os arquivos do pop-up aberto) e uma assinatura por vez, porque em paralelo os tempos saem errados.
- `ultimo.log` e `runs/` têm o que a pessoa falou: não copiar para o código, testes ou documentos.
- Cada defeito corrigido ganha um teste, e vale quebrar o código de propósito para ver o teste cair.

## O que já deu errado
- Imagem de teste em 1920 em vez de 1280: modelos antigos do Claude erravam o clique por 200 pixels, e parecia defeito do modelo.
- Um teste abriu o Chrome de verdade, e dois ensaios ligaram o microfone por alguns segundos. Daí as travas.
- Medir três assinaturas ao mesmo tempo deu tempos sem valor.
- Versões mais novas de um modelo nem sempre são mais rápidas: medir antes de trocar o padrão.

## Já oferecido, sem interesse (não oferecer de novo)
- Baixar o modelo de voz maior (Cohere Transcribe 2, 1,4 GB). Está pesquisado em `LEIA-ME.md`.
- Um passo separado só para responder o cartão em voz alta.
- Ignorar voz distante nos modos rápido e total.

## Em andamento
Pedido de 29/12/2026: três tamanhos do pop-up (círculo, regular e grande), um modo ao lado do Anki com as falas em letra grande e a opção de ouvi-las, desenho melhor e, por último, a skill `otimizacao-cientifica` com agentes. Está no branch `tamanhos`. O `main` é a versão em uso: **não juntar antes de as janelas novas existirem**, porque os comandos de tamanho ainda não mudam nada na tela.

Pronto no branch, com teste (`teste_rapido` 151, `teste_motores` 45, `teste_microfone` 28; `teste_voz` não foi rodado nele):
- Falas em voz alta: `liga_falas`, `fala_da_ia` e a fila em `leitor.Voz.diz(depois=True)`. Desligadas por padrão. A nota espera a fala acabar, e a própria voz do computador não aciona comando.
- Comandos de voz de tamanho e de falas (`atalhos.py`), escolha guardada (`muda_tamanho`), quando o painel aparece (`Forma`), histórico das falas sem repetição (`Diario`) e força da voz para o desenho (`microfone.nivel`).
- `janelas.Encosto`: o Anki ocupa a tela até o painel e depois volta como estava. Testado em um Anki separado, com cartões inventados.
- `visual.py`: cores, sinal de cada estado, barrinhas da nota, botões, janelas sem foco e fora das capturas, texto que escolhe a maior letra em que cabe. O sinal foi conferido em imagem; o resto ainda não foi usado por ninguém.

Falta, nesta ordem:
1. Em `visual.py`, as formas `Circulo` (com balão), `Barra` (regular e grande) e o painel do Anki, mais a gaveta de botões e o menu de tamanhos. Em `rapido.py`, `Popup` passa a montar uma `Cena` e a engrenagem vira janela própria, com as linhas "Tamanho" e "Ouvir as falas".
2. Ensaio com o Anki separado para escolher a letra, os quatro testes, LEIA-ME e só então juntar ao `main`.
3. Otimização: medir antes, um ganho por commit, provar com pelo menos 3 medidas. Pista já vista: abrir importa 879 módulos em 2,7 s, e 1 s disso é `mcp.server`, puxado por `agentes.py`.

Desenho escolhido entre três propostas:
- Círculo de 56 pontos: um clique pausa, o mouse em cima mostra os outros botões, e um balão aparece ao lado quando há algo para ler. Anel verde ouvindo, disco cheio com voz entrando, giro azul fazendo, losango amarelo na pergunta (a barra ou o balão inteiro fica amarelo), placa vermelha no problema, microfone cortado na pausa.
- Regular 700 x 64, fala em 28 pontos. Grande 1050 x 100, fala em 46. Com fala na tela, os botões secundários dão lugar a ela; Pausar nunca muda de lugar, e a barra cresce para cima. A letra só encolhe quando o texto não cabe.
- Painel de 720 pontos: em cima, estado e Pausar; no meio, a fala com a nota em cor e barrinhas, e o que foi ouvido; embaixo, as falas anteriores, "Ouvir" e "Ouvir sempre". O Anki fica com 1200, e o cartão dele não muda.
- Medida da letra: ler sem perder velocidade pede altura de "x" de pelo menos 0,2 grau (Legge e Bigelow, 2011, https://doi.org/10.1167/11.5.8). Nesta tela (6,2 pontos por milímetro) são 26 pontos a 60 cm e 37 a 85 cm. As falas de hoje têm 12.

## Instalar em outro computador
1. Python 3.13 e `uv`. Nesta pasta: `uv venv --python 3.13` e `uv pip install -r dependencias.txt`.
2. Modelo de voz e detector de fala: `ouvido.py` e `microfone.py` procuram os arquivos do BUA Dive em `%LOCALAPPDATA%\BUADive-Computer\voice-0.6`, conferem cada um e fazem o segundo nome em `.freefall\models`. Sem eles, vale o reconhecedor reserva, que se instala com `.venv\Scripts\freefall speech-model install parakeet:v3`.
3. Os programas oficiais das assinaturas (Codex, Claude Code, Antigravity), já com o login feito.
4. Para o Anki: o complemento AnkiMCP, na porta 3141.
5. Atalho: `conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "...\falar.ps1" -Real`.
