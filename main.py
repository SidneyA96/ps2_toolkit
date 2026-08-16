#!/usr/bin/env python3
"""
PS2 Toolkit - alternativa moderna ao USBUtil.

Funcionalidades:
  - Converter ISOs > 4GB para o formato ul.cfg/OPL (pagina "Converter")
  - Baixar capas de jogos automaticamente (pagina "Capas")
  - Instalar/atualizar o OPL num pen drive (pagina "Instalar/Atualizar OPL")
  - Deteccao automatica de pen drive (opcional, com popup de acao)

Interface grafica feita com customtkinter (tema escuro, inspirado na
identidade visual do PS2/OPL, com tipografia grande e alto contraste na
linha do Playnite/Steam Big Picture Mode). Toda a logica de negocio
continua nos modulos ul_format.py, cover_art.py, game_lookup.py,
opl_setup.py, usb_detect.py e opl_updater.py - este arquivo so cuida da
apresentacao.

Requisitos: Python 3.10+. customtkinter (ver requirements.txt). py7zr
e opcional, so necessario para extracao automatica do OPL (ver
opl_updater.py).

Rodar: python main.py
"""

from __future__ import annotations

import io
import os
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

import cover_art
import game_lookup
import opl_setup
import opl_updater
import resources
import ul_format
import usb_detect

# ---------------------------------------------------------------------------
# Paleta de cores - inspirada na identidade visual do PS2/OPL: azul-marinho
# escuro de fundo, detalhes em ciano e branco. A paleta base nao mudou na
# repaginada visual - so a tipografia, o contraste e o espacamento.
# ---------------------------------------------------------------------------
COLOR_BG = "#0a1220"
COLOR_SIDEBAR = "#0c1b30"
COLOR_CARD = "#101f36"
COLOR_CARD_BORDER = "#294570"
COLOR_INPUT = "#0c1a2c"
COLOR_CYAN = "#22d3ee"
COLOR_CYAN_HOVER = "#0ea5c0"
COLOR_CYAN_SOFT = "#8fe3f2"
COLOR_WHITE = "#f5faff"
COLOR_MUTED = "#aec2de"
COLOR_NAV_ACTIVE = "#17385c"
COLOR_NAV_HOVER = "#132a47"
COLOR_SUCCESS = "#34d399"
COLOR_ERROR = "#f87171"
COLOR_WARNING = "#fbbf24"
COLOR_DONATE = "#f5a524"
COLOR_DONATE_HOVER = "#dc900f"

DONATE_URL = "https://mpago.la/1yFZF3w"

FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"

# ---------------------------------------------------------------------------
# Escala tipografica - referencia visual: Playnite (gerenciador de
# biblioteca de jogos) e o Steam Big Picture Mode (textos grandes, alto
# contraste, hierarquia clara, feitos pra ler rapido). So a tipografia e
# o espacamento mudam aqui - a paleta de cor acima continua a mesma.
# ---------------------------------------------------------------------------
FS_H1 = 30                # titulo de pagina
FS_SUBTITLE = 16           # subtitulo de pagina
FS_H2 = 15                # cabecalho de secao (REGISTRO, JOGOS JA NESSA PASTA...)
FS_LABEL = 15              # rotulo de campo
FS_BODY = 15               # texto de campo/entrada
FS_BUTTON_PRIMARY = 17     # texto de botao principal
FS_BUTTON_SECONDARY = 14   # texto de botao secundario
FS_SMALL = 13              # texto auxiliar (meta info, log, legendas)
FS_NAV = 17                # itens de navegacao da sidebar
FS_LOGO = 21               # logo do app na sidebar

H_ENTRY = 44           # altura padrao de campos de entrada
H_BTN_PRIMARY = 50     # altura do botao principal
H_BTN_SECONDARY = 42   # altura do botao secundario

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


# ---------------------------------------------------------------------------
# Widgets reutilizaveis
# ---------------------------------------------------------------------------

class SectionLabel(ctk.CTkLabel):
    """Rotulo de campo, padronizado (cor/tamanho) pra todas as paginas."""

    def __init__(self, master, text):
        super().__init__(master, text=text, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL),
                          text_color=COLOR_MUTED, anchor="w")


class PathPicker(ctk.CTkFrame):
    """Campo de texto + botao (por padrao 'Procurar...') pra escolher um
    arquivo/pasta - tambem reaproveitado com outro texto/icone e comando
    pra acoes de "buscar e preencher" (ex: busca de Game ID por nome)."""

    def __init__(self, master, textvariable, button_text="Procurar...", command=None):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)

        self.entry = ctk.CTkEntry(self, textvariable=textvariable, height=H_ENTRY,
                                   fg_color=COLOR_INPUT, border_color=COLOR_CARD_BORDER,
                                   text_color=COLOR_WHITE, corner_radius=8,
                                   font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY))
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        ctk.CTkButton(self, text=button_text, width=150, height=H_ENTRY, command=command,
                      fg_color=COLOR_CARD, hover_color=COLOR_NAV_HOVER,
                      border_width=1, border_color=COLOR_CARD_BORDER,
                      text_color=COLOR_CYAN_SOFT, corner_radius=8,
                      font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BUTTON_SECONDARY)).grid(row=0, column=1)


class StatusBadge(ctk.CTkLabel):
    """Rotulo de status com icone (sucesso/erro/em andamento/ocioso)."""

    _STYLES = {
        "idle": ("", COLOR_MUTED),
        "running": ("⏳ Em andamento...", COLOR_CYAN_SOFT),
        "success": ("✔ Concluido com sucesso", COLOR_SUCCESS),
        "error": ("✘ Ocorreu um erro", COLOR_ERROR),
        "warning": ("⚠ Concluido com avisos", COLOR_WARNING),
    }

    def __init__(self, master):
        super().__init__(master, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold"),
                          anchor="w")
        self.set_state("idle")

    def set_state(self, state: str, custom_text: str | None = None):
        text, color = self._STYLES.get(state, self._STYLES["idle"])
        self.configure(text=custom_text or text, text_color=color)


class LogPanel(ctk.CTkFrame):
    """Area de log com rolagem, cores por tipo de mensagem e icones."""

    _TAGS = {
        "info": ("›", COLOR_CYAN_SOFT),
        "success": ("✔", COLOR_SUCCESS),
        "error": ("✘", COLOR_ERROR),
        "warning": ("⚠", COLOR_WARNING),
        "muted": ("·", COLOR_MUTED),
    }

    def __init__(self, master, height=220):
        super().__init__(master, fg_color=COLOR_CARD, corner_radius=14,
                          border_width=1, border_color=COLOR_CARD_BORDER)

        ctk.CTkLabel(self, text="REGISTRO", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_H2, weight="bold"),
                     text_color=COLOR_MUTED).pack(anchor="w", padx=20, pady=(16, 0))

        self.textbox = ctk.CTkTextbox(self, height=height, fg_color="#060d18", text_color=COLOR_WHITE,
                                       corner_radius=8, wrap="word", activate_scrollbars=True,
                                       font=ctk.CTkFont(family=FONT_MONO, size=FS_SMALL),
                                       scrollbar_button_color=COLOR_CARD_BORDER,
                                       scrollbar_button_hover_color=COLOR_CYAN_HOVER)
        self.textbox.pack(fill="both", expand=True, padx=18, pady=18)
        for name, (_, color) in self._TAGS.items():
            self.textbox.tag_config(name, foreground=color)
        self.textbox.configure(state="disabled")

    def log(self, message: str, level: str = "info"):
        icon, _ = self._TAGS.get(level, self._TAGS["info"])
        self.textbox.configure(state="normal")
        self.textbox.insert("end", f"{icon} {message}\n", level)
        self.textbox.see("end")
        self.textbox.configure(state="disabled")
        self.textbox.update_idletasks()

    def clear(self):
        self.textbox.configure(state="normal")
        self.textbox.delete("1.0", "end")
        self.textbox.configure(state="disabled")


