# Contexto do projeto

> Para quem for continuar, pessoa ou IA. O que o programa faz e como usar está em `LEIA-ME.md`; aqui ficam o caminho até aqui, as decisões e os cuidados. Atualizado em 29/12/2026.

## Estado
- Instalado e em uso todos os dias, em um notebook com Windows 11, 8 GB de memória (costuma ter perto de 1 GB livre) e tela de 1920 x 1080.
- 259 testes automáticos passando (152 + 45 + 28 + 6 + 28).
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
| 29/12 | quatro tamanhos (círculo, regular, grande e ao lado do Anki), falas em letra grande e em voz alta, desenho novo | queria o pop-up mais enxuto, e ler as falas com clareza durante a revisão |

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

## Decisões técnicas
- O código do Freefall em `.venv` nunca é editado: as trocas são feitas na memória (`instala()` em `rapido.py`, `motores.py` e `microfone.py`). Se ele for atualizado, rodar todos os testes.
- Claude e Antigravity conduzem a tarefa pelo programa oficial, com duas ferramentas locais. Nenhum login ou token é lido ou copiado.
- Pedido simples não passa por IA (`atalhos.py`, `comandos.py`). Na dúvida, vai para a IA.
- As janelas do pop-up nunca tomam o foco, não aparecem nas capturas de tela e só deixam o clique passar nos 0,3 s em volta de cada clique da IA. Todas entram em `visual.alcas`; janela nova que não entrar fica no caminho da IA.
- `visual.py` não conhece o programa: recebe uma `Cena` (o que mostrar) e chama as ações que lhe deram. Quem monta a cena é `Popup.cena`, em `rapido.py`.
- O desenho saiu de três propostas feitas por agentes com a pasta de pesquisa de design da pessoa. Nada de marca, imagem ou texto dessas referências entrou aqui.
- O painel do Anki tem 720 pontos porque o Anki com 1200 não muda o desenho do cartão. A letra foi escolhida por medida: ver "Tamanhos" no LEIA-ME.
- Claude em modo de tarefa usa pixels da captura de 1280; Gemini, uma grade de 0 a 1000.

## Como mexer sem atrapalhar
- O pop-up pode estar aberto e em uso. Não encerrar: trabalhar em outra cópia (`git worktree`), testar e só então trazer para esta pasta. A versão nova vale quando a pessoa fecha e abre.
- Nunca sobrescrever `motor.txt`, `ajustes.json` nem `chave.dat`: são as escolhas dela.
- Testes: `teste_rapido.py`, `teste_motores.py`, `teste_microfone.py`, `teste_voz.py` e `teste_visual.py`, cada um com `.venv\Scripts\python.exe`. Podem rodar juntos (uns 20 s).
- Teste nenhum pode ligar o microfone, clicar, digitar, abrir janela ou mexer no Anki de verdade. As travas estão no começo de cada arquivo de teste.
- Ensaio com IA de verdade: tela e mouse falsos, frases e cartões inventados, `agentes.PASTA` em outra pasta (senão troca os arquivos do pop-up aberto) e uma assinatura por vez, porque em paralelo os tempos saem errados.
- `ultimo.log` e `runs/` têm o que a pessoa falou: não copiar para o código, testes ou documentos.
- Cada defeito corrigido ganha um teste, e vale quebrar o código de propósito para ver o teste cair.

## O que já deu errado
- Imagem de teste em 1920 em vez de 1280: modelos antigos do Claude erravam o clique por 200 pixels, e parecia defeito do modelo.
- Um teste abriu o Chrome de verdade, e dois ensaios ligaram o microfone por alguns segundos. Daí as travas.
- Medir três assinaturas ao mesmo tempo deu tempos sem valor.
- Versões mais novas de um modelo nem sempre são mais rápidas: medir antes de trocar o padrão.
- O Tk refaz o estilo da janela quando a transparência muda, e apaga o "não tomar o foco". A ordem em `Janela.__init__` importa.
- Um Anki separado para ensaio só mostra o cartão se a revisão for pedida alguns segundos depois de ele abrir, e o perfil precisa ter cartões ainda não respondidos.

## Já oferecido, sem interesse (não oferecer de novo)
- Baixar o modelo de voz maior (Cohere Transcribe 2, 1,4 GB). Está pesquisado em `LEIA-ME.md`.
- Um passo separado só para responder o cartão em voz alta.
- Ignorar voz distante nos modos rápido e total.

## Em andamento
Otimização com a skill `otimizacao-cientifica` (pedido de 29/12/2026). Regra: um ganho por commit, provado com pelo menos 3 medidas antes e 3 depois, todos os testes a cada passo. O que fica dentro da variação normal é descartado.
- **Pronto:** a medição de antes (3 voltas) e a tabela de gargalos, no branch `otimizacao` (`benchmarks/BOTTLENECKS.md` e `benchmarks/resultados/antes.json`). Janela em 3,39 s, "Ouvindo" em 4,35 s, fala até o comando em 0,40 s, 19,3% de um núcleo só ouvindo.
- **Em curso, um branch por frente, nada disso está no `main`:** `perf-abertura` (janela antes do resto, peças de IA só quando usadas, entrada `abrir.pyw`), `perf-ouvindo` (fotografar a tela só quando um pedido olha para ela), `perf-voz` (fala longa transcrita aos poucos), `perf-anki` (botões do Anki lidos uma vez só). Commit com título "Em andamento" está pela metade.
- **Falta:** terminar as quatro frentes, conferir cada mudança, juntar em `otimizacao` um commit por ganho, medir de novo (`python benchmarks/mede.py depois 3` e depois `--compara antes depois`), atualizar este arquivo e o `LEIA-ME.md`, juntar no `main` e trocar os dois atalhos da Área de Trabalho se a entrada nova passar nos testes.

## Instalar em outro computador
1. Python 3.13 e `uv`. Nesta pasta: `uv venv --python 3.13` e `uv pip install -r dependencias.txt`.
2. Modelo de voz e detector de fala: `ouvido.py` e `microfone.py` procuram os arquivos do BUA Dive em `%LOCALAPPDATA%\BUADive-Computer\voice-0.6`, conferem cada um e fazem o segundo nome em `.freefall\models`. Sem eles, vale o reconhecedor reserva, que se instala com `.venv\Scripts\freefall speech-model install parakeet:v3`.
3. Os programas oficiais das assinaturas (Codex, Claude Code, Antigravity), já com o login feito.
4. Para o Anki: o complemento AnkiMCP, na porta 3141.
5. Atalho: `conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "...\falar.ps1" -Real`.
