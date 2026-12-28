# Freefall por voz (Windows)

Pop-up que ouve um pedido e mexe no computador. Pedidos simples são feitos aqui mesmo, sem IA. Nos outros, quem decide os passos são as assinaturas (ChatGPT, Claude, Antigravity), sem chave de API.

## Uso
- Atalhos na Área de Trabalho: "Freefall Voz (REAL)" age de verdade; "Freefall Voz (simulado)" só mostra o que faria.
- O pop-up abre ouvindo. Toque curto no Ctrl direito: pausa e retoma; numa pergunta, autoriza; durante a leitura, cala. ✕ fecha.
- Para interromper uma tarefa: diga "para" ou aperte Esc duas vezes.
- Se não reagir, comece com "Freefall": aí sempre vale como pedido. Só "Freefall" responde "Pode falar", e a próxima frase vale.
- ⚡ liga o modo rápido: qualquer frase de duas palavras ou mais vira pedido, sem filtro, e o ChatGPT responde na fila rápida, que gasta mais do plano. Começa sempre desligado. Enviar, apagar, pagar e senha continuam perguntando.
- Clique no nome azul (assinatura e modelo em uso): abre o painel para trocar de assinatura e de modelo, ver o consumo, ligar a leitura e trocar a voz. As escolhas ficam em `motor.txt` e `ajustes.json`.

## O que é feito sem IA (0,6 a 0,8 s depois do fim da fala, medido em 27/12/2026)
| Diga | Faz |
|---|---|
| "mostrar resposta" | mostra a resposta no Anki |
| "errei" ou "de novo", "difícil", "fácil", "clica em bom" | dá a nota (o botão se chama "De novo"). "Bom" sozinho só vale no modo rápido, porque é vício de fala |
| "desfazer" ou "volta" | desfaz a última nota |
| "lê a pergunta", "lê a resposta", "repete" | lê o cartão em voz alta |
| "liga a leitura", "desliga a leitura" | lê sozinho cada cartão que aparecer |
| "abre o Chrome", "abre a calculadora"... | abre um programa do menu Iniciar |
| "aumenta o volume", "tira o som", "pausa a música" | som |
| "modo rápido", "modo normal", "usa o Claude", "modelo mais forte" | muda o próprio Freefall |

- O Anki precisa estar na frente. A nota vai pela tecla que o próprio botão anuncia, só para a janela do Anki.
- No meio de uma revisão, falar a resposta em voz alta não vira pedido, nem no modo rápido.

## Assinaturas e modelos (do mais rápido ao mais forte)
| Assinatura | Como entra | Modelos |
|---|---|---|
| ChatGPT | programa oficial Codex, pelo suporte do próprio Freefall | Luna, Terra, Astra |
| Claude | programa oficial Claude Code, com duas ferramentas locais | Haiku, Sonnet, Opus |
| Antigravity | entrada oficial `agy acp`, com as mesmas duas ferramentas | Hydrogen, Neon, Carbon (ordem deduzida: o Google não publica uma) |

- Ordem padrão: ChatGPT, Claude, Antigravity. ChatGPT primeiro para não gastar o limite do Claude Code. Se uma falha, passa para a próxima e repete o pedido sozinho, desde que nada tenha sido feito.
- Os limites são os mesmos do uso normal de cada plano. O consumo do painel é o que cada programa oficial informa (`uso.py`); nenhum modelo é chamado.
- Decisão: nunca ler nem copiar login ou token. Claude e Antigravity não podem ser usados como "modelo escondido" de outro programa (termos lidos em 27/12/2026), por isso o programa oficial é que conduz a tarefa. A Anthropic não tem página que trate de `claude -p` em script pessoal.
- O Codex desta pessoa passa pelo `codex-lb`, que dobrava a espera. Só aqui ele fala direto com o ChatGPT (`DIRETO` em `motores.py`); a configuração do Codex não mudou.
- API do Gemini: fora do uso normal. Para voltar, pôr `gemini:gemini-3-flash-preview` em `motor.txt` (chave em `chave.dat`, trocada por `configurar-chave.ps1`).