class ProgressPanel(ctk.CTkFrame):
    """Barra de progresso estilizada, com rotulo de porcentagem."""

    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)

        self.bar = ctk.CTkProgressBar(self, height=16, corner_radius=8,
                                       fg_color=COLOR_INPUT, progress_color=COLOR_CYAN,
                                       border_width=1, border_color=COLOR_CARD_BORDER)
        self.bar.grid(row=0, column=0, sticky="ew", padx=(0, 14))
        self.bar.set(0)

        self.pct_label = ctk.CTkLabel(self, text="0%", width=56,
                                       font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold"),
                                       text_color=COLOR_CYAN_SOFT)
        self.pct_label.grid(row=0, column=1)

    def set_progress(self, pct: float):
        pct = max(0.0, min(100.0, pct))
        self.bar.set(pct / 100)
        self.pct_label.configure(text=f"{pct:.0f}%")

    def start_indeterminate(self):
        self.bar.configure(mode="indeterminate")
        self.pct_label.configure(text="")
        self.bar.start()

    def stop_indeterminate(self, final_pct: float = 100.0):
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.set_progress(final_pct)

    def reset(self):
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.set_progress(0)


def primary_button(master, text, command):
    return ctk.CTkButton(master, text=text, command=command, height=H_BTN_PRIMARY,
                          corner_radius=12, fg_color=COLOR_CYAN, hover_color=COLOR_CYAN_HOVER,
                          text_color="#04121c",
                          font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BUTTON_PRIMARY, weight="bold"))


def secondary_button(master, text, command, height=H_BTN_SECONDARY, width=None):
    kwargs = {"width": width} if width is not None else {}
    return ctk.CTkButton(master, text=text, command=command, height=height, corner_radius=10,
                          fg_color=COLOR_CARD, hover_color=COLOR_NAV_HOVER, border_width=1,
                          border_color=COLOR_CARD_BORDER, text_color=COLOR_CYAN_SOFT,
                          font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BUTTON_SECONDARY), **kwargs)


def page_title(master, text, subtitle):
    frame = ctk.CTkFrame(master, fg_color="transparent")
    ctk.CTkLabel(frame, text=text, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_H1, weight="bold"),
                 text_color=COLOR_WHITE, anchor="w").pack(anchor="w")
    ctk.CTkLabel(frame, text=subtitle, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SUBTITLE),
                 text_color=COLOR_MUTED, anchor="w").pack(anchor="w", pady=(4, 0))
    return frame


THUMB_WIDTH, THUMB_HEIGHT = 48, 64


class GameListPanel(ctk.CTkFrame):
    """Lista compacta dos jogos ja cadastrados no ul.cfg de uma pasta OPL.

    Serve pra quem ja tinha jogos convertidos (por este programa ou pelo
    USBUtil) saber o que ja esta la antes de adicionar um novo. Cada
    item mostra uma thumbnail da capa (se ja existir em
    ART/<GAME_ID>_COV.jpg) ou um indicador "sem capa", e permite
    renomear, excluir ou buscar uma capa pro jogo.
    """

    def __init__(self, master, on_search_cover=None, on_rename=None, on_delete=None):
        super().__init__(master, fg_color=COLOR_CARD, corner_radius=14,
                          border_width=1, border_color=COLOR_CARD_BORDER)
        self.on_search_cover = on_search_cover
        self.on_rename = on_rename
        self.on_delete = on_delete
        self._art_dir = ""

        self.header = ctk.CTkLabel(self, text="JOGOS JA NESSA PASTA",
                                    font=ctk.CTkFont(family=FONT_FAMILY, size=FS_H2, weight="bold"),
                                    text_color=COLOR_MUTED)
        self.header.pack(anchor="w", padx=20, pady=(16, 8))

        self.rows_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.rows_frame.pack(fill="x", padx=16, pady=(0, 18))

        self.refresh([], "")

    def refresh(self, games: list[ul_format.UlGameEntry], art_dir: str = ""):
        self._art_dir = art_dir
        for child in self.rows_frame.winfo_children():
            child.destroy()

        if not games:
            self.header.configure(text="JOGOS JA NESSA PASTA")
            ctk.CTkLabel(self.rows_frame, text="Nenhum jogo encontrado nessa pasta ainda.",
                         text_color=COLOR_MUTED, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL)).pack(
                anchor="w", pady=6)
            return

        self.header.configure(text=f"JOGOS JA NESSA PASTA ({len(games)})")
        for game in games:
            row = ctk.CTkFrame(self.rows_frame, fg_color=COLOR_INPUT, corner_radius=10)
            row.pack(fill="x", pady=5)
            row.grid_columnconfigure(1, weight=1)

            self._build_thumbnail(row, game).grid(row=0, column=0, rowspan=2, padx=(14, 12), pady=12)

            ctk.CTkLabel(row, text=f"🎮 {game.display_name or '(sem nome)'}", anchor="w",
                        text_color=COLOR_WHITE, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold")
                        ).grid(row=0, column=1, sticky="w", padx=(0, 12), pady=(11, 0))
            ctk.CTkLabel(row, text=f"{game.game_id}  ·  {game.media.upper()}  ·  {game.num_parts} parte(s)",
                        anchor="w", text_color=COLOR_MUTED, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL)
                        ).grid(row=1, column=1, sticky="w", padx=(0, 12), pady=(0, 11))

            actions = ctk.CTkFrame(row, fg_color="transparent")
            actions.grid(row=0, column=2, rowspan=2, padx=14, pady=10, sticky="e")
            if self.on_rename:
                secondary_button(actions, "✏", lambda g=game: self.on_rename(g),
                                  height=36, width=42).pack(side="left", padx=(0, 8))
            if self.on_delete:
                delete_btn = ctk.CTkButton(
                    actions, text="🗑", command=lambda g=game: self.on_delete(g),
                    height=36, width=42, corner_radius=10,
                    fg_color=COLOR_ERROR, hover_color="#dc4444", text_color="#2b0a0a",
                    font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BUTTON_SECONDARY))
                delete_btn.pack(side="left", padx=(0, 8))
            if self.on_search_cover:
                secondary_button(actions, "🖼 Buscar capa...", lambda g=game: self.on_search_cover(g),
                                  height=36, width=150).pack(side="left")

    def _build_thumbnail(self, master, game: ul_format.UlGameEntry) -> ctk.CTkFrame:
        """Caixa de tamanho fixo com a thumbnail da capa (se ART/<GAME_ID>_COV.jpg
        ja existir) ou um indicador "sem capa" quando ainda nao existe."""
        box = ctk.CTkFrame(master, width=THUMB_WIDTH, height=THUMB_HEIGHT, corner_radius=8,
                            fg_color=COLOR_CARD, border_width=1, border_color=COLOR_CARD_BORDER)
        box.pack_propagate(False)

        cover_path = os.path.join(self._art_dir, f"{game.game_id}_COV.jpg") if self._art_dir else ""
        if cover_path and os.path.isfile(cover_path):
            try:
                image = Image.open(cover_path)
                image.thumbnail((THUMB_WIDTH - 4, THUMB_HEIGHT - 4))
                thumb_image = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
                thumb_label = ctk.CTkLabel(box, text="", image=thumb_image)
                thumb_label.image = thumb_image
                thumb_label.pack(expand=True)
                return box
            except Exception:
                pass  # capa corrompida/ilegivel - cai no indicador "sem capa" abaixo

        ctk.CTkLabel(box, text="🖼\nsem capa", text_color=COLOR_MUTED,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=9)).pack(expand=True)
        return box


