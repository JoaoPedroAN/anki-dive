# Freefall por voz (Windows)

Pop-up que ouve um pedido e mexe no computador. Pedidos simples são feitos aqui mesmo, sem IA. Nos outros, quem decide os passos são as assinaturas (ChatGPT, Claude, Antigravity), sem chave de API.

## Uso
- Atalhos na Área de Trabalho: "Freefall Voz (REAL)" age de verdade; "Freefall Voz (simulado)" só mostra o que faria.
- O pop-up abre ouvindo. Toque curto no Ctrl, sozinho (serve o esquerdo ou o direito): pausa e retoma; numa pergunta, autoriza; durante a leitura, cala. Ctrl+C, Ctrl+clique e zoom não contam. ✕ fecha.
- Para interromper uma tarefa: diga "para" ou aperte Esc duas vezes.
- Se não reagir, comece com "Freefall": aí sempre vale como pedido. Só "Freefall" responde "Pode falar", e a próxima frase vale.
- Clique no nome azul (assinatura e modelo em uso): abre o painel para trocar de assinatura, modelo e modo, ligar o Fast, ver o consumo, ligar a leitura e trocar a voz. Assinatura, modelo e voz ficam guardados em `motor.txt` e `ajustes.json`; modo e Fast, não.

## Modos (o pop-up sempre abre no cuidadoso)
| Modo | O que escuta | O que pergunta antes |
|---|---|---|
| Cuidadoso | só o que parecer pedido | enviar, apagar, pagar, senha, comando no terminal |
| ⚡ Rápido | qualquer frase de duas palavras ou mais | o mesmo do cuidadoso |
| 🔓 Permissão total | o mesmo do rápido | nada: envia, apaga, paga e roda comandos sem perguntar |

- Permissão total: clique no 🔓 ou diga "permissão total". Outro clique (ou "tira a permissão total") volta ao modo de antes. Enquanto está ligada, o pop-up fica vermelho.
- O que ela expõe: vale para qualquer voz que o microfone ouvir, inclusive um vídeo, e um texto malicioso em uma página pode enganar a IA. Use com a tela em coisas conhecidas e desligue ao terminar.
- O que continua nela, por não ser trava: Esc duas vezes, "para", ✕, o limite de 15 minutos por tarefa e a ordem à IA de não obedecer a textos da tela. A janela de administrador do Windows não aceita clique de programa nenhum.
- **Fast do ChatGPT** é outra chave, no painel ou por voz ("liga o Fast", "desliga o Fast"). Responde antes e gasta mais do plano. Começa desligado em toda abertura e nenhum modo mexe nele (decisão de 28/12/2026; antes o modo rápido ligava sozinho).

## O que é feito sem IA (cerca de 0,5 s depois do fim da fala, medido em 28/12/2026)
| Diga | Faz |
|---|---|
| "mostrar resposta", "errei" ou "de novo", "difícil", "fácil", "clica em bom", "desfazer" | Anki. O botão se chama "De novo". "Bom" sozinho só vale no modo rápido, porque é vício de fala |
| "lê a pergunta", "lê a resposta", "repete", "liga a leitura" | lê o cartão em voz alta |
| "abre o Word", "abre o YouTube", "abre a pasta Downloads" | programa, site ou pasta. Se já estiver aberto, traz para a frente |
| "vai para o Anki", "vai para a aba do YouTube", "troca de janela" | muda de janela ou de aba |
| "minimiza a janela", "maximiza a janela", "fecha o Word", "fecha o YouTube" | janelas. Site fecha só a aba; sem dizer "janela", no navegador também |
| "nova aba", "fecha essa aba", "reabre a última aba", "volta a página", "atualiza a página" | navegador |
| "rola a página para baixo", "sobe um pouco a página", "vai para o final da página" | rolagem |
| "pesquisa sepse no PubMed", "pesquisa no YouTube aula de ECG" | busca. Sem dizer onde, vai para o Google |
| "clica em Entrar" | clica, se houver um só botão com esse nome. Enviar, apagar e pagar passam pela IA, que pergunta (menos na permissão total) |
| "digita bom dia", "copia isso", "cola aqui", "desfaz isso", "seleciona tudo", "salva o documento", "aperta enter", "tira um print", "aumenta o zoom" | texto e teclas |
| "aumenta o volume", "tira o som", "pausa a música", "próxima música" | som |
| "modo rápido", "usa o Claude", "modelo mais forte", "esquece tudo" | muda o próprio Freefall |

- O que não se encaixa vai para a IA. "Abre o YouTube e clica no primeiro vídeo": o site abre na hora e a IA faz o resto.
- As notas do Anki vão pela tecla que o próprio botão anuncia, só para a janela dele, com o Anki na frente.
- No meio de uma revisão, falar a resposta em voz alta não vira pedido, a não ser que haja um combinado (abaixo). Dá para emendar o comando nela: "Pericardite aguda. Mostrar a resposta", "não sei, mostra a resposta".
- Comando repetido ("mostrar resposta, mostrar resposta") é feito uma vez só. No Anki, "show answer", "click on good", "again", "hard" e "easy" também valem.

