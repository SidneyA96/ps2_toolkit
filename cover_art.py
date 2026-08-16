"""
cover_art.py

Baixa capas de jogos de PS2 do acervo publico xlenore/ps2-covers
(github.com/xlenore/ps2-covers) e salva na pasta ART do OPL, com o
nome de arquivo que o OPL espera para reconhecer a arte automaticamente.

Convencao de nomes que o OPL le da pasta ART:
    <GAME_ID>_COV.jpg   -> capa frontal
    <GAME_ID>_COV2.jpg  -> capa traseira (nao baixada por este modulo)
    <GAME_ID>_LAB.jpg   -> label do disco (nao baixada por este modulo)
Onde <GAME_ID> mantem o formato original com underscore e ponto,
ex: SLUS_211.06_COV.jpg
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request

from ul_format import normalize_id_dash

COVER_URL_TEMPLATE = "https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/{serial}.jpg"


def fetch_cover_bytes(game_id: str, timeout: int = 15) -> bytes | None:
    """Busca os bytes da capa frontal no acervo para o game_id informado
    (usado apenas para montar a URL de busca), sem salvar nada em disco.

    Retorna os bytes da imagem, ou None se a capa nao foi encontrada no
    acervo (404). Usado tanto por download_cover() quanto pela busca
    manual por ID alternativo na interface (que mostra uma previa antes
    de decidir sob qual Game ID salvar).
    """
    serial = normalize_id_dash(game_id)
    url = COVER_URL_TEMPLATE.format(serial=serial)

    request = urllib.request.Request(url, headers={"User-Agent": "ps2-toolkit"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    except urllib.error.URLError:
        raise


def save_cover_bytes(data: bytes, game_id: str, art_dir: str) -> str:
    """Salva os bytes de uma capa em <art_dir>/<game_id>_COV.jpg (o
    game_id aqui e o do jogo de destino, nao necessariamente o mesmo
    usado pra buscar a imagem). Retorna o caminho do arquivo salvo.
    """
    os.makedirs(art_dir, exist_ok=True)
    dest_path = os.path.join(art_dir, f"{game_id}_COV.jpg")
    with open(dest_path, "wb") as f:
        f.write(data)
    return dest_path


def download_cover(game_id: str, art_dir: str, timeout: int = 15) -> str | None:
    """Baixa a capa frontal para <art_dir>/<game_id>_COV.jpg.

    Retorna o caminho do arquivo salvo, ou None se a capa nao foi
    encontrada no acervo (nem todo jogo tem cover disponivel).
    """
    data = fetch_cover_bytes(game_id, timeout=timeout)
    if data is None:
        return None
    return save_cover_bytes(data, game_id, art_dir)
