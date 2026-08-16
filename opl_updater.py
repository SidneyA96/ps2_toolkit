"""
opl_updater.py

Baixa a build mais recente do Open PS2 Loader diretamente do
repositorio oficial (github.com/ps2homebrew/Open-PS2-Loader) e
instala/atualiza no pen drive selecionado.

O projeto publica a build mais recente sempre no mesmo link fixo
(tag "latest"), como um arquivo .7z:
    https://github.com/ps2homebrew/Open-PS2-Loader/releases/download/latest/OPNPS2LD.7z

Extracao de .7z:
  - Se o pacote opcional "py7zr" estiver instalado, a extracao e
    automatica.
  - Caso contrario, o arquivo e apenas baixado e o usuario e avisado
    para extrair manualmente com o 7-Zip (gratuito, 7-zip.org) - isso
    evita depender de uma lib externa so para esse passo.

Este modulo so baixa/copia arquivos "core" do OPL (o ELF e pastas de
recursos). Ele NAO sobrescreve por padrao as pastas de configuracao
do usuario (CFG, LNG, ART, tema) se voce optar por preservar_config=True,
para nao perder personalizacoes/senhas de rede salvas etc.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import urllib.request

LATEST_URL = "https://github.com/ps2homebrew/Open-PS2-Loader/releases/download/latest/OPNPS2LD.7z"
PRESERVE_ON_UPDATE = {"CFG", "LNG", "ART", "THM", "CHT", "SCR", "VMC"}


def download_latest(dest_dir: str, log=lambda msg: None) -> str:
    """Baixa o OPNPS2LD.7z mais recente para dest_dir. Retorna o caminho do arquivo."""
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, "OPNPS2LD.7z")

    log("Baixando build mais recente do OPL...")
    request = urllib.request.Request(LATEST_URL, headers={"User-Agent": "ps2-toolkit"})
    with urllib.request.urlopen(request, timeout=60) as response, open(dest_path, "wb") as out:
        shutil.copyfileobj(response, out)
    log(f"Download concluido: {dest_path}")
    return dest_path


def _try_extract_7z(archive_path: str, extract_to: str, log) -> bool:
    try:
        import py7zr  # dependencia opcional
    except ImportError:
        return False

    log("Extraindo com py7zr...")
    os.makedirs(extract_to, exist_ok=True)
    with py7zr.SevenZipFile(archive_path, mode="r") as archive:
        archive.extractall(path=extract_to)
    return True


def install_or_update(usb_root: str, log=lambda msg: None, preserve_config: bool = True) -> dict:
    """Baixa e instala/atualiza o OPL na raiz do pen drive (usb_root).

    Retorna um dict com o status: {"installed": bool, "manual_extract_needed": bool,
    "archive_path": str}
    """
    with tempfile.TemporaryDirectory(prefix="opl_update_") as tmp_dir:
        archive_path = download_latest(tmp_dir, log)
        extract_dir = os.path.join(tmp_dir, "extracted")

        extracted = _try_extract_7z(archive_path, extract_dir, log)
        if not extracted:
            # Sem py7zr disponivel: entrega o .7z pro usuario extrair na mao
            final_archive = os.path.join(usb_root, "OPNPS2LD.7z")
            shutil.copy2(archive_path, final_archive)
            log("py7zr nao esta instalado - o arquivo .7z foi copiado pro pen drive.")
            log("Extraia OPNPS2LD.7z na raiz do pen drive usando o 7-Zip e apague o .7z depois.")
            return {"installed": False, "manual_extract_needed": True, "archive_path": final_archive}

        log(f"Copiando arquivos para {usb_root} ...")
        for item in os.listdir(extract_dir):
            src = os.path.join(extract_dir, item)
            dst = os.path.join(usb_root, item)
            if preserve_config and item.upper() in PRESERVE_ON_UPDATE and os.path.exists(dst):
                log(f"Preservando pasta existente: {item} (nao sobrescrita)")
                continue
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dst)
        log("OPL instalado/atualizado com sucesso.")
        return {"installed": True, "manual_extract_needed": False, "archive_path": archive_path}
