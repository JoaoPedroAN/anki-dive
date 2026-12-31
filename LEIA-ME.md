# Ankidive (Windows)

Pop-up que ouve um pedido e mexe no computador. Pedidos simples são feitos aqui mesmo, sem IA. Nos outros, quem decide os passos são as assinaturas (ChatGPT, Claude, Antigravity), sem chave de API.

## Uso
- Atalhos na Área de Trabalho: "Anki Dive (REAL)" age de verdade; "Anki Dive (simulado)" só mostra o que faria.
- A janela aparece em menos de 1 s, com "Carregando...", já no modo claro ou escuro escolhido, e dá para pausar ou fechar. O pop-up começa a ouvir sozinho em 2 a 3 s. ✕ fecha.
- **Pausar** (botão na barra) vale a qualquer momento: ouvindo, depois de falar, no meio de uma tarefa, com uma pergunta na tela ou durante a leitura. Desliga o microfone, para o que estiver sendo feito em até 1 s e esquece o que foi dito, porque podia ser conversa com outra pessoa. **Voltar** retoma.
- Toque curto no Ctrl, sozinho (serve o esquerdo ou o direito): também pausa e retoma, menos em dois casos. Numa pergunta, autoriza; durante a leitura, cala. Ctrl+C, Ctrl+clique e zoom não contam.
- Pausar por voz: "pausa a escuta", "para de ouvir", "desliga o microfone" ou "Ankidive, pausa". Voltar, só pelo botão ou pelo Ctrl, porque o microfone está desligado. "Pausa" sozinho não vale: pode ser a resposta de um cartão.
- Para interromper uma tarefa e continuar ouvindo: diga "para" ou aperte Esc duas vezes.
- Se não reagir, comece com "Ankidive": aí sempre vale como pedido. Só "Ankidive" responde "Pode falar", e a próxima frase vale.
- **Engrenagem** abre as configurações, explicadas mais abaixo. Assinaturas, modelos, voz, tamanho, lugar do pop-up e modo claro ou escuro ficam guardados em `motor.txt` e `ajustes.json`; o modo de ouvir (cuidadoso, rápido ou permissão total) e o Fast, não.
- Botões, da esquerda para a direita: raio (modo rápido), cadeado (permissão total), engrenagem, sol ou lua (modo claro ou escuro), setas (tamanho) e ✕. O nome de cada um aparece com o mouse em cima.
- **Claro e escuro**: o sol leva ao modo claro, e a lua, ao escuro. A troca vale na hora em todas as janelas abertas, também durante uma tarefa, uma pergunta ou a pausa, e fica guardada. No círculo, e na barra que está mostrando uma fala, os botões aparecem quando o mouse para em cima. Quem nunca escolheu fica no escuro.

## Instalar
- `Instalar-Ankidive.exe` é um arquivo só. Em outro computador, instala tudo sem pedir administrador: o programa, o Python 3.13, as peças e, se faltar, o reconhecedor de voz reserva (670 MB). Aberto de dentro desta pasta, só coloca aqui o `Ankidive.exe` e cria os atalhos.
- `Ankidive.exe` abre o pop-up agindo de verdade. Com `--simulado`, só mostra o que faria; com `--pausado`, abre sem ouvir.
- Instalar por cima atualiza e mantém as escolhas e as palavras acrescentadas em `termos.txt`. Para remover: Configurações do Windows > Aplicativos > Ankidive. O desinstalador só apaga pasta que o instalador criou, nunca a do projeto, e deixa os outros arquivos que estiverem nela.
- Os dois não têm assinatura digital, que é paga. Em arquivo baixado da internet, o Windows pode mostrar "O Windows protegeu o computador"; onde o Controle Inteligente de Aplicativos estiver ligado, ele pode bloquear.
- Montar de novo, depois de mudar o programa: `powershell -ExecutionPolicy Bypass -File instalador\montar.ps1`. O resultado fica em `instalador\saida`, fora do Git.

## Tamanhos
Clique nas setas, abra a engrenagem ou diga "modo círculo", "tamanho regular", "modo grande" ou "modo Anki". A escolha vale na próxima abertura, e cada tamanho guarda o lugar para onde foi arrastado.

| Tamanho | Como é | Letra das falas |
|---|---|---|
| Círculo | uma bolinha de 56 pontos. Um clique pausa e volta; arrastar muda de lugar; parar o mouse em cima mostra os outros botões. Quando há algo para ler, abre um balão ao lado | 28 |
| Regular | barra de 700 x 64 | 28 |
| Grande | barra de 1050 x 100, para ler de longe | 46 |
| Ao lado do Anki | painel de 720 de largura, na altura da tela. O Anki encolhe para 1200 e volta como estava na saída | 52 |