class CoverSearchDialog(ctk.CTkToplevel):
    """Janela pra buscar a capa de um jogo pelo NOME - util pra quem nao
    sabe o serial (Game ID) de cor, ou quando o acervo so tem a capa
    catalogada sob a edicao/regiao de outra versao do mesmo jogo (ex:
    ISO SLUS americano, capa so existe sob SLES europeu). Busca o nome
    na base local (game_lookup.py), lista as edicoes encontradas, deixa
    escolher uma, mostra uma previa da capa antes de salvar - e salva
    sempre com o Game ID ORIGINAL do jogo (nao o serial escolhido na
    busca).
    """

    def __init__(self, master, target_game_id: str, art_dir: str, on_saved=None):
        super().__init__(master)
        self.title("Buscar capa por nome")
        self.geometry("500x740")
        self.minsize(440, 520)
        self.configure(fg_color=COLOR_BG)
        self.transient(master)
        self.grab_set()

        self.target_game_id = target_game_id
        self.art_dir = art_dir
        self.on_saved = on_saved
        self._preview_bytes: bytes | None = None

        # O botao de confirmar fica fixo no rodape (fora da area rolavel) pra
        # nunca ficar espremido/escondido, seja qual for a quantidade de
        # resultados da busca (ver bug: janela de altura fixa + lista de
        # resultados grande espremia esse botao a poucos pixels de altura).
        self.confirm_btn = primary_button(self, "Usar essa capa", self.confirm)
        self.confirm_btn.configure(state="disabled")
        self.confirm_btn.pack(side="bottom", fill="x", padx=24, pady=24)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOR_BG,
                                       scrollbar_button_color=COLOR_CARD_BORDER,
                                       scrollbar_button_hover_color=COLOR_CYAN_HOVER)
        body.pack(side="top", fill="both", expand=True)

        ctk.CTkLabel(body, text=f"Salvando capa para: {target_game_id}",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold"),
                     text_color=COLOR_WHITE, wraplength=430, justify="left").pack(
            anchor="w", padx=24, pady=(18, 0))
        ctk.CTkLabel(body, text="Digite o nome do jogo (ex: god of war) - varias edicoes/regioes podem aparecer",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL), text_color=COLOR_MUTED,
                     wraplength=430, justify="left").pack(anchor="w", padx=24, pady=(4, 12))

        search_row = ctk.CTkFrame(body, fg_color="transparent")
        search_row.pack(fill="x", padx=24)
        self.query_var = tk.StringVar()
        entry = ctk.CTkEntry(search_row, textvariable=self.query_var, placeholder_text="ex: god of war",
                              height=H_ENTRY, fg_color=COLOR_INPUT, border_color=COLOR_CARD_BORDER,
                              text_color=COLOR_WHITE, corner_radius=8,
                              font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY))
        entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        entry.bind("<Return>", lambda e: self.search_by_name())
        entry.focus_set()

        self.search_btn = secondary_button(search_row, "Buscar", self.search_by_name,
                                            height=H_ENTRY, width=110)
        self.search_btn.pack(side="left")

        self.results_frame = ctk.CTkFrame(body, fg_color=COLOR_CARD, corner_radius=10)
        self.results_frame.pack(fill="x", padx=24, pady=(12, 0))
        self._show_results_message("Digite um nome e clique em Buscar.")

        self.status_label = ctk.CTkLabel(body, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL),
                                          text_color=COLOR_MUTED, wraplength=430, justify="left")
        self.status_label.pack(anchor="w", padx=24, pady=(12, 6))

        preview_card = ctk.CTkFrame(body, fg_color=COLOR_CARD, corner_radius=14, border_width=1,
                                     border_color=COLOR_CARD_BORDER, width=300, height=240)
        preview_card.pack(padx=24, pady=(4, 18))
        preview_card.pack_propagate(False)
        self.preview_label = ctk.CTkLabel(preview_card, text="Nenhuma capa buscada ainda",
                                           text_color=COLOR_MUTED, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL))
        self.preview_label.pack(expand=True)

    def _clear_results(self):
        for child in self.results_frame.winfo_children():
            child.destroy()

    def _show_results_message(self, text: str):
        self._clear_results()
        ctk.CTkLabel(self.results_frame, text=text, text_color=COLOR_MUTED,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL)).pack(anchor="w", pady=8, padx=10)

    def _reset_preview(self, placeholder="Nenhuma capa buscada ainda"):
        self._preview_bytes = None
        self.confirm_btn.configure(state="disabled")
        self.preview_label.configure(image=None, text=placeholder)

    def search_by_name(self):
        query = self.query_var.get().strip()
        if not query:
            self.status_label.configure(text="Digite um nome pra buscar.", text_color=COLOR_WARNING)
            return

        self._reset_preview()
        matches = game_lookup.search_games_by_name(query)

        if not matches:
            self._show_results_message("Nenhum jogo encontrado com esse nome.")
            self.status_label.configure(text="Nenhum jogo encontrado com esse nome.", text_color=COLOR_ERROR)
            return

        self._clear_results()
        self.status_label.configure(text=f"{len(matches)} resultado(s) - escolha uma edicao/regiao abaixo:",
                                     text_color=COLOR_CYAN_SOFT)
        for match in matches:
            secondary_button(self.results_frame, f"{match.title} ({match.serial})",
                              lambda m=match: self.select_result(m), height=38).pack(fill="x", pady=3, padx=4)

    def select_result(self, match: game_lookup.GameMatch):
        self._reset_preview("Buscando...")
        self.status_label.configure(text=f"Buscando capa de {match.title} ({match.serial})...",
                                     text_color=COLOR_CYAN_SOFT)

        def worker():
            try:
                data = cover_art.fetch_cover_bytes(match.serial)
                self.after(0, lambda: self._on_cover_fetched(match, data, None))
            except Exception as exc:
                self.after(0, lambda: self._on_cover_fetched(match, None, exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_cover_fetched(self, match: game_lookup.GameMatch, data, error):
        if error is not None:
            self.status_label.configure(text=f"Erro ao buscar: {error}", text_color=COLOR_ERROR)
            self.preview_label.configure(image=None, text="Erro ao buscar")
            return
        if data is None:
            self.status_label.configure(
                text=f"Nenhuma capa encontrada para {match.title} ({match.serial}). Tente outra edicao/regiao acima.",
                text_color=COLOR_ERROR)
            self.preview_label.configure(image=None, text="Nenhuma capa encontrada")
            return

        try:
            image = Image.open(io.BytesIO(data))
            image.thumbnail((280, 220))
            preview = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
        except Exception:
            self.status_label.configure(text="Capa encontrada, mas nao foi possivel exibir a previa.",
                                         text_color=COLOR_WARNING)
            self._preview_bytes = data
            self.confirm_btn.configure(state="normal")
            return

        self._preview_bytes = data
        self.preview_label.configure(image=preview, text="")
        self.preview_label.image = preview
        self.status_label.configure(text=f"Capa encontrada para {match.title} ({match.serial}).",
                                     text_color=COLOR_SUCCESS)
        self.confirm_btn.configure(state="normal")

    def confirm(self):
        if not self._preview_bytes:
            return
        try:
            path = cover_art.save_cover_bytes(self._preview_bytes, self.target_game_id, self.art_dir)
        except Exception as exc:
            self.status_label.configure(text=f"Erro ao salvar: {exc}", text_color=COLOR_ERROR)
            return
        if self.on_saved:
            self.on_saved(path)
        self.destroy()


class GameIdSearchDialog(ctk.CTkToplevel):
    """Janela pra buscar o Game ID de um jogo pelo NOME - mesma base de
    dados e o mesmo padrao visual da busca de capas (game_lookup.py /
    CoverSearchDialog), mas em vez de baixar uma capa, so preenche um
    campo com o serial escolhido. O serial que a busca devolve vem no
    formato "com traco" (ex: SLUS-21134); quem chama este dialogo deve
    passar esse valor por ul_format.normalize_game_id() antes de usar,
    pra ficar no formato interno correto (ex: SLUS_211.34).
    """

    def __init__(self, master, on_select):
        super().__init__(master)
        self.title("Buscar Game ID por nome")
        self.geometry("500x620")
        self.minsize(440, 440)
        self.configure(fg_color=COLOR_BG)
        self.transient(master)
        self.grab_set()

        self.on_select = on_select

        ctk.CTkLabel(self, text="Digite o nome do jogo",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold"),
                     text_color=COLOR_WHITE, wraplength=440, justify="left").pack(
            anchor="w", padx=24, pady=(20, 0))
        ctk.CTkLabel(self, text="Varias edicoes/regioes podem aparecer - escolha a que combina com o seu ISO.",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL), text_color=COLOR_MUTED,
                     wraplength=440, justify="left").pack(anchor="w", padx=24, pady=(4, 12))

        search_row = ctk.CTkFrame(self, fg_color="transparent")
        search_row.pack(fill="x", padx=24)
        self.query_var = tk.StringVar()
        entry = ctk.CTkEntry(search_row, textvariable=self.query_var, placeholder_text="ex: god of war",
                              height=H_ENTRY, fg_color=COLOR_INPUT, border_color=COLOR_CARD_BORDER,
                              text_color=COLOR_WHITE, corner_radius=8,
                              font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY))
        entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        entry.bind("<Return>", lambda e: self.search_by_name())
        entry.focus_set()

        self.search_btn = secondary_button(search_row, "Buscar", self.search_by_name,
                                            height=H_ENTRY, width=110)
        self.search_btn.pack(side="left")

        self.status_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL),
                                          text_color=COLOR_MUTED, wraplength=440, justify="left")
        self.status_label.pack(anchor="w", padx=24, pady=(12, 6))

        self.results_frame = ctk.CTkScrollableFrame(self, fg_color=COLOR_CARD, corner_radius=12,
                                                      scrollbar_button_color=COLOR_CARD_BORDER,
                                                      scrollbar_button_hover_color=COLOR_CYAN_HOVER)
        self.results_frame.pack(fill="both", expand=True, padx=24, pady=(0, 24))
        self._show_message("Digite um nome e clique em Buscar.")

    def _clear_results(self):
        for child in self.results_frame.winfo_children():
            child.destroy()

    def _show_message(self, text: str):
        self._clear_results()
        ctk.CTkLabel(self.results_frame, text=text, text_color=COLOR_MUTED,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL)).pack(anchor="w", pady=8, padx=8)

    def search_by_name(self):
        query = self.query_var.get().strip()
        if not query:
            self.status_label.configure(text="Digite um nome pra buscar.", text_color=COLOR_WARNING)
            return

        matches = game_lookup.search_games_by_name(query)
        if not matches:
            self._show_message("Nenhum jogo encontrado com esse nome.")
            self.status_label.configure(text="Nenhum jogo encontrado com esse nome.", text_color=COLOR_ERROR)
            return

        self._clear_results()
        self.status_label.configure(text=f"{len(matches)} resultado(s) - clique pra escolher:",
                                     text_color=COLOR_CYAN_SOFT)
        for match in matches:
            secondary_button(self.results_frame, f"{match.title} ({match.serial})",
                              lambda m=match: self.select(m), height=38).pack(fill="x", pady=3, padx=4)

    def select(self, match: game_lookup.GameMatch):
        self.on_select(match)
        self.destroy()


