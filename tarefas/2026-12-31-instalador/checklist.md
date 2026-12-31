# Instalador com janela e Ankidive.exe: checklist

Pedido: trocar o "rodar um script e liberar" por um instalador bonito ou um executável direto.
Modo: uma conversa (a verificação é de um agente novo)
Próximo passo: ver a primeira etapa sem marca

- [x] 01 Planejar
- [x] 02 Definir o esperado e os testes (`02_esperado.md`)
- [ ] 03 Executar
- [ ] 04 Verificar (subagente novo, sem o contexto da conversa)
- [ ] 05 Juntar

## Plano
- `Ankidive.exe`: abre o pop-up, com ícone, sem janela preta.
- `Instalar-Ankidive.exe`: um arquivo só. Em computador novo, instala tudo; na pasta do projeto (com `.git`), só cria o `Ankidive.exe` e os atalhos.
- Compilado com o csc e o WPF que já vêm no Windows: nada novo para baixar.
- Não pode quebrar: a pasta em uso, `motor.txt`, `ajustes.json`, `chave.dat` e a `.venv`.
- Limite: sem assinatura digital paga, o Windows pode avisar "editor desconhecido" em arquivo baixado da internet.