- **O que o sinal quer dizer**: anel verde, ouvindo; disco verde cheio, voz entrando; giro azul, fazendo; giro cinza com um microfone no meio, carregando; losango âmbar, pergunta (a barra ou o balão inteiro fica âmbar); placa vermelha, problema; microfone cortado, pausado. Fundo vinho (rosado no modo claro), com o cadeado aberto, é a permissão total. Cada um tem forma própria, para não depender da cor, e ela é a mesma nos dois modos.
- A letra só diminui quando o texto não cabe. Uma fala nunca é cortada, até umas 600 letras.
- **Ao lado do Anki**: em cima, a nota (cor e barrinhas) e o que faltou; depois, o que o microfone ouviu e as falas anteriores. A fala fica na tela até a próxima. "Ouvir" lê a última em voz alta; "Ouvir sempre" lê todas. Com outro programa na frente, o painel dá lugar ao tamanho que estava em uso antes, para não tapar a tela, e volta junto com o Anki. "Sai do modo Anki" desfaz.
- **Por que essas letras**: para ler sem perder velocidade, a altura do "x" precisa de pelo menos 0,2 grau do campo de visão (Legge e Bigelow, 2011, https://doi.org/10.1167/11.5.8). Nesta tela, são 26 pontos a 60 cm e 37 a 85 cm; as falas tinham 12. No teste ao lado do Anki, com cartões inventados, de 36 a 52 pontos as falas comuns ocuparam as mesmas linhas, e a partir de 56 passaram a ocupar uma a mais. Ficou 52: 0,40 grau a 60 cm e 0,28 a 85 cm.

## Modos (o pop-up sempre abre no cuidadoso)
| Modo | O que escuta | O que pergunta antes |
|---|---|---|
| Cuidadoso | só o que parecer pedido | enviar, apagar, pagar, senha, comando no terminal |
| Rápido (raio) | qualquer frase de duas palavras ou mais | o mesmo do cuidadoso |
| Permissão total (cadeado) | o mesmo do rápido | nada: envia, apaga, paga e roda comandos sem perguntar |

- Permissão total: clique no cadeado ou diga "permissão total". Outro clique (ou "tira a permissão total") volta ao modo de antes. Enquanto está ligada, o pop-up fica vinho (rosado no modo claro) e o cadeado aparece aberto.
- O que ela expõe: vale para qualquer voz que o microfone ouvir, inclusive um vídeo, e um texto malicioso em uma página pode enganar a IA. Use com a tela em coisas conhecidas e desligue ao terminar.
- O que continua nela, por não ser trava: Esc duas vezes, "para", ✕, o limite de 15 minutos por tarefa e a ordem à IA de não obedecer a textos da tela. A janela de administrador do Windows não aceita clique de programa nenhum.
- **Fast do ChatGPT** é outra chave, na engrenagem ou por voz ("liga o Fast", "desliga o Fast"). Responde antes e gasta mais do plano. Começa desligado em toda abertura e nenhum modo mexe nele (decisão de 28/12/2026; antes o modo rápido ligava sozinho).

## O que é feito sem IA (0,26 s depois do fim da fala, medido em 29/12/2026)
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
| "modo rápido", "usa o Claude", "modelo mais forte", "para de ouvir", "esquece tudo", "modo grande", "modo Anki" | muda o próprio Ankidive |
| "repete o que você disse", "fala em voz alta", "para de falar" | lê a última fala da IA; liga e desliga todas em voz alta |

- O que não se encaixa vai para a IA. "Abre o YouTube e clica no primeiro vídeo": o site abre na hora e a IA faz o resto.
- As notas do Anki vão pela tecla que o próprio botão anuncia, só para a janela dele, com o Anki na frente.
- No meio de uma revisão, falar a resposta em voz alta não vira pedido, a não ser que haja um combinado (abaixo). Dá para emendar o comando nela: "Pericardite aguda. Mostrar a resposta", "não sei, mostra a resposta".
- Comando repetido ("mostrar resposta, mostrar resposta") é feito uma vez só. No Anki, "show answer", "click on good", "again", "hard" e "easy" também valem.

## Corrigir cartões por voz
1. Abra o Anki em uma revisão e ligue o modo rápido (raio) ou a permissão total (cadeado). O tamanho "ao lado do Anki" foi feito para isto.
2. Diga "avalia as minhas respostas", ou outra frase com esse sentido ("eu respondo e você corrige", "quando eu responder, dá a nota"). A IA responde "Combinado..." e o pop-up passa a mostrar "Pode responder".
3. Responda em voz alta, com calma. O cartão vira sozinho e a nota é dada.

- **Pode parar para pensar.** O pop-up mostra o que ouviu até ali. O cartão só vira depois de 1,6 s de silêncio. Vira antes se tudo o que o cartão pede já foi dito, ou se a frase acabar em "pronto". Se ela parou no meio ("ceftriaxona e..."), espera 3 s. Uma resposta pode ter até 40 s.
- Lembrou do resto depois? Se a nota ainda não saiu, o que for dito entra na conta. Se já saiu, o pop-up avisa, e "desfazer" volta o cartão.
- A resposta certa fica pelo menos 1 s na tela para quem acertou e 2 s para quem errou ou esqueceu algo. Com a leitura ligada, quem errou ouve a resposta certa inteira antes do próximo cartão (toque no Ctrl para pular).
- Como funciona (`avalia.py`): o programa vira o cartão e manda para a IA só os textos (pergunta, resposta certa e o que foi dito). Ela devolve a nota e uma frase, e quem aperta o botão é o programa. Resposta igual à do cartão, palavra por palavra, nem vai para a IA. Antes a IA olhava a tela e agia em 3 ou 4 idas.
- Pelo caminho antigo, com a tela, ficam: cartão só com imagem, pergunta para a IA no meio da revisão e regra que pede mais do que a nota ("dá a nota e anota no Word"). Modo cuidadoso: só com "Ankidive" antes da resposta.
- A IA nunca mexe no cartão seguinte ao que foi respondido, em nenhum modo: o programa bloqueia.
- Tempo no ensaio (Anki falso, IA de verdade, pausas de 0,7 a 0,9 s no meio das respostas): o cartão vira de 1 a 1,7 s e a nota "Bom" sai de 2 a 4 s depois do fim da fala. O que sobra é a resposta da empresa da IA, de 1,4 a 3,4 s.
- Notas conferidas em 26 cartões inventados, com erros de reconhecimento de propósito: Claude Haiku 26 de 26.

## Memória da sessão e combinados
- A IA recebe os últimos 12 pedidos e as regras ditas por voz. Vale como regra a frase que o programa reconhece (`conversa.py`) e também a que a própria IA aceitar respondendo "Combinado".
- Fica só na memória do programa. Some com "esquece tudo", ao fechar o pop-up ou depois de 30 minutos parado.

## Engrenagem: tudo o que dá para escolher
Tudo vale na hora, inclusive com o pop-up pausado. Em cima, o que vale para todas as assinaturas: tamanho, modo, ouvir as falas, leitura dos cartões, voz e Fast do ChatGPT. Embaixo, uma coluna para cada assinatura:
- **Nome**: clique para usar agora. A que estava em uso vira a 1ª reserva.
- **Consumo**: o que o programa oficial da empresa informa (`uso.py`); nenhum modelo é chamado. Os limites são os do uso normal de cada plano.
- **1ª reserva, 2ª reserva, desligada**: cada clique passa para o seguinte. A reserva assume se a anterior falhar ou chegar no limite, e repete o pedido sozinha, desde que nada tenha sido feito. A desligada nunca assume.
- **Modelo**: em cima, os mais leves; embaixo, os mais fortes; à direita, as versões anteriores.
- **Quanto pensa antes de agir**: de "pouco" (padrão) a "máx.". Aparece só o que o modelo aceita. Quem pensa mais demora mais, gasta mais do plano e recebe de 2 a 4 vezes mais tempo antes de o programa passar para a reserva.

| Assinatura | Como entra | Modelos em 29/12/2026 (padrão em negrito) | Tempo da nota de um cartão |
|---|---|---|---|
| ChatGPT | programa oficial Codex, pelo suporte do próprio Freefall | **Luna 6**, Terra 6.1, Sol 6.2, Astra 6.3; anteriores: Luna 5.6, Sol 6 e 6.1, Astra 6 e 6.2 | Luna e Sol, 3,2 s; Astra, 3,7 s; Terra, 5,6 s |
| Claude | programa oficial Claude Code, com duas ferramentas locais | **Haiku 5.5**, Sonnet 5.6, Opus 5.6; anteriores: Haiku 4.5, Sonnet 5 e 5.5, Opus 4.6 a 5.5 | os três atuais, de 1,2 a 1,6 s; Haiku 4.5, 5,7 s |
| Antigravity | entrada oficial `agy acp`, com as mesmas duas ferramentas | **Hydrogen**, Helium, Neon, Carbon, Sonnet 5.5, Opus 5.5 (ordem deduzida: o Google não publica uma) | Helium e Sonnet, 2,6 s; Hydrogen e Opus, 3,3 s; Neon e Carbon, 4,5 s |

- Tempos: média de só dois cartões inventados por modelo, pensando pouco. Pensar "muito" somou até 2 s; no "máx." houve nota de 7,9 s. Todas as notas saíram certas, até com os modelos mais leves.
- A OpenAI descreve o Terra 6.1 como o que se destaca em "visual understanding and computer use" (texto da lista do Codex, 29/12/2026).
- Quem dá a lista são os programas oficiais, uma vez por dia, quando a engrenagem é aberta. Ela fica em `modelos.json` (só nomes); para pedir outra, apague esse arquivo. Se um modelo antigo for aposentado, o pop-up avisa.
- **Fora da lista**: Fable, porque o Claude responde que ele exige créditos pagos à parte do plano; os orquestradores do Antigravity e o nível "ultra" do ChatGPT, que dividem a tarefa entre vários agentes; o modo rápido do próprio Claude, cobrado à parte.
- Por voz: "usa o Claude" e "modelo mais rápido", "médio" ou "mais forte" (Luna, Terra e Astra; Haiku, Sonnet e Opus; Hydrogen, Neon e Carbon). O quanto pensa só muda na engrenagem.
- `motor.txt`: uma assinatura por linha, na ordem em que assumem, como `chatgpt:gpt-6.2-sol@high`. "-" na frente é desligada. Níveis: low, medium, high, xhigh e max; no Antigravity, eles já fazem parte do nome (`antigravity:gemini-4-neon-high`).
- Ordem padrão: ChatGPT, Claude, Antigravity. ChatGPT primeiro para não gastar o limite do Claude Code.
- Decisão: nunca ler nem copiar login ou token. Claude e Antigravity não podem ser usados como "modelo escondido" de outro programa (termos lidos em 27/12/2026), por isso o programa oficial é que conduz a tarefa. A Anthropic não tem página que trate de `claude -p` em script pessoal.
- O Codex desta pessoa passa pelo `codex-lb`, que dobrava a espera. Só aqui ele fala direto com o ChatGPT (`DIRETO` em `motores.py`); a configuração do Codex não mudou.
- API do Gemini: fora do uso normal. Para voltar, pôr `gemini:gemini-3-flash-preview` em `motor.txt` (chave em `chave.dat`, trocada por `configurar-chave.ps1`).

## Microfone
- Vale o que estiver como padrão no Windows. Se um for ligado ou desligado com o pop-up aberto, ele troca em cerca de 2 s e avisa ("Agora ouço por: ..."). Na pausa, o microfone é desligado de verdade.
- Quem separa fala de ruído é o Silero (rede neural de 2 MB, licença MIT, dos arquivos do BUA Dive). Roda neste computador. Se o arquivo faltar, volta o detector do Freefall, que olha só o volume.
- **Quanto silêncio encerra a fala** (`paciencia` em `rapido.py`): a transcrição já começa em 0,2 s de pausa (0,1 s em fala de até 2,5 s, o tamanho de um comando), e o que foi dito decide. Nada é decidido antes dos 0,2 s. Comando inteiro, "para" ou "pronto": na hora, e por isso uma pausa de 0,3 s depois dele já basta para o programa agir. Conversa ou resposta completa: 0,5 s. Pedido ou resposta: 1 s (e o cartão espera mais 0,6 s para virar). Frase parada no meio: 3 s. As pausas reais da pessoa, medidas em 28/12/2026: quase todas de 0,7 a 0,9 s, uma de 1,5 e uma de 2,3 s.
- **Lark A1** (medido em 28/12/2026): o Windows usa o volume dele em 100%, que são +30 dB. O som chegava a 11 vezes o teto e o ruído passava por fala. Em 25 s de som real, o detector antigo fez uma gravação só, de 20 s; o novo separou 10 falas. O pop-up abaixa o som sozinho e não mexe no volume do Windows, então outros programas (WhatsApp, Zoom) continuam recebendo o som alto.
- Botão do Lark A1: um toque liga ou desliga o filtro de ruído; dois toques deixam mudo (cópia do manual em https://manuals.plus/asin/B0F3D55D5R; não testado aqui).
- Limite: outra pessoa falando quase na mesma altura se mistura ao comando. Voz ao fundo bem mais fraca (testado com 28 dB) não estica nem entra no comando, mas sozinha ainda pode ser ouvida como fala.
- Ficou lento com o uso? Crie um arquivo vazio `medir.txt` na pasta do programa e abra de novo. `tempos.csv` ganha uma linha por pedido, com o tempo de cada etapa, só com números e nenhuma fala, e `python benchmarks/sessao.py` resume (esse vem só no código do GitHub, não no instalador). Medindo, os últimos 20 `ultimo.log` ficam em `registros/`, e esses têm o que você falou. Também se mede o tempo de abrir uma conexão com a empresa da assinatura, sem mandar nada. Sem o `medir.txt`, nada disso acontece. Para desligar, apague-o.
- Ficou lento ou errando? Em `ultimo.log`, cada fala tem uma linha com duração, volume e quanto foi baixado, e outra com o tempo da transcrição. Voz perto do microfone deu de -2 a -9 dB; som distante, -35 dB.

## Reconhecimento de voz
- Motor: Cohere Transcribe 2 Nano (licença Apache 2.0) na transcribe.cpp (MIT), o mesmo do BUA Dive, rodando neste computador. Com ruído de sala errou 15% das palavras, contra 25% do anterior (Parakeet); sem ruído, 9% contra 11%. Leva o mesmo tempo e metade da memória. Medido com vozes sintéticas.
- Os arquivos (`.freefall\models\cohere-transcribe-2-nano`) são um segundo nome para os que o BUA Dive baixou: não ocupam mais espaço e continuam lá se ele for desinstalado. Foram conferidos um a um antes de entrar. Se faltarem, o Parakeet assume sozinho.
- **Corretor de termos** (`termos.py`): conserta a grafia de palavra que não existe em português e soa como um termo de `termos.txt` (cerca de 2.260, escritos para este projeto). "Septriaxona" vira "Ceftriaxona"; "E cita a Loprão" vira "Escitalopram". Palavra que existe no dicionário do Windows, nome e programa não mudam, e hiper nunca vira hipo. Para ensinar uma palavra: acrescente uma linha em `termos.txt` e reabra o pop-up.
- Ganho medido em 26 respostas médicas ditas por vozes sintéticas: termos certos de 87% para 95% (com pausas de 1 s no meio, de 85% para 93%). É otimista: parte dos termos foi escolhida vendo essas gravações.
- Limite: o modelo às vezes ouve hipo onde foi dito hiper (2 de 48 no teste). A frase da nota diz o que foi ouvido, e "desfazer" resolve.
- **Modelo melhor** (pesquisa de 28/12/2026): o irmão maior do atual, Cohere Transcribe 2, erra de 15% a 28% menos, conforme a fonte (https://huggingface.co/CohereLabs/cohere-transcribe-2.0, https://whispernotes.app/blog/cohere-transcribe-2-nano-vs-parakeet-whisper, https://github.com/handy-computer/transcribe.cpp). Usa a mesma `transcribe.dll`: arquivo `cohere-transcribe-2.0-Q4_K_M.gguf`, 1,40 GB, Apache 2.0, em https://huggingface.co/handy-computer/cohere-transcribe-2.0-gguf. É cerca de 3,6 vezes mais lento e pede uns 1,5 GB de memória, em um notebook que costuma ter de 0,7 a 1,4 GB livres. Não testado aqui. Whisper large-v3-turbo levou 19 s por resposta neste computador, e o Parakeet acertou menos.
- O idioma vai fixo em português, porque no automático uma palavra solta podia virar japonês. Frases em inglês continuam saindo em inglês.

## Voz da leitura e das falas
- São duas chaves, as duas desligadas de fábrica: "Ler os cartões do Anki" lê a pergunta e a resposta; "Ouvir as minhas falas" lê o que a IA diz (nota, o que faltou, resultado de um pedido). Na correção de cartões, a nota espera a fala acabar. Um toque no Ctrl cala.
- Francisca, Antônio e Thalita, vozes neurais do Microsoft Edge: começam em 0,3 s (cerca de 2 s na primeira frase) e ocupam 170 MB. Precisam de internet.
- `amostras-de-voz.html` tem também 16 vozes que rodam no próprio computador (Supertonic, Kokoro e Piper). As da Supertonic levam de 1 a 3 s por frase e 660 MB de memória. Nenhuma está no pop-up ainda: a escolha, de ouvido, é da pessoa.
- Pode responder por cima da leitura: a voz se cala. O programa separa as duas pelo volume, pelo texto que está sendo lido e pelo que foi dito depois que ela acabou (com eco simulado: 0 enganos em 52 leituras, pessoa ouvida em 26 de 26). Se a pessoa já fala quando a leitura ia começar, ela não começa.

## Privacidade
- A voz é transcrita no computador, e a decisão "é um pedido?" também é local (`juizo.py`).
- Na correção de cartões vão só os textos: a pergunta, a resposta certa, o que foi dito e os combinados.
- A tela só é fotografada depois que um pedido vai para a IA. Só ouvindo, em comando feito aqui e na nota de um cartão, não há foto nenhuma.
- Nos outros pedidos com IA, vão para a empresa da assinatura em uso a tela inteira, os nomes dos botões da janela e a memória da sessão. No modo rápido e na permissão total, conversa perto do microfone também pode ir.
- Com a leitura ligada, o texto do cartão vai para a Microsoft; com as falas ligadas (ou no botão "Ouvir"), o texto da fala. As duas começam desligadas.
- O Antigravity guarda no computador cada conversa com as imagens da tela. Para ver e apagar: `agy conversations list` e `agy conversations clean ID`.

## Travas (cuidadoso e rápido)
- Antes de cada ação da IA, o Windows informa o que está sob o clique ou com o cursor (`olho.py`), e `juizo.motivo` decide se pergunta: enviar, apagar, pagar, senha, comando no terminal ou alvo desconhecido em pedido sensível. Sem o toque em 20 s, não faz e para. Se a tela mudar enquanto a pessoa decide, o "sim" não vale e a IA olha de novo. As travas do Freefall continuam valendo.
- Enter na barra de endereço do navegador não pergunta mais: só abre uma página.
- Claude roda sem ferramentas próprias. O Antigravity lê arquivos sem pedir; se tentar qualquer coisa além das duas ferramentas e das próprias imagens, a tarefa para na hora (`permitida` em `agentes.py`).
- A nota por ferramenta do complemento do Anki (`gui_answer_card`) continua desligada: não é necessária.

## Velocidade (medida em 29/12/2026)
| | Antes | Agora |
|---|---|---|
| Do clique no atalho até a janela aparecer | 2,9 s | 0,65 s |
| Do clique até começar a ouvir | 3,6 s | 2,3 s |
| Do fim da fala ao comando feito | 0,40 s | 0,26 s |
| Processador, só ouvindo | 20% de um núcleo | 4% |
| Fotos da tela, só ouvindo | 4 por segundo | nenhuma |
| Memória reservada | 373 MB | 110 MB |
| Memória ocupada | 530 MB | 501 MB |

- Medianas de 3 voltas de cada versão, alternadas, com o computador quieto e microfone, tela, IA e Anki de mentira. Os comandos, as notas e os textos saíram iguais nas duas. Faixas, tentativas que não entraram e como repetir: `benchmarks/BOTTLENECKS.md`.
- Não mudou: o tempo dos cartões, em que as esperas são de propósito, nem a resposta da IA (no uso real, 3,4 s por passo), que é da empresa.
- Com o desenho novo (30/12/2026), 3 voltas de cada versão, alternadas: janela em 0,80 s, ouvir em 3,01 s, comando em 0,306 s, processador só ouvindo em 4,2% de um núcleo, memória reservada de 115 MB. No mesmo dia, a versão de antes deu 0,75 s, 2,88 s, 0,290 s, 3,6% e 111 MB: só a memória mudou além da variação.

## Arquivos
- `abrir.pyw` é a entrada, que o atalho chama; `porta.py` mostra a janela "Carregando..." enquanto o resto carrega; `falar.ps1` abre o mesmo programa por um terminal.
- `rapido.py` programa principal; `visual.py` janelas do pop-up (onde aparecem, o clique e o mouse); `pintura.py` peças do desenho; `tema.py` cores do modo claro e do escuro; `barra.py`, `circulo.py`, `painel.py`, `tamanhos.py` e `ajustes.py` desenho de cada janela; `pranchas.py` grava as telas em PNG, para conferir sem abrir nada; `atalhos.py` e `comandos.py` entendem as frases sem IA; `janelas.py` age no Windows; `anki.py` botões e texto do cartão; `microfone.py` abre o microfone e separa as falas; `ouvido.py` transforma a fala em texto; `avalia.py` corrige os cartões; `termos.py` e `termos.txt` consertam a grafia dos termos; `conversa.py` memória da sessão; `leitor.py` voz; `uso.py` consumo e lista de modelos; `modelos.py` nomes, ordem e quanto cada modelo pensa (`modelos.json` é a última lista).
- `motores.py` ligação com o Freefall; `agentes.py` Claude e Antigravity; `juizo.py` regras locais; `olho.py` leitura do Windows; `confianca.py` só roda programa que ninguém mais pode trocar.
- `instalador/` monta o instalador: `Instalador.cs` (o trabalho e a janela), `janela.xaml` (o desenho dela), `Abridor.cs` (o `Ankidive.exe`) e `icone.py` (o ícone, com as cores de `tema.py`).
- `benchmarks/` mede o programa inteiro sempre do mesmo jeito (`python benchmarks/mede.py NOME 3`, com o Python do `.venv`), em uma área de trabalho invisível, com microfone, tela, IA e Anki de mentira. Os números e o que foi tentado estão em `benchmarks/BOTTLENECKS.md`.
- `tecla.txt` (opcional) troca a tecla: Ctrl direito, Insert, Pause, Scroll Lock ou Menu. Sem ele, vale qualquer Ctrl, porque o notebook da pessoa só tem o esquerdo. `ultimo.log`: registro da última sessão, com o que foi ouvido e por que foi aceito ou recusado.
- `README.md` é a página do GitHub, com as imagens de `imagens/`, recortadas das que `pranchas.py` gera.
- Todas as versões estão no Git (repositório público `anki-dive` no GitHub, antes `freefall-voz`). Decisões, cuidados e pendências para quem for continuar: `CONTEXTO-DO-PROJETO.md`.
- Para voltar atrás sem o Git: fechar o pop-up, apagar `motor.txt` (a versão antiga não entende os níveis) e extrair `versao-anterior-29-12-antes-da-engrenagem.zip` por cima desta pasta. `versao-anterior-28-12-antes-da-paciencia.zip` é a de antes de esperar as pausas, do corretor de termos e da correção em uma ida. `versao-anterior-28-12-antes-do-microfone.zip` é a de antes do detector de fala novo. `versao-anterior-28-12.zip` é a de antes do motor de voz novo e da permissão total. `versao-anterior-27-12.zip` é a de antes do modo rápido e do Anki.
- Freefall 0.3.2 em `.venv`, código oficial sem alteração: https://github.com/walidboulanouar/freefall (tag v0.3.2). Se atualizar, rodar os testes: as trocas são feitas na memória.
- Ideias trazidas do BUA Dive 3.0.0 (MIT, https://github.com/AliSharjeell/BUADive), reescritas aqui: comandos sem IA, lista numerada dos botões para a IA, abrir pelo nome, memória da sessão e permissão total. Não vieram: desenho, Blender e jogos.

## Defeitos corrigidos, com teste
- A fala sobre um cartão ("Bom…") só saía depois de o botão da nota ser apertado, em cima da pergunta seguinte. Agora sai com a resposta ainda na tela, e a nota espera ela acabar. Se o cartão já passou, a fala fica só escrita, e o cartão novo cala o que sobrou do anterior (30/12/2026).
- Nos cartões de oclusão, o verso repete a frente sem marcar onde a resposta começa: a pergunta era lida outra vez, junto com o nome do botão "Mostrar todas". Agora se lê só a resposta. E o mesmo cartão não é relido se os botões do Anki somem por um instante (30/12/2026).
- Pedidos que não terminavam iam junto com os seguintes, porque a lista de tarefas do Freefall ficava em disco. Agora cada pedido começa do zero.
- O que era dito enquanto o modelo pensava se perdia. Agora chega a ele ou vira o próximo pedido.
- O nome do programa sozinho ia para a IA como se fosse um pedido.
- Digitar um endereço no navegador e dar Enter era recusado depois de 20 s.
- Uma ação que falhava encerrava a tarefa inteira. Agora a IA fica sabendo e tenta de outro jeito.
- As perguntas pediam o Ctrl direito, que o notebook não tem: nada podia ser autorizado.
- Encostar no touchpad com a pergunta aberta descartava a ação que a pessoa tinha autorizado.
- Com um microfone amplificado, o ruído mantinha a gravação aberta por até 20 s: o comando demorava e saía misturado com outras falas.
- A cada pedido o microfone era fechado e reaberto. Agora fica aberto, e uma fala no meio da troca não se perde.
- Repetir o comando, por achar que não foi ouvido, fazia o pedido ir para a IA.
- Um teste abriu uma busca no Chrome de verdade. Agora os testes são impedidos de agir no computador, e nem enxergam o Anki aberto.
- A gravação fechava com 0,5 s de silêncio: 1 em cada 5 respostas de cartão chegava pela metade.
- Pedir a correção com outras palavras não valia: a IA dizia "pode responder" e as respostas eram ignoradas sem explicação. Só 3 de 38 jeitos comuns de pedir funcionavam; agora são 38 de 38, e 16 de 16 em frases novas. Resposta que fica sem nota mostra no pop-up o que falta.
- Um modelo mais forte, respondendo pela tela, seguiu dando "De novo" em cartões que ninguém tinha respondido (visto no ensaio).
- Com a leitura ligada, o que era dito por cima dela se perdia, e o começo da leitura contava como começo da resposta.
- Uma assinatura que travava prendia o pedido (visto: 50 s). Sem sinal de vida por 25 s, ou 12 s na nota de um cartão, passa para a próxima.
- Durante uma tarefa, o clique no botão de pausa passava através do pop-up. Agora só o clique da própria IA passa.
- Com o ChatGPT pensando, a pausa só valia quando ele respondesse. O que era dito logo depois de voltar se perdia, e o pedido cortado podia voltar sozinho.
- Trocar de assinatura no meio de uma tarefa que falhava devolvia para a que tinha acabado de ser largada.
- As falas da IA saíam em letra de 12 pontos, menos da metade do que se lê com conforto.
- Nas janelas novas, ajustar a transparência apagava o "não tomar o foco": clicar no pop-up tiraria o Anki da frente (visto no teste, antes de entrar em uso).
- Um botão "Mostrar resposta" dentro do próprio cartão fazia a resposta parecer pergunta: pedir "mostrar resposta" daria a nota "Bom". Agora só valem os botões de baixo da janela do Anki.
- Com o Claude ou o Antigravity, se a tela não desse imagem (bloqueada, por exemplo), a pausa demorava até 5 s, e o programa deles ficava aberto.
- Um erro ao abrir sumia sem aviso nenhum. Agora a janela diz que não abriu e que o motivo está em `ultimo.log`.
- No desenho novo, o clique na sombra da janela caía no pop-up, e ela fica em cima dos botões do Anki. A sombra virou outra janela, que o clique atravessa (visto no ensaio, antes de entrar em uso).
- Um símbolo que a letra das falas não tem (⇌, ℃, algarismo romano) saía como uma caixinha. Agora a frase usa a letra dos botões, quase igual (visto no ensaio, antes de entrar em uso).
- O nome do botão continuava escrito depois que uma fala tomava o lugar dele, com o mouse parado (visto no ensaio, antes de entrar em uso).

## Testes
- `.venv\Scripts\python.exe teste_rapido.py` (regras), `teste_motores.py` (Freefall real com tela, mouse e modelo falsos), `teste_voz.py` (reconhecedor real com gravações de `teste_audio`), `teste_microfone.py` (detector de fala real, sem abrir microfone), `teste_visual.py` (janelas de verdade, que nunca aparecem na tela), `teste_anki.py` (botões do Anki, com um Anki de mentira), `teste_abertura.py` (a abertura, a passagem da janela e a chave do Gemini, sempre inventada), `teste_tema.py` (os dois modos completos e o contraste de cada letra, ícone e sinal) e `teste_instalador.py` (instala, atualiza e remove de verdade em pastas temporárias; montar antes).
- São 365 testes (157 + 61 + 6 + 32 + 38 + 25 + 30 + 4 + 12). Cada defeito acima tem o seu, e foi conferido que o teste cai se o defeito voltar.
- Oito comandos no ruído imitado do Lark A1, pelo pop-up inteiro: 0,45 s da fala à ação, pior caso 0,52 s (28/12/2026, antes da otimização; não repetido depois dela).
- Revisão de cartões inteira em tempo real, com a regra dita por voz, leitura simulada e ChatGPT Terra: 3 de 3 na última rodada, com respostas começando antes de a leitura acabar. Com Claude Haiku, sem leitura: 3 de 4. A que falhou foi o modelo de voz, que escreveu hipo onde foi dito hiper.
- Feito também na tela de verdade, com janelas de teste: clicar, ditar, rolar, minimizar, trazer, fechar, trocar de aba e autorizar com o Ctrl (apertado por programa). E com as três IAs de verdade em uma tela falsa do Anki: regra por voz, comparação e nota.
- Comandos novos falados por cinco vozes sintéticas: 94% viraram a ação certa sem ruído e 83% com ruído de sala. É um número otimista, porque as frases foram ajustadas com essas mesmas gravações.
- Com as IAs de verdade, tela e mouse falsos (29/12/2026): os 26 modelos da lista clicaram em um desenho sem nome, com erro de até 7 pixels, e a pausa no meio da tarefa parou de 0,25 a 0,95 s depois nas três assinaturas. O Luna (6 e 5.6) às vezes clica de novo quando a tela quase não muda; a versão anterior também fazia isso.
- Os quatro tamanhos com cliques de verdade, em uma área de trabalho invisível: Pausar, menu de tamanhos e engrenagem funcionaram, e o clique da IA passou através da janela. O painel foi testado ao lado de um Anki separado, com cartões inventados: o Anki abriu lugar, os botões dele continuaram legíveis para o programa e ele voltou exatamente como estava. As janelas do desenho novo passaram pela mesma prova em 30/12/2026: cada botão, o clique na sombra e na quina chegando ao que está atrás, puxar, menu, gaveta e troca de modo. As telas, nos dois modos, foram comparadas com as cinco imagens de referência.
- Não testado: o desenho novo no uso real, o atalho novo com o microfone, uma assinatura e o Anki de verdade, a chave verdadeira do Gemini na entrada nova, os quatro tamanhos, a pausa e a engrenagem com a voz da pessoa e no uso real, um segundo monitor, a escala do Windows diferente de 100%, o nível "extra" em cada modelo, a correção de cartões com a voz da pessoa e a coleção real do Anki, a leitura de verdade saindo pelo alto-falante durante uma resposta e a permissão total em um programa de verdade. Nas vozes sintéticas, "errei" sozinho acertou 3 de 8; "marca errei", 7 de 8; "de novo", 6 de 6.

## Remover
Se veio do instalador: Configurações do Windows > Aplicativos > Ankidive. Se não: apagar esta pasta, a pasta `.freefall` do usuário (onde estão os modelos de voz) e os atalhos. O BUA Dive não é afetado.
