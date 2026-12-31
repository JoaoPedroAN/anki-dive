# Contexto do projeto

> Para quem for continuar, pessoa ou IA. O que o programa faz e como usar está em `LEIA-ME.md`; aqui ficam o caminho até aqui, as decisões e os cuidados. Atualizado em 31/12/2026.

## Estado
- Instalado e em uso todos os dias, em um notebook com Windows 11, 8 GB de memória (costuma ter perto de 1 GB livre) e tela de 1920 x 1080.
- 365 testes automáticos (157 + 61 + 32 + 6 + 38 + 25 + 30 + 4 + 12).
- Repositório público no GitHub: `anki-dive` (antes `freefall-voz`). As cinco primeiras versões do histórico foram reconstruídas de cópias zip, porque o Git só entrou em 29/12/2026.

## Linha do tempo
| Data | O que entrou | O que motivou |
|---|---|---|
| 27/12 | Freefall 0.3.2 no Windows, voz, pop-up que já abre ouvindo, assinaturas no lugar da API | queria falar com o computador, sem confirmar cada comando e sem chave paga |
| 27/12 | modo rápido, comandos do Anki sem IA, leitura em voz alta, escolha de modelo, consumo do plano | queria mais velocidade e controle |
| 28/12 | motor de voz do BUA Dive, comandos sem IA para o Windows, permissão total, Fast separado, qualquer Ctrl | o reconhecimento errava muito, as confirmações atrapalhavam e o notebook só tem o Ctrl esquerdo |
| 28/12 | detector de fala para o microfone sem fio | o ruído amplificado prendia a gravação por até 20 s |
| 28/12 | espera das pausas, corretor de termos médicos, nota do cartão em uma ida à IA | respostas longas eram cortadas e a nota demorava |
| 29/12 | Pausar a qualquer momento e engrenagem com 26 modelos | o programa ouvia conversas com outras pessoas e já agia |
| 29/12 | quatro tamanhos (círculo, regular, grande e ao lado do Anki), falas em letra grande e em voz alta, desenho novo | queria o pop-up mais enxuto, e ler as falas com clareza durante a revisão |
| 29/12 | otimização medida: janela em 0,65 s, comando em 0,26 s, tela fotografada só quando a IA vai olhar | queria o projeto mais veloz |
| 30/12 | leitura: a fala do cartão sai antes da nota, e a oclusão lê só a resposta | a fala saía em cima do cartão seguinte, e os de oclusão repetiam a pergunta |
| 30/12 | desenho novo, com modo claro e escuro | reimaginou as telas e quis trocar de modo por um ícone |
| 31/12 | o programa e o chamado por voz passam a ser "Ankidive" (`juizo.NOME`) | quis o mesmo nome da pasta e do repositório |
| 31/12 | instalador com janela e `Ankidive.exe` com ícone | abrir por script e "liberar" ficava feio |

## Decisões da pessoa (não mudar sem perguntar)
- Usar as assinaturas (ChatGPT, Claude, Antigravity), não API paga.
- Nada que gaste mais do plano liga sozinho. O Fast do ChatGPT é chave separada, desligada em toda abertura, e nenhum modo mexe nele.
- O modo cuidadoso, que separa conversa de pedido, fica como está. A permissão total não pergunta nada, e nenhuma confirmação nova entra nela.
- Tecla única, sem combinação: Ctrl. Nada de Ctrl direito nem de teclas F, que pedem Fn no notebook.
- A pausa vale em qualquer estado, e o que ela cortou não volta sozinho nem vai para a IA depois.
- Voz de leitura natural (as do Edge); as antigas do Windows, não. A leitura começa desligada.
- Fala ignorada precisa dizer no pop-up o que faltou.
- Nenhuma forma do pop-up pode ficar sem o Pausar, e nenhum estado novo pode deixá-lo sem efeito.
- As falas em voz alta são uma opção, desligada de fábrica.
- O desenho é o das cinco telas que a pessoa reimaginou, guardadas em `design/`, fora do Git. Elas foram geradas por IA e se contradizem em alguns pontos.
- O modo claro e o escuro trocam por um ícone, ao alcance em todas as formas. A escolha fica gravada; quem nunca escolheu fica no escuro.
- Medição de tempos: ligada só no computador da pessoa (`medir.txt`, fora do Git) e desligada para quem baixa. Ela quer avaliar as sessões e achar os gargalos (31/12/2026).

