# Cua (trycua/cua) para o Ankidive: avaliação de 31/12/2026

Três agentes leram o código sem ver o parecer um do outro: defensor, crítico e avaliador. Ninguém executou o Cua. Commit lido: `1841d19`.

**Veredito dos três: não trocar o Freefall. Copiar uma ideia: apertar o botão pela acessibilidade do Windows, e usar o mouse só se falhar.**

O Cua é um conjunto grande: máquinas virtuais, macOS, testes de IA. Para cá só serviria o `cua-driver`, que é local e tem licença MIT.

| Critério | Hoje | Cua | Melhor |
|---|---|---|---|
| Segundo plano no Windows | move o mouse de verdade | aciona o botão sem mouse, com limites | Cua |
| Ver uma janela coberta | fotografa a tela inteira | fotografa só a janela | Cua |
| Anki | tecla só para a janela dele, sem mouse | nenhum teste com Anki ou Qt encontrado | hoje |
| Travas antes de enviar, apagar e pagar | tudo passa por elas | ligado direto à IA, passaria por fora | hoje |
| Estabilidade | 353 testes, uso diário | pré-lançamento, seis versões em três dias | hoje |
| Privacidade | a tela vai só para a assinatura | envia estatística de uso, sem conteúdo segundo eles; dá para desligar | hoje |
| Velocidade e memória | medidas | não achamos medida no Windows | não se sabe |

## O que pesa contra o "faz em segundo plano"
- No teste da própria Cua no Windows, 26 de 40 tarefas foram concluídas e só 11 (28%) sem incomodar a pessoa. Nas que usam vários programas, 0 de 15 (`blog/cua-driver-bench.md`, seção 2.2; driver 0.38). Os 58% são do macOS.
- Em programas Electron no Windows, só o clique esquerdo passa. Digitar, teclas e clique direito são recusados (`libs/cua-driver/docs/action-support.md`).
- Há relatos abertos de janela que pula para a frente (issue 6823).

## Onde encaixaria
- Lugar certo: `_executa`, em `motores.py`, depois das travas. Em `_posta` já é tarde: só restam "mover" e "apertar".
- Trocar só o clique evita roubar o mouse. Trabalhar em outra janela ao mesmo tempo exige mudar também a foto, a lista de botões, as travas e a interrupção pelo mouse.

## Menor experimento
Sem o Cua e sem IA: um script com perfil de teste do Anki, cartões inventados e o Bloco de Notas na frente. Aciona "Mostrar resposta" e "Bom" 20 vezes cada, e 10 botões inofensivos do Chrome.
Aprova com 38 de 40 no Anki e nenhum no cartão errado, 9 de 10 no Chrome, zero movimento do mouse, zero troca de janela e mediana de até 0,3 s. Os limites foram escolhidos pelo avaliador.
Se reprovar, repetir com o `cua-driver` em versão fixa, sem serviço e com `DO_NOT_TRACK=1`, pedindo autorização para instalar.

Cuidado: dar nota com o Anki atrás de outra janela pode avaliar um cartão que a pessoa não está vendo. Hoje `anki.py` impede isso de propósito.