class RenameGameDialog(ctk.CTkToplevel):
    """Janela simples pra renomear um jogo ja convertido (troca o nome de
    exibicao). A troca de fato - recalcular o CRC32, renomear os
    arquivos ul.* no disco e so depois atualizar o ul.cfg - e feita por
    ul_format.rename_ul_game(); esta janela so cuida de pedir o nome
    novo e mostrar o erro inline se a troca falhar (ex: nome vazio,
    colisao de arquivo), sem fechar sozinha nesse caso.
    """

    def __init__(self, master, current_name: str, on_confirm):
        super().__init__(master)
        self.title("Renomear jogo")
        self.geometry("440x280")
        self.resizable(False, False)
        self.configure(fg_color=COLOR_BG)
        self.transient(master)
        self.grab_set()

        self.on_confirm = on_confirm

        ctk.CTkLabel(self, text=f"Nome atual: {current_name}",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold"),
                     text_color=COLOR_WHITE, wraplength=390, justify="left").pack(
            anchor="w", padx=24, pady=(22, 6))
        ctk.CTkLabel(self, text="Novo nome de exibicao (max 32 caracteres)",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL), text_color=COLOR_MUTED).pack(
            anchor="w", padx=24, pady=(0, 6))

        self.name_var = tk.StringVar(value=current_name)
        entry = ctk.CTkEntry(self, textvariable=self.name_var, height=H_ENTRY, fg_color=COLOR_INPUT,
                              border_color=COLOR_CARD_BORDER, text_color=COLOR_WHITE, corner_radius=8,
                              font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY))
        entry.pack(fill="x", padx=24, pady=(0, 6))
        entry.bind("<Return>", lambda e: self.confirm())
        entry.focus_set()
        entry.select_range(0, "end")

        self.status_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL),
                                          text_color=COLOR_ERROR, wraplength=390, justify="left")
        self.status_label.pack(anchor="w", padx=24, pady=(0, 6))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=24, pady=(6, 22), side="bottom")
        btn_row.grid_columnconfigure((0, 1), weight=1)
        secondary_button(btn_row, "Cancelar", self.destroy, height=H_BTN_SECONDARY).grid(
            row=0, column=0, sticky="ew", padx=(0, 8))
        primary_button(btn_row, "Renomear", self.confirm).grid(row=0, column=1, sticky="ew", padx=(8, 0))

    def confirm(self):
        new_name = self.name_var.get().strip()[:32]
        if not new_name:
            self.status_label.configure(text="Digite um nome valido.")
            return
        try:
            self.on_confirm(new_name)
        except Exception as exc:
            self.status_label.configure(text=f"Erro ao renomear: {exc}")
            return
        self.destroy()


class DeleteGameDialog(ctk.CTkToplevel):
    """Popup de confirmacao pra excluir um jogo ja convertido. Acao
    irreversivel (apaga os arquivos ul.* do disco - e a capa, se
    existir - e remove o registro do ul.cfg via ul_format.delete_ul_game()),
    por isso pede uma confirmacao explicita antes, com o botao de
    excluir bem marcado em vermelho.
    """

    def __init__(self, master, display_name: str, on_confirm):
        super().__init__(master)
        self.title("Excluir jogo")
        self.geometry("440x260")
        self.resizable(False, False)
        self.configure(fg_color=COLOR_BG)
        self.transient(master)
        self.grab_set()

        self.on_confirm = on_confirm

        ctk.CTkLabel(self, text=f'Excluir "{display_name}"?',
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LABEL, weight="bold"),
                     text_color=COLOR_WHITE, wraplength=390, justify="left").pack(
            anchor="w", padx=24, pady=(24, 8))
        ctk.CTkLabel(self, text="Isso vai apagar os arquivos do jogo (e a capa, se existir) do "
                                 "pen drive. Essa ação não pode ser desfeita.",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY), text_color=COLOR_MUTED,
                     wraplength=390, justify="left").pack(anchor="w", padx=24, pady=(0, 6))

        self.status_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL),
                                          text_color=COLOR_ERROR, wraplength=390, justify="left")
        self.status_label.pack(anchor="w", padx=24, pady=(0, 6))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=24, pady=(6, 24), side="bottom")
        btn_row.grid_columnconfigure((0, 1), weight=1)
        secondary_button(btn_row, "Cancelar", self.destroy, height=H_BTN_SECONDARY).grid(
            row=0, column=0, sticky="ew", padx=(0, 8))
        delete_btn = ctk.CTkButton(
            btn_row, text="🗑 Excluir", command=self.confirm,
            height=H_BTN_SECONDARY, corner_radius=10,
            fg_color=COLOR_ERROR, hover_color="#dc4444", text_color="#2b0a0a",
            font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BUTTON_SECONDARY, weight="bold"))
        delete_btn.grid(row=0, column=1, sticky="ew", padx=(8, 0))

    def confirm(self):
        try:
            self.on_confirm()
        except Exception as exc:
            self.status_label.configure(text=f"Erro ao excluir: {exc}")
            return
        self.destroy()


