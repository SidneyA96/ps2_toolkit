"""
game_lookup.py

Busca de jogos de PS2 por nome, pra quem nao sabe o serial (Game ID) de
cor. Usa como base de dados o mapeamento serial -> titulo publicado pelo
projeto niemasd/GameDB-PS2 (github.com/niemasd/GameDB-PS2, arquivo de
release PS2.titles.json), empacotado localmente em data/ps2_titles.json -
isso evita depender de internet so pra buscar um nome, e ja cobre a
maioria das edicoes/regioes de cada jogo (SLUS americano, SLES europeu,
SLPS/SLPM japones etc).
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from resources import resource_path

DATA_PATH = resource_path("data", "ps2_titles.json")
DEFAULT_LIMIT = 30


@dataclass
class GameMatch:
    title: str
    serial: str


def _fold(text: str) -> str:
    """Baixa-caixa e sem acentos, pra comparação por substring tolerante."""
    normalized = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return without_accents.casefold()


@lru_cache(maxsize=1)
def _load_titles() -> dict[str, str]:
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def search_games_by_name(query: str, limit: int = DEFAULT_LIMIT) -> list[GameMatch]:
    """Busca jogos cujo titulo contem query (substring, sem diferenciar
    maiusculas/minusculas nem acentos). Um mesmo jogo costuma aparecer
    varias vezes na base, uma por edicao/regiao (serial diferente) -
    todas as correspondencias sao retornadas (ate o limite), ordenadas
    por titulo. Lista vazia se query for vazio ou nada for encontrado.
    """
    query = query.strip()
    if not query:
        return []

    needle = _fold(query)
    matches = [
        GameMatch(title=title, serial=serial)
        for serial, title in _load_titles().items()
        if needle in _fold(title)
    ]
    matches.sort(key=lambda m: (m.title.lower(), m.serial))
    return matches[:limit]
