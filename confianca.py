"""Checagem de confiança para Windows, exigida pelo Freefall antes de rodar o Codex.

O Freefall só roda o programa do Codex se ninguém além do dono do computador
puder trocá-lo. O código original só sabe conferir isso no Mac e no Linux e,
no Windows, recusa. Aqui está a mesma regra com as permissões do Windows:
dono e escrita apenas para a própria pessoa, administradores e o sistema.
Na dúvida, a resposta é não.
"""
import os
from pathlib import Path

import ntsecuritycon as con
import win32api
import win32security as ws

from freefall.providers import chatgpt

# Sistema, Administradores e TrustedInstaller: já controlam o computador.
CONFIAVEIS = {"S-1-5-18", "S-1-5-32-544", "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"}
# "Criador" só vale para arquivos futuros; "direitos do proprietário" é o dono, já conferido.
NEUTROS = {"S-1-3-0", "S-1-3-4"}
ESCRITA = (
    con.FILE_WRITE_DATA | con.FILE_APPEND_DATA | con.FILE_DELETE_CHILD | con.DELETE
    | con.WRITE_DAC | con.WRITE_OWNER | con.GENERIC_WRITE | con.GENERIC_ALL
)  # fmt: skip
SO_HERANCA = 0x08  # INHERIT_ONLY_ACE: não se aplica a este item
# Variáveis que um programa do Windows precisa para abrir. Nenhuma é chave.
VARIAVEIS = {
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "PATHEXT",
    "COMSPEC", "HOMEDRIVE", "HOMEPATH", "USERNAME", "PROGRAMFILES", "PROGRAMDATA", "NUMBER_OF_PROCESSORS",
}  # fmt: skip


def _eu() -> str:
    ficha = ws.OpenProcessToken(win32api.GetCurrentProcess(), ws.TOKEN_QUERY)
    return ws.ConvertSidToStringSid(ws.GetTokenInformation(ficha, ws.TokenUser)[0])


def so_dono_altera(caminho: Path) -> bool:
    """Só a pessoa, administradores ou o sistema são donos e podem escrever?"""
    try:
        d = ws.GetNamedSecurityInfo(
            str(caminho), ws.SE_FILE_OBJECT, ws.OWNER_SECURITY_INFORMATION | ws.DACL_SECURITY_INFORMATION
        )
        ok = CONFIAVEIS | {_eu()}
        dono, lista = d.GetSecurityDescriptorOwner(), d.GetSecurityDescriptorDacl()
        if dono is None or lista is None or ws.ConvertSidToStringSid(dono) not in ok:
            return False  # sem lista de permissões, qualquer um escreve
        for i in range(lista.GetAceCount()):
            (tipo, marcas), mascara, sid = lista.GetAce(i)[:3]
            if tipo == ws.ACCESS_DENIED_ACE_TYPE or marcas & SO_HERANCA:
                continue
            if tipo != ws.ACCESS_ALLOWED_ACE_TYPE:
                return False  # permissão de tipo que não sei ler
            if mascara & ESCRITA and ws.ConvertSidToStringSid(sid) not in ok | NEUTROS:
                return False
        return True
    except Exception:
        return False


def instala() -> None:
    """Ensina a checagem ao Freefall. Nada muda fora do Windows."""
    if os.name != "nt":
        return
    chatgpt.ownership_issue = lambda: None
    chatgpt._safe_owner = lambda caminho: so_dono_altera(Path(caminho))
    chatgpt._ENV_KEEP |= VARIAVEIS
    chatgpt._SYSTEM_PATH[:] = [os.path.join(os.environ["SYSTEMROOT"], "System32"), os.environ["SYSTEMROOT"]]


def acha(programa: str) -> str | None:
    """Caminho confiável do programa (codex.exe, claude.exe...) nas pastas do PATH."""
    for pasta in chatgpt._path_dirs(dict(os.environ)):
        if achado := chatgpt.trusted_executable(os.path.join(pasta, programa)):
            return achado
    return None