class HelpDialog(ctk.CTkToplevel):
    """Painel de ajuda pra quem nunca usou o app (ou nunca mexeu com
    homebrew de PS2) - linguagem simples, sem jargao, direto ao ponto.
    """

    def __init__(self, master):
        super().__init__(master)
        self.title("Ajuda")
        self.geometry("620x680")
        self.minsize(480, 420)
        self.configure(fg_color=COLOR_BG)
        self.transient(master)
        self.grab_set()

        close_btn = primary_button(self, "Entendi, fechar", self.destroy)
        close_btn.pack(side="bottom", fill="x", padx=24, pady=24)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOR_BG,
                                       scrollbar_button_color=COLOR_CARD_BORDER,
                                       scrollbar_button_hover_color=COLOR_CYAN_HOVER)
        body.pack(side="top", fill="both", expand=True)

        ctk.CTkLabel(body, text="❓ Como usar o PS2 Toolkit",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_H1 - 6, weight="bold"),
                     text_color=COLOR_WHITE, anchor="w").pack(anchor="w", padx=24, pady=(20, 16))

        self._section(
            body, "O que é isso?",
            "É um programa pra preparar jogos de PlayStation 2 e colocar num "
            "pen drive, pra você jogar no console de verdade usando o Open PS2 "
            "Loader (OPL) - um \"menu\" que roda no PS2 e lista os jogos do pen "
            "drive, sem precisar de disco original nem modificar o console além "
            "de já ter o homebrew instalado.")

        self._section(
            body, "Passo a passo básico",
            "1. Na aba \"Converter Jogo\", clique em Procurar e escolha o "
            "arquivo ISO do seu jogo.\n"
            "2. Escolha a pasta OPL do seu pen drive (ou deixe o app criar "
            "uma).\n"
            "3. Dê um nome pro jogo (esse nome aparece na lista do OPL).\n"
            "4. Clique em \"Converter Jogo\" e espere terminar.")

        self._section(
            body, "O jogo não veio com capa automática?",
            "Nem todo jogo tem capa no acervo público usado pelo app. Use o "
            "botão \"Buscar capa por nome...\" - digite o nome do jogo (tipo "
            "\"god of war\"), escolha a edição certa na lista e confirme.")

        self._section(
            body, "O jogo não aparece no OPL depois de convertido?",
            "Isso pode acontecer por causa do formato ul.cfg (foi criado por "
            "engenharia reversa da comunidade, não é oficial). O jeito mais "
            "simples e garantido de resolver é: formate o pen drive em NTFS "
            "ou exFAT e copie o arquivo ISO original pra ele sem dividir - o "
            "OPL moderno lê os dois formatos sem limite de 4GB.")

        ctk.CTkFrame(body, fg_color="transparent", height=8).pack()

    def _section(self, master, title, text):
        ctk.CTkLabel(master, text=title, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SUBTITLE, weight="bold"),
                     text_color=COLOR_CYAN_SOFT, anchor="w").pack(anchor="w", padx=24, pady=(4, 4))
        ctk.CTkLabel(master, text=text, font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY),
                     text_color=COLOR_WHITE, anchor="w", justify="left", wraplength=560).pack(
            anchor="w", padx=24, pady=(0, 18))


# ---------------------------------------------------------------------------
# Paginas
# ---------------------------------------------------------------------------