## Decisões técnicas
- "Freefall" é só a biblioteca de terceiros que o programa usa. O nome continua nos imports, em `.freefall` e nas variáveis `FREEFALL_*`: não trocar.
- O código do Freefall em `.venv` nunca é editado: as trocas são feitas na memória (`instala()` em `rapido.py`, `motores.py` e `microfone.py`). Se ele for atualizado, rodar todos os testes.
- Claude e Antigravity conduzem a tarefa pelo programa oficial, com duas ferramentas locais. Nenhum login ou token é lido ou copiado.
- Pedido simples não passa por IA (`atalhos.py`, `comandos.py`). Na dúvida, vai para a IA.
- As janelas do pop-up nunca tomam o foco, não aparecem nas capturas de tela e só deixam o clique passar nos 0,3 s em volta de cada clique da IA. O corpo de cada uma entra em `visual.alcas`, e a sombra, em `visual.sombras`; janela nova que não entrar em uma das duas fica no caminho da IA.
- `visual.py` não conhece o programa: recebe uma `Cena` (o que mostrar) e chama as ações que lhe deram. Quem monta a cena é `Popup.cena`, em `rapido.py`. Cada forma se desenha no próprio arquivo (`barra.py`, `circulo.py`, `painel.py`, `tamanhos.py`, `ajustes.py`), com as peças de `pintura.py`.
- O desenho de 29/12 saiu de três propostas feitas por agentes com a pasta de pesquisa de design da pessoa; o de 30/12, das telas dela. Nada de marca, imagem ou texto dessas referências entrou aqui.
- Cor só em `tema.py`, e sempre nos dois modos. Quem desenha lê `tema.atual` na hora e nunca guarda a cor: é por isso que a troca vale em todas as janelas. `porta.py` aplica o modo gravado, e `rapido.le_ajustes` não o lê de novo, para não desfazer um clique feito durante a carga.
- Cada janela é uma imagem só: formas do PIL, letras do Windows (GDI). Só ouvindo, nada é redesenhado; com a voz entrando, troca-se apenas o quadradinho do sinal. Um teste vigia isso, porque é o que mantém o processador livre.
- A sombra é outra janela, atrás do corpo, que o clique sempre atravessa. Na mesma janela, o clique na sombra caía no pop-up.
- Onde as telas da pessoa se contradiziam, valeu o significado que o programa já tinha: disco verde cheio só com a voz entrando, cadeado aberto só na permissão total, quatro barrinhas para as notas. Os tons que não alcançavam o contraste mínimo mudaram o menos possível.
- O painel do Anki tem 720 pontos porque o Anki com 1200 não muda o desenho do cartão. A letra foi escolhida por medida: ver "Tamanhos" no LEIA-ME.
- Claude em modo de tarefa usa pixels da captura de 1280; Gemini, uma grade de 0 a 1000.
- A tela só começa a ser fotografada em `Cerebro._run`, quando um pedido vai para a IA. Quem ligar a captura antes disso traz de volta a foto de antes do pedido. Três testes vigiam isso.
- O servidor das ferramentas do Claude e do Antigravity (`agentes.Ponte`) só é importado se um deles for usado.
- A janela aparece antes de o programa carregar (`porta.py`) e é a mesma até o fim: `rapido.assume` fica com ela. Ela é atendida entre um módulo e outro que o Python importa, na mesma linha de execução: em outra, o Python teria de revezar as duas. `porta.py` repete três regras pequenas do programa, e os testes comparam as duas versões.
- Os botões do Anki são lidos só no rodapé da janela dele (`BottomWebView`). Se uma versão nova mudar esse nome, volta sozinho para a leitura da janela inteira.
- O instalador é compilado com o csc e o WPF do próprio Windows: nada a baixar para montar. Empacotar tudo em um exe único (PyInstaller) ficou de fora: a `.venv` tem 197 MB, abriria mais devagar e antivírus costumam desconfiar.
- O instalador só apaga pasta com a marca `instalado-pelo-ankidive.txt` e sem `.git`. Na pasta do projeto ele não toca em mais nada além do `Ankidive.exe`.
- O Cua foi avaliado em 31/12/2026: não trocar o Freefall. Motivos e o menor experimento em `tarefas/2026-12-31-cua/avaliacao.md`.