## Memória da sessão e combinados
- A IA recebe os últimos 12 pedidos e as regras ditas por voz, como "quando eu responder, mostra a resposta, compara com o que eu falei, dá a nota e diz o que faltou". Com uma regra assim e o modo rápido ou total ligado, basta responder ao cartão em voz alta: a IA aperta "Difícil", "Bom" etc.
- Cada cartão assim leva de 6 a 17 s e gasta a assinatura (ensaio com tela falsa: Claude Haiku 6 a 7 s, ChatGPT Luna 7 a 12 s, Antigravity Hydrogen 14 a 17 s).
- Fica só na memória do programa. Some com "esquece tudo", ao fechar o pop-up ou depois de 30 minutos parado.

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

## Microfone
- Vale o que estiver como padrão no Windows. Se um for ligado ou desligado com o pop-up aberto, ele troca em cerca de 2 s e avisa ("Agora ouço por: ..."). Na pausa, o microfone é desligado de verdade.
- Quem separa fala de ruído é o Silero (rede neural de 2 MB, licença MIT, dos arquivos do BUA Dive). Roda neste computador e fecha a gravação 0,5 s depois da última palavra. Se o arquivo faltar, volta o detector do Freefall, que olha só o volume.
- **Lark A1** (medido em 28/12/2026): o Windows usa o volume dele em 100%, que são +30 dB. O som chegava a 11 vezes o teto e o ruído passava por fala. Em 25 s de som real, o detector antigo fez uma gravação só, de 20 s; o novo separou 10 falas. O pop-up abaixa o som sozinho e não mexe no volume do Windows, então outros programas (WhatsApp, Zoom) continuam recebendo o som alto.
- Botão do Lark A1: um toque liga ou desliga o filtro de ruído; dois toques deixam mudo (cópia do manual em https://manuals.plus/asin/B0F3D55D5R; não testado aqui).
- Limite: outra pessoa falando quase na mesma altura se mistura ao comando. Voz ao fundo bem mais fraca (testado com 28 dB) não estica nem entra no comando, mas sozinha ainda pode ser ouvida como fala.
- Ficou lento ou errando? Em `ultimo.log`, cada fala tem uma linha com duração, volume e quanto foi baixado, e outra com o tempo da transcrição. Voz perto do microfone deu de -2 a -9 dB; som distante, -35 dB.

## Reconhecimento de voz
- Motor: Cohere Transcribe 2 Nano (licença Apache 2.0) na transcribe.cpp (MIT), o mesmo do BUA Dive, rodando neste computador. Com ruído de sala errou 15% das palavras, contra 25% do anterior (Parakeet); sem ruído, 9% contra 11%. Leva o mesmo tempo e metade da memória. Medido com vozes sintéticas.
- Os arquivos (`.freefall\models\cohere-transcribe-2-nano`) são um segundo nome para os que o BUA Dive baixou: não ocupam mais espaço e continuam lá se ele for desinstalado. Foram conferidos um a um antes de entrar. Se faltarem, o Parakeet assume sozinho.
- O idioma vai fixo em português, porque no automático uma palavra solta podia virar japonês. Frases em inglês continuam saindo em inglês.

## Voz da leitura
- Francisca, Antônio e Thalita, vozes neurais do Microsoft Edge: começam em 0,3 s (cerca de 2 s na primeira frase) e ocupam 170 MB. Precisam de internet.
- `amostras-de-voz.html` tem também 16 vozes que rodam no próprio computador (Supertonic, Kokoro e Piper). As da Supertonic levam de 1 a 3 s por frase e 660 MB de memória. Nenhuma está no pop-up ainda: a escolha, de ouvido, é da pessoa.
- Sem fone, o microfone ouve a leitura. Enquanto ela fala, nada do que for ouvido vai para a IA.

## Privacidade
- A voz é transcrita no computador, e a decisão "é um pedido?" também é local (`juizo.py`).
- Durante um pedido com IA, vão para a empresa da assinatura em uso a tela inteira, os nomes dos botões da janela e a memória da sessão. No modo rápido e na permissão total, conversa perto do microfone também pode ir.
- Com a leitura ligada, o texto do cartão vai para a Microsoft. Começa desligada.
- O Antigravity guarda no computador cada conversa com as imagens da tela. Para ver e apagar: `agy conversations list` e `agy conversations clean ID`.

## Travas (cuidadoso e rápido)
- Antes de cada ação da IA, o Windows informa o que está sob o clique ou com o cursor (`olho.py`), e `juizo.motivo` decide se pergunta: enviar, apagar, pagar, senha, comando no terminal ou alvo desconhecido em pedido sensível. Sem o toque em 20 s, não faz e para. Se a tela mudar enquanto a pessoa decide, o "sim" não vale e a IA olha de novo. As travas do Freefall continuam valendo.
- Enter na barra de endereço do navegador não pergunta mais: só abre uma página.
- Claude roda sem ferramentas próprias. O Antigravity lê arquivos sem pedir; se tentar qualquer coisa além das duas ferramentas e das próprias imagens, a tarefa para na hora (`permitida` em `agentes.py`).
- A nota por ferramenta do complemento do Anki (`gui_answer_card`) continua desligada: não é necessária.

## Arquivos
- `rapido.py` pop-up; `atalhos.py` e `comandos.py` entendem as frases sem IA; `janelas.py` age no Windows; `anki.py` botões e texto do cartão; `microfone.py` abre o microfone e separa as falas; `ouvido.py` transforma a fala em texto; `conversa.py` memória da sessão; `leitor.py` voz; `uso.py` consumo.
- `motores.py` ligação com o Freefall; `agentes.py` Claude e Antigravity; `juizo.py` regras locais; `olho.py` leitura do Windows; `confianca.py` só roda programa que ninguém mais pode trocar.
- `tecla.txt` (opcional) troca a tecla: Ctrl direito, Insert, Pause, Scroll Lock ou Menu. Sem ele, vale qualquer Ctrl, porque o notebook da pessoa só tem o esquerdo. `ultimo.log`: registro da última sessão, com o que foi ouvido e por que foi aceito ou recusado.
- Para voltar atrás: fechar o pop-up e extrair `versao-anterior-28-12-antes-do-microfone.zip` por cima desta pasta (a versão antes do detector de fala novo). `versao-anterior-28-12.zip` é a de antes do motor de voz novo e da permissão total. `versao-anterior-27-12.zip` é a de antes do modo rápido e do Anki.
- Freefall 0.3.2 em `.venv`, código oficial sem alteração: https://github.com/walidboulanouar/freefall (tag v0.3.2). Se atualizar, rodar os testes: as trocas são feitas na memória.
- Ideias trazidas do BUA Dive 3.0.0 (MIT, https://github.com/AliSharjeell/BUADive), reescritas aqui: comandos sem IA, lista numerada dos botões para a IA, abrir pelo nome, memória da sessão e permissão total. Não vieram: desenho, Blender e jogos.

## Defeitos corrigidos, com teste
- Pedidos que não terminavam iam junto com os seguintes, porque a lista de tarefas do Freefall ficava em disco. Agora cada pedido começa do zero.
- O que era dito enquanto o modelo pensava se perdia. Agora chega a ele ou vira o próximo pedido.
- "Freefall" sozinho ia para a IA como se fosse um pedido.
- Digitar um endereço no navegador e dar Enter era recusado depois de 20 s.
- Uma ação que falhava encerrava a tarefa inteira. Agora a IA fica sabendo e tenta de outro jeito.
- As perguntas pediam o Ctrl direito, que o notebook não tem: nada podia ser autorizado.
- Encostar no touchpad com a pergunta aberta descartava a ação que a pessoa tinha autorizado.
- Com um microfone amplificado, o ruído mantinha a gravação aberta por até 20 s: o comando demorava e saía misturado com outras falas.
- A cada pedido o microfone era fechado e reaberto. Agora fica aberto, e uma fala no meio da troca não se perde.
- Repetir o comando, por achar que não foi ouvido, fazia o pedido ir para a IA.
- Um teste abriu uma busca no Chrome de verdade. Agora os testes são impedidos de agir no computador.

## Testes
- `.venv\Scripts\python.exe teste_rapido.py` (regras), `teste_motores.py` (Freefall real com tela, mouse e modelo falsos), `teste_voz.py` (reconhecedor real com gravações de `teste_audio`) e `teste_microfone.py` (detector de fala real, sem abrir microfone).
- Oito comandos no ruído imitado do Lark A1, pelo pop-up inteiro: 0,51 s da fala à ação, pior caso 0,54 s. Na versão anterior, 1,17 s em média e 2,44 s no pior.
- Feito também na tela de verdade, com janelas de teste: clicar, ditar, rolar, minimizar, trazer, fechar, trocar de aba e autorizar com o Ctrl (apertado por programa). E com as três IAs de verdade em uma tela falsa do Anki: regra por voz, comparação e nota.
- Comandos novos falados por cinco vozes sintéticas: 94% viraram a ação certa sem ruído e 83% com ruído de sala. É um número otimista, porque as frases foram ajustadas com essas mesmas gravações.
- Não testado: a voz da pessoa dando comandos pelo Lark A1 (só o volume dela foi medido), a coleção real do Anki e a permissão total em um programa de verdade. Nas vozes sintéticas, "errei" sozinho acertou 3 de 8; "marca errei", 7 de 8; "de novo", 6 de 6.

## Remover
Apagar esta pasta, a pasta `.freefall` do usuário (onde estão os modelos de voz) e os atalhos. O BUA Dive não é afetado.