class ConvertPage(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)

        page_title(self, "Converter Jogo", "Divide um ISO grande para o formato ul.cfg/OPL").grid(
            row=0, column=0, sticky="w", pady=(0, 22))

        card = ctk.CTkFrame(self, fg_color=COLOR_CARD, corner_radius=14,
                             border_width=1, border_color=COLOR_CARD_BORDER)
        card.grid(row=1, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        pad = {"padx": 24, "pady": (8, 0)}

        SectionLabel(card, "Arquivo ISO").grid(row=0, column=0, sticky="w", **pad)
        self.iso_var = tk.StringVar()
        PathPicker(card, self.iso_var, command=self.pick_iso).grid(row=1, column=0, sticky="ew", padx=24, pady=(6, 0))

        SectionLabel(card, "Pasta OPL no pen drive").grid(row=2, column=0, sticky="w", **pad)
        self.out_var = tk.StringVar()
        PathPicker(card, self.out_var, command=self.pick_out).grid(row=3, column=0, sticky="ew", padx=24, pady=(6, 0))

        two_col = ctk.CTkFrame(card, fg_color="transparent")
        two_col.grid(row=4, column=0, sticky="ew", padx=24, pady=(16, 0))
        two_col.grid_columnconfigure((0, 1), weight=1)

        left = ctk.CTkFrame(two_col, fg_color="transparent")
        left.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        SectionLabel(left, "Nome de exibicao (max 32 caracteres)").pack(anchor="w")
        self.name_var = tk.StringVar()
        ctk.CTkEntry(left, textvariable=self.name_var, height=H_ENTRY, fg_color=COLOR_INPUT,
                     border_color=COLOR_CARD_BORDER, text_color=COLOR_WHITE, corner_radius=8,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY)).pack(fill="x", pady=(6, 0))

        right = ctk.CTkFrame(two_col, fg_color="transparent")
        right.grid(row=0, column=1, sticky="ew", padx=(12, 0))
        SectionLabel(right, "Game ID (em branco = detectar sozinho)").pack(anchor="w")
        self.id_var = tk.StringVar()
        PathPicker(right, self.id_var, button_text="🔎 Buscar...", command=self.open_game_id_search).pack(
            fill="x", pady=(6, 0))

        SectionLabel(card, "Tipo de midia").grid(row=5, column=0, sticky="w", padx=24, pady=(20, 0))
        self.media_var = tk.StringVar(value="dvd")
        ctk.CTkSegmentedButton(card, values=["dvd", "cd"], variable=self.media_var,
                                fg_color=COLOR_INPUT, selected_color=COLOR_CYAN,
                                selected_hover_color=COLOR_CYAN_HOVER, unselected_color=COLOR_INPUT,
                                unselected_hover_color=COLOR_NAV_HOVER, text_color=COLOR_WHITE,
                                font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY),
                                width=180, height=H_ENTRY).grid(row=6, column=0, sticky="w", padx=24, pady=(8, 0))

        self.cover_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(card, text="Baixar capa automaticamente apos converter", variable=self.cover_var,
                        fg_color=COLOR_CYAN, hover_color=COLOR_CYAN_HOVER, checkmark_color="#04121c",
                        text_color=COLOR_WHITE, border_color=COLOR_CARD_BORDER,
                        checkbox_width=26, checkbox_height=26,
                        font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY)).grid(
            row=7, column=0, sticky="w", padx=24, pady=(20, 6))

        self.start_btn = primary_button(card, "Converter Jogo", self.start)
        self.start_btn.grid(row=8, column=0, sticky="ew", padx=24, pady=(16, 8))

        self.status_badge = StatusBadge(card)
        self.status_badge.grid(row=9, column=0, sticky="w", padx=24, pady=(0, 6))

        self.progress = ProgressPanel(card)
        self.progress.grid(row=10, column=0, sticky="ew", padx=24, pady=(6, 24))

        self.game_list = GameListPanel(self, on_search_cover=self.open_cover_search_for_game,
                                        on_rename=self.open_rename_dialog, on_delete=self.open_delete_dialog)
        self.game_list.grid(row=2, column=0, sticky="ew", pady=(22, 0))
        self.out_var.trace_add("write", lambda *_args: self.refresh_game_list())

        self.log_panel = LogPanel(self, height=200)
        self.log_panel.grid(row=3, column=0, sticky="ew", pady=(22, 0))

    def pick_iso(self):
        path = filedialog.askopenfilename(title="Selecione o ISO do jogo",
                                           filetypes=[("ISO files", "*.iso"), ("Todos", "*.*")])
        if path:
            self.iso_var.set(path)
            if not self.name_var.get():
                self.name_var.set(os.path.splitext(os.path.basename(path))[0][:32])

    def pick_out(self):
        path = filedialog.askdirectory(title="Selecione a pasta OPL no pen drive")
        if path:
            self.out_var.set(path)
            self._maybe_offer_opl_setup(path)

    def open_game_id_search(self):
        def on_select(match: game_lookup.GameMatch):
            normalized = ul_format.normalize_game_id(match.serial)
            self.id_var.set(normalized)
            self.log_panel.log(f"Game ID preenchido: {match.title} ({normalized})", "info")

        GameIdSearchDialog(self, on_select=on_select)

    def log(self, msg):
        # Thread-safe: pode ser chamado tanto do thread principal quanto
        # de dentro do worker de conversao (passado como callback pra
        # ul_format.split_iso). Tkinter nao e thread-safe - mexer em
        # widgets direto de uma threading.Thread pode deixar o Tcl com
        # referencias de widget invalidas/penduradas e causar corrupcao
        # visual ou um TclError ("invalid command name") intermitente.
        # self.after(0, ...) sempre agenda a chamada real pro thread do
        # Tk, nunca executa a atualizacao de widget direto da thread que
        # chamou log().
        self.after(0, lambda: self.log_panel.log(msg))

    def set_progress(self, pct):
        self.after(0, lambda: self.progress.set_progress(pct))

    def prefill_target(self, root: str):
        self.out_var.set(os.path.join(root, "OPL"))

    def refresh_game_list(self):
        out_dir = self.out_var.get().strip()
        games = ul_format.list_ul_games(out_dir) if out_dir and os.path.isdir(out_dir) else []
        art_dir = self._art_dir_for(out_dir) if out_dir else ""
        self.game_list.refresh(games, art_dir)
        self._force_scrollregion_update()

    def _force_scrollregion_update(self):
        """GameListPanel.refresh() destroi e recria varias linhas de uma
        vez. O CTkScrollableFrame que engloba as paginas (self.master,
        criado em App.__init__) so recalcula a scrollregion do canvas
        quando processa o evento <Configure> pendente dessa mudanca de
        tamanho - o que o gerenciador de geometria do Tk normalmente
        adia pro proximo ciclo ocioso do event loop, em vez de fazer na
        hora. Se o usuario rolar a tela nesse intervalo, o canvas ainda
        usa a scrollregion antiga e os itens aparecem fora do lugar ate
        alguma outra interacao forcar o recalculo. Chamando
        update_idletasks() + configure(scrollregion=...) direto aqui
        garante que a area rolavel fique correta assim que a lista
        termina de atualizar, sem precisar de scroll/interacao extra.
        """
        scrollable = self.master
        scrollable.update_idletasks()
        canvas = getattr(scrollable, "_parent_canvas", None)
        if canvas is not None:
            canvas.configure(scrollregion=canvas.bbox("all"))

    def _art_dir_for(self, out_dir: str) -> str:
        out_dir = out_dir.rstrip("\\/")
        if os.path.basename(out_dir).upper() == "ART":
            return out_dir
        return os.path.join(os.path.dirname(out_dir), "ART")

    def _root_dir_for(self, out_dir: str) -> str:
        """Raiz do pen drive (pai da pasta OPL escolhida) - onde as pastas
        padrao do OPL (CD, DVD, ART, CFG...) devem ficar."""
        return os.path.dirname(out_dir.rstrip("\\/"))

    def _maybe_offer_opl_setup(self, out_dir: str):
        root = self._root_dir_for(out_dir)
        if not root or not os.path.isdir(root):
            return
        missing = opl_setup.missing_opl_folders(root)
        if not missing:
            return
        if messagebox.askyesno(
            "Estrutura do OPL incompleta",
            f"A pasta selecionada nao tem a estrutura completa de pastas que o OPL espera.\n\n"
            f"Faltam: {', '.join(missing)}.\n\n"
            "Quer que o app crie essas pastas agora?"
        ):
            result = opl_setup.ensure_opl_structure(root)
            self.log_panel.log(
                f"Estrutura OPL criada em {root}: {', '.join(result['created'])}.", "success")

    def open_cover_search_for_game(self, game: ul_format.UlGameEntry):
        art_dir = self._art_dir_for(self.out_var.get().strip())

        def on_saved(path):
            self.log_panel.log(f"Capa salva em: {path}", "success")
            self.refresh_game_list()

        CoverSearchDialog(self, target_game_id=game.game_id, art_dir=art_dir, on_saved=on_saved)

    def open_rename_dialog(self, game: ul_format.UlGameEntry):
        out_dir = self.out_var.get().strip()

        def do_rename(new_name: str):
            ul_format.rename_ul_game(out_dir, game.display_name, game.game_id, new_name)
            self.log_panel.log(f"Jogo renomeado: '{game.display_name}' -> '{new_name}'.", "success")
            self.refresh_game_list()

        RenameGameDialog(self, current_name=game.display_name, on_confirm=do_rename)

    def open_delete_dialog(self, game: ul_format.UlGameEntry):
        out_dir = self.out_var.get().strip()
        art_dir = self._art_dir_for(out_dir)
        cover_path = os.path.join(art_dir, f"{game.game_id}_COV.jpg")

        def do_delete():
            deleted = ul_format.delete_ul_game(out_dir, game.game_id)
            self.log_panel.log(
                f"Jogo excluido: '{game.display_name}' ({len(deleted)} arquivo(s) removido(s)).", "success")
            if os.path.isfile(cover_path):
                try:
                    os.remove(cover_path)
                    self.log_panel.log(f"Capa removida: {cover_path}", "success")
                except OSError as exc:
                    self.log_panel.log(f"Nao foi possivel remover a capa: {exc}", "warning")
            self.refresh_game_list()

        DeleteGameDialog(self, display_name=game.display_name, on_confirm=do_delete)

    def start(self):
        iso = self.iso_var.get().strip()
        out_dir = self.out_var.get().strip()
        name = self.name_var.get().strip()[:32]
        game_id = self.id_var.get().strip()
        media = self.media_var.get()

        if not iso or not os.path.isfile(iso):
            messagebox.showerror("Erro", "Selecione um arquivo ISO valido.")
            return
        if not out_dir:
            messagebox.showerror("Erro", "Selecione a pasta OPL de destino.")
            return
        if not name:
            messagebox.showerror("Erro", "Informe um nome de exibicao.")
            return

        self.start_btn.configure(state="disabled", text="Convertendo...")
        self.status_badge.set_state("running")
        self.progress.set_progress(0)
        download_cover_after = self.cover_var.get()

        # O worker roda numa thread separada (I/O bloqueante: copiar o
        # ISO, baixar a capa) e SO faz trabalho puro aqui - self.log()/
        # self.set_progress() ja marcham pro thread do Tk sozinhos, mas
        # qualquer outra coisa que mexe em widget (log_panel.log direto,
        # status_badge, refresh_game_list, messagebox, o botao) precisa
        # ficar de fora do worker e rodar so dentro do callback final via
        # self.after(0, ...), senao a UI pode corromper (ver bug: lista
        # bugada/sobreposta apos converter - era exatamente isso).
        def worker():
            error: Exception | None = None
            cover_result = None
            cover_error: Exception | None = None
            gid = None
            try:
                gid = game_id or ul_format.extract_game_id(iso)
                if gid:
                    ul_format.split_iso(iso, out_dir, name, gid, media, self.log, self.set_progress)
                    if download_cover_after:
                        self.log("Baixando capa...")
                        art_dir = self._art_dir_for(out_dir)
                        try:
                            cover_result = cover_art.download_cover(ul_format.normalize_game_id(gid), art_dir)
                        except Exception as cover_err:
                            cover_error = cover_err
            except Exception as exc:
                error = exc

            self.after(0, lambda: self._on_convert_finished(
                gid, error, download_cover_after, cover_result, cover_error))

        threading.Thread(target=worker, daemon=True).start()

    def _on_convert_finished(self, gid, error, download_cover_after, cover_result, cover_error):
        """Roda inteiro no thread principal (agendado via self.after(0, ...)
        pelo worker de start()) - unico lugar que mexe em widgets depois
        da conversao, pra nunca disputar com o Tk."""
        self.start_btn.configure(state="normal", text="Converter Jogo")

        if gid is None:
            self.log_panel.log("Nao consegui detectar o Game ID automaticamente.", "error")
            self.log_panel.log("Preencha o campo 'Game ID' manualmente (ex: SLUS_123.45) e tente de novo.", "warning")
            self.status_badge.set_state("error", "✘ Game ID nao detectado")
            return

        if error is not None:
            self.log_panel.log(f"ERRO: {error}", "error")
            self.status_badge.set_state("error")
            messagebox.showerror("Erro", str(error))
            return

        self.refresh_game_list()

        if download_cover_after:
            if cover_error is not None:
                self.log_panel.log(f"Nao foi possivel baixar a capa: {cover_error}", "warning")
            elif cover_result:
                self.log_panel.log(f"Capa salva em: {cover_result}", "success")
            else:
                self.log_panel.log("Capa nao encontrada no acervo pra esse jogo (nem todos tem).", "warning")
            self.refresh_game_list()

        self.status_badge.set_state("success")
        messagebox.showinfo("Pronto", "Jogo convertido! Confira a pasta de destino.")


