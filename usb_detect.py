"""
usb_detect.py

Deteccao de pen drives (dispositivos removiveis) no Windows e
verificacao se ja existe uma instalacao do OPL na raiz do drive.

Usa apenas ctypes/stdlib (sem dependencias externas). Em sistemas
que nao sejam Windows, list_removable_drives() sempre retorna uma
lista vazia (o app ainda funciona, so essa deteccao fica inativa).
"""

from __future__ import annotations

import os
import string
import sys
from dataclasses import dataclass

DRIVE_REMOVABLE = 2

# Arquivos/pastas que indicam uma instalacao do OPL na raiz do drive
_OPL_MARKERS = ("OPNPS2LD.ELF", "opl.elf", "CFG", "ART", "DVD", "CD", "ul.cfg")


@dataclass
class DriveInfo:
    letter: str          # ex: "D:\\"
    has_opl: bool
    opl_markers_found: list[str]


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def list_removable_drives() -> list[str]:
    """Retorna as letras (ex: ['D:\\\\', 'E:\\\\']) dos drives removiveis conectados."""
    if not _is_windows():
        return []

    import ctypes

    kernel32 = ctypes.windll.kernel32
    bitmask = kernel32.GetLogicalDrives()
    drives = []
    for i, letter in enumerate(string.ascii_uppercase):
        if bitmask & (1 << i):
            root = f"{letter}:\\"
            if kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == DRIVE_REMOVABLE:
                drives.append(root)
    return drives


def inspect_drive(root: str) -> DriveInfo:
    """Verifica se o drive ja tem uma instalacao do OPL (procura por
    marcadores conhecidos na raiz: ELF do OPL, pastas CFG/ART/DVD/CD, ul.cfg).
    """
    found = [m for m in _OPL_MARKERS if os.path.exists(os.path.join(root, m))]
    return DriveInfo(letter=root, has_opl=len(found) > 0, opl_markers_found=found)


class UsbWatcher:
    """Observador simples por polling: chama on_new_drive(DriveInfo) sempre
    que um pen drive novo (que nao estava presente na ultima checagem)
    e detectado. Pensado para ser chamado periodicamente via
    Tk.after(), sem precisar de threads ou dependencias de sistema.
    """

    def __init__(self):
        self._known: set[str] = set(list_removable_drives())

    def poll(self) -> list[DriveInfo]:
        current = set(list_removable_drives())
        new_drives = current - self._known
        self._known = current
        return [inspect_drive(d) for d in sorted(new_drives)]
