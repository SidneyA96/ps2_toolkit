"""
ul_format.py

Logica para converter ISOs de PS2 para o formato ul.cfg/USBExtreme
que o OPL le em dispositivos FAT32, alem de utilitarios de ID/CRC
usados tambem pelo modulo de capas (cover_art.py).

O formato ul.cfg foi documentado pela comunidade de homebrew do PS2
(nao existe especificacao oficial da Sony ou do projeto OPL). Testado
contra a descricao publica mais confiavel disponivel no momento da
escrita. Recomenda-se sempre validar com um jogo pequeno antes de
converter uma colecao inteira.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

CHUNK_SIZE = 1024 * 1024 * 1024  # 1 GiB por parte
UL_CFG_RECORD_SIZE = 64

_BOOT2_PATTERN = re.compile(rb"BOOT2\s*=\s*cdrom0?\\?:?\\([A-Za-z0-9_.]+);1")


@dataclass
class ConversionResult:
    display_name: str
    game_id: str
    ul_id: str
    crc32: int
    num_parts: int
    total_bytes: int
    part_files: list[str]


@dataclass
class UlGameEntry:
    display_name: str
    game_id: str
    num_parts: int
    media: str  # "dvd", "cd" ou "desconhecido"


def opl_crc32(name: str) -> int:
    """CRC32 nao-padrao usado pelo OPL para nomear os arquivos ul.*

    Poly: 0x04C11DB7. Processa strlen(name) + 1 bytes (inclui o
    terminador nulo), com XOR quando o bit mais significativo esta
    setado (variante MSB-first classica da familia CRC-32/BZIP2).
    """
    poly = 0x04C11DB7
    crc = 0xFFFFFFFF
    data = name.encode("ascii", errors="ignore") + b"\x00"
    for byte in data:
        crc ^= (byte << 24) & 0xFFFFFFFF
        for _ in range(8):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ poly) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
    return crc


def extract_game_id(iso_path: str) -> str | None:
    """Tenta extrair o Game ID (ex: SLUS_123.45) lendo o SYSTEM.CNF
    de dentro do ISO. Faz uma busca heuristica pelo padrao BOOT2 nos
    primeiros 16MB do arquivo, o que cobre a grande maioria dos ISOs
    ISO9660 padrao (o SYSTEM.CNF fica perto do inicio do filesystem).
    """
    with open(iso_path, "rb") as f:
        chunk = f.read(16 * 1024 * 1024)
    match = _BOOT2_PATTERN.search(chunk)
    if match:
        return match.group(1).decode("ascii").split(";")[0]
    return None


_GAME_ID_PATTERN = re.compile(r"^([A-Z]{4})[_-]?(\d{3})\.?(\d{2})$")


def normalize_game_id(game_id: str) -> str:
    """Normaliza um Game ID pro formato interno usado por este modulo:
    prefixo de 4 letras + underscore + 3 digitos + ponto + 2 digitos
    (ex: SLUS_211.34).

    Existem dois formatos de Game ID em circulacao nessa ferramenta:
      - Formato "original" (com underscore e ponto), o que aparece no
        SYSTEM.CNF do proprio jogo e o que este modulo usa internamente
        em toda parte: ex: SLUS_211.34
      - Formato "serial" (com traco, sem ponto), usado por bancos de
        dados externos como capas e a busca por nome (game_lookup.py,
        que devolve GameMatch.serial nesse formato): ex: SLUS-21134

    Sem essa normalizacao na entrada, um Game ID escolhido pela busca
    por nome (formato com traco) e passado direto pra split_iso() ou
    rename_ul_game() gerava nomes de arquivo ul.* e um registro de
    ul.cfg com o separador errado (traco em vez de underscore),
    quebrando a conversao (ou pior, "funcionando" mas gerando um Game ID
    que o OPL nao reconhece). Por isso normalize_id_underscore() e
    normalize_id_dash() abaixo sempre passam a entrada por aqui primeiro.

    Se o formato nao bater com o esperado (4 letras + 5 digitos), devolve
    a string como veio (so em maiusculas e sem espaco nas pontas) - deixa
    o erro aparecer mais adiante com mais contexto, em vez de mascarar um
    ID realmente invalido.
    """
    candidate = game_id.strip().upper()
    match = _GAME_ID_PATTERN.match(candidate)
    if not match:
        return candidate
    prefix, first, second = match.groups()
    return f"{prefix}_{first}.{second}"


def normalize_id_underscore(game_id: str) -> str:
    """SLUS_123.45 (ou SLUS-12345) -> SLUS_12345 (usado no nome dos
    arquivos ul.* e no ul.cfg). Ver normalize_game_id() pros dois
    formatos de entrada aceitos."""
    return normalize_game_id(game_id).replace(".", "")


def normalize_id_dash(game_id: str) -> str:
    """SLUS_123.45 (ou SLUS-12345) -> SLUS-12345 (formato 'serial' usado
    por bancos de capas). Ver normalize_game_id() pros dois formatos de
    entrada aceitos."""
    return normalize_game_id(game_id).replace("_", "-").replace(".", "")


def update_ul_cfg(out_dir: str, display_name: str, ul_id: str, num_parts: int, media: str) -> None:
    """Adiciona/atualiza um registro de 64 bytes no ul.cfg.

    Layout do registro (offsets documentados pela comunidade):
      0x00 (32B) nome de exibicao, ASCII, preenchido com zeros
      0x20 (15B) "ul." + game id, preenchido com zeros
      0x2F (1B)  numero de partes
      0x30 (1B)  tipo de midia (0x14 = DVD, 0x12 = CD)
      0x35 (1B)  0x08 (byte magico USBExtreme)
      restante   reservado / zero
    """
    cfg_path = os.path.join(out_dir, "ul.cfg")
    media_byte = 0x14 if media == "dvd" else 0x12

    name_field = display_name.encode("ascii", errors="ignore")[:32].ljust(32, b"\x00")
    id_field = f"ul.{ul_id}".encode("ascii")[:15].ljust(15, b"\x00")

    record = bytearray(UL_CFG_RECORD_SIZE)
    record[0x00:0x20] = name_field
    record[0x20:0x2F] = id_field
    record[0x2F] = num_parts
    record[0x30] = media_byte
    record[0x35] = 0x08

    existing = b""
    if os.path.exists(cfg_path):
        with open(cfg_path, "rb") as f:
            existing = f.read()

    usable_len = len(existing) - (len(existing) % UL_CFG_RECORD_SIZE)
    records = [existing[i:i + UL_CFG_RECORD_SIZE] for i in range(0, usable_len, UL_CFG_RECORD_SIZE)]
    id_prefix = id_field.rstrip(b"\x00")
    records = [r for r in records if not r[0x20:0x2F].startswith(id_prefix)]
    records.append(bytes(record))

    with open(cfg_path, "wb") as f:
        for r in records:
            f.write(r)


def _reconstruct_game_id(ul_id: str) -> str:
    """Reconstroi o Game ID com ponto (ex: SLUS_12345 -> SLUS_123.45) a
    partir do ID gravado no ul.cfg, que nao tem ponto (ver normalize_id_underscore).
    Assume o padrao consistente dos seriais de PS2 (4 letras + '_' + 5
    digitos, ponto sempre antes dos ultimos 2 digitos). Se o formato nao
    bater com o esperado, devolve o ID como esta gravado.
    """
    if "_" not in ul_id:
        return ul_id
    prefix, _, digits = ul_id.partition("_")
    if len(digits) != 5 or not digits.isdigit():
        return ul_id
    return f"{prefix}_{digits[:3]}.{digits[3:]}"


def list_ul_games(out_dir: str) -> list[UlGameEntry]:
    """Le o ul.cfg de out_dir e retorna os jogos ja cadastrados nele -
    por exemplo, jogos convertidos anteriormente pelo USBUtil ou por uma
    execucao anterior deste programa. Usa o mesmo layout de registro de
    64 bytes escrito por update_ul_cfg(). Retorna lista vazia se a pasta
    nao tiver ul.cfg ainda.
    """
    cfg_path = os.path.join(out_dir, "ul.cfg")
    if not os.path.isfile(cfg_path):
        return []

    with open(cfg_path, "rb") as f:
        data = f.read()

    usable_len = len(data) - (len(data) % UL_CFG_RECORD_SIZE)
    games: list[UlGameEntry] = []
    for i in range(0, usable_len, UL_CFG_RECORD_SIZE):
        record = data[i:i + UL_CFG_RECORD_SIZE]
        name = record[0x00:0x20].rstrip(b"\x00").decode("ascii", errors="replace")
        id_field = record[0x20:0x2F].rstrip(b"\x00").decode("ascii", errors="replace")
        ul_id = id_field[3:] if id_field.startswith("ul.") else id_field
        if not name and not ul_id:
            continue
        media = {0x14: "dvd", 0x12: "cd"}.get(record[0x30], "desconhecido")
        games.append(UlGameEntry(
            display_name=name,
            game_id=_reconstruct_game_id(ul_id),
            num_parts=record[0x2F],
            media=media,
        ))
    return games


def _rename_ul_cfg_record(out_dir: str, ul_id: str, new_display_name: str) -> None:
    """Atualiza so o campo de nome (32 bytes, offset 0x00) do registro de
    ul_id dentro do ul.cfg, preservando id, numero de partes, midia e o
    resto do registro exatamente como estavam. Usado por rename_ul_game().
    """
    cfg_path = os.path.join(out_dir, "ul.cfg")
    with open(cfg_path, "rb") as f:
        data = bytearray(f.read())

    usable_len = len(data) - (len(data) % UL_CFG_RECORD_SIZE)
    id_field = f"ul.{ul_id}".encode("ascii")[:15]
    name_field = new_display_name.encode("ascii", errors="ignore")[:32].ljust(32, b"\x00")

    for i in range(0, usable_len, UL_CFG_RECORD_SIZE):
        record_id = bytes(data[i + 0x20:i + 0x2F]).rstrip(b"\x00")
        if record_id == id_field:
            data[i:i + 0x20] = name_field
            with open(cfg_path, "wb") as f:
                f.write(data)
            return

    raise ValueError(f"Registro de {ul_id} nao encontrado no ul.cfg.")


def rename_ul_game(out_dir: str, old_display_name: str, game_id: str, new_display_name: str) -> None:
    """Renomeia um jogo ja convertido (nome de exibicao).

    Detalhe critico do formato: o OPL recalcula o CRC32 (opl_crc32) do
    nome de exibicao gravado no ul.cfg pra saber qual arquivo ul.*
    procurar no disco (ul.{CRC}.{ID}.NN) - o CRC nao fica gravado em
    nenhum campo do ul.cfg, so implicito no nome dos arquivos. Ou seja,
    renomear um jogo exige tres passos sincronizados:
      1. Calcular o novo CRC32 a partir do nome novo.
      2. Renomear FISICAMENTE cada arquivo ul.{CRC_ANTIGO}.{ID}.NN pra
         ul.{CRC_NOVO}.{ID}.NN no disco.
      3. So depois, atualizar o campo de nome do registro correspondente
         no ul.cfg.
    Se qualquer coisa falhar no meio do caminho, os arquivos ja renomeados
    sao devolvidos ao nome original antes do erro ser propagado - nunca
    fica um estado onde os arquivos no disco e o ul.cfg apontam pra nomes
    diferentes (o que faria o OPL parar de encontrar o jogo).
    """
    new_display_name = new_display_name.strip()
    if not new_display_name:
        raise ValueError("O novo nome nao pode ser vazio.")
    new_display_name = new_display_name[:32]

    ul_id = normalize_id_underscore(game_id)
    old_base = f"ul.{opl_crc32(old_display_name):08X}.{ul_id}"
    new_base = f"ul.{opl_crc32(new_display_name):08X}.{ul_id}"

    old_prefix = old_base + "."
    part_files = sorted(
        fname for fname in os.listdir(out_dir)
        if fname.startswith(old_prefix) and len(fname) == len(old_prefix) + 2
        and fname[len(old_prefix):].isdigit()
    )
    if not part_files:
        raise FileNotFoundError(
            f"Nenhum arquivo ul.* encontrado pra '{old_display_name}' ({game_id}) em {out_dir}."
        )

    renamed: list[tuple[str, str]] = []

    def _rollback():
        for old_path, new_path in reversed(renamed):
            try:
                os.rename(new_path, old_path)
            except OSError:
                pass  # nao tem mais o que fazer alem de reportar o erro original

    try:
        for fname in part_files:
            suffix = fname[len(old_prefix):]
            new_fname = f"{new_base}.{suffix}"
            old_path = os.path.join(out_dir, fname)
            new_path = os.path.join(out_dir, new_fname)
            if os.path.exists(new_path):
                raise FileExistsError(f"Ja existe um arquivo chamado {new_fname}.")
            os.rename(old_path, new_path)
            renamed.append((old_path, new_path))
    except Exception:
        _rollback()
        raise

    try:
        _rename_ul_cfg_record(out_dir, ul_id, new_display_name)
    except Exception:
        _rollback()
        raise


def _delete_ul_cfg_record(out_dir: str, ul_id: str) -> None:
    """Remove o registro de ul_id do ul.cfg (reescreve o arquivo sem
    esse registro, preservando os demais). Usado por delete_ul_game()."""
    cfg_path = os.path.join(out_dir, "ul.cfg")
    with open(cfg_path, "rb") as f:
        data = f.read()

    usable_len = len(data) - (len(data) % UL_CFG_RECORD_SIZE)
    id_field = f"ul.{ul_id}".encode("ascii")[:15]

    records = [data[i:i + UL_CFG_RECORD_SIZE] for i in range(0, usable_len, UL_CFG_RECORD_SIZE)]
    remaining = [r for r in records if bytes(r[0x20:0x2F]).rstrip(b"\x00") != id_field]

    if len(remaining) == len(records):
        raise ValueError(f"Registro de {ul_id} nao encontrado no ul.cfg.")

    with open(cfg_path, "wb") as f:
        for r in remaining:
            f.write(r)


def delete_ul_game(out_dir: str, game_id: str) -> list[str]:
    """Exclui um jogo ja convertido: apaga fisicamente todos os arquivos
    ul.{CRC}.{ID}.NN correspondentes ao game_id e remove o registro dele
    do ul.cfg. Retorna a lista de caminhos apagados.

    Os arquivos sao localizados pelo ID (que fica fixo, independente do
    nome de exibicao/CRC - ver rename_ul_game() pra detalhes de como o
    CRC entra no nome do arquivo), usando o padrao
    "ul.<8 digitos hex>.<ID>.<2 digitos>".

    Diferente de rename_ul_game(), aqui nao da pra "desfazer" uma
    exclusao de arquivo se algo falhar no meio (nao existe undelete). A
    seguranca contra dessincronizacao vem da ORDEM estrita das operacoes:
    o ul.cfg so e atualizado depois que TODOS os arquivos ja foram
    apagados com sucesso. Se apagar algum arquivo falhar no meio do
    caminho, para imediatamente sem tocar no ul.cfg - o jogo continua
    listado (agora apontando pra um conjunto de arquivos incompleto),
    entao repetir a exclusao mais tarde apaga so o que sobrou e termina
    o trabalho, em vez de deixar um registro no ul.cfg pra arquivos que
    nao existem mais.
    """
    ul_id = normalize_id_underscore(game_id)
    pattern = re.compile(rf"^ul\.[0-9A-Fa-f]{{8}}\.{re.escape(ul_id)}\.\d{{2}}$")
    part_files = sorted(fname for fname in os.listdir(out_dir) if pattern.match(fname))

    if not part_files:
        raise FileNotFoundError(f"Nenhum arquivo ul.* encontrado pra {game_id} em {out_dir}.")

    deleted: list[str] = []
    for fname in part_files:
        path = os.path.join(out_dir, fname)
        try:
            os.remove(path)
        except OSError as exc:
            raise OSError(
                f"Falha ao apagar {fname} ({exc}). Parando aqui - o ul.cfg NAO foi alterado "
                f"(o jogo continua listado). {len(deleted)} de {len(part_files)} arquivo(s) ja "
                "tinham sido apagados; tente excluir de novo pra terminar o resto."
            ) from exc
        deleted.append(path)

    try:
        _delete_ul_cfg_record(out_dir, ul_id)
    except Exception as exc:
        raise RuntimeError(
            f"Os arquivos foram apagados, mas nao foi possivel atualizar o ul.cfg: {exc}. "
            "O registro desse jogo pode ter ficado no ul.cfg apontando pra arquivos que nao existem mais."
        ) from exc

    return deleted


def split_iso(iso_path: str, out_dir: str, display_name: str, game_id: str, media: str,
              log=lambda msg: None, progress=lambda pct: None) -> ConversionResult:
    """Divide o ISO em partes de 1GiB no formato ul.* e atualiza o ul.cfg."""
    game_id = normalize_game_id(game_id)
    file_size = os.path.getsize(iso_path)
    num_parts = (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE
    if num_parts > 99:
        raise ValueError("ISO grande demais (mais de 99 partes de 1GiB).")

    crc = opl_crc32(display_name)
    ul_id = normalize_id_underscore(game_id)
    base_name = f"ul.{crc:08X}.{ul_id}"

    os.makedirs(out_dir, exist_ok=True)

    log(f"Nome exibido : {display_name}")
    log(f"Game ID      : {game_id}")
    log(f"CRC32 (OPL)  : {crc:08X}")
    log(f"Tamanho      : {file_size / (1024**3):.2f} GiB em {num_parts} parte(s)")
    log("")

    written = 0
    part_files: list[str] = []
    with open(iso_path, "rb") as src:
        for part_num in range(num_parts):
            part_name = f"{base_name}.{part_num:02d}"
            part_path = os.path.join(out_dir, part_name)
            remaining = min(CHUNK_SIZE, file_size - part_num * CHUNK_SIZE)
            log(f"Escrevendo {part_name} ({remaining / (1024**2):.0f} MiB)...")
            with open(part_path, "wb") as dst:
                to_copy = remaining
                buf_size = 8 * 1024 * 1024
                while to_copy > 0:
                    buf = src.read(min(buf_size, to_copy))
                    if not buf:
                        break
                    dst.write(buf)
                    to_copy -= len(buf)
                    written += len(buf)
                    progress(written / file_size * 100)
            part_files.append(part_name)

    update_ul_cfg(out_dir, display_name, ul_id, num_parts, media)
    log("")
    log("Concluido.")

    return ConversionResult(
        display_name=display_name,
        game_id=game_id,
        ul_id=ul_id,
        crc32=crc,
        num_parts=num_parts,
        total_bytes=file_size,
        part_files=part_files,
    )
