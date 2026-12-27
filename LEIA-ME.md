# Freefall por voz (Windows)

Pop-up que ouve um pedido e mexe no computador. Quem decide os passos são as assinaturas (ChatGPT, Claude, Antigravity), sem chave de API.

## Uso
- Atalhos na Área de Trabalho: "Freefall Voz (REAL)" age de verdade; "Freefall Voz (simulado)" só mostra o que faria.
- O pop-up abre ouvindo. Ctrl direito (toque curto) pausa e retoma; numa pergunta, autoriza. Esc duas vezes para a tarefa. ✕ fecha.
- Se não reagir, comece com "Freefall": aí sempre vale como pedido.
- O nome azul é a assinatura em uso, que recebe a tela. Um clique troca, e a escolha fica em `motor.txt`.

## Assinaturas (medidas em 27/12/2026, com tela artificial)
| Assinatura | Como entra | "Abra a calculadora" |
|---|---|---|
| ChatGPT (`chatgpt:gpt-6-luna`) | programa oficial Codex, pelo suporte do próprio Freefall | cerca de 5 s |
| Claude (`claude-code:haiku`) | programa oficial Claude Code, com duas ferramentas locais | cerca de 5 s |
| Antigravity (`antigravity:gemini-4-hydrogen-low`) | entrada oficial `agy acp`, com as mesmas duas ferramentas | cerca de 11 s |

- Ordem padrão: ChatGPT, Claude, Antigravity. ChatGPT primeiro para não gastar o limite do Claude Code. Se uma falha, passa para a próxima e repete o pedido sozinho, desde que nada tenha sido feito.
- Os limites são os mesmos do uso normal de cada plano.
- Decisão: nunca ler nem copiar login ou token. Claude e Antigravity não podem ser usados como "modelo escondido" de outro programa (termos lidos em 27/12/2026), por isso o programa oficial é que conduz a tarefa. A Anthropic não tem página que trate de `claude -p` em script pessoal.
- O Codex desta pessoa passa pelo `codex-lb`, que dobrava a espera. Só aqui ele fala direto com o ChatGPT (`DIRETO` em `motores.py`); a configuração do Codex não mudou.
- API do Gemini: fora do uso normal. Para voltar, pôr `gemini:gemini-3-flash-preview` em `motor.txt` (chave em `chave.dat`, trocada por `configurar-chave.ps1`).

## Privacidade
- A voz é transcrita no computador (parakeet:v3), e a decisão "é um pedido?" também é local (`juizo.py`).
- Durante um pedido, a tela inteira vai para a empresa da assinatura em uso.
- O Antigravity guarda no computador cada conversa com as imagens da tela. Para ver e apagar: `agy conversations list` e `agy conversations clean ID`.

## Travas
- Antes de cada ação, o Windows informa o que está sob o clique ou com o cursor (`olho.py`), e `juizo.motivo` decide se pergunta: enviar, apagar, pagar, senha, comando no terminal ou alvo desconhecido em pedido sensível. Sem o toque em 20 s, não faz e para. As travas do Freefall continuam valendo.
- Claude roda sem ferramentas próprias. O Antigravity lê arquivos sem pedir; se tentar qualquer coisa além das duas ferramentas e das próprias imagens, a tarefa para na hora (`permitida` em `agentes.py`).

## Arquivos
- `rapido.py` pop-up; `motores.py` ligação com o Freefall; `agentes.py` Claude e Antigravity; `juizo.py` regras locais; `olho.py` leitura do Windows; `confianca.py` só roda programa que ninguém mais pode trocar.
- `tecla.txt` (opcional): ctrl direito, insert, pause, scroll lock ou menu. `ultimo.log`: registro da última sessão.
- Freefall 0.3.2 em `.venv`, código oficial sem alteração: https://github.com/walidboulanouar/freefall (tag v0.3.2). Se atualizar, rodar os testes: as trocas são feitas na memória.

## Testes
- `.venv\Scripts\python.exe teste_rapido.py` (regras) e `.venv\Scripts\python.exe teste_motores.py` (Freefall real com tela, mouse e modelo falsos).
- Não testado por mim: cliques reais com o microfone real nesta versão.

## Remover
`.venv\Scripts\freefall.exe speech-model remove parakeet:v3`, depois apagar esta pasta e os atalhos.