## Voz da leitura
- Francisca, Antônio e Thalita, vozes neurais do Microsoft Edge: começam em 0,3 s (cerca de 2 s na primeira frase) e ocupam 170 MB. Precisam de internet.
- `amostras-de-voz.html` tem também 16 vozes que rodam no próprio computador (Supertonic, Kokoro e Piper). As da Supertonic levam de 1 a 3 s por frase e 660 MB de memória. Nenhuma está no pop-up ainda: a escolha, de ouvido, é da pessoa.
- Sem fone, o microfone ouve a leitura. Enquanto ela fala, nada do que for ouvido vai para a IA.

## Privacidade
- A voz é transcrita no computador (parakeet:v3), e a decisão "é um pedido?" também é local (`juizo.py`).
- Durante um pedido com IA, a tela inteira vai para a empresa da assinatura em uso. No modo rápido, conversa perto do microfone também pode ir.
- Com a leitura ligada, o texto do cartão vai para a Microsoft. Começa desligada.
- O Antigravity guarda no computador cada conversa com as imagens da tela. Para ver e apagar: `agy conversations list` e `agy conversations clean ID`.

## Travas
- Antes de cada ação da IA, o Windows informa o que está sob o clique ou com o cursor (`olho.py`), e `juizo.motivo` decide se pergunta: enviar, apagar, pagar, senha, comando no terminal ou alvo desconhecido em pedido sensível. Sem o toque em 20 s, não faz e para. As travas do Freefall continuam valendo.
- Claude roda sem ferramentas próprias. O Antigravity lê arquivos sem pedir; se tentar qualquer coisa além das duas ferramentas e das próprias imagens, a tarefa para na hora (`permitida` em `agentes.py`).
- A nota por ferramenta do complemento do Anki (`gui_answer_card`) continua desligada: não é necessária.

## Arquivos
- `rapido.py` pop-up; `atalhos.py` comandos sem IA; `anki.py` botões e texto do cartão; `ouvido.py` acerta comandos curtos mal transcritos; `leitor.py` voz; `uso.py` consumo.
- `motores.py` ligação com o Freefall; `agentes.py` Claude e Antigravity; `juizo.py` regras locais; `olho.py` leitura do Windows; `confianca.py` só roda programa que ninguém mais pode trocar.
- `tecla.txt` (opcional): ctrl direito, insert, pause, scroll lock ou menu. `ultimo.log`: registro da última sessão, com o que foi ouvido e por que foi aceito ou recusado.
- `versao-anterior-27-12.zip`: a versão antes do modo rápido e do Anki.
- Freefall 0.3.2 em `.venv`, código oficial sem alteração: https://github.com/walidboulanouar/freefall (tag v0.3.2). Se atualizar, rodar os testes: as trocas são feitas na memória.

## Defeitos corrigidos, com teste
- Pedidos que não terminavam iam junto com os seguintes, porque a lista de tarefas do Freefall ficava em disco. Agora cada pedido começa do zero.
- O que era dito enquanto o modelo pensava se perdia. Agora chega a ele ou vira o próximo pedido.
- "Freefall" sozinho ia para a IA como se fosse um pedido.

## Testes
- `.venv\Scripts\python.exe teste_rapido.py` (regras), `teste_motores.py` (Freefall real com tela, mouse e modelo falsos) e `teste_voz.py` (reconhecedor real com gravações de `teste_audio`).
- Feito também com um Anki separado, com cartões falsos: mostrar, as quatro notas, desfazer e leitura.
- Não testado: a coleção real do Anki e "errei" com a voz da pessoa. Nas vozes sintéticas, "errei" sozinho falhou na maioria e "de novo" acertou em todas.

## Próxima ideia (não feita)
Juntar com o projeto do Anki sem as mãos: o pop-up lê a pergunta, ouve a resposta falada, a IA compara com o cartão e diz o que faltou, e a pessoa dá a nota por voz.

## Remover
`.venv\Scripts\freefall.exe speech-model remove parakeet:v3`, depois apagar esta pasta, a pasta `.freefall` do usuário e os atalhos.