## Como mexer sem atrapalhar
- O pop-up pode estar aberto e em uso. Não encerrar: trabalhar em outra cópia (`git worktree`), testar e só então trazer para esta pasta. A versão nova vale quando a pessoa fecha e abre.
- Nunca sobrescrever `motor.txt`, `ajustes.json` nem `chave.dat`: são as escolhas dela.
- Testes: `teste_rapido.py`, `teste_motores.py`, `teste_microfone.py`, `teste_voz.py`, `teste_visual.py`, `teste_anki.py`, `teste_abertura.py`, `teste_tema.py` e `teste_instalador.py` (depois de `instalador\montar.ps1`), cada um com `.venv\Scripts\python.exe`. Podem rodar juntos, menos o da voz, que pede o processador só para ele (cerca de 1 minuto no total).
- Velocidade: `python benchmarks/mede.py NOME 3` e depois `--compara antes NOME`, com o computador quieto e uma medida por vez. Mudança que fica dentro da variação não entra.
- Desenho: as janelas não saem em captura de tela. `python pranchas.py PASTA design` grava todas em PNG, nos dois modos, ao lado das imagens de referência.
- Teste nenhum pode ligar o microfone, clicar, digitar, abrir janela ou mexer no Anki de verdade. As travas estão no começo de cada arquivo de teste.
- Ensaio com IA de verdade: tela e mouse falsos, frases e cartões inventados, `agentes.PASTA` em outra pasta (senão troca os arquivos do pop-up aberto) e uma assinatura por vez, porque em paralelo os tempos saem errados.
- `ultimo.log` e `runs/` têm o que a pessoa falou: não copiar para o código, testes ou documentos.
- Cada defeito corrigido ganha um teste, e vale quebrar o código de propósito para ver o teste cair.

## O que já deu errado
- Imagem de teste em 1920 em vez de 1280: modelos antigos do Claude erravam o clique por 200 pixels, e parecia defeito do modelo.
- Um teste abriu o Chrome de verdade, e dois ensaios ligaram o microfone por alguns segundos. Daí as travas.
- Medir três assinaturas ao mesmo tempo deu tempos sem valor.
- "Fica lento com o uso" parecia o contexto crescendo, e não era: os cartões de lacuna saíam sem resposta e iam pela tela (9 s em vez de 3). `tempos.csv` mostrou em uma sessão; olhar nele a coluna `motivo` antes de supor.
- Versões mais novas de um modelo nem sempre são mais rápidas: medir antes de trocar o padrão.
- O Tk refaz o estilo da janela quando a transparência muda, e apaga o "não tomar o foco". As janelas de hoje não usam `-alpha`: a transparência é a de cada ponto da imagem.
- Medir com outros testes rodando ao mesmo tempo levou a uma conclusão errada (que o sinal girando atrasava a abertura). Conclusão, só da comparação alternada e com o computador quieto.
- Nos testes, o Tk precisa ser descartado na linha de execução que o criou. O coletor de lixo o descartava em outra, e o processo caía.
- Um Anki separado para ensaio só mostra o cartão se a revisão for pedida alguns segundos depois de ele abrir, e o perfil precisa ter cartões ainda não respondidos.
- A família `Segoe UI Variable Display Semib` não troca de fonte para um símbolo que não tem, e ele sai como caixinha. `pintura._familia` cuida disso.
- `teste_motores.py` falha em uma área de trabalho invisível, porque lá o Windows não informa o lugar do mouse. Rodar na normal.

## Já oferecido, sem interesse (não oferecer de novo)
- Testar ou trazer algo do Cua agora. A pessoa preferiu esperar amadurecer e rever Freefall, Cua e BUA Dive em 13/02/2027.
- Baixar o modelo de voz maior (Cohere Transcribe 2, 1,4 GB). Está pesquisado em `LEIA-ME.md`.
- Um passo separado só para responder o cartão em voz alta.
- Ignorar voz distante nos modos rápido e total.

## Ideia guardada, sem prova
Transcrever a fala longa em partes sobrepostas, emendadas por uma palavra igual. Em falas de mais de 20 s, a espera no fim cairia de 2,74 para cerca de 1,5 s (simulado). O acerto ficou quase igual, mas a medida parou em 74 das 115 falas (contando dois-pontos como pontuação, 140 palavras erradas contra 136). O código e os testes estão no branch `rascunho-fala-longa`, que não deve ser juntado sem terminar essa medida. Falta também a pausa chamar `ouvido.esquece()`: o teste que cobra isso está no branch, e falha até lá.

## Instalar em outro computador
O `Instalar-Ankidive.exe` faz os passos 1, 2 (com o reconhecedor reserva) e 5. À mão:
1. Python 3.13 e `uv`. Nesta pasta: `uv venv --python 3.13` e `uv pip install -r dependencias.txt`.
2. Modelo de voz e detector de fala: `ouvido.py` e `microfone.py` procuram os arquivos do BUA Dive em `%LOCALAPPDATA%\BUADive-Computer\voice-0.6`, conferem cada um e fazem o segundo nome em `.freefall\models`. Sem eles, vale o reconhecedor reserva, que se instala com `.venv\Scripts\python.exe -m freefall speech-model install parakeet:v3`.
3. Os programas oficiais das assinaturas (Codex, Claude Code, Antigravity), já com o login feito.
4. Para o Anki: o complemento AnkiMCP, na porta 3141.
5. Atalho, iniciando na pasta do programa: `conhost.exe --headless "...\.venv\Scripts\python.exe" -X utf8 "...\abrir.pyw" --real`. Sem `--real`, só mostra o que faria.
