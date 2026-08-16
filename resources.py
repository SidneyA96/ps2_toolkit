"""
resources.py

Resolve caminhos de arquivos de dados (base de titulos, icone) tanto
rodando a partir do codigo-fonte quanto rodando como .exe empacotado
pelo PyInstaller, que extrai os arquivos de dados (declarados no
build.spec) pra uma pasta temporaria apontada por sys._MEIPASS.
"""

from __future__ import annotations

import os
import sys


def resource_path(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)
