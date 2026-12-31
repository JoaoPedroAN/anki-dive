# Esperado

| Comportamento | Teste | Resultado |
|---|---|---|
| Pasta nova | instalar em silêncio em pasta vazia | programa, `.venv`, `Ankidive.exe` e atalhos; as peças importam |
| Atualizar | instalar de novo por cima | `ajustes.json` e `motor.txt` iguais |
| Pasta do projeto (`.git`) | instalar nela | só `Ankidive.exe` e atalhos; nenhum outro arquivo muda |
| Pasta com outras coisas | escolher uma pasta alheia | instala na subpasta `Ankidive`; se essa também for alheia, recusa |
| Falha no meio | uv que falha | código 1 e mensagem com o motivo |
| Remover | rodar o desinstalador | some a pasta instalada e os atalhos dela; atalho alheio fica |
| Remover sem marca | pasta sem a marca do instalador ou com `.git` | não apaga nada |
| Pop-up aberto | instalar com ele aberto | recusa e pede para fechar |
| `Ankidive.exe` | sem opção, `--simulado`, `--pausado` | passa `--real`; não passa; passa `--pausado` |
| Nada pessoal no pacote | listar o conteúdo | sem chave, ajustes, registros, `design/` |
