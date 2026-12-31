<div align="center">

<img src="imagens/icone.png" width="120" alt="Ícone do Ankidive: um microfone dentro de um anel verde">

# Ankidive

**Peça em voz alta, em português. Ele faz no seu computador.**

Revise o Anki sem encostar no teclado, abra programas, pesquise e deixe a IA cuidar do resto.

[**Baixar o instalador**](https://github.com/JoaoPedroAN/anki-dive/releases/latest/download/Instalar-Ankidive.exe) · [Manual completo](LEIA-ME.md) · Windows 11

</div>

![Barra do Ankidive ouvindo, dando a nota de um cartão, pedindo autorização, fazendo um pedido e pausada, nos modos escuro e claro](imagens/barra.png)

## O que ele faz

- **Corrige seus cartões do Anki.** Você responde em voz alta, ele vira o cartão, dá a nota e diz o que faltou.
- **Obedece na hora.** "Abre o Word" ou "mostrar resposta" são feitos no próprio computador, sem IA, em cerca de 0,3 s.
- **Resolve o que é mais complicado.** Nos outros pedidos, uma IA olha a tela e clica por você.
- **Usa a assinatura que você já tem.** ChatGPT, Claude ou Antigravity, sem chave de API.
- **Pergunta antes do que é sério.** Enviar, apagar e pagar pedem a sua autorização, a não ser que você ligue a permissão total.
- **Transcreve a voz no computador.** O áudio do microfone não vai para a internet.

## Instalar

1. Baixe o [`Instalar-Ankidive.exe`](https://github.com/JoaoPedroAN/anki-dive/releases/latest/download/Instalar-Ankidive.exe).
2. Abra e clique em **Instalar**. Não precisa ser administrador. Ele baixa até 1 GB e pode levar uns 10 minutos.
3. Abra o **Ankidive** pelo ícone da Área de Trabalho.

<img src="imagens/instalador.png" width="640" alt="Janela do instalador, com a pasta e as opções de atalho">

> [!NOTE]
> O instalador não tem assinatura digital, que é paga. O Windows pode mostrar "O Windows protegeu o computador". Se você baixou daqui e quiser continuar, clique em **Mais informações** e em **Executar assim mesmo**.

**O que é preciso ter**

| Para | Precisa de |
|---|---|
| Comandos simples | Windows 11 e um microfone |
| Pedidos com IA e correção de cartões | Codex, Claude Code ou Antigravity instalado, com o login feito |
| Corrigir cartões por voz | Anki com o complemento AnkiMCP, na porta 3141 |

Para remover: Configurações do Windows > Aplicativos > Ankidive.

## Usar

O pop-up já abre ouvindo. É só falar:

| Diga | Ele faz |
|---|---|
| "mostrar resposta", "difícil", "de novo" | responde ao cartão do Anki |
| "abre o YouTube", "abre a pasta Downloads" | abre programa, site ou pasta |
| "pesquisa sepse no PubMed" | faz a busca |
| "aumenta o volume", "troca de janela" | mexe no Windows |
| "Ankidive, abre o YouTube e clica no primeiro vídeo" | a IA assume o que não é simples |

- **Pausar:** o botão da barra ou um toque curto no Ctrl. O microfone desliga de verdade.
- **Interromper uma tarefa:** diga "para" ou aperte Esc duas vezes.
- **Se ele não reagir:** comece a frase com "Ankidive".

### Corrigir cartões por voz

1. Abra uma revisão no Anki e ligue o modo rápido, no raio.
2. Diga "avalia as minhas respostas".
3. Responda com calma: ele espera as suas pausas.

![Painel ao lado do Anki, com a nota, o que faltou e o histórico das falas](imagens/ao-lado-do-anki.png)

### Do seu jeito

São quatro tamanhos, do círculo ao painel ao lado do Anki, com modo claro e escuro. Na engrenagem você escolhe a assinatura, o modelo, a voz e quanto a IA pensa antes de agir.

![Configurações, com tamanho, modo, voz e os modelos de cada assinatura](imagens/configuracoes.png)

![Tamanho círculo, com a nota e o pedido de autorização em um balão](imagens/circulo.png)

## Privacidade e cuidados

- Só ouvindo, nada é fotografado. A tela inteira só vai para a empresa da sua assinatura quando um pedido precisa da IA.
- Na correção de cartões vão só os textos: a pergunta, a resposta certa e o que você disse.
- A leitura em voz alta usa vozes da Microsoft pela internet e começa desligada.
- A IA pode errar, tanto no clique quanto na nota. Confira o que for importante.
- Na permissão total ele não pergunta nada, vale para qualquer voz que o microfone ouvir, e um texto na tela pode enganar a IA. Ligue só quando precisar.

Os detalhes estão em [Privacidade](LEIA-ME.md#privacidade), no manual.

## Para quem quer mexer no código

É Python 3.13, com quase 400 testes automáticos. Comece por [CONTEXTO-DO-PROJETO.md](CONTEXTO-DO-PROJETO.md), que tem as decisões e a instalação à mão. O instalador é montado por [instalador/montar.ps1](instalador/montar.ps1), só com o que já vem no Windows.

## Créditos

- [Freefall](https://github.com/walidboulanouar/freefall) (MIT): a base que controla o computador.
- [BUA Dive](https://github.com/AliSharjeell/BUADive) (MIT): ideias reescritas aqui, como os comandos sem IA e a lista numerada dos botões.

Projeto independente, sem ligação com o Anki, a OpenAI, a Anthropic, o Google ou a Microsoft. As imagens saem do próprio programa, com exemplos inventados.

## Licença

[MIT](LICENSE): pode usar, copiar e modificar, desde que mantenha o aviso com o nome do autor.
