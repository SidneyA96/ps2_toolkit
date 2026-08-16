"""
opl_setup.py

Cria a estrutura de pastas que o Open PS2 Loader espera na raiz do
dispositivo (pen drive USB, MX4SIO, iLink ou compartilhamento SMB).

Lista de pastas confirmada na documentacao oficial do projeto (secao
"How to use" do README, tabela "OPL uses the following directory tree
structure across HDD, SMB, and USB modes"):
    https://github.com/ps2homebrew/Open-PS2-Loader/blob/master/README.md

    CD    - jogos em midia CD
    DVD   - imagens DVD5/DVD9
    VMC   - memory cards virtuais
    CFG   - configuracao por jogo
    ART   - capas/artes
    THM   - temas
    LNG   - traducoes
    CHT   - cheats
    APPS  - aplicativos homebrew (ELF)

O proprio OPL cria essas pastas sozinho na primeira vez que roda e
detecta o dispositivo - esta funcao so adianta esse passo pra quem
ainda nao rodou o OPL no pen drive, ou quer confirmar que a estrutura
esta completa antes de copiar os jogos.
"""

from __future__ import annotations

import os

OPL_FOLDERS = ("CD", "DVD", "VMC", "CFG", "ART", "THM", "LNG", "CHT", "APPS")


def missing_opl_folders(root_dir: str) -> list[str]:
    """Retorna quais das pastas do OPL_FOLDERS ainda nao existem em root_dir."""
    return [name for name in OPL_FOLDERS if not os.path.isdir(os.path.join(root_dir, name))]


def ensure_opl_structure(root_dir: str) -> dict[str, list[str]]:
    """Garante que todas as pastas de OPL_FOLDERS existam dentro de root_dir.

    Nao apaga nem sobrescreve nada - so cria (com os.makedirs) as pastas
    que ainda nao existem. Retorna um dict com duas listas: "created"
    (pastas criadas agora) e "already_existed" (pastas que ja estavam la).
    """
    created: list[str] = []
    already_existed: list[str] = []

    for name in OPL_FOLDERS:
        path = os.path.join(root_dir, name)
        if os.path.isdir(path):
            already_existed.append(name)
        else:
            os.makedirs(path, exist_ok=True)
            created.append(name)

    return {"created": created, "already_existed": already_existed}