class CoverPage(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)

        page_title(self, "Capas", "Baixa a arte de um jogo especifico avulso").grid(
            row=0, column=0, sticky="w", pady=(0, 22))

        card = ctk.CTkFrame(self, fg_color=COLOR_CARD, corner_radius=14,
                             border_width=1, border_color=COLOR_CARD_BORDER)
        card.grid(row=1, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        pad = {"padx": 24, "pady": (8, 0)}

        SectionLabel(card, "Game ID (ex: SLUS_123.45)").grid(row=0, column=0, sticky="w", **pad)
        self.id_var = tk.StringVar()
        ctk.CTkEntry(card, textvariable=self.id_var, height=H_ENTRY, fg_color=COLOR_INPUT,
                     border_color=COLOR_CARD_BORDER, text_color=COLOR_WHITE, corner_radius=8,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY),
                     width=300).grid(row=1, column=0, sticky="w", padx=24, pady=(6, 0))

        SectionLabel(card, "Pasta ART no pen drive").grid(row=2, column=0, sticky="w", padx=24, pady=(20, 0))
        self.art_var = tk.StringVar()
        PathPicker(card, self.art_var, command=self.pick_art).grid(row=3, column=0, sticky="ew", padx=24, pady=(6, 0))

        self.start_btn = primary_button(card, "Baixar Capa", self.start)
        self.start_btn.grid(row=4, column=0, sticky="ew", padx=24, pady=(22, 8))

        secondary_button(card, "Buscar capa por nome...", self.open_cover_search).grid(
            row=5, column=0, sticky="ew", padx=24, pady=(0, 8))

        self.status_badge = StatusBadge(card)
        self.status_badge.grid(row=6, column=0, sticky="w", padx=24, pady=(0, 24))

        self.log_panel = LogPanel(self, height=180)
        self.log_panel.grid(row=2, column=0, sticky="ew", pady=(22, 0))

    def pick_art(self):
        path = filedialog.askdirectory(title="Selecione a pasta ART do OPL")
        if path:
            self.art_var.set(path)

    def open_cover_search(self):
        gid = self.id_var.get().strip()
        art_dir = self.art_var.get().strip()
        if not gid or not art_dir:
            messagebox.showerror("Erro", "Preencha o Game ID e a pasta ART.")
            return

        def on_saved(path):
            self.log_panel.log(f"Capa salva em: {path}", "success")
            self.status_badge.set_state("success")

        CoverSearchDialog(self, target_game_id=ul_format.normalize_game_id(gid), art_dir=art_dir, on_saved=on_saved)

    def start(self):
        gid = self.id_var.get().strip()
        art_dir = self.art_var.get().strip()
        if not gid or not art_dir:
            messagebox.showerror("Erro", "Preencha o Game ID e a pasta ART.")
            return

        self.start_btn.configure(state="disabled", text="Baixando...")
        self.status_badge.set_state("running")

        def worker():
            # so trabalho puro aqui - toda atualizacao de widget fica no
            # callback final (self.after(0, ...)), rodando no thread do Tk
            result = None
            error = None
            try:
                result = cover_art.download_cover(ul_format.normalize_game_id(gid), art_dir)
            except Exception as exc:
                error = exc
            self.after(0, lambda: self._on_download_finished(result, error))

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_finished(self, result, error):
        self.start_btn.configure(state="normal", text="Baixar Capa")
        if error is not None:
            self.log_panel.log(f"Erro: {error}", "error")
            self.status_badge.set_state("error")
        elif result:
            self.log_panel.log(f"Capa salva em: {result}", "success")
            self.status_badge.set_state("success")
        else:
            self.log_panel.log("Capa nao encontrada no acervo pra esse jogo.", "warning")
            self.status_badge.set_state("warning")


class OplUpdatePage(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)

        page_title(self, "Instalar / Atualizar OPL", "Baixa e instala a build mais recente do Open PS2 Loader").grid(
            row=0, column=0, sticky="w", pady=(0, 22))

        card = ctk.CTkFrame(self, fg_color=COLOR_CARD, corner_radius=14,
                             border_width=1, border_color=COLOR_CARD_BORDER)
        card.grid(row=1, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        SectionLabel(card, "Pen drive / pasta raiz do OPL").grid(row=0, column=0, sticky="w", padx=24, pady=(22, 0))
        self.root_var = tk.StringVar()
        PathPicker(card, self.root_var, command=self.pick_root).grid(row=1, column=0, sticky="ew", padx=24, pady=(6, 0))

        secondary_button(card, "📁 Configurar Pasta OPL", self.configure_opl_structure, height=H_ENTRY).grid(
            row=2, column=0, sticky="ew", padx=24, pady=(10, 0))

        self.preserve_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(card, text="Preservar configuracoes existentes (CFG, LNG, ART, THM, CHT...)",
                        variable=self.preserve_var, fg_color=COLOR_CYAN, hover_color=COLOR_CYAN_HOVER,
                        checkmark_color="#04121c", text_color=COLOR_WHITE, border_color=COLOR_CARD_BORDER,
                        checkbox_width=26, checkbox_height=26,
                        font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BODY)).grid(
            row=3, column=0, sticky="w", padx=24, pady=(20, 6))

        self.start_btn = primary_button(card, "Instalar / Atualizar OPL", self.start)
        self.start_btn.grid(row=4, column=0, sticky="ew", padx=24, pady=(16, 8))

        self.status_badge = StatusBadge(card)
        self.status_badge.grid(row=5, column=0, sticky="w", padx=24, pady=(0, 6))

        self.progress = ProgressPanel(card)
        self.progress.grid(row=6, column=0, sticky="ew", padx=24, pady=(6, 24))

        self.log_panel = LogPanel(self, height=220)
        self.log_panel.grid(row=2, column=0, sticky="ew", pady=(22, 0))

    def pick_root(self):
        path = filedialog.askdirectory(title="Selecione a raiz do pen drive")
        if path:
            self.root_var.set(path)

    def prefill_target(self, root: str):
        self.root_var.set(root)

    def log(self, msg):
        # Thread-safe: passado como callback pra opl_updater.install_or_update,
        # que roda dentro do worker de start() - ver ConvertPage.log() pra
        # explicacao completa de por que isso precisa marchar pro thread do Tk.
        self.after(0, lambda: self.log_panel.log(msg))

    def configure_opl_structure(self):
        root = self.root_var.get().strip()
        if not root or not os.path.isdir(root):
            messagebox.showerror("Erro", "Selecione uma pasta/pen drive valido primeiro.")
            return

        result = opl_setup.ensure_opl_structure(root)
        created = ", ".join(result["created"]) if result["created"] else "(nenhuma)"
        existed = ", ".join(result["already_existed"]) if result["already_existed"] else "(nenhuma)"

        self.log_panel.log(f"Criadas: {created}. Ja existiam: {existed}.", "success")
        messagebox.showinfo("Estrutura OPL", f"Criadas: {created}.\nJa existiam: {existed}.")

    def start(self):
        root = self.root_var.get().strip()
        if not root or not os.path.isdir(root):
            messagebox.showerror("Erro", "Selecione uma pasta/pen drive valido.")
            return

        self.start_btn.configure(state="disabled", text="Instalando...")
        self.status_badge.set_state("running")
        self.progress.start_indeterminate()

        def worker():
            # so trabalho puro aqui - toda atualizacao de widget fica no
            # callback final (self.after(0, ...)), rodando no thread do Tk
            result = None
            error = None
            try:
                result = opl_updater.install_or_update(root, self.log, self.preserve_var.get())
            except Exception as exc:
                error = exc
            self.after(0, lambda: self._on_install_finished(result, error))

        threading.Thread(target=worker, daemon=True).start()

    def _on_install_finished(self, result, error):
        self.start_btn.configure(state="normal", text="Instalar / Atualizar OPL")

        if error is not None:
            self.progress.reset()
            self.log_panel.log(f"ERRO: {error}", "error")
            self.status_badge.set_state("error")
            messagebox.showerror("Erro", str(error))
            return

        if result["manual_extract_needed"]:
            self.progress.stop_indeterminate()
            self.status_badge.set_state("warning", "⚠ Extracao manual necessaria")
            messagebox.showwarning(
                "Extracao manual necessaria",
                "O arquivo OPNPS2LD.7z foi copiado pro pen drive.\n"
                "Extraia ele com o 7-Zip na raiz do pen drive e apague o .7z depois.\n\n"
                "Dica: instale 'pip install py7zr' pra deixar isso automatico da proxima vez."
            )
        else:
            self.progress.stop_indeterminate()
            self.status_badge.set_state("success")
            messagebox.showinfo("Pronto", "OPL instalado/atualizado com sucesso.")


# ---------------------------------------------------------------------------
# Sidebar de navegacao
# ---------------------------------------------------------------------------

class NavButton(ctk.CTkButton):
    def __init__(self, master, icon, text, command):
        super().__init__(master, text=f"{icon}   {text}", command=command,
                          anchor="w", height=52, corner_radius=10,
                          fg_color="transparent", hover_color=COLOR_NAV_HOVER,
                          text_color=COLOR_MUTED,
                          font=ctk.CTkFont(family=FONT_FAMILY, size=FS_NAV))

    def set_active(self, active: bool):
        if active:
            self.configure(fg_color=COLOR_NAV_ACTIVE, text_color=COLOR_WHITE)
        else:
            self.configure(fg_color="transparent", text_color=COLOR_MUTED)


class Sidebar(ctk.CTkFrame):
    def __init__(self, master, on_navigate, on_help, auto_detect_var):
        super().__init__(master, fg_color=COLOR_SIDEBAR, corner_radius=0, width=300)
        self.grid_propagate(False)
        self.grid_rowconfigure(5, weight=1)
        self.on_navigate = on_navigate
        self.buttons: dict[str, NavButton] = {}

        logo = ctk.CTkFrame(self, fg_color="transparent")
        logo.grid(row=0, column=0, sticky="ew", padx=24, pady=(28, 8))
        ctk.CTkLabel(logo, text="🎮 PS2 TOOLKIT", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_LOGO, weight="bold"),
                     text_color=COLOR_WHITE).pack(anchor="w")
        ctk.CTkLabel(logo, text="alternativa ao USBUtil", font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL),
                     text_color=COLOR_CYAN_SOFT).pack(anchor="w", pady=(2, 0))

        ctk.CTkFrame(self, fg_color=COLOR_CARD_BORDER, height=1).grid(row=1, column=0, sticky="ew", padx=24, pady=(20, 16))

        nav_items = [
            ("convert", "💿", "Converter Jogo"),
            ("cover", "🖼", "Capas"),
            ("opl", "🛠", "Instalar/Atualizar OPL"),
        ]
        nav_frame = ctk.CTkFrame(self, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", padx=14)
        for key, icon, label in nav_items:
            btn = NavButton(nav_frame, icon, label, command=lambda k=key: self.on_navigate(k))
            btn.pack(fill="x", pady=4)
            self.buttons[key] = btn

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="ew", padx=24, pady=(18, 0))

        donate_btn = ctk.CTkButton(
            actions, text="💛 Fazer uma doação", command=self._open_donate_link,
            height=H_BTN_SECONDARY, corner_radius=10,
            fg_color=COLOR_DONATE, hover_color=COLOR_DONATE_HOVER, text_color="#241200",
            font=ctk.CTkFont(family=FONT_FAMILY, size=FS_BUTTON_SECONDARY, weight="bold"))
        donate_btn.pack(fill="x", pady=(0, 8))

        secondary_button(actions, "📖 Ajuda / Leia-me", on_help, height=H_BTN_SECONDARY).pack(fill="x")

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=6, column=0, sticky="ews", padx=24, pady=22)
        ctk.CTkFrame(self, fg_color=COLOR_CARD_BORDER, height=1).grid(row=5, column=0, sticky="sew", padx=24)
        ctk.CTkSwitch(bottom, text="Detectar pen drive\nautomaticamente", variable=auto_detect_var,
                      onvalue=True, offvalue=False, progress_color=COLOR_CYAN, button_color=COLOR_WHITE,
                      button_hover_color=COLOR_CYAN_SOFT, text_color=COLOR_MUTED,
                      font=ctk.CTkFont(family=FONT_FAMILY, size=FS_SMALL)).pack(anchor="w")

    def _open_donate_link(self):
        webbrowser.open(DONATE_URL)

    def set_active(self, key: str):
        for k, btn in self.buttons.items():
            btn.set_active(k == key)


# ---------------------------------------------------------------------------
# Janela principal
# ---------------------------------------------------------------------------

class App(ctk.CTk):
    POLL_INTERVAL_MS = 3000

    def __init__(self):
        super().__init__(fg_color=COLOR_BG)
        self.title("PS2 Toolkit - alternativa ao USBUtil")
        self.geometry("1180x800")
        self.minsize(1000, 700)
        try:
            self.iconbitmap(resources.resource_path("assets", "icon.ico"))
        except Exception:
            pass  # icone e cosmetico - se faltar o arquivo, segue sem quebrar o app

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.auto_detect_var = tk.BooleanVar(value=True)
        self.sidebar = Sidebar(self, self.navigate, self.open_help, self.auto_detect_var)
        self.sidebar.grid(row=0, column=0, sticky="ns")

        content = ctk.CTkFrame(self, fg_color=COLOR_BG, corner_radius=0)
        content.grid(row=0, column=1, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(content, fg_color=COLOR_BG,
                                         scrollbar_button_color=COLOR_CARD_BORDER,
                                         scrollbar_button_hover_color=COLOR_CYAN_HOVER)
        scroll.grid(row=0, column=0, sticky="nsew", padx=36, pady=32)
        scroll.grid_columnconfigure(0, weight=1)

        self.convert_page = ConvertPage(scroll)
        self.cover_page = CoverPage(scroll)
        self.opl_page = OplUpdatePage(scroll)
        self.pages = {"convert": self.convert_page, "cover": self.cover_page, "opl": self.opl_page}
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

        self.navigate("convert")

        self.watcher = usb_detect.UsbWatcher()
        self.after(self.POLL_INTERVAL_MS, self._poll_usb)

    def navigate(self, key: str):
        self.sidebar.set_active(key)
        self.pages[key].tkraise()

    def open_help(self):
        HelpDialog(self)

    def _poll_usb(self):
        if self.auto_detect_var.get():
            for drive in self.watcher.poll():
                self._handle_new_drive(drive)
        self.after(self.POLL_INTERVAL_MS, self._poll_usb)

    def _handle_new_drive(self, drive: usb_detect.DriveInfo):
        if drive.has_opl:
            msg = (f"Pen drive detectado: {drive.letter}\n"
                   f"Ja encontramos uma instalacao do OPL nele "
                   f"({', '.join(drive.opl_markers_found)}).\n\n"
                   "Quer verificar/instalar a versao mais recente do OPL agora?")
        else:
            msg = (f"Pen drive detectado: {drive.letter}\n"
                   "Nao encontramos uma instalacao do OPL nele.\n\n"
                   "Quer instalar o OPL nesse pen drive agora?")

        if messagebox.askyesno("Pen drive detectado", msg):
            self.opl_page.prefill_target(drive.letter)
            self.convert_page.prefill_target(drive.letter)
            self.navigate("opl")


if __name__ == "__main__":
    App().mainloop()
