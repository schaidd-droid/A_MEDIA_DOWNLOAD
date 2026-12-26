#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A Media Download
================
Software independente (mesmo modelo do A_Media_Cronometro).

Funções:
  • Download de vídeos/áudios públicos (universal via yt-dlp):
    YouTube, Vimeo, Instagram, TikTok, Twitter/X, Facebook, Twitch,
    Dailymotion, Rumble, Bilibili, Reddit, SoundCloud, Bandcamp,
    Kwai, Kick, Pinterest e qualquer site que o yt-dlp suporte
  • Somente áudio → MP3 CBR 320 kbps (ffmpeg + libmp3lame)
  • Conversão local: qualquer vídeo/áudio da máquina → MP3 320 kbps
  • Playlist Winamp só de MP3 (Play/Pause/Stop, loop, volume, Delete só da lista)
  • Tempo regressivo (− restante) no LCD da playlist
  • Miniaturas visíveis nos vídeos da lista de arquivos
  • Pasta dedicada: Documentos/A_Media_Download/Downloads
  • Lista de arquivos baixados
  • PVW com player completo (Play/Pause/Stop, timeline, volume, VU)
  • Arquivos prontos para uso em outros programas

Motores:
  • yt-dlp  → download (subprocess isolado, não trava a UI)
  • MPV     → preview PVW (preferencial, estável)
  • Qt Multimedia → fallback se MPV não estiver disponível

Versão 1.1.0 — progresso de download de verdade (porcentagem, velocidade,
tamanho, tempo decorrido e restante no rodapé), builds Windows e Mac.

Instalação (antes de compilar ou rodar):
  python -m pip install -U PySide6 yt-dlp imageio-ffmpeg
  ffmpeg: vem embutido via imageio-ffmpeg nas builds; rodando pelo código,
          o app também aceita ffmpeg no PATH ou na mesma pasta.
  python-mpv é opcional (preview PVW); sem ele usa Qt Multimedia.

Compilar: use os workflows .github/workflows/build-windows.yml e
build-macos.yml (PyInstaller --windowed, yt-dlp e ffmpeg embutidos,
logo no topo + ícone nos dois sistemas).
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
import logging

from PySide6.QtCore import (
    Qt, QThread, Signal, QUrl, QTimer, QSize, QRect, QRectF, QMimeData,
)
from PySide6.QtGui import (
    QFont, QColor, QPixmap, QImage, QDesktopServices, QPainter,
    QLinearGradient, QPen, QBrush, QGuiApplication, QScreen, QIcon,
    QKeySequence, QShortcut, QDrag,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QProgressBar, QListWidget, QListWidgetItem,
    QMessageBox, QFrame, QComboBox, QTextEdit, QAbstractItemView,
    QSlider, QSizePolicy, QFileDialog, QSplitter, QScrollArea, QGridLayout,
)

# ---- motores de vídeo (opcionais) ----
HAS_MPV = False
_mpv_mod = None
try:
    import mpv as _mpv_mod
    HAS_MPV = True
except Exception:
    pass

HAS_QTMM = False
try:
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
    from PySide6.QtMultimediaWidgets import QVideoWidget
    HAS_QTMM = True
except Exception:
    QMediaPlayer = None
    QAudioOutput = None
    QVideoSink = None
    QVideoWidget = None


# ===================== constantes / pastas =====================

APP_NAME = "A Media Download"
APP_VERSION = "1.2.1"
APP_DIR = Path.home() / "Documents" / "A_Media_Download"
DEFAULT_DOWNLOADS = APP_DIR / "Downloads"
CONFIG_PATH = APP_DIR / "config.json"

# ---- logging (sem print de debug na UI) ----
LOG = logging.getLogger("A_Media_Download")
if not LOG.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    LOG.addHandler(_h)
    LOG.setLevel(logging.WARNING)

# ===================== i18n (5 idiomas) =====================
# pt · en · es · fr · de  — idioma salvo em config.json

LANG_CODES = ("pt", "en", "es", "fr", "de")
LANG_LABELS = {
    "pt": "Português",
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
}

_TRANSLATIONS = {
    # --- UI chrome ---
    "app_sub": {
        "pt": "A× Media Presenter · YouTube · Instagram · TikTok · X · MP3 320k · PVW",
        "en": "A× Media Presenter · YouTube · Instagram · TikTok · X · MP3 320k · PVW",
        "es": "A× Media Presenter · YouTube · Instagram · TikTok · X · MP3 320k · PVW",
        "fr": "A× Media Presenter · YouTube · Instagram · TikTok · X · MP3 320k · PVW",
        "de": "A× Media Presenter · YouTube · Instagram · TikTok · X · MP3 320k · PVW",
    },
    "url_placeholder": {
        "pt": "Cole o link público: YouTube, Vimeo, Instagram, TikTok, X, Facebook, Twitch…",
        "en": "Paste a public link: YouTube, Vimeo, Instagram, TikTok, X, Facebook, Twitch…",
        "es": "Pega un enlace público: YouTube, Vimeo, Instagram, TikTok, X, Facebook, Twitch…",
        "fr": "Collez un lien public : YouTube, Vimeo, Instagram, TikTok, X, Facebook, Twitch…",
        "de": "Öffentlichen Link einfügen: YouTube, Vimeo, Instagram, TikTok, X, Facebook, Twitch…",
    },
    "btn_info": {"pt": "Info", "en": "Info", "es": "Info", "fr": "Info", "de": "Info"},
    "btn_download": {
        "pt": "Baixar", "en": "Download", "es": "Descargar", "fr": "Télécharger", "de": "Download",
    },
    "btn_cancel": {
        "pt": "Cancelar", "en": "Cancel", "es": "Cancelar", "fr": "Annuler", "de": "Abbrechen",
    },
    "quality": {
        "pt": "Qualidade", "en": "Quality", "es": "Calidad", "fr": "Qualité", "de": "Qualität",
    },
    "q_best": {
        "pt": "Melhor possível (≥1080p quando houver → MP4)",
        "en": "Best available (≥1080p when possible → MP4)",
        "es": "Mejor posible (≥1080p si hay → MP4)",
        "fr": "Meilleure qualité (≥1080p si dispo → MP4)",
        "de": "Beste Qualität (≥1080p wenn möglich → MP4)",
    },
    "q_1080": {
        "pt": "Até 1080p", "en": "Up to 1080p", "es": "Hasta 1080p", "fr": "Jusqu'à 1080p", "de": "Bis 1080p",
    },
    "q_720": {
        "pt": "Até 720p", "en": "Up to 720p", "es": "Hasta 720p", "fr": "Jusqu'à 720p", "de": "Bis 720p",
    },
    "q_audio": {
        "pt": "Somente áudio (MP3 320 kbps)",
        "en": "Audio only (MP3 320 kbps)",
        "es": "Solo audio (MP3 320 kbps)",
        "fr": "Audio seul (MP3 320 kbps)",
        "de": "Nur Audio (MP3 320 kbps)",
    },
    "pvw_idle": {
        "pt": "PVW — selecione um arquivo na lista ou baixe um link",
        "en": "PVW — select a file from the list or download a link",
        "es": "PVW — seleccione un archivo de la lista o descargue un enlace",
        "fr": "PVW — sélectionnez un fichier ou téléchargez un lien",
        "de": "PVW — Datei aus der Liste wählen oder Link laden",
    },
    "player_detecting": {
        "pt": "Player: detectando…",
        "en": "Player: detecting…",
        "es": "Reproductor: detectando…",
        "fr": "Lecteur : détection…",
        "de": "Player: wird erkannt…",
    },
    "files_header": {
        "pt": "Arquivos baixados",
        "en": "Downloaded files",
        "es": "Archivos descargados",
        "fr": "Fichiers téléchargés",
        "de": "Heruntergeladene Dateien",
    },
    "list_drag_tip": {
        "pt": "Arraste um vídeo/áudio para a playlist WINAMP\n→ converte automaticamente para MP3 320 kbps",
        "en": "Drag a video/audio to the WINAMP playlist\n→ converts automatically to MP3 320 kbps",
        "es": "Arrastre un vídeo/audio a la lista WINAMP\n→ convierte automáticamente a MP3 320 kbps",
        "fr": "Glissez une vidéo/audio vers la playlist WINAMP\n→ conversion auto en MP3 320 kbps",
        "de": "Video/Audio auf die WINAMP-Playlist ziehen\n→ wird automatisch zu MP3 320 kbps",
    },
    "btn_open_ext": {
        "pt": "PLAY externo", "en": "Open external", "es": "Abrir externo", "fr": "Ouvrir externe", "de": "Extern öffnen",
    },
    "tip_open_ext": {
        "pt": "Abre o arquivo selecionado no player externo do sistema",
        "en": "Opens the selected file in the system external player",
        "es": "Abre el archivo seleccionado en el reproductor externo",
        "fr": "Ouvre le fichier sélectionné dans le lecteur externe",
        "de": "Öffnet die ausgewählte Datei im externen Systemplayer",
    },
    "btn_folder": {
        "pt": "Pasta", "en": "Folder", "es": "Carpeta", "fr": "Dossier", "de": "Ordner",
    },
    "btn_clear_list": {
        "pt": "LIMPAR lista", "en": "CLEAR list", "es": "LIMPIAR lista", "fr": "EFFACER liste", "de": "Liste LEEREN",
    },
    "tip_clear_list": {
        "pt": "Limpa as listas na tela (Arquivos baixados e playlist Winamp).\nNão apaga nenhum arquivo da pasta de downloads.",
        "en": "Clears on-screen lists (Downloaded files and Winamp playlist).\nDoes not delete any file from the downloads folder.",
        "es": "Limpia las listas en pantalla (Archivos y playlist Winamp).\nNo borra ningún archivo de la carpeta de descargas.",
        "fr": "Efface les listes à l'écran (Fichiers et playlist Winamp).\nNe supprime aucun fichier du dossier de téléchargements.",
        "de": "Leert die Listen auf dem Bildschirm (Dateien und Winamp-Playlist).\nLöscht keine Datei im Download-Ordner.",
    },
    "btn_dest": {
        "pt": "Destino…", "en": "Destination…", "es": "Destino…", "fr": "Destination…", "de": "Ziel…",
    },
    "winamp_title": {
        "pt": "WINAMP · MP3", "en": "WINAMP · MP3", "es": "WINAMP · MP3", "fr": "WINAMP · MP3", "de": "WINAMP · MP3",
    },
    "tracks_0": {
        "pt": "0 faixas", "en": "0 tracks", "es": "0 pistas", "fr": "0 pistes", "de": "0 Titel",
    },
    "tracks_n": {
        "pt": "{n} faixa", "en": "{n} track", "es": "{n} pista", "fr": "{n} piste", "de": "{n} Titel",
    },
    "tracks_ns": {
        "pt": "{n} faixas", "en": "{n} tracks", "es": "{n} pistas", "fr": "{n} pistes", "de": "{n} Titel",
    },
    "no_track": {
        "pt": "— sem faixa —", "en": "— no track —", "es": "— sin pista —", "fr": "— aucune piste —", "de": "— kein Titel —",
    },
    "status_stopped": {
        "pt": "⏹ STOPPED", "en": "⏹ STOPPED", "es": "⏹ DETENIDO", "fr": "⏹ ARRÊTÉ", "de": "⏹ GESTOPPT",
    },
    "status_ready": {
        "pt": "⏹ READY", "en": "⏹ READY", "es": "⏹ LISTO", "fr": "⏹ PRÊT", "de": "⏹ BEREIT",
    },
    "status_playing": {
        "pt": "▶ PLAYING", "en": "▶ PLAYING", "es": "▶ REPRODUCIENDO", "fr": "▶ LECTURE", "de": "▶ WIEDERGABE",
    },
    "status_paused": {
        "pt": "⏸ PAUSED", "en": "⏸ PAUSED", "es": "⏸ PAUSA", "fr": "⏸ PAUSE", "de": "⏸ PAUSE",
    },
    "status_end": {
        "pt": "⏹ END", "en": "⏹ END", "es": "⏹ FIN", "fr": "⏹ FIN", "de": "⏹ ENDE",
    },
    "btn_convert": {
        "pt": "CONVERTER PARA MP3 320 Kbps",
        "en": "CONVERT TO MP3 320 Kbps",
        "es": "CONVERTIR A MP3 320 Kbps",
        "fr": "CONVERTIR EN MP3 320 Kbps",
        "de": "IN MP3 320 Kbps KONVERTIEREN",
    },
    "tip_about": {
        "pt": "Sobre — autor e marca",
        "en": "About — author and brand",
        "es": "Acerca de — autor y marca",
        "fr": "À propos — auteur et marque",
        "de": "Info — Autor und Marke",
    },
    "tip_lang": {
        "pt": "Idioma do programa",
        "en": "Program language",
        "es": "Idioma del programa",
        "fr": "Langue du programme",
        "de": "Programmsprache",
    },
    "tip_prev": {
        "pt": "Faixa anterior", "en": "Previous track", "es": "Pista anterior", "fr": "Piste précédente", "de": "Vorheriger Titel",
    },
    "tip_play": {
        "pt": "Play — tocar faixa / retomar",
        "en": "Play — play track / resume",
        "es": "Play — reproducir / reanudar",
        "fr": "Play — lire / reprendre",
        "de": "Play — Titel abspielen / fortsetzen",
    },
    "tip_pause": {
        "pt": "Pause", "en": "Pause", "es": "Pausa", "fr": "Pause", "de": "Pause",
    },
    "tip_stop": {
        "pt": "Stop — parar e voltar ao início da faixa",
        "en": "Stop — stop and return to start of track",
        "es": "Stop — detener y volver al inicio",
        "fr": "Stop — arrêter et revenir au début",
        "de": "Stop — anhalten und zum Anfang springen",
    },
    "tip_next": {
        "pt": "Próxima faixa", "en": "Next track", "es": "Siguiente pista", "fr": "Piste suivante", "de": "Nächster Titel",
    },
    "tip_loop": {
        "pt": "Loop: OFF → clique para FAIXA → PLAYLIST",
        "en": "Loop: OFF → click for TRACK → PLAYLIST",
        "es": "Loop: OFF → clic para PISTA → LISTA",
        "fr": "Boucle : OFF → clic pour PISTE → PLAYLIST",
        "de": "Loop: AUS → Klick für TITEL → PLAYLIST",
    },
    "loop_off": {"pt": "OFF", "en": "OFF", "es": "OFF", "fr": "OFF", "de": "AUS"},
    "loop_1": {"pt": "1", "en": "1", "es": "1", "fr": "1", "de": "1"},
    "loop_all": {"pt": "ALL", "en": "ALL", "es": "TODO", "fr": "TOUT", "de": "ALLE"},
    "loop_tip_0": {
        "pt": "Loop OFF — ao terminar a última faixa, para",
        "en": "Loop OFF — stops after the last track",
        "es": "Loop OFF — se detiene tras la última pista",
        "fr": "Boucle OFF — s'arrête après la dernière piste",
        "de": "Loop AUS — stoppt nach dem letzten Titel",
    },
    "loop_tip_1": {
        "pt": "Loop FAIXA — repete a música atual indefinidamente",
        "en": "Loop TRACK — repeats the current song forever",
        "es": "Loop PISTA — repite la canción actual sin fin",
        "fr": "Boucle PISTE — répète le morceau actuel indéfiniment",
        "de": "Loop TITEL — wiederholt den aktuellen Titel endlos",
    },
    "loop_tip_2": {
        "pt": "Loop PLAYLIST — ao terminar a última, volta à primeira",
        "en": "Loop PLAYLIST — after the last track, restarts from the first",
        "es": "Loop LISTA — tras la última, vuelve a la primera",
        "fr": "Boucle PLAYLIST — après la dernière, repart de la première",
        "de": "Loop PLAYLIST — nach dem letzten Titel von vorn",
    },
    "vol": {"pt": "Vol", "en": "Vol", "es": "Vol", "fr": "Vol", "de": "Laut"},
    "about_title": {
        "pt": "Sobre — A Media Download Studio",
        "en": "About — A Media Download Studio",
        "es": "Acerca de — A Media Download Studio",
        "fr": "À propos — A Media Download Studio",
        "de": "Info — A Media Download Studio",
    },
    # --- messages ---
    "msg_need_url": {
        "pt": "Cole um link público (http/https) de vídeo ou áudio.",
        "en": "Paste a public video or audio link (http/https).",
        "es": "Pegue un enlace público de vídeo o audio (http/https).",
        "fr": "Collez un lien public vidéo ou audio (http/https).",
        "de": "Fügen Sie einen öffentlichen Video- oder Audio-Link ein (http/https).",
    },
    "msg_dl_running": {
        "pt": "Já existe um download em andamento.",
        "en": "A download is already in progress.",
        "es": "Ya hay una descarga en curso.",
        "fr": "Un téléchargement est déjà en cours.",
        "de": "Ein Download läuft bereits.",
    },
    "msg_dl_done": {
        "pt": "Download concluído:\n\n{path}",
        "en": "Download finished:\n\n{path}",
        "es": "Descarga completada:\n\n{path}",
        "fr": "Téléchargement terminé :\n\n{path}",
        "de": "Download abgeschlossen:\n\n{path}",
    },
    "msg_conv_running": {
        "pt": "Já existe uma conversão em andamento.",
        "en": "A conversion is already in progress.",
        "es": "Ya hay una conversión en curso.",
        "fr": "Une conversion est déjà en cours.",
        "de": "Eine Konvertierung läuft bereits.",
    },
    "msg_wait_dl": {
        "pt": "Aguarde o download terminar antes de converter.",
        "en": "Wait for the download to finish before converting.",
        "es": "Espere a que termine la descarga antes de convertir.",
        "fr": "Attendez la fin du téléchargement avant de convertir.",
        "de": "Warten Sie, bis der Download fertig ist, bevor Sie konvertieren.",
    },
    "msg_conv_done": {
        "pt": "Conversão concluída:\n\n{path}",
        "en": "Conversion finished:\n\n{path}",
        "es": "Conversión completada:\n\n{path}",
        "fr": "Conversion terminée :\n\n{path}",
        "de": "Konvertierung abgeschlossen:\n\n{path}",
    },
    "msg_playlist_empty": {
        "pt": "A playlist MP3 está vazia.\n\nBaixe com qualidade «Somente áudio» ou use «→ MP3 320k» para converter.",
        "en": "The MP3 playlist is empty.\n\nDownload with «Audio only» quality or use convert to MP3 320k.",
        "es": "La lista MP3 está vacía.\n\nDescargue con calidad «Solo audio» o convierta a MP3 320k.",
        "fr": "La playlist MP3 est vide.\n\nTéléchargez en « Audio seul » ou convertissez en MP3 320k.",
        "de": "Die MP3-Playlist ist leer.\n\nMit «Nur Audio» laden oder nach MP3 320k konvertieren.",
    },
    "msg_ext_unsupported": {
        "pt": "Extensão não suportada para conversão: {suf}\n\nArraste vídeo ou áudio (MP4, MKV, WAV, M4A…).",
        "en": "Unsupported extension for conversion: {suf}\n\nDrag video or audio (MP4, MKV, WAV, M4A…).",
        "es": "Extensión no compatible: {suf}\n\nArrastre vídeo o audio (MP4, MKV, WAV, M4A…).",
        "fr": "Extension non prise en charge : {suf}\n\nGlissez une vidéo ou un audio (MP4, MKV, WAV, M4A…).",
        "de": "Nicht unterstützte Erweiterung: {suf}\n\nVideo oder Audio ziehen (MP4, MKV, WAV, M4A…).",
    },
    "dlg_convert_title": {
        "pt": "Converter para MP3 320 kbps — escolha um ou mais arquivos",
        "en": "Convert to MP3 320 kbps — choose one or more files",
        "es": "Convertir a MP3 320 kbps — elija uno o más archivos",
        "fr": "Convertir en MP3 320 kbps — choisissez un ou plusieurs fichiers",
        "de": "In MP3 320 kbps konvertieren — eine oder mehrere Dateien wählen",
    },
    "dlg_dest_title": {
        "pt": "Pasta de destino dos downloads",
        "en": "Download destination folder",
        "es": "Carpeta de destino de descargas",
        "fr": "Dossier de destination des téléchargements",
        "de": "Zielordner für Downloads",
    },
    "filter_media": {
        "pt": "Vídeo e áudio",
        "en": "Video and audio",
        "es": "Vídeo y audio",
        "fr": "Vidéo et audio",
        "de": "Video und Audio",
    },
    "filter_all": {
        "pt": "Todos os arquivos",
        "en": "All files",
        "es": "Todos los archivos",
        "fr": "Tous les fichiers",
        "de": "Alle Dateien",
    },
    "log_lists_cleared": {
        "pt": "Listas limpas (arquivos preservados na pasta de downloads)",
        "en": "Lists cleared (files kept in the downloads folder)",
        "es": "Listas limpiadas (archivos conservados en la carpeta)",
        "fr": "Listes effacées (fichiers conservés dans le dossier)",
        "de": "Listen geleert (Dateien bleiben im Download-Ordner)",
    },
    "lang_changed": {
        "pt": "Idioma: {lang}",
        "en": "Language: {lang}",
        "es": "Idioma: {lang}",
        "fr": "Langue : {lang}",
        "de": "Sprache: {lang}",
    },
}

_current_lang = "pt"


def tr(key: str, **kwargs) -> str:
    """Traduz chave para o idioma atual; fallback pt → en → key."""
    entry = _TRANSLATIONS.get(key)
    if not entry:
        return kwargs.get("default", key)
    text = entry.get(_current_lang) or entry.get("pt") or entry.get("en") or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def set_language(code: str) -> str:
    global _current_lang
    code = (code or "pt").lower()[:2]
    if code not in LANG_CODES:
        code = "pt"
    _current_lang = code
    return _current_lang


def get_language() -> str:
    return _current_lang



# Logo: arquivo externo (resources/logo.png) — sem base64 gigante no .py
_LOGO_PNG_B64 = ""  # PNG legado (não usado)
# Logo oficial A Media Download Studio (JPEG 512px, embutido como fallback)
_LOGO_JPG_B64 = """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QBECBAEREAREQBERASoREAREQEqERAEREACIiAIiIAiIgCIiAIidyAlQiIAiBEAREQBERAAiIgJUIiAIERAERQgJREQBERAEREARQpQBERAEREAREQBERAEREAREQEKURAEREAREQBERAEREAREQBEUICUREAREQBERAEREARFCAlQpRAERQgJUIpCABERAEUKUAREQBERAEREAREQEIpRAEREARCiAIiIAEQIgCIiAIERAEREAREQBERAERAgCIiAIiIAiBEARMogCBEQBERAERAgCIiAIiIAmERAEREARAiAIiIAiIgCIiAIiIAEREAREQAInqiAIiIAgREAREQBERAEREAREQD1RQiAlERAEyihASgUKUARFCAlEUICUREAyihSgCBEQBFCICUREAREQBFCICUREAyihEBKIiAZREQEKVClAERQgClQpQAIihASiIgCIiAIoUoAiIgCIoQEqFKIAiKEBKhEQEoiIAoU96IAoUogIUoiAIiICFKIEAREQEKURAEREAREQBQpRAERQgJREQBERAECIEAREQBQpRAEREAUKUQBECIAiIgChSiAIiIAiIEAREQBERAQpQIgAREQBERAEREARECAIiIAiIgCIiAIiIAiIgCIiAIiIAiIgCIiAIiIAgREA9UREAREQBERAEREAT1REAREQBERAEREAREQBERAEREACIEQBERAEREAREQBERAPVERAEREAREQBERAEREARECAIiIAiBEARThQgCKUQEIpRAQinCYQEIpRAQilEBCKcIgIRSoQBFKICEUogIRSiAhFKICEU4RAQgUogIRSiAhFKICEUogIQKUQEIpRAQilEBCKUQEIilAQgUogIRSiAhEUoCAilEBCKUQEIpRAQilMICEUogIRSiA/9k="""

VIDEO_EXTS = {
    ".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".wmv",
    ".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac",
}

# Só vídeo (miniaturas na lista de arquivos)
VIDEO_ONLY_EXTS = {
    ".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".wmv", ".flv", ".ts", ".m2ts",
}

# Extensões aceitas na conversão local → MP3 320 kbps
CONVERT_EXTS = {
    ".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".wmv", ".flv", ".ts", ".m2ts",
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma", ".aiff", ".aif",
}

THUMBS_DIR = APP_DIR / "thumbs"


def ensure_dirs():
    APP_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_DOWNLOADS.mkdir(parents=True, exist_ok=True)
    try:
        THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def media_duration_ms(path: str) -> int:
    """Duração em ms via ffprobe (0 se falhar)."""
    ff = find_ffmpeg_cmd()
    if not ff:
        return 0
    # ffprobe costuma estar ao lado do ffmpeg
    probe = Path(ff).with_name("ffprobe.exe" if Path(ff).suffix.lower() == ".exe" else "ffprobe")
    if not probe.is_file():
        probe = Path(ff).with_name("ffprobe")
    cmd = None
    if probe.is_file():
        cmd = [
            str(probe), "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ]
    else:
        # fallback: ffmpeg -i (parse Duration)
        cmd = [ff, "-i", str(path)]
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=12, creationflags=win_flags(),
        )
        out = (r.stdout or "") + "\n" + (r.stderr or "")
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", out)
        if m:
            h, mi, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return int((h * 3600 + mi * 60 + s) * 1000)
        m2 = re.search(r"^([\d.]+)\s*$", (r.stdout or "").strip(), re.M)
        if m2:
            return int(float(m2.group(1)) * 1000)
    except Exception:
        pass
    return 0


def video_thumbnail(path: str, size: int = 72) -> QPixmap | None:
    """Extrai frame (~1s) com ffmpeg e devolve QPixmap escalado; cache em THUMBS_DIR."""
    try:
        src = Path(path)
        if not src.is_file() or src.suffix.lower() not in VIDEO_ONLY_EXTS:
            return None
        ensure_dirs()
        key = f"{src.stem}_{src.stat().st_size}_{src.stat().st_mtime_ns}.jpg"
        # sanitiza nome
        key = re.sub(r"[^\w.\-]+", "_", key)[:120]
        cache = THUMBS_DIR / key
        if not cache.is_file():
            ff = find_ffmpeg_cmd()
            if not ff:
                return None
            cmd = [
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", "1", "-i", str(src),
                "-frames:v", "1", "-q:v", "4",
                str(cache),
            ]
            subprocess.run(
                cmd, capture_output=True, timeout=20, creationflags=win_flags(),
            )
        if not cache.is_file() or cache.stat().st_size < 64:
            return None
        pix = QPixmap(str(cache))
        if pix.isNull():
            return None
        return pix.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    except Exception:
        return None


def load_config() -> dict:
    """Carrega config.json com validação básica e backup se corrompido."""
    ensure_dirs()
    if not CONFIG_PATH.is_file():
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("config root is not a dict")
        return data
    except Exception as e:
        LOG.warning("config.json inválido (%s) — fazendo backup", e)
        try:
            bak = CONFIG_PATH.with_suffix(".json.bak")
            if CONFIG_PATH.is_file():
                shutil.copy2(CONFIG_PATH, bak)
        except Exception:
            pass
        return {}


def save_config(data: dict):
    ensure_dirs()
    if not isinstance(data, dict):
        return
    cur = load_config()
    cur.update(data)
    # sanitiza tipos comuns
    for k in ("window_maximized",):
        if k in cur:
            cur[k] = bool(cur[k])
    for k in ("split_body_sizes", "split_main_sizes", "split_lists_sizes"):
        if k in cur and isinstance(cur[k], list):
            try:
                cur[k] = [int(x) for x in cur[k][:4]]
            except Exception:
                cur.pop(k, None)
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=2, ensure_ascii=False)
    except Exception as e:
        LOG.warning("falha ao salvar config: %s", e)


def downloads_dir() -> Path:
    ensure_dirs()
    cfg = load_config()
    d = Path(cfg.get("out_dir") or str(DEFAULT_DOWNLOADS))
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        d = DEFAULT_DOWNLOADS
        d.mkdir(parents=True, exist_ok=True)
    return d


# Hosts conhecidos (só para rótulo amigável na UI)
_MEDIA_HOSTS = (
    "youtube.com", "youtu.be", "youtube-nocookie.com", "m.youtube.com",
    "vimeo.com", "player.vimeo.com",
    "instagram.com", "instagr.am",
    "tiktok.com", "vm.tiktok.com", "vt.tiktok.com",
    "twitter.com", "x.com", "t.co", "mobile.twitter.com",
    "facebook.com", "fb.watch", "fb.gg", "m.facebook.com",
    "twitch.tv", "clips.twitch.tv",
    "dailymotion.com", "dai.ly",
    "rumble.com",
    "bilibili.com", "b23.tv",
    "reddit.com", "redd.it", "v.redd.it",
    "soundcloud.com", "on.soundcloud.com",
    "bandcamp.com",
    "kwai.com", "kick.com", "pinterest.com", "pin.it",
    "telegram.org", "t.me", "ok.ru", "vk.com", "vk.ru",
    "streamable.com", "odysee.com", "bitchute.com",
)


def looks_like_media_url(text: str) -> bool:
    """Aceita qualquer link público http/https (yt-dlp decide se extrai)."""
    t = (text or "").strip()
    if not t:
        return False
    low = t.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        return False
    # bloqueia só esquemas/lixo óbvio
    if any(x in low for x in ("javascript:", "data:", "file://", "about:")):
        return False
    return True


def platform_of(url: str) -> str:
    u = (url or "").lower()
    if "instagram.com" in u or "instagr.am" in u:
        return "Instagram"
    if "tiktok.com" in u or "vm.tiktok" in u or "vt.tiktok" in u:
        return "TikTok"
    if "twitter.com" in u or "x.com/" in u or "t.co/" in u:
        return "Twitter/X"
    if "facebook.com" in u or "fb.watch" in u or "fb.gg" in u:
        return "Facebook"
    if "twitch.tv" in u:
        return "Twitch"
    if "dailymotion.com" in u or "dai.ly" in u:
        return "Dailymotion"
    if "rumble.com" in u:
        return "Rumble"
    if "bilibili.com" in u or "b23.tv" in u:
        return "Bilibili"
    if "reddit.com" in u or "redd.it" in u:
        return "Reddit"
    if "soundcloud.com" in u:
        return "SoundCloud"
    if "bandcamp.com" in u:
        return "Bandcamp"
    if "vimeo" in u:
        return "Vimeo"
    if "youtube" in u or "youtu.be" in u:
        return "YouTube"
    if "kwai.com" in u:
        return "Kwai"
    if "kick.com" in u:
        return "Kick"
    if "pinterest.com" in u or "pin.it" in u:
        return "Pinterest"
    if "t.me/" in u or "telegram" in u:
        return "Telegram"
    if "vk.com" in u or "vk.ru" in u or "ok.ru" in u:
        return "VK/OK"
    if "odysee.com" in u:
        return "Odysee"
    if "streamable.com" in u:
        return "Streamable"
    return "Web"


def fmt_ms(ms: int) -> str:
    s = max(0, int(ms) // 1000)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def fmt_sec(sec) -> str:
    try:
        return fmt_ms(int(float(sec or 0) * 1000))
    except Exception:
        return "--:--"


def win_flags():
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


# ===================== yt-dlp =====================


def _app_base_dirs():
    """Pastas onde o app (ou o .exe PyInstaller) pode achar binários empacotados."""
    dirs = []
    try:
        # PyInstaller: pasta temporária dos dados embutidos
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            dirs.append(Path(sys._MEIPASS))
    except Exception:
        pass
    try:
        if getattr(sys, "frozen", False):
            dirs.append(Path(sys.executable).resolve().parent)
        else:
            dirs.append(Path(__file__).resolve().parent)
    except Exception:
        pass
    try:
        dirs.append(Path.cwd())
    except Exception:
        pass
    # únicos, na ordem
    seen = set()
    out = []
    for d in dirs:
        try:
            k = str(d.resolve())
        except Exception:
            k = str(d)
        if k not in seen:
            seen.add(k)
            out.append(d)
    return out


_FFMPEG_CACHE = None  # str | None | False (False = already searched, not found)

def find_ffmpeg_cmd():
    """Localiza ffmpeg: PATH, pasta do app, ou bundle (PyInstaller). Resultado cacheado."""
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is False:
        return None
    if _FFMPEG_CACHE:
        return _FFMPEG_CACHE
    for name in ("ffmpeg", "ffmpeg.exe"):
        p = shutil.which(name)
        if p:
            _FFMPEG_CACHE = p
            return p
    names = ("ffmpeg.exe", "ffmpeg")
    subdirs = (
        Path("."),
        Path("ffmpeg"),
        Path("bin"),
        Path("tools"),
        Path("tools") / "ffmpeg",
        Path("vendor") / "ffmpeg",
    )
    candidates = []
    for base in _app_base_dirs():
        for sub in subdirs:
            for name in names:
                candidates.append(base / sub / name if str(sub) != "." else base / name)
    try:
        candidates.append(Path.home() / "scoop" / "apps" / "ffmpeg" / "current" / "bin" / "ffmpeg.exe")
    except Exception:
        pass
    candidates.append(Path(r"C:\ffmpeg\bin\ffmpeg.exe"))
    candidates.append(Path("/usr/bin/ffmpeg"))
    candidates.append(Path("/usr/local/bin/ffmpeg"))
    for c in candidates:
        try:
            if c.is_file():
                _FFMPEG_CACHE = str(c.resolve())
                return _FFMPEG_CACHE
        except Exception:
            continue
    # ffmpeg embutido nas builds (imageio-ffmpeg): nada para o usuário instalar
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            _FFMPEG_CACHE = str(Path(exe).resolve())
            return _FFMPEG_CACHE
    except Exception:
        pass
    _FFMPEG_CACHE = False
    return None


def ffmpeg_location_arg(ff: str) -> str:
    """Valor para --ffmpeg-location do yt-dlp.

    Se o binário se chama exatamente ffmpeg/ffmpeg.exe, passa a pasta;
    se tem outro nome (ex.: ffmpeg-win-x86_64-v7.1.exe do imageio-ffmpeg),
    passa o caminho do próprio binário (o yt-dlp aceita os dois)."""
    pth = Path(ff)
    if pth.name.lower() in ("ffmpeg", "ffmpeg.exe"):
        return str(pth.resolve().parent)
    return str(pth.resolve())


def kill_process(proc, timeout: float = 3.0) -> None:
    """terminate → wait → kill (robusto em Windows/Linux)."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
    except Exception:
        return
    try:
        proc.terminate()
    except Exception:
        pass
    try:
        proc.wait(timeout=timeout)
        return
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=2)
    except Exception:
        pass


def cleanup_partials(out_dir: str) -> None:
    """Remove arquivos temporários de download/conversão interrompidos."""
    try:
        d = Path(out_dir)
        if not d.is_dir():
            return
        for p in d.iterdir():
            if not p.is_file():
                continue
            suf = p.suffix.lower()
            name = p.name.lower()
            if suf in (".part", ".ytdl", ".temp", ".tmp") or name.endswith(".part"):
                try:
                    p.unlink()
                except Exception:
                    pass
    except Exception:
        pass



def find_ytdlp_cmd():
    """Comando do yt-dlp: embutido nas builds, módulo local ou externo.

    Nas builds (PyInstaller) o próprio executável roda o yt-dlp embutido
    via modo oculto --ytdlp-worker — nada para o usuário instalar, igual
    no Windows e no Mac. Rodando pelo código, usa `python -u -m yt_dlp`
    (-u = sem buffer, para o progresso chegar na hora)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--ytdlp-worker"]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-u", "-m", "yt_dlp"]
    except Exception:
        pass
    for name in ("yt-dlp", "yt-dlp.exe"):
        p = shutil.which(name)
        if p:
            return [p]
    pythons = []
    for name in ("python", "python3", "py"):
        p = shutil.which(name)
        if p and p not in pythons:
            pythons.append(p)
    for py in pythons:
        low = Path(py).name.lower()
        if any(x in low for x in ("a_media", "presenter", "download", "vmilk", "studio")):
            continue
        try:
            r = subprocess.run(
                [py, "-u", "-m", "yt_dlp", "--version"],
                capture_output=True, text=True, timeout=20, creationflags=win_flags(),
            )
            if r.returncode == 0:
                return [py, "-u", "-m", "yt_dlp"]
        except Exception:
            continue
    return None


# ===================== progresso (download/conversão) =====================
# Causa do antigo "1% até o fim": o comando usava --print after_move:filepath,
# e no yt-dlp o --print suprime TODAS as linhas de progresso (modo quiet).
# A barra recebia só o 1% inicial e o 100% final. Correção: --no-quiet
# --progress + --progress-template legível por máquina (bytes/velocidade/ETA/
# fragmentos) e leitura do subprocesso sem buffer, quebrando em \\r e \\n.

YTDLP_PROGRESS_ARGS = [
    "--no-quiet",
    "--progress",
    "--newline",
    "--progress-template",
    "download:AMD_PROG|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
    "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s|"
    "%(progress.fragment_index)s|%(progress.fragment_count)s",
    "--progress-template",
    "postprocess:AMD_PP|%(progress.status)s|%(progress.postprocessor)s",
]


def _num(v):
    try:
        if v is None:
            return None
        t = str(v).strip()
        if not t or t.upper() in ("NA", "NONE", "UNKNOWN"):
            return None
        return float(t)
    except Exception:
        return None


def fmt_bytes(n) -> str:
    try:
        n = float(n)
    except Exception:
        return "?"
    if n < 1024:
        return f"{n:.0f} B"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1024.0
        if n < 1024 or unit == "TB":
            return f"{n:.1f}".replace(".", ",") + f" {unit}"
    return "?"


def fmt_clock(sec) -> str:
    try:
        sec = max(0, int(round(float(sec))))
    except Exception:
        return "--:--"
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def iter_proc_lines(proc):
    """Lê stdout do subprocesso em pedaços, quebrando em \\r e \\n.

    Iterar `for line in proc.stdout` espera o \\n e segura o progresso
    (ffmpeg e yt-dlp usam \\r); aqui cada atualização chega na hora."""
    buf = ""
    stream = proc.stdout
    while True:
        try:
            chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)
        except Exception:
            break
        if not chunk:
            break
        if isinstance(chunk, bytes):
            chunk = chunk.decode("utf-8", "replace")
        buf += chunk
        parts = re.split(r"[\r\n]+", buf)
        buf = parts.pop()
        for part in parts:
            if part.strip():
                yield part.strip()
    if buf.strip():
        yield buf.strip()


_CLASSIC_PROG_RE = re.compile(
    r"\[download\]\s+(\d{1,3}(?:\.\d+)?)%\s+of\s+~?\s*([\d.]+)\s*([KMGT]i?B)"
    r"(?:\s+at\s+([\d.]+)\s*([KMGT]i?B)/s)?"
    r"(?:\s+ETA\s+([0-9:]+))?"
    r"(?:\s+\(frag\s+(\d+)/(\d+)\))?",
    re.IGNORECASE,
)
_ITEM_RE = re.compile(r"Downloading item\s+(\d+)\s+of\s+(\d+)", re.IGNORECASE)
_SIZE_MULT = {"B": 1, "KB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4,
              "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}


def _eta_to_sec(t):
    try:
        parts = [int(x) for x in str(t).split(":")]
        sec = 0
        for x in parts:
            sec = sec * 60 + x
        return sec
    except Exception:
        return None


def parse_ytdlp_line(line: str):
    """Uma linha do yt-dlp -> dict de progresso (ou None se não for progresso).

    dict: phase, pct (None = indeterminado), downloaded, total, speed, eta,
    frag_i, frag_n, item_i, item_n, msg."""
    line = (line or "").strip()
    if not line:
        return None
    if line.startswith("AMD_PROG|"):
        f = line.split("|")
        while len(f) < 8:
            f.append("NA")
        downloaded = _num(f[1])
        total = _num(f[2]) or _num(f[3])
        pct = None
        if downloaded is not None and total:
            pct = max(0.0, min(100.0, downloaded * 100.0 / total))
        return {
            "phase": "baixando", "pct": pct, "downloaded": downloaded,
            "total": total, "speed": _num(f[4]), "eta": _num(f[5]),
            "frag_i": _num(f[6]), "frag_n": _num(f[7]), "msg": "",
        }
    if line.startswith("AMD_PP|"):
        f = line.split("|")
        status = f[1] if len(f) > 1 else ""
        name = f[2] if len(f) > 2 else ""
        if status != "started":
            return None
        msgs = {
            "Merger": "Juntando vídeo + áudio (ffmpeg)…",
            "ExtractAudio": "Convertendo para MP3 320 kbps (ffmpeg)…",
            "MoveFiles": "Finalizando arquivo…",
        }
        return {"phase": "pos", "pct": None, "msg": msgs.get(name, f"Processando ({name})…")}
    m = _ITEM_RE.search(line)
    if m:
        return {"phase": "baixando", "pct": None,
                "item_i": int(m.group(1)), "item_n": int(m.group(2)),
                "msg": f"Item {m.group(1)} de {m.group(2)} da playlist"}
    if "[download] Destination:" in line:
        return {"phase": "parte", "pct": None, "msg": "Baixando…"}
    if "has already been downloaded" in line:
        return {"phase": "baixando", "pct": 100.0, "msg": "Arquivo já baixado"}
    if "[Merger] Merging formats" in line:
        return {"phase": "pos", "pct": None, "msg": "Juntando vídeo + áudio (ffmpeg)…"}
    if "[ExtractAudio]" in line and ("Destination" in line or "Converting" in line):
        return {"phase": "pos", "pct": None, "msg": "Convertendo para MP3 320 kbps (ffmpeg)…"}
    m = _CLASSIC_PROG_RE.search(line)
    if m:
        pct = float(m.group(1))
        total = float(m.group(2)) * _SIZE_MULT.get(m.group(3).upper(), 1)
        speed = None
        if m.group(4):
            speed = float(m.group(4)) * _SIZE_MULT.get(m.group(5).upper(), 1)
        return {
            "phase": "baixando", "pct": pct,
            "downloaded": total * pct / 100.0, "total": total,
            "speed": speed, "eta": _eta_to_sec(m.group(6)) if m.group(6) else None,
            "frag_i": _num(m.group(7)), "frag_n": _num(m.group(8)), "msg": "",
        }
    return None



class InfoWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = (url or "").strip()

    def run(self):
        cmd = find_ytdlp_cmd()
        if not cmd:
            self.failed.emit("yt-dlp não encontrado.\n\npython -m pip install -U yt-dlp")
            return
        try:
            args = cmd + [
                "--dump-single-json", "--no-playlist", "--no-warnings",
                "--skip-download", self.url,
            ]
            r = subprocess.run(
                args, capture_output=True, text=True, timeout=90,
                creationflags=win_flags(), encoding="utf-8", errors="replace",
            )
            if r.returncode != 0:
                self.failed.emit((r.stderr or r.stdout or "falha")[:900])
                return
            data = json.loads(r.stdout)
            info = {
                "id": data.get("id") or "",
                "title": data.get("title") or "Sem título",
                "duration": data.get("duration") or 0,
                "uploader": data.get("uploader") or data.get("channel") or "",
                "webpage_url": data.get("webpage_url") or self.url,
                "thumbnail": data.get("thumbnail") or "",
                "width": int(data.get("width") or 0),
                "height": int(data.get("height") or 0),
                "platform": platform_of(self.url),
            }
            best_h = info["height"]
            for f in data.get("formats") or []:
                try:
                    h = int(f.get("height") or 0)
                    if h > best_h:
                        best_h = h
                        info["height"] = h
                        info["width"] = int(f.get("width") or 0)
                except Exception:
                    pass
            self.finished_ok.emit(info)
        except Exception as e:
            self.failed.emit(str(e))


def download_format(quality: str, url: str):
    """(fmt, sort, audio_only) do yt-dlp.

    Prefere H.264 (avc1)+AAC (mp4a) — toca direto no preview Mac/
    Windows — mas POR FAIXA de resolucao: nunca troca um 4K/1080p
    VP9/AV1 por um H.264 de faixa menor em silencio. Dentro da mesma
    faixa, H.264 primeiro; sem H.264 na faixa, o melhor da faixa
    (o preview usa proxy compativel). Redes sociais: stream unico
    H.264 se houver; TikTok mantem "best" (extractor fragil)."""
    ul = (url or "").lower()
    is_tiktok = any(x in ul for x in ("tiktok.com", "vm.tiktok", "vt.tiktok"))
    is_simple = is_tiktok or any(
        x in ul for x in (
            "instagram.com", "instagr.am", "facebook.com", "fb.watch",
            "twitter.com", "x.com/", "reddit.com", "redd.it"))
    if quality == "audio":
        return "ba/b", "abr,aext:m4a", True
    if is_tiktok:
        return "best", None, False
    if is_simple:
        return "best[vcodec^=avc1]/best", "res,ext:mp4:m4a", False
    def tiers(faixas, cap=None):
        partes = []
        for h in faixas:
            teto = f"[height<={cap}]" if cap else ""
            partes.append(f"bv*[vcodec^=avc1][height>={h}]{teto}+ba[acodec^=mp4a]")
            partes.append(f"bv*[height>={h}]{teto}+ba")
        teto = f"[height<={cap}]" if cap else ""
        partes += [f"bv*[vcodec^=avc1]{teto}+ba[acodec^=mp4a]",
                   f"bv*{teto}+ba", f"b{teto}", "b"]
        return "/".join(partes)
    if quality == "1080":
        return tiers((1080, 720), cap=1080), "res:1080,ext:mp4:m4a", False
    if quality == "720":
        return tiers((720, 480), cap=720), "res:720,ext:mp4:m4a", False
    return tiers((2160, 1440, 1080, 720)), "res,ext:mp4:m4a", False


class DownloadWorker(QThread):
    """Subprocess yt-dlp isolado, com progresso detalhado (v1.1.0)."""
    progress = Signal(str, float)
    progress_detail = Signal(dict)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str, out_dir: str, quality: str = "best", parent=None):
        super().__init__(parent)
        self.url = (url or "").strip()
        self.out_dir = str(out_dir)
        self.quality = quality
        self._cancel = False
        self._proc = None
        self._parte_i = 0
        self._parte_n = 1
        self._item_i = None
        self._item_n = None
        self._last_pct = 0.0

    def cancel(self):
        self._cancel = True
        kill_process(self._proc, timeout=3.0)
        try:
            cleanup_partials(self.out_dir)
        except Exception:
            pass

    def _emit_detail(self, d: dict):
        d = dict(d or {})
        d.setdefault("parte_i", max(1, self._parte_i))
        d.setdefault("parte_n", self._parte_n)
        if self._item_i:
            d.setdefault("item_i", self._item_i)
            d.setdefault("item_n", self._item_n)
        pct = d.get("pct")
        if pct is not None:
            self._last_pct = pct
        self.progress_detail.emit(d)
        msg = d.get("msg") or ""
        if pct is not None:
            self.progress.emit(msg or f"Baixando… {pct:.1f}%", pct)
        elif msg:
            self.progress.emit(msg, self._last_pct)

    def _stream_ytdlp(self, cmd, log_tail):
        """Roda o yt-dlp lendo a saída sem buffer; devolve o código de saída
        (None se cancelado). Progresso vai para progress_detail na hora."""
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            env=env,
            creationflags=win_flags(),
        )
        for line in iter_proc_lines(self._proc):
            if self._cancel:
                kill_process(self._proc, timeout=2.0)
                cleanup_partials(self.out_dir)
                return None
            log_tail.append(line)
            if len(log_tail) > 60:
                del log_tail[:-60]
            d = parse_ytdlp_line(line)
            if d is None:
                continue
            if d.get("phase") == "parte":
                self._parte_i = min(self._parte_n, self._parte_i + 1)
                d = {"phase": "baixando", "pct": None, "msg": "Baixando…"}
            if d.get("item_i"):
                self._item_i, self._item_n = d["item_i"], d["item_n"]
            self._emit_detail(d)
        rc = self._proc.wait()
        if self._cancel:
            return None
        return rc

    def run(self):
        if not self.url:
            self.failed.emit("Cole um link público (http/https) de vídeo ou áudio.")
            return
        cmd_base = find_ytdlp_cmd()
        if not cmd_base:
            self.failed.emit(
                "yt-dlp não encontrado.\n\n"
                "Nas versões Windows/Mac ele já vem embutido; rodando pelo "
                "código, instale com:\n  python -m pip install -U yt-dlp"
            )
            return
        Path(self.out_dir).mkdir(parents=True, exist_ok=True)
        before = {str(p.resolve()) for p in Path(self.out_dir).glob("*") if p.is_file()}
        outtmpl = str(Path(self.out_dir) / "%(title).80s [%(id)s].%(ext)s")

        fmt, sort, audio_only = download_format(self.quality, self.url)
        ul = self.url.lower()
        is_tiktok = any(x in ul for x in ("tiktok.com", "vm.tiktok", "vt.tiktok"))

        # vídeo+áudio separados = 2 partes (mostra "parte 1 de 2" no rodapé)
        self._parte_n = 2 if ("+" in fmt and not audio_only) else 1
        cmd = cmd_base + [
            "--no-playlist",
            "--retries", "10",
            "--fragment-retries", "10",
            "--socket-timeout", "30",
            "-f", fmt,
            "-o", outtmpl,
            "--no-mtime",
        ]
        if sort:
            cmd += ["-S", sort]
        if is_tiktok:
            # headers / UA ajudam o extractor TikTok a não falhar com 403/empty
            cmd += [
                "--user-agent",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                "--add-header", "Referer:https://www.tiktok.com/",
                "--add-header", "Origin:https://www.tiktok.com",
            ]
        if audio_only:
            ff = find_ffmpeg_cmd()
            if not ff:
                self.failed.emit(
                    "Para Somente áudio (MP3 320 kbps) é necessário o ffmpeg.\n\n"
                    "Nas versões Windows/Mac ele já vem embutido; rodando pelo "
                    "código, instale com:\n  python -m pip install imageio-ffmpeg"
                )
                return
            # -x extrai melhor áudio e converte para MP3 CBR 320 kbps (libmp3lame)
            cmd += [
                "-x",
                "--audio-format", "mp3",
                "--audio-quality", "320K",
                "--postprocessor-args", "ExtractAudio+ffmpeg:-codec:a libmp3lame -b:a 320k",
            ]
            cmd += ["--ffmpeg-location", ffmpeg_location_arg(ff)]
        else:
            ff = find_ffmpeg_cmd()
            if ff:
                cmd += ["--ffmpeg-location", ffmpeg_location_arg(ff)]
                cmd += ["--merge-output-format", "mp4"]
            # sem ffmpeg: ainda tenta baixar stream único (TikTok/IG costumam ser 1 arquivo)
        cmd += YTDLP_PROGRESS_ARGS
        cmd += ["--print", "after_move:filepath"]
        cmd.append(self.url)

        self._emit_detail({"phase": "preparando", "pct": None,
                           "msg": "Preparando download (lendo o link)…"})
        try:
            log_tail = []
            rc = self._stream_ytdlp(cmd, log_tail)
            if rc is None:
                self.failed.emit("Download cancelado.")
                return
            if rc != 0:
                # 2ª tentativa TikTok / redes: comando mínimo (só best, sem -S)
                if is_simple and not self._cancel:
                    self._parte_i = 0
                    self._parte_n = 1
                    self._emit_detail({"phase": "preparando", "pct": None,
                                       "msg": "Nova tentativa (modo compatível)…"})
                    cmd2 = cmd_base + [
                        "--no-playlist",
                        "--retries", "8",
                        "-f", "best/b",
                        "-o", outtmpl,
                        "--no-mtime",
                        "--user-agent",
                        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
                        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
                    ]
                    if is_tiktok:
                        cmd2 += [
                            "--add-header", "Referer:https://www.tiktok.com/",
                        ]
                    if audio_only:
                        ff = find_ffmpeg_cmd()
                        if ff:
                            cmd2 += [
                                "-x", "--audio-format", "mp3", "--audio-quality", "320K",
                                "--ffmpeg-location", ffmpeg_location_arg(ff),
                            ]
                    cmd2 += YTDLP_PROGRESS_ARGS
                    cmd2 += ["--print", "after_move:filepath"]
                    cmd2.append(self.url)
                    log_tail = []
                    rc = self._stream_ytdlp(cmd2, log_tail)
                    if rc is None:
                        self.failed.emit("Download cancelado.")
                        return
                if rc != 0:
                    # extrai linhas de ERROR reais do yt-dlp
                    err_lines = [x for x in log_tail if "ERROR" in x.upper() or "error" in x.lower()]
                    detail = "\n".join(err_lines[-6:] if err_lines else log_tail[-8:])
                    hint = (
                        "Atualize o yt-dlp e tente de novo:\n"
                        "  python -m pip install -U yt-dlp\n\n"
                        "TikTok: use o link completo do vídeo (não só o perfil).\n"
                        "Vídeos privados / região bloqueada podem falhar."
                    )
                    self.failed.emit(
                        f"yt-dlp terminou com erro (código {rc}).\n\n"
                        f"{detail}\n\n{hint}"
                    )
                    return
            candidates = []
            # 1) caminho explícito do yt-dlp (--print after_move:filepath)
            for line in reversed(log_tail):
                t = (line or "").strip().strip('"').strip("'")
                if not t or t.startswith("["):
                    continue
                try:
                    pp = Path(t)
                    if pp.is_file() and pp.stat().st_size > 1024:
                        candidates.append(pp)
                        break
                except Exception:
                    continue
            # 2) arquivos novos na pasta
            if not candidates:
                after = list(Path(self.out_dir).glob("*"))
                for p in after:
                    if not p.is_file():
                        continue
                    if p.suffix.lower() not in VIDEO_EXTS:
                        continue
                    rp = str(p.resolve())
                    if rp not in before and p.stat().st_size > 1024:
                        candidates.append(p)
            if not candidates:
                vids = [
                    p for p in Path(self.out_dir).glob("*")
                    if p.is_file() and p.suffix.lower() in VIDEO_EXTS and p.stat().st_size > 1024
                ]
                vids.sort(key=lambda x: x.stat().st_mtime, reverse=True)
                if vids:
                    candidates = [vids[0]]
            if not candidates:
                self.failed.emit("Download terminou, mas o arquivo não foi encontrado.")
                return
            # áudio: prioriza .mp3 320k; vídeo: prioriza .mp4
            if audio_only:
                candidates.sort(
                    key=lambda p: (
                        0 if p.suffix.lower() == ".mp3" else 1,
                        -p.stat().st_mtime,
                    )
                )
            else:
                candidates.sort(
                    key=lambda p: (
                        0 if p.suffix.lower() == ".mp4" else 1,
                        -p.stat().st_mtime,
                    )
                )
            found = str(candidates[0].resolve())
            # se pediu áudio e ficou sem mp3, avisa
            if audio_only and Path(found).suffix.lower() != ".mp3":
                self.failed.emit(
                    "O arquivo baixado não é MP3.\n"
                    "Verifique se o ffmpeg está instalado e tente de novo."
                )
                return
            self._emit_detail({"phase": "concluido", "pct": 100.0, "msg": "Concluído"})
            self.finished_ok.emit(found)
        except Exception as e:
            if self._cancel:
                self.failed.emit("Download cancelado.")
            else:
                self.failed.emit(f"Erro no download:\n{e}")
        finally:
            self._proc = None


class ConvertWorker(QThread):
    """Converte arquivo local de vídeo/áudio para MP3 CBR 320 kbps (ffmpeg + libmp3lame)."""
    progress = Signal(str, float)
    progress_detail = Signal(dict)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, src_path: str, out_dir: str, parent=None):
        super().__init__(parent)
        self.src_path = str(src_path or "")
        self.out_dir = str(out_dir or "")
        self._cancel = False
        self._proc = None

    def cancel(self):
        self._cancel = True
        kill_process(self._proc, timeout=3.0)

    def run(self):
        src = Path(self.src_path)
        if not src.is_file():
            self.failed.emit("Arquivo de origem não encontrado.")
            return
        if src.suffix.lower() not in CONVERT_EXTS:
            self.failed.emit(
                f"Extensão não suportada: {src.suffix}\n"
                "Use vídeo ou áudio comum (MP4, MKV, WAV, M4A, FLAC…)."
            )
            return
        ff = find_ffmpeg_cmd()
        if not ff:
            self.failed.emit(
                "ffmpeg não encontrado.\n\n"
                "Nas versões Windows/Mac ele já vem embutido; rodando pelo "
                "código, instale com:\n  python -m pip install imageio-ffmpeg"
            )
            return
        out_dir = Path(self.out_dir)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            self.failed.emit(f"Não foi possível criar a pasta de destino:\n{e}")
            return
        # nome de saída: mesmo stem + .mp3 (evita sobrescrever a origem se já for mp3)
        base = src.stem
        dest = out_dir / f"{base}.mp3"
        if dest.resolve() == src.resolve() or dest.exists():
            n = 1
            while True:
                cand = out_dir / f"{base}_{n}.mp3"
                if not cand.exists():
                    dest = cand
                    break
                n += 1
                if n > 999:
                    self.failed.emit("Não foi possível gerar nome de arquivo de saída.")
                    return
        cmd = [
            ff,
            "-y",
            "-hide_banner",
            "-nostats",
            "-progress", "pipe:1",
            "-i", str(src),
            "-vn",
            "-codec:a", "libmp3lame",
            "-b:a", "320k",
            "-ar", "44100",
            "-ac", "2",
            str(dest),
        ]
        # duração prévia para % real (ffprobe; sem ele, indeterminado honesto)
        dur_ms = media_duration_ms(str(src)) or 0
        self.progress_detail.emit({"phase": "convertendo", "pct": None,
                                   "msg": f"Convertendo → {dest.name}"})
        self.progress.emit(f"Convertendo → {dest.name}", 0.0)
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                creationflags=win_flags(),
            )
            dur_re = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
            block = {}
            for line in iter_proc_lines(self._proc):
                if self._cancel:
                    kill_process(self._proc, timeout=2.0)
                    self.failed.emit("Conversão cancelada.")
                    return
                if not dur_ms:
                    m = dur_re.search(line)
                    if m:
                        dur_ms = int((int(m.group(1)) * 3600 + int(m.group(2)) * 60
                                      + float(m.group(3))) * 1000)
                        continue
                if "=" not in line:
                    continue
                key, _, val = line.partition("=")
                block[key.strip()] = val.strip()
                if key.strip() != "progress":
                    continue
                # fim de um bloco -progress: out_time_us, total_size, speed
                out_us = _num(block.get("out_time_us")) or _num(block.get("out_time_ms"))
                size = _num(block.get("total_size"))
                spd = block.get("speed", "").rstrip("x")
                speed_x = _num(spd)
                pct = None
                eta = None
                if out_us is not None and dur_ms > 0:
                    pos_ms = out_us / 1000.0
                    pct = max(0.0, min(99.0, pos_ms * 100.0 / dur_ms))
                    if speed_x:
                        eta = max(0.0, (dur_ms - pos_ms) / 1000.0 / speed_x)
                self.progress_detail.emit({
                    "phase": "convertendo", "pct": pct, "downloaded": size,
                    "total": None, "speed": None, "eta": eta,
                    "msg": f"Convertendo → {dest.name}",
                })
                if pct is not None:
                    self.progress.emit(f"Convertendo… {pct:.0f}%", pct)
                block = {}
            rc = self._proc.wait()
            if self._cancel:
                self.failed.emit("Conversão cancelada.")
                return
            if rc != 0 or not dest.is_file() or dest.stat().st_size < 512:
                self.failed.emit(
                    f"ffmpeg falhou (código {rc}).\n"
                    "Verifique se o arquivo de origem é válido."
                )
                return
            self.progress_detail.emit({"phase": "concluido", "pct": 100.0,
                                       "msg": "Conversão concluída"})
            self.progress.emit("Conversão concluída", 100.0)
            self.finished_ok.emit(str(dest.resolve()))
        except Exception as e:
            if self._cancel:
                self.failed.emit("Conversão cancelada.")
            else:
                self.failed.emit(f"Erro na conversão:\n{e}")
        finally:
            self._proc = None



# ===================== Drag & Drop (lista → Winamp) =====================


class FileDragList(QListWidget):
    """Lista de arquivos baixados — arrasta o caminho (UserRole) para o Winamp."""

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item:
            return
        path = item.data(Qt.UserRole)
        if not path or not Path(str(path)).is_file():
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        mime.setText(str(path))
        drag = QDrag(self)
        drag.setMimeData(mime)
        try:
            ic = item.icon()
            if not ic.isNull():
                drag.setPixmap(ic.pixmap(48, 32))
        except Exception:
            pass
        drag.exec(Qt.CopyAction)


class Mp3DropList(QListWidget):
    """Playlist Winamp — aceita drop de vídeo/áudio para converter → MP3 320k."""
    pathDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        md = event.mimeData()
        if md and (md.hasUrls() or md.hasText()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        md = event.mimeData()
        if md and (md.hasUrls() or md.hasText()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        md = event.mimeData()
        paths = []
        if md.hasUrls():
            for u in md.urls():
                try:
                    f = u.toLocalFile()
                except Exception:
                    f = ""
                if f:
                    paths.append(f)
        if not paths and md.hasText():
            t = (md.text() or "").strip().strip('"')
            if t and Path(t).is_file():
                paths.append(t)
        seen = set()
        for p in paths:
            key = str(Path(p).resolve()) if Path(p).exists() else p
            if key in seen:
                continue
            seen.add(key)
            self.pathDropped.emit(p)
        event.acceptProposedAction()


# ===================== PVW Player (MPV preferencial) =====================


class FileVuProbe:
    """Envelope RMS real da mídia (pré-calculado) — mesma estratégia do A Media Presenter.

    Ao carregar o vídeo, monta RMS por fatia de 50ms (ffmpeg).
    No timer do VU só faz lookup por time_pos.
    """

    HOP = 0.05  # 50ms

    def __init__(self):
        self._cache = {}       # path -> list[float] 0..1
        self._building = set()
        self._level = 0.0
        self._ok_ffmpeg = False
        self._ffmpeg = None
        self._ffmpeg = find_ffmpeg_cmd()
        self._ok_ffmpeg = bool(self._ffmpeg)
        LOG.debug(f"[VU file] ffmpeg={'OK' if self._ok_ffmpeg else 'no'}")

    def request_build(self, path):
        """Agenda construção do envelope em thread (idempotente)."""
        if not path:
            return
        path = str(path)
        if not path or path in self._cache or path in self._building:
            return
        if not self._ok_ffmpeg:
            return
        self._building.add(path)
        import threading

        def _run():
            try:
                try:
                    import sys as _sys
                    if _sys.platform == "win32":
                        import ctypes
                        ctypes.windll.kernel32.SetThreadPriority(
                            ctypes.windll.kernel32.GetCurrentThread(), -1
                        )
                    else:
                        import os as _os
                        _os.nice(5)
                except Exception:
                    pass
                self._build(path)
            except Exception as e:
                LOG.debug("[VU file] thread:", e)
                self._building.discard(path)

        threading.Thread(target=_run, daemon=True).start()

    def _build(self, path):
        try:
            env = self._build_ffmpeg(path) if self._ok_ffmpeg else None
            if env is not None and len(env) > 0:
                self._cache[path] = env
                LOG.debug(f"[VU file] envelope OK ({len(env)} slices)")
            else:
                partial = self._cache.get(path)
                if partial:
                    LOG.debug(f"[VU file] envelope parcial ({len(partial)} slices)")
                else:
                    LOG.debug(f"[VU file] envelope FALHOU {path}")
        except Exception as e:
            LOG.debug(f"[VU file] build erro: {e}")
        finally:
            self._building.discard(path)

    def _build_ffmpeg(self, path):
        """PCM f32le mono 8kHz → RMS a cada HOP (igual Presenter)."""
        import subprocess, struct, math, sys
        if not self._ffmpeg:
            return None
        cmd = [
            self._ffmpeg, "-v", "error", "-nostdin",
            "-i", path,
            "-vn", "-sn", "-dn",
            "-ac", "1", "-ar", "8000", "-f", "f32le",
            "pipe:1",
        ]
        popen_kwargs = dict(
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            bufsize=256 * 1024,
        )
        if sys.platform == "win32":
            cf = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            popen_kwargs["creationflags"] = cf
            try:
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = 0
                popen_kwargs["startupinfo"] = si
            except Exception:
                pass
        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)
        except Exception as e:
            LOG.debug("[VU file] ffmpeg popen:", e)
            return None
        hop_samples = max(1, int(8000 * self.HOP))
        chunk_bytes = hop_samples * 4
        env = []
        buf = b""
        last_publish = 0
        try:
            while True:
                data = proc.stdout.read(65536)
                if not data:
                    break
                buf += data
                while len(buf) >= chunk_bytes:
                    piece = buf[:chunk_bytes]
                    buf = buf[chunk_bytes:]
                    n = hop_samples
                    s = 0.0
                    for i in range(n):
                        v = struct.unpack_from("<f", piece, i * 4)[0]
                        s += v * v
                    rms = math.sqrt(s / n) if n else 0.0
                    level = max(0.0, min(1.0, (rms * 3.2) ** 0.55))
                    env.append(level)
                if len(env) - last_publish >= 10:
                    self._cache[path] = list(env)
                    last_publish = len(env)
            try:
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        except Exception as e:
            LOG.debug("[VU file] ffmpeg read:", e)
            try:
                proc.kill()
            except Exception:
                pass
            if env:
                self._cache[path] = list(env)
                return env
            return None
        if env:
            self._cache[path] = list(env)
        return env if env else None

    def level_at(self, path, time_sec):
        if not path:
            return None
        path = str(path)
        env = self._cache.get(path)
        if env is None:
            self.request_build(path)
            return None
        try:
            t = max(0.0, float(time_sec or 0.0))
        except Exception:
            t = 0.0
        idx = int(t / self.HOP)
        if idx < 0:
            idx = 0
        if idx >= len(env):
            idx = len(env) - 1
        if idx < 0:
            return 0.0
        target = float(env[idx])
        if target > self._level:
            self._level = self._level * 0.25 + target * 0.75
        else:
            self._level = self._level * 0.70 + target * 0.30
        return float(self._level)

    def close(self):
        self._cache.clear()
        self._building.clear()


class RealAudioVu:
    """Loopback do sistema — mesma estratégia do RealtimeVuEngine do Presenter.

    1) Windows: WASAPI loopback na saída
    2) Stereo Mix / monitor
    3) (sem mic forçado — evita VU falso)
    """

    def __init__(self):
        self._level_val = 0.0
        self._ok = False
        self._mode = "off"
        self._stream = None
        self._np = None
        self._sd = None
        try:
            import sounddevice as sd
            import numpy as np
            self._sd = sd
            self._np = np
            self._start()
        except Exception as e:
            LOG.debug("[VU] sounddevice indisponível:", e)

    def _callback(self, indata, frames, time_info, status):
        try:
            np = self._np
            mono = indata
            if getattr(mono, "ndim", 1) > 1:
                mono = mono.mean(axis=1)
            rms = float((mono ** 2).mean() ** 0.5)
            peak = float(abs(mono).max()) if getattr(mono, "size", 0) else 0.0
            target = max(rms * 3.0, peak * 1.1)
            target = max(0.0, min(1.0, target ** 0.5))
            if target > self.level:
                self._level_val = self._level_val * 0.25 + target * 0.75
            else:
                self._level_val = self._level_val * 0.72 + target * 0.28
        except Exception:
            pass

    def _find_monitor(self, sd):
        try:
            devices = sd.query_devices()
        except Exception:
            return None
        keywords = (
            "monitor", ".monitor", "loopback", "stereo mix",
            "what u hear", "mistura", "wave out", "cable output",
        )
        candidates = []
        for i, d in enumerate(devices):
            try:
                if int(d.get("max_input_channels") or 0) < 1:
                    continue
                name = str(d.get("name") or "").lower()
                if any(k in name for k in keywords):
                    candidates.append((0 if "monitor" in name or "loopback" in name else 1, i, d))
            except Exception:
                continue
        if not candidates:
            return None
        candidates.sort(key=lambda t: t[0])
        return candidates[0][1]

    def _start(self):
        sd = self._sd
        devices = []
        try:
            devices = sd.query_devices()
        except Exception:
            pass
        hostapis = []
        try:
            hostapis = sd.query_hostapis()
        except Exception:
            pass
        wasapi_idx = None
        for i, h in enumerate(hostapis):
            if "wasapi" in str(h.get("name", "")).lower():
                wasapi_idx = i
                break

        # 1) WASAPI loopback (Windows)
        candidates = []
        try:
            default_out = sd.default.device[1] if isinstance(sd.default.device, (list, tuple)) else sd.default.device
            if default_out is not None:
                candidates.append(int(default_out))
        except Exception:
            pass
        for i, d in enumerate(devices):
            try:
                if int(d.get("max_output_channels") or 0) <= 0:
                    continue
                if wasapi_idx is not None and d.get("hostapi") != wasapi_idx:
                    continue
                if i not in candidates:
                    candidates.append(i)
            except Exception:
                pass

        for out_dev in candidates:
            try:
                info = sd.query_devices(out_dev)
                sr = int(info.get("default_samplerate") or 48000)
                ch_out = max(1, min(2, int(info.get("max_output_channels") or 2)))
                extra = None
                try:
                    extra = sd.WasapiSettings(loopback=True)
                except Exception:
                    try:
                        extra = sd.WasapiSettings(loopback=True, exclusive=False)
                    except Exception:
                        extra = None
                if extra is None:
                    continue
                kwargs = dict(
                    samplerate=sr,
                    channels=ch_out,
                    dtype="float32",
                    blocksize=512,
                    callback=self._callback,
                    device=out_dev,
                    extra_settings=extra,
                )
                self._stream = sd.InputStream(**kwargs)
                self._stream.start()
                self._ok = True
                self._mode = f"wasapi-loopback#{out_dev}"
                LOG.debug(f"[VU] ON ({self._mode})")
                return
            except Exception as e:
                LOG.debug(f"[VU] loopback #{out_dev}:", e)
                try:
                    if self._stream is not None:
                        self._stream.close()
                except Exception:
                    pass
                self._stream = None

        # 2) monitor / stereo mix
        try:
            mon = self._find_monitor(sd)
            if mon is not None:
                info = sd.query_devices(mon)
                ch = max(1, min(2, int(info.get("max_input_channels") or 1)))
                rate = int(info.get("default_samplerate") or 48000)
                self._stream = sd.InputStream(
                    device=mon,
                    channels=ch,
                    dtype="float32",
                    blocksize=512,
                    samplerate=rate,
                    callback=self._callback,
                )
                self._stream.start()
                self._ok = True
                self._mode = f"monitor:{mon}"
                LOG.debug(f"[VU] ON ({self._mode})")
                return
        except Exception as e:
            LOG.debug("[VU] monitor:", e)

        self._ok = False
        self._mode = "off"
        LOG.debug("[VU] loopback indisponível")

    def read(self) -> float:
        if not self._ok:
            return 0.0
        return max(0.0, min(1.0, float(self._level_val)))

    def level(self):
        """API compatível com RealtimeVuEngine do Presenter (None se off)."""
        if not self._ok:
            return None
        return max(0.0, min(1.0, float(self._level_val)))

    def close(self):
        try:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
        except Exception:
            pass
        self._stream = None
        self._ok = False



# ===================== Preview Mac/Windows (proxy + frames) =============
# Nas builds nao ha libmpv: o PVW usa Qt Multimedia. No macOS o backend
# e o AVFoundation e no Windows e o Media Foundation; nenhum dos dois
# garante VP9/AV1/HEVC/WebM/MKV/AVI (depende de extensoes/codecs da
# maquina — relato 2026-12-26: YouTube nao aparecia num notebook
# Windows, Instagram/TikTok H.264 apareciam). Como o
# download pode gerar MP4 com VP9/AV1 (YouTube) ou o usuario pode abrir
# qualquer arquivo local, nesses casos o preview ficava preto, sem erro
# nenhum na tela. Solucao em camadas:
#   1. proxy MP4 H.264/AAC com o ffmpeg embutido (cacheado) para tudo
#      que nao seja H.264 8-bit comprovado pelo probe;
#   2. apresentacao por frames proprios (QVideoSink -> widget nosso que
#      desenha o QImage), sem depender do QVideoWidget nativo
#      (AVPlayerLayer/Media Foundation) — relato da v1.1.2: som tocava, imagem nao aparecia e
#      nenhum erro era emitido;
#   3. watchdog: tocando sem nenhum frame apresentado -> gera o proxy
#      automaticamente (ou erro nomeado, se ja era proxy).

_AVF_AUDIO_OK = {"aac", "mp3", "alac", "pcm_s16le", "pcm_s24le"}
_AVF_EXT_OK = {".mp4", ".mov", ".m4v"}
_AUDIO_EXT_OK = {".mp3", ".m4a", ".aac", ".wav", ".aif", ".aiff"}
# pixel formats 8-bit 4:2:0 que o AVFoundation/Media Foundation decodificam com certeza
_AVF_PIX_OK = {"yuv420p", "yuvj420p", "nv12"}


def parse_ffmpeg_probe(text: str) -> dict:
    """Extrai codecs/perfil/pix_fmt/tamanho/duracao de `ffmpeg -i` (stderr)."""
    info = {"video": None, "audio": None, "duration": 0.0,
            "profile": None, "pix_fmt": None, "tag": None,
            "width": 0, "height": 0}
    for line in (text or "").splitlines():
        m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", line)
        if m:
            info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        m = re.search(r"Stream #\d+:\d+.*?: Video: ([a-zA-Z0-9_]+)"
                      r"((?: \([^)]*\))*), ([a-zA-Z0-9_]+)", line)
        if m and info["video"] is None:
            info["video"] = m.group(1).lower()
            grupos = re.findall(r"\(([^)]*)\)", m.group(2) or "")
            for g in grupos:
                tag = re.match(r"([a-zA-Z0-9]{4}) / ", g)
                if tag:
                    info["tag"] = tag.group(1).lower()
                elif info["profile"] is None and not g.startswith("lib"):
                    info["profile"] = g.strip() or None
            info["pix_fmt"] = m.group(3).lower()
            sz = re.search(r", (\d{2,5})x(\d{2,5})[\s,\[]", line)
            if sz:
                info["width"], info["height"] = int(sz.group(1)), int(sz.group(2))
        m = re.search(r"Stream #\d+:\d+.*?: Audio: ([a-zA-Z0-9_]+)", line)
        if m and info["audio"] is None:
            info["audio"] = m.group(1).lower()
    return info


def probe_media(path: str) -> dict:
    ff = find_ffmpeg_cmd()
    if not ff:
        return parse_ffmpeg_probe("")
    try:
        r = subprocess.run([ff, "-hide_banner", "-nostdin", "-i", str(path)],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=20,
                           creationflags=win_flags())
        return parse_ffmpeg_probe((r.stderr or "") + (r.stdout or ""))
    except Exception:
        return parse_ffmpeg_probe("")


def preview_frames_platform(platform: str | None = None) -> bool:
    """Plataformas das builds (sem libmpv) onde o PVW usa frames
    proprios + proxy: macOS (AVFoundation) e Windows (Media
    Foundation, cujos codecs VP9/AV1/HEVC dependem de extensoes)."""
    return (platform or sys.platform) in ("darwin", "win32")


def preview_needs_proxy(path: str, probe: dict, platform: str | None = None) -> bool:
    """True se o Qt Multimedia nao toca este arquivo direto com certeza.

    Vale para macOS e Windows (v1.2.1). Audio puro compativel nao
    precisa de proxy.

    Regra estrita (v1.2.0, apos "som toca, imagem nao, sem erro" na
    v1.1.2): direto so com H.264 8-bit 4:2:0 COMPROVADO pelo probe.
    HEVC vai para proxy (MP4 com tag hev1, comum em merge do yt-dlp, o
    AVFoundation recusa em silencio: audio toca, video preto), H.264
    10-bit idem, e probe que falhou nao e prova de nada — arquivo de
    video sem codec confirmado tambem vai para proxy.
    """
    if not preview_frames_platform(platform):
        return False
    ext = Path(path).suffix.lower()
    video, audio = probe.get("video"), probe.get("audio")
    if video is None:
        # audio puro conhecido toca direto; resto e incerteza -> proxy
        if ext in _AUDIO_EXT_OK:
            return False
        return True
    if ext not in _AVF_EXT_OK:
        return True
    if video != "h264":
        return True
    pix = probe.get("pix_fmt")
    if pix not in _AVF_PIX_OK:  # sem pix_fmt confirmado 8-bit -> proxy
        return True
    profile = (probe.get("profile") or "").lower()
    if "10" in profile:  # High 10 / 10-bit: AVFoundation nao decodifica
        return True
    if audio is not None and audio not in _AVF_AUDIO_OK:
        return True
    return False


def preview_proxy_path(path: str) -> Path:
    """Caminho do proxy em cache, chaveado por arquivo+mtime+tamanho."""
    try:
        st = Path(path).stat()
        key = f"{Path(path).resolve()}|{int(st.st_mtime)}|{st.st_size}"
    except Exception:
        key = str(path)
    digest = hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:16]
    try:
        from PySide6.QtCore import QStandardPaths
        base = QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
    except Exception:
        base = ""
    root = Path(base) if base else Path.home() / ".cache" / "A_Media_Download"
    return root / "preview" / f"{digest}.mp4"


def proxy_ffmpeg_cmd(ff: str, src: str, dst) -> list:
    """Comando do proxy de preview: H.264 High yuv420p + AAC, moov na
    frente (faststart) e no maximo 1280px/30fps — formato que o
    AVFoundation decodifica com certeza e o sink apresenta leve."""
    return [ff, "-hide_banner", "-nostdin", "-y", "-i", str(src),
            "-vf", "scale='min(1280,iw)':-2,fps=30",
            "-c:v", "libx264", "-profile:v", "high",
            "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-tag:v", "avc1",
            "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart",
            "-progress", "pipe:1", "-nostats", str(dst)]


class PreviewProxyWorker(QThread):
    """Gera o proxy H.264/AAC do preview sem travar a UI."""
    progress = Signal(int)          # 0..100
    done = Signal(str, str)         # (original, proxy)
    failed = Signal(str, str)       # (original, erro nomeado)

    def __init__(self, src: str, dst: Path, duration: float = 0.0):
        super().__init__()
        self.src, self.dst, self.duration = src, dst, float(duration or 0)

    def run(self):
        ff = find_ffmpeg_cmd()
        if not ff:
            self.failed.emit(self.src, "ffmpeg embutido não encontrado")
            return
        try:
            self.dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.dst.with_suffix(".part.mp4")
            cmd = proxy_ffmpeg_cmd(ff, self.src, tmp)
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True,
                                    encoding="utf-8", errors="replace",
                                    creationflags=win_flags())
            last = -1
            for line in proc.stdout:
                m = re.match(r"out_time_ms=(\d+)", line.strip())
                if m and self.duration > 0:
                    pct = min(99, int(int(m.group(1)) / 1e6 / self.duration * 100))
                    if pct != last:
                        last = pct
                        self.progress.emit(pct)
            err = proc.stderr.read() if proc.stderr else ""
            proc.wait()
            if proc.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
                tail = " ".join((err or "").strip().splitlines()[-2:])
                self.failed.emit(self.src, f"ffmpeg não gerou o preview ({tail[:160]})")
                return
            tmp.replace(self.dst)
            self.progress.emit(100)
            self.done.emit(self.src, str(self.dst))
        except Exception as e:
            self.failed.emit(self.src, f"erro ao preparar o preview: {e}")


def image_mean_luminance(img) -> float:
    """Luminancia media 0..1 de um QImage (amostrada), p/ provar que o
    frame apresentado nao e preto. Retorna -1 se nao der para medir."""
    try:
        if img is None or img.isNull():
            return -1.0
        small = img.scaled(32, 18, Qt.IgnoreAspectRatio,
                           Qt.FastTransformation).convertToFormat(
                               QImage.Format_RGB32)
        total, n = 0.0, 0
        for y in range(small.height()):
            for x in range(small.width()):
                c = small.pixelColor(x, y)
                total += (0.2126 * c.red() + 0.7152 * c.green()
                          + 0.0722 * c.blue()) / 255.0
                n += 1
        return total / n if n else -1.0
    except Exception:
        return -1.0


class FrameWidget(QWidget):
    """Apresentacao do PVW controlada pelo programa (Mac/Windows): desenha o
    ultimo QImage recebido do QVideoSink, mantendo a proporcao. Nao
    depende do QVideoWidget nativo, que no Mac do Alan tocava o
    audio sem apresentar imagem e sem emitir erro (v1.1.2). Pausado, o
    ultimo frame continua na tela."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._img = None
        self.setMinimumSize(160, 90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, img):
        if img is not None and not img.isNull():
            self._img = img
            self.update()

    def clear(self):
        self._img = None
        self.update()

    def has_image(self) -> bool:
        return self._img is not None and not self._img.isNull()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(5, 8, 12))
        if self._img is not None and not self._img.isNull():
            target = self.rect()
            scaled = self._img.size()
            scaled.scale(target.size(), Qt.KeepAspectRatio)
            x = target.x() + (target.width() - scaled.width()) // 2
            y = target.y() + (target.height() - scaled.height()) // 2
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(QRect(x, y, scaled.width(), scaled.height()),
                        self._img)
        p.end()


class PvwPlayer:
    """Preview estável: MPV embutido ou Qt Multimedia.
    VU: mesma estratégia do Presenter (FileVuProbe + loopback + af-metadata).
    No Mac e no Windows (Qt Multimedia das builds), a imagem e
    apresentada por frames proprios (QVideoSink -> FrameWidget).
    """

    def __init__(self, host: QWidget):
        self.host = host
        self.backend = "none"
        self._mpv = None
        self._player = None
        self._audio = None
        self._video = None
        self._path = None
        self._duration_ms = 0
        self._vu = 0.0
        self._vu_cache = 0.0
        self._vu_obs = False
        self._vu_meter_on = False
        self._vu_af_t = 0.0
        self._file_vu = None
        self._vu_engine = None
        self._file_vu = None
        self.on_error = None      # callable(str) — erro nomeado p/ a UI
        self._want_play = False
        self._first_frame_done = False
        # apresentacao por frames: estatisticas p/ diagnostico
        self._sink = None
        self._frame_widget = None
        self.frames_received = 0
        self.frame_size = (0, 0)
        self.frame_luminance = -1.0
        self._last_paint_t = 0.0
        self._build()

    def _build(self):
        if HAS_MPV and _mpv_mod is not None:
            try:
                wid = int(self.host.winId())
                kw = dict(
                    wid=wid,
                    vo="gpu",
                    hwdec="auto-safe",
                    keep_open="yes",
                    idle="yes",
                    osc="no",
                    input_default_bindings="no",
                    input_vo_keyboard="no",
                    hr_seek="yes",
                    cache="yes",
                    demuxer_readahead_secs="2.0",
                    volume=100,
                    quiet=True,
                    audio_display="no",
                )
                # Windows: WASAPI shared para loopback ouvir o MPV (como Presenter)
                if sys.platform == "win32":
                    kw["ao"] = "wasapi"
                    kw["audio_exclusive"] = "no"
                    kw["audio_buffer"] = "0.08"
                # VU real no pipeline
                kw["af"] = "lavfi=[astats=metadata=1:reset=1:length=0.05]"
                self._mpv = _mpv_mod.MPV(**kw)
                self._ensure_astats()
                self._setup_af_observer()
                self.backend = "mpv"
                return
            except Exception as e:
                LOG.debug("[PVW] mpv:", e)
                self._mpv = None
        if HAS_QTMM:
            try:
                self._player = QMediaPlayer(self.host)
                self._audio = QAudioOutput(self.host)
                self._audio.setVolume(1.0)
                self._player.setAudioOutput(self._audio)
                if preview_frames_platform() and QVideoSink is not None:
                    # Mac/Windows: frames proprios, sem QVideoWidget nativo
                    self._frame_widget = FrameWidget(self.host)
                    self._video = self._frame_widget
                    self._sink = QVideoSink(self.host)
                    self._sink.videoFrameChanged.connect(self._on_video_frame)
                    self._player.setVideoSink(self._sink)
                else:
                    self._video = QVideoWidget(self.host)
                    self._player.setVideoOutput(self._video)
                if self.host.layout() is None:
                    from PySide6.QtWidgets import QVBoxLayout as _V
                    _l = _V(self.host)
                    _l.setContentsMargins(0, 0, 0, 0)
                    _l.addWidget(self._video)
                else:
                    self.host.layout().addWidget(self._video)
                self._player.errorOccurred.connect(self._on_qt_error)
                self._player.mediaStatusChanged.connect(self._on_qt_status)
                self.backend = "qtmm"
                return
            except Exception as e:
                LOG.debug("[PVW] qtmm:", e)
        self.backend = "none"

    def _on_video_frame(self, frame):
        try:
            if frame is None or not frame.isValid():
                return
            img = frame.toImage()
            if img is None or img.isNull():
                return
            self._present_image(img)
        except Exception as e:
            LOG.debug("[PVW frame]", e)

    def _present_image(self, img):
        """Conta o frame, mede (amostrado) e desenha no FrameWidget."""
        self.frames_received += 1
        self.frame_size = (img.width(), img.height())
        if self.frames_received == 1 or self.frames_received % 30 == 0:
            self.frame_luminance = image_mean_luminance(img)
        now = time.monotonic()
        # pinta no maximo ~30fps; o primeiro frame sempre pinta
        if self.frames_received > 1 and now - self._last_paint_t < 0.03:
            return
        self._last_paint_t = now
        if self._frame_widget is not None:
            self._frame_widget.set_image(img)

    def reset_frame_stats(self):
        self.frames_received = 0
        self.frame_size = (0, 0)
        self.frame_luminance = -1.0
        self._last_paint_t = 0.0
        if self._frame_widget is not None:
            self._frame_widget.clear()

    def _report_error(self, msg: str):
        LOG.debug("[PVW erro]", msg)
        if callable(self.on_error):
            try:
                self.on_error(msg)
            except Exception:
                pass

    def _on_qt_error(self, error, error_string=""):
        nomes = {}
        try:
            nomes = {
                QMediaPlayer.NoError: "",
                QMediaPlayer.ResourceError: "arquivo não encontrado ou inacessível",
                QMediaPlayer.FormatError: "formato/codec não suportado pelo player deste computador",
                QMediaPlayer.NetworkError: "erro de rede ao abrir o vídeo",
                QMediaPlayer.AccessDeniedError: "sem permissão para abrir o arquivo",
            }
        except Exception:
            pass
        nome = nomes.get(error, "erro no player de preview")
        if not nome:
            return
        detalhe = f" ({error_string})" if error_string else ""
        self._report_error(f"Preview: {nome}{detalhe}")

    def _on_qt_status(self, status):
        try:
            if status == QMediaPlayer.InvalidMedia:
                self._report_error(
                    "Preview: o player deste computador não conseguiu abrir este "
                    "formato/codec")
                return
            if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
                if not self._want_play and not self._first_frame_done:
                    self._first_frame_done = True
                    self._show_first_frame()
        except Exception:
            pass

    def _show_first_frame(self):
        """Pausado, o backend pode nao desenhar frame nenhum:
        toca um instante mudo e pausa, para a imagem aparecer."""
        if self.backend != "qtmm" or not self._player:
            return
        try:
            vol = self._audio.volume() if self._audio else 1.0
            if self._audio:
                self._audio.setVolume(0.0)
            self._player.play()

            def _pause():
                if not self._want_play and self._player:
                    self._player.pause()
                if self._audio:
                    self._audio.setVolume(vol)
            QTimer.singleShot(120, _pause)
        except Exception:
            pass

    def _setup_af_observer(self):
        if self._mpv is None or self._vu_obs:
            return
        import math as _math

        def _on_af_meta(_name, value):
            try:
                if not value:
                    return
                items = value.items() if isinstance(value, dict) else []
                best = None
                for k, v in items:
                    ks = str(k).lower()
                    if "rms" not in ks and "peak" not in ks and "r128" not in ks:
                        continue
                    try:
                        s = str(v).strip().lower()
                        if s in ("-inf", ""):
                            continue
                        db = float(v)
                        if db != db or db <= -70:
                            continue
                        lin = _math.pow(10.0, db / 20.0)
                        vu = _math.sqrt(max(0.0, min(1.0, lin * 2.8)))
                        if best is None or vu > best:
                            best = vu
                    except Exception:
                        pass
                if best is not None:
                    self._vu_cache = float(best)
            except Exception:
                pass

        try:
            self._mpv.observe_property("af-metadata", _on_af_meta)
            self._vu_obs = True
        except Exception:
            try:
                self._mpv.observe_property("af-metadata", lambda n, v: _on_af_meta(n, v))
                self._vu_obs = True
            except Exception:
                pass

    def _ensure_astats(self):
        """Garante filtro lavfi/astats (igual enable_vu_meter do Presenter)."""
        if self._mpv is None:
            return False
        filters = (
            "lavfi=[astats=metadata=1:reset=1:length=0.05]",
            "lavfi=[astats=metadata=1:reset=1]",
            "lavfi=[ebur128=metadata=1]",
        )
        ok = False
        for filt in filters:
            try:
                try:
                    self._mpv.command("af", "set", filt)
                except Exception:
                    try:
                        self._mpv.command("af", "add", filt)
                    except Exception:
                        self._mpv.af = filt
                ok = True
                break
            except Exception:
                continue
        self._vu_meter_on = bool(ok)
        return ok

    def load(self, path: str) -> bool:
        if not path:
            return False
        self._path = path
        self._duration_ms = 0
        self._vu = 0.0
        self._vu_cache = 0.0
        if self.backend == "mpv" and self._mpv is not None:
            try:
                self._ensure_astats()
                self._mpv.play(path)
                self._mpv.pause = True
                try:
                    self._ensure_astats()
                except Exception:
                    pass
                # pré-calcula envelope RMS do arquivo (como Presenter)
                try:
                    fv = getattr(self, "_file_vu", None)
                    if fv is not None:
                        fv.request_build(path)
                except Exception:
                    pass
                return True
            except Exception as e:
                LOG.debug("[PVW load mpv]", e)
                return False
        if self.backend == "qtmm" and self._player is not None:
            try:
                self._first_frame_done = False
                self.reset_frame_stats()
                self._player.setSource(QUrl.fromLocalFile(path) if Path(path).is_file() else QUrl(path))
                try:
                    fv = getattr(self, "_file_vu", None)
                    if fv is not None:
                        fv.request_build(path)
                except Exception:
                    pass
                return True
            except Exception as e:
                LOG.debug("[PVW load qt]", e)
                return False
        return False

    def play(self):
        try:
            if self.backend == "mpv" and self._mpv:
                try:
                    self._ensure_astats()
                except Exception:
                    pass
                self._mpv.pause = False
            elif self.backend == "qtmm" and self._player:
                self._want_play = True
                self._player.play()
        except Exception:
            pass

    def pause(self):
        try:
            if self.backend == "mpv" and self._mpv:
                self._mpv.pause = True
            elif self.backend == "qtmm" and self._player:
                self._want_play = False
                self._player.pause()
        except Exception:
            pass

    def stop(self):
        try:
            if self.backend == "mpv" and self._mpv:
                try:
                    self._mpv.command("stop")
                except Exception:
                    self._mpv.pause = True
                    try:
                        self._mpv.time_pos = 0
                    except Exception:
                        pass
            elif self.backend == "qtmm" and self._player:
                self._want_play = False
                self._player.stop()
                self.reset_frame_stats()
        except Exception:
            pass
        self._vu = 0.0

    def is_playing(self) -> bool:
        try:
            if self.backend == "mpv" and self._mpv:
                return (not bool(self._mpv.pause)) and bool(getattr(self._mpv, "path", None) or self._path)
            if self.backend == "qtmm" and self._player:
                return self._player.playbackState() == QMediaPlayer.PlayingState
        except Exception:
            pass
        return False

    def position_ms(self) -> int:
        try:
            if self.backend == "mpv" and self._mpv:
                t = self._mpv.time_pos
                return int(float(t or 0) * 1000)
            if self.backend == "qtmm" and self._player:
                return int(self._player.position())
        except Exception:
            pass
        return 0

    def duration_ms(self) -> int:
        try:
            if self.backend == "mpv" and self._mpv:
                d = self._mpv.duration
                if d:
                    self._duration_ms = int(float(d) * 1000)
            if self.backend == "qtmm" and self._player:
                d = int(self._player.duration())
                if d > 0:
                    self._duration_ms = d
        except Exception:
            pass
        return int(self._duration_ms or 0)

    def seek_ms(self, ms: int):
        try:
            ms = max(0, int(ms))
            if self.backend == "mpv" and self._mpv:
                self._mpv.time_pos = ms / 1000.0
            elif self.backend == "qtmm" and self._player:
                self._player.setPosition(ms)
        except Exception:
            pass

    def set_volume(self, v_0_100: int):
        try:
            v = max(0, min(100, int(v_0_100)))
            if self.backend == "mpv" and self._mpv:
                self._mpv.volume = v
            elif self.backend == "qtmm" and self._audio:
                self._audio.setVolume(v / 100.0)
        except Exception:
            pass

    def _db_to_vu(self, db) -> float | None:
        """Conversão dB → VU idêntica ao Presenter."""
        import math
        try:
            if db is None:
                return None
            s = str(db).strip().lower()
            if s in ("-inf", "inf", "nan", ""):
                return 0.0 if s == "-inf" else None
            db = float(db)
        except Exception:
            return None
        if db != db:  # NaN
            return None
        if db <= -70.0:
            return 0.0
        lin = math.pow(10.0, db / 20.0)
        vu = math.sqrt(max(0.0, min(1.0, lin * 2.8)))
        return max(0.0, min(1.0, vu))

    def _mpv_rms(self) -> float | None:
        """Lê RMS do af-metadata (mesma lógica do read_vu_level do Presenter)."""
        if self.backend != "mpv" or self._mpv is None:
            return None
        # cache do observe_property
        if self._vu_cache > 0.0005:
            return float(self._vu_cache)

        pl = self._mpv
        meta = None
        for getter in (
            lambda: pl.command("get_property", "af-metadata"),
            lambda: pl["af-metadata"],
            lambda: getattr(pl, "af_metadata", None),
        ):
            try:
                meta = getter()
                if isinstance(meta, dict) and meta:
                    break
            except Exception:
                meta = None

        if not meta:
            for dk in (
                "af-metadata/lavfi.astats.Overall.RMS_level",
                "af-metadata/lavfi.astats.1.RMS_level",
                "af-metadata/lavfi.astats.Overall.Peak_level",
                "af-metadata/lavfi.astats.1.Peak_level",
            ):
                try:
                    v = pl[dk]
                    if v is not None:
                        meta = {dk: v}
                        break
                except Exception:
                    pass

        if not isinstance(meta, dict) or not meta:
            return None

        best = None
        for k, v in meta.items():
            if v is None:
                continue
            ks = str(k).lower()
            if not any(x in ks for x in ("rms", "peak", "r128", "loudness")):
                continue
            if any(x in ks for x in ("count", "number", "time", "duration", "bit")):
                continue
            vu = self._db_to_vu(v)
            if vu is None:
                continue
            weight = 1.0 if "rms" in ks else 0.85
            score = vu * weight
            if best is None or score > best:
                best = score
        if best is not None:
            self._vu_cache = float(best)
        return best

    def vu_level(self) -> float:
        """Nível real — mesma prioridade do Presenter:
        1) FileVuProbe (RMS do arquivo na posição)
        2) Loopback do sistema
        3) MPV af-metadata
        """
        playing = False
        try:
            playing = bool(self.is_playing())
        except Exception:
            playing = False
        if not playing:
            self._vu *= 0.40
            return max(0.0, self._vu)

        # volume
        vol = 1.0
        try:
            if self.backend == "mpv" and self._mpv is not None:
                vol = max(0.0, min(1.0, float(getattr(self._mpv, "volume", 100) or 0) / 100.0))
            elif self.backend == "qtmm" and self._audio is not None:
                vol = max(0.0, min(1.0, float(self._audio.volume())))
        except Exception:
            vol = 1.0
        if vol <= 0.001:
            self._vu *= 0.35
            return max(0.0, self._vu)

        levels = []

        # 1) RMS real do arquivo na posição do playhead
        try:
            fv = getattr(self, "_file_vu", None)
            if fv is not None and self._path:
                t_sec = max(0.0, float(self.position_ms()) / 1000.0)
                file_lvl = fv.level_at(str(self._path), t_sec)
                if file_lvl is not None and float(file_lvl) > 0.0005:
                    levels.append(float(file_lvl))
        except Exception:
            pass

        # 2) Loopback
        try:
            eng = getattr(self, "_vu_engine", None)
            if eng is not None:
                eng_lvl = eng.level() if hasattr(eng, "level") else eng.read()
                if eng_lvl is not None and float(eng_lvl) > 0.0005:
                    levels.append(float(eng_lvl))
        except Exception:
            pass

        # 3) MPV metadata — reaplica filtro a cada 2s se precisar
        try:
            import time as _t
            now = _t.time()
            if (not self._vu_meter_on) or (now - float(self._vu_af_t or 0) > 2.0):
                self._ensure_astats()
                self._vu_af_t = now
            peak = self._mpv_rms()
            if peak is not None and float(peak) > 0.0005:
                levels.append(float(peak))
        except Exception:
            pass

        if not levels:
            self._vu *= 0.80
            return max(0.0, self._vu)

        base = max(levels)
        target = max(0.0, min(1.0, base * (0.30 + 0.70 * vol)))
        if target > self._vu:
            self._vu = self._vu * 0.22 + target * 0.78
        else:
            self._vu = self._vu * 0.65 + target * 0.35
        return max(0.0, min(1.0, self._vu))



# ===================== widgets visuais =====================

class CardFrame(QFrame):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -2, -2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 80))
        p.drawRoundedRect(r.adjusted(2, 3, 0, 1), 10, 10)
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0.0, QColor(30, 38, 52))
        g.setColorAt(0.5, QColor(18, 24, 34))
        g.setColorAt(1.0, QColor(12, 16, 24))
        p.setBrush(g)
        p.setPen(QPen(QColor(70, 95, 130, 160), 1.2))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(QPen(QColor(150, 180, 220, 40), 1))
        p.drawLine(r.left() + 14, r.top() + 1, r.right() - 14, r.top() + 1)
        p.end()
        super().paintEvent(event)


class VuMeter(QWidget):
    """Barra VU vertical, suave, proporcional ao PVW."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = 0.0
        self._peak = 0.0
        self._target = 0.0
        self.setMinimumWidth(28)
        self.setMaximumWidth(48)
        self.setMinimumHeight(80)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        tim = QTimer(self)
        tim.setInterval(30)
        tim.timeout.connect(self._tick)
        tim.start()
        self._timer = tim

    def set_level(self, v):
        try:
            self._target = max(0.0, min(1.0, float(v)))
        except Exception:
            self._target = 0.0

    def _tick(self):
        if self._target > self._level:
            self._level = self._level * 0.25 + self._target * 0.75
        else:
            self._level = self._level * 0.78 + self._target * 0.22
        if self._level > self._peak:
            self._peak = self._level
        else:
            self._peak = max(self._level, self._peak * 0.96)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(3, 4, -3, -4)
        # fundo
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 18, 26))
        p.drawRoundedRect(r, 4, 4)
        h = r.height()
        w = r.width()
        lvl = max(0.0, min(1.0, self._level))
        fill_h = int(h * lvl)
        if fill_h > 1:
            # gradiente verde → amarelo → vermelho
            from PySide6.QtGui import QLinearGradient
            g = QLinearGradient(0, r.bottom(), 0, r.top())
            g.setColorAt(0.0, QColor(30, 200, 90))
            g.setColorAt(0.55, QColor(220, 200, 40))
            g.setColorAt(0.85, QColor(255, 140, 40))
            g.setColorAt(1.0, QColor(240, 50, 50))
            p.setBrush(g)
            p.drawRoundedRect(
                r.left(), r.bottom() - fill_h, w, fill_h, 3, 3
            )
        # peak hold
        peak_h = int(h * max(0.0, min(1.0, self._peak)))
        if peak_h > 2:
            y = r.bottom() - peak_h
            p.setPen(QPen(QColor(255, 255, 255, 180), 2))
            p.drawLine(r.left() + 1, y, r.right() - 1, y)
        # borda
        p.setPen(QPen(QColor(40, 60, 80), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 4, 4)
        p.end()



class TimelineSlider(QSlider):
    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.setRange(0, 1000)
        self.setTracking(True)
        self.setFixedHeight(24)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(6, 9, -6, -9)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(8, 12, 18))
        p.drawRoundedRect(r, 5, 5)
        ratio = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        fw = int(r.width() * ratio)
        if fw > 0:
            g = QLinearGradient(r.left(), 0, r.left() + fw, 0)
            g.setColorAt(0, QColor(35, 110, 190))
            g.setColorAt(1, QColor(80, 180, 255))
            p.setBrush(g)
            p.drawRoundedRect(r.left(), r.top(), fw, r.height(), 5, 5)
        hx = r.left() + fw
        p.setBrush(QColor(230, 240, 255))
        p.setPen(QPen(QColor(30, 50, 80), 1))
        p.drawEllipse(hx - 7, r.center().y() - 7, 14, 14)
        p.end()


# ===================== UI principal =====================

STYLE = """
QMainWindow { background: #080C12; }
QWidget { color: #E8EEF6; font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 13px; }
QLabel#title { font-size: 20px; font-weight: 800; color: #F2F7FF; }
QLabel#sub { color: #7A8A9A; font-size: 11px; }
QLineEdit, QComboBox {
    background: #121820; border: 1px solid #2E3C50; border-radius: 8px;
    padding: 9px 12px; color: #E8EEF6; selection-background-color: #2A6BB0;
}
QLineEdit:focus { border-color: #4A9BE0; }
QPushButton {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #2A3548, stop:1 #1A2433);
    border: 1px solid #3A4E66; border-radius: 8px; padding: 8px 10px;
    font-weight: 700; color: #E8EEF6;
}
QPushButton:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #354860, stop:1 #243448);
    border-color: #5A9BE0;
}
QPushButton:disabled { color: #556070; background: #121820; border-color: #2A3544; }
QPushButton#primary {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #2A8AD0, stop:1 #1A5A98);
    border-color: #4AA0E0;
}
QPushButton#primary:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #3A9AE0, stop:1 #2A6AB0);
}
QPushButton#danger {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #A04040, stop:1 #602020);
    border-color: #C06060;
}
QPushButton#tr { min-width: 40px; min-height: 30px; font-size: 14px; padding: 4px 6px; }
QProgressBar {
    background: #0C121A; border: 1px solid #2A3544; border-radius: 6px;
    text-align: center; color: #D0E0F0; height: 16px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #1E8A50, stop:1 #3AD080);
    border-radius: 5px;
}
QListWidget {
    background: #0C121A; border: 1px solid #2A3848; border-radius: 8px; padding: 4px;
}
QListWidget::item { padding: 7px 8px; border-radius: 5px; }
QListWidget::item:selected { background: #1E3A5C; }
QListWidget::item:hover { background: #1A2838; }
QTextEdit {
    background: #0A1018; border: 1px solid #2A3544; border-radius: 8px;
    color: #8A9AAA; font-family: Consolas, Menlo, monospace; font-size: 11px;
}
QSlider::groove:horizontal { height: 0px; }
QSplitter::handle {
    background: #1A2838;
}
QSplitter::handle:horizontal {
    width: 6px;
    margin: 2px 0;
    border-radius: 3px;
}
QSplitter::handle:horizontal:hover {
    background: #3A6A9A;
}
QSplitter::handle:vertical {
    height: 6px;
    margin: 0 2px;
    border-radius: 3px;
}
QSplitter::handle:vertical:hover {
    background: #3A6A9A;
}
QScrollArea { border: none; background: transparent; }
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setStyleSheet(STYLE)
        # mínimo baixo: notebook pequeno até 4K
        self.setMinimumSize(640, 420)

        self._info_w = None
        self._dl_w = None
        self._conv_w = None
        self._player = None
        self._seeking = False
        self._current_path = None
        self._proxy_worker = None
        self._proxy_pending = None
        self._pvw_route = ""
        self._pvw_codec = ""
        self._pvw_has_video = False
        self._pvw_loaded_at = 0.0
        self._pvw_watchdog_done = True
        self._pvw_diag_t = 0.0
        self._vu_engine = None
        self._file_vu = None
        self._layout_ready = False
        self._geom_save_timer = None
        self._responsive_timer = None
        self._logo_pix_cache = None
        self._logo_applied_h = -1
        self._playlist_mode = False  # True enquanto a playlist MP3 está no comando
        self._playlist_index = -1
        self._mp3_removed_paths = set()  # removidos só da playlist (não apaga disco)
        self._vol_syncing = False  # evita loop entre sliders de volume
        self._was_playing = False
        # loop: 0=off, 1=faixa (track), 2=playlist inteira
        self._loop_mode = 0

        # idioma: portugues e o padrao nos dois sistemas (igual ao Windows).
        # Nao ha deteccao de idioma do sistema; um "es" salvo sem escolha
        # explicita (cliques acidentais no botao de idioma na v1.1.0, como
        # na foto do Mac do Alan) volta para pt uma unica vez.
        try:
            _cfg = load_config()
            _cfg_lang = str(_cfg.get("language", "pt"))
            if _cfg_lang != "pt" and not _cfg.get("language_explicit"):
                _cfg_lang = "pt"
                save_config({"language": "pt"})
            set_language(_cfg_lang)
        except Exception:
            set_language("pt")

        root = QWidget()
        self.setCentralWidget(root)
        root.setStyleSheet("background:#080C12;")
        self._root_lay = QVBoxLayout(root)
        self._root_lay.setContentsMargins(10, 8, 10, 8)
        self._root_lay.setSpacing(8)

        # ---- topo: logo + título (encolhe em telas baixas) ----
        self._top_wrap = QWidget()
        top_lay = QVBoxLayout(self._top_wrap)
        top_lay.setContentsMargins(0, 0, 0, 0)
        top_lay.setSpacing(6)

        logo_row = QHBoxLayout()
        logo_row.setContentsMargins(0, 0, 0, 0)
        self.logo_lbl = QLabel()
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        self.logo_lbl.setStyleSheet(
            "background:#05080C; border:1px solid #1A2838; border-radius:10px; padding:4px;"
        )
        self.logo_lbl.setMinimumHeight(48)
        self.logo_lbl.setMaximumHeight(120)
        self.logo_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.logo_lbl.setToolTip("A Media Download Studio")
        logo_row.addWidget(self.logo_lbl, 1)
        top_lay.addLayout(logo_row)

        head = QHBoxLayout()
        head.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.lbl_app_title = QLabel(APP_NAME)
        self.lbl_app_title.setObjectName("title")
        col.addWidget(self.lbl_app_title)
        self.lbl_app_sub = QLabel(tr("app_sub"))
        self.lbl_app_sub.setObjectName("sub")
        self.lbl_app_sub.setWordWrap(True)
        col.addWidget(self.lbl_app_sub)
        head.addLayout(col, 1)
        self.btn_about = QPushButton("ⓘ")
        self.btn_about.setFixedSize(28, 28)
        self.btn_about.setToolTip(tr("tip_about"))
        self.btn_about.setStyleSheet(
            "QPushButton {"
            "  background: transparent; border: 1px solid #2A3848;"
            "  border-radius: 14px; color: #6A7A8A; font-size: 14px;"
            "  font-weight: 700; padding: 0;"
            "}"
            "QPushButton:hover {"
            "  background: #1A2430; border-color: #FF8C00; color: #FF8C00;"
            "}"
        )
        head.addWidget(self.btn_about, 0, Qt.AlignTop)

        # idioma discreto (5 principais)
        self.btn_lang = QPushButton("🌐")
        self.btn_lang.setFixedSize(28, 28)
        self.btn_lang.setToolTip(tr("tip_lang"))
        self.btn_lang.setStyleSheet(
            "QPushButton {"
            "  background: transparent; border: 1px solid #2A3848;"
            "  border-radius: 14px; color: #6A7A8A; font-size: 13px;"
            "  font-weight: 700; padding: 0;"
            "}"
            "QPushButton:hover {"
            "  background: #1A2430; border-color: #4A9BE0; color: #8AC0F0;"
            "}"
        )
        head.addWidget(self.btn_lang, 0, Qt.AlignTop)
        top_lay.addLayout(head)

        # URL + qualidade
        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(tr("url_placeholder"))
        self.url_edit.setMinimumWidth(120)
        self.btn_info = QPushButton(tr("btn_info"))
        self.btn_dl = QPushButton(tr("btn_download"))
        self.btn_dl.setObjectName("primary")
        self.btn_cancel = QPushButton(tr("btn_cancel"))
        self.btn_cancel.setObjectName("danger")
        self.btn_cancel.setEnabled(False)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.btn_info)
        url_row.addWidget(self.btn_dl)
        url_row.addWidget(self.btn_cancel)
        top_lay.addLayout(url_row)

        qrow = QHBoxLayout()
        qrow.setSpacing(8)
        self.lbl_quality = QLabel(tr("quality"))
        qrow.addWidget(self.lbl_quality)
        self.quality = QComboBox()
        self.quality.addItem(tr("q_best"), "best")
        self.quality.addItem(tr("q_1080"), "1080")
        self.quality.addItem(tr("q_720"), "720")
        self.quality.addItem(tr("q_audio"), "audio")
        self.quality.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.quality.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.quality.setMinimumContentsLength(16)
        qrow.addWidget(self.quality, 1)
        self.lbl_plat = QLabel("")
        self.lbl_plat.setObjectName("sub")
        qrow.addWidget(self.lbl_plat)
        top_lay.addLayout(qrow)

        self._root_lay.addWidget(self._top_wrap, 0)

        # ---- área gráfica principal: splitter vertical (corpo | log) ----
        self.split_main = QSplitter(Qt.Vertical)
        self.split_main.setChildrenCollapsible(False)
        self.split_main.setHandleWidth(6)

        # corpo: splitter horizontal (PVW | lista)
        self.split_body = QSplitter(Qt.Horizontal)
        self.split_body.setChildrenCollapsible(False)
        self.split_body.setHandleWidth(6)

        # PVW
        pvw = CardFrame()
        pvw.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        pl = QVBoxLayout(pvw)
        pl.setContentsMargins(10, 10, 10, 10)
        pl.setSpacing(6)

        vid_row = QHBoxLayout()
        vid_row.setSpacing(6)
        self.video_host = QWidget()
        self.video_host.setMinimumHeight(120)
        self.video_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.video_host.setStyleSheet(
            "background:#05080C; border-radius:8px; border:1px solid #1A2838;"
        )
        vid_row.addWidget(self.video_host, 1)
        vu_col = QVBoxLayout()
        vu_col.setSpacing(2)
        vu_lbl = QLabel("VU")
        vu_lbl.setAlignment(Qt.AlignCenter)
        vu_lbl.setStyleSheet("color:#8A9AAA; font-size:10px; font-weight:800;")
        vu_col.addWidget(vu_lbl)
        self.vu = VuMeter()
        self.vu.setMinimumWidth(28)
        self.vu.setMaximumWidth(56)
        self.vu.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        vu_col.addWidget(self.vu, 1)
        vid_row.addLayout(vu_col)
        pl.addLayout(vid_row, 1)

        self.lbl_title = QLabel(tr("pvw_idle"))
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setStyleSheet("font-weight:800; font-size:13px;")
        pl.addWidget(self.lbl_title)
        self.lbl_meta = QLabel("Player: detectando…")
        self.lbl_meta.setObjectName("sub")
        self.lbl_meta.setWordWrap(True)
        pl.addWidget(self.lbl_meta)
        # diagnostico do preview (codec/rota/frames): linha pequena,
        # decisiva numa foto se a imagem nao aparecer
        self.lbl_pvw_diag = QLabel("")
        self.lbl_pvw_diag.setStyleSheet(
            "color:#7A8A9A; font-size:10px; font-weight:600;")
        self.lbl_pvw_diag.setWordWrap(True)
        pl.addWidget(self.lbl_pvw_diag)

        tr_row = QHBoxLayout()
        tr_row.setSpacing(6)
        self.btn_play = QPushButton("▶")
        self.btn_pause = QPushButton("⏸")
        self.btn_stop = QPushButton("⏹")
        for b in (self.btn_play, self.btn_pause, self.btn_stop):
            b.setObjectName("tr")
        tr_row.addWidget(self.btn_play)
        tr_row.addWidget(self.btn_pause)
        tr_row.addWidget(self.btn_stop)
        self.lbl_time = QLabel("0:00 / 0:00")
        self.lbl_time.setStyleSheet("color:#A0B0C0; font-weight:700;")
        tr_row.addWidget(self.lbl_time)
        tr_row.addStretch(1)
        self.lbl_vol = QLabel("Vol")
        tr_row.addWidget(self.lbl_vol)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setObjectName("volSlider")
        self.vol.setRange(0, 100)
        self.vol.setValue(100)
        self.vol.setMinimumWidth(60)
        self.vol.setMaximumWidth(180)
        self.vol.setFixedHeight(22)
        self.vol.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        tr_row.addWidget(self.vol, 0)
        pl.addLayout(tr_row)

        self.timeline = TimelineSlider()
        self.timeline.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        pl.addWidget(self.timeline)
        self.split_body.addWidget(pvw)

        # Lista de arquivos + Playlist MP3 (lado a lado, dentro do painel direito)
        right = CardFrame()
        right.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        right.setMinimumWidth(280)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 10, 10, 10)
        rl.setSpacing(6)

        self.split_lists = QSplitter(Qt.Horizontal)
        self.split_lists.setChildrenCollapsible(False)
        self.split_lists.setHandleWidth(5)

        # --- coluna: todos os arquivos baixados ---
        col_all = QWidget()
        lay_all = QVBoxLayout(col_all)
        lay_all.setContentsMargins(0, 0, 0, 0)
        lay_all.setSpacing(4)
        self.lbl_list_hdr = QLabel(tr("files_header"))
        self.lbl_list_hdr.setStyleSheet("font-weight:700;")
        lay_all.addWidget(self.lbl_list_hdr)
        self.list = FileDragList()
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.list.setMinimumSize(0, 48)
        self.list.setIconSize(QSize(72, 48))
        self.list.setSpacing(2)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragOnly)
        self.list.setDefaultDropAction(Qt.CopyAction)
        self.list.setToolTip(tr("list_drag_tip"))
        self.list.setStyleSheet(
            "QListWidget::item { padding: 4px 6px; min-height: 48px; }"
            "QListWidget::item:selected { background: #1E3A5C; }"
            "QListWidget::item:hover { background: #1A2838; }"
        )
        lay_all.addWidget(self.list, 1)
        rowb = QGridLayout()
        rowb.setSpacing(4)
        self.btn_open = QPushButton(tr("btn_open_ext"))
        self.btn_open.setToolTip(tr("tip_open_ext"))
        self.btn_folder = QPushButton(tr("btn_folder"))
        self.btn_refresh = QPushButton(tr("btn_clear_list"))
        self.btn_refresh.setToolTip(tr("tip_clear_list"))
        self.btn_change = QPushButton(tr("btn_dest"))
        for i, b in enumerate(
            (self.btn_open, self.btn_folder, self.btn_refresh, self.btn_change)
        ):
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            rowb.addWidget(b, i // 2, i % 2)
        rowb.setColumnStretch(0, 1)
        rowb.setColumnStretch(1, 1)
        lay_all.addLayout(rowb)
        self.split_lists.addWidget(col_all)

        # --- coluna: playlist MP3 estilo Winamp ---
        col_mp3 = QFrame()
        col_mp3.setObjectName("winampPanel")
        col_mp3.setStyleSheet(
            "QFrame#winampPanel {"
            "  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "    stop:0 #2A2A38, stop:0.45 #1A1A24, stop:1 #0E0E14);"
            "  border: 1px solid #4A4A5A; border-radius: 8px;"
            "}"
        )
        lay_mp3 = QVBoxLayout(col_mp3)
        lay_mp3.setContentsMargins(6, 6, 6, 6)
        lay_mp3.setSpacing(4)

        # título clássico
        title_row = QHBoxLayout()
        title_row.setSpacing(4)
        self.lbl_mp3_hdr = QLabel("WINAMP · MP3")
        self.lbl_mp3_hdr.setStyleSheet(
            "color:#B8C0C8; font-size:10px; font-weight:800; letter-spacing:1px;"
            "background:transparent; border:none;"
        )
        title_row.addWidget(self.lbl_mp3_hdr, 1)
        self.lbl_mp3_count = QLabel("0 tracks")
        self.lbl_mp3_count.setStyleSheet(
            "color:#6A7A88; font-size:9px; font-weight:700; background:transparent; border:none;"
        )
        title_row.addWidget(self.lbl_mp3_count, 0, Qt.AlignRight)
        lay_mp3.addLayout(title_row)

        # display LCD (estilo Winamp)
        lcd = QFrame()
        lcd.setObjectName("winampLcd")
        lcd.setStyleSheet(
            "QFrame#winampLcd {"
            "  background: #000800;"
            "  border: 2px solid #1A3A1A;"
            "  border-radius: 4px;"
            "}"
        )
        lcd_lay = QVBoxLayout(lcd)
        lcd_lay.setContentsMargins(8, 6, 8, 6)
        lcd_lay.setSpacing(2)
        self.lbl_mp3_status = QLabel("STOPPED")
        self.lbl_mp3_status.setStyleSheet(
            "color:#00E060; font-family: Consolas, Menlo, 'Courier New', monospace;"
            "font-size:10px; font-weight:800; background:transparent; border:none;"
        )
        lcd_lay.addWidget(self.lbl_mp3_status)
        self.lbl_mp3_track = QLabel("— sem faixa —")
        self.lbl_mp3_track.setWordWrap(True)
        self.lbl_mp3_track.setStyleSheet(
            "color:#40FF90; font-family: Consolas, Menlo, 'Courier New', monospace;"
            "font-size:12px; font-weight:700; background:transparent; border:none;"
        )
        self.lbl_mp3_track.setMinimumHeight(28)
        lcd_lay.addWidget(self.lbl_mp3_track)
        time_row = QHBoxLayout()
        time_row.setSpacing(6)
        self.lbl_mp3_time = QLabel("0:00")
        self.lbl_mp3_time.setStyleSheet(
            "color:#00E060; font-family: Consolas, Menlo, 'Courier New', monospace;"
            "font-size:18px; font-weight:900; background:transparent; border:none;"
        )
        time_row.addWidget(self.lbl_mp3_time)
        self.lbl_mp3_time_total = QLabel("/ 0:00")
        self.lbl_mp3_time_total.setStyleSheet(
            "color:#208040; font-family: Consolas, Menlo, 'Courier New', monospace;"
            "font-size:12px; font-weight:700; background:transparent; border:none;"
        )
        time_row.addWidget(self.lbl_mp3_time_total)
        time_row.addStretch(1)
        self.lbl_mp3_kbps = QLabel("320 kbps")
        self.lbl_mp3_kbps.setStyleSheet(
            "color:#30A050; font-family: Consolas, Menlo, 'Courier New', monospace;"
            "font-size:9px; font-weight:700; background:transparent; border:none;"
        )
        time_row.addWidget(self.lbl_mp3_kbps)
        lcd_lay.addLayout(time_row)
        # mini barra de progresso da faixa (dentro do LCD)
        self.mp3_seek = QSlider(Qt.Horizontal)
        self.mp3_seek.setObjectName("winampSeek")
        self.mp3_seek.setRange(0, 1000)
        self.mp3_seek.setValue(0)
        self.mp3_seek.setFixedHeight(12)
        self.mp3_seek.setStyleSheet(
            "QSlider#winampSeek::groove:horizontal {"
            "  height: 6px; border-radius: 3px; background: #0A180A;"
            "  border: 1px solid #1A3A1A;"
            "}"
            "QSlider#winampSeek::sub-page:horizontal {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "    stop:0 #00A040, stop:1 #40FF80); border-radius: 3px;"
            "}"
            "QSlider#winampSeek::handle:horizontal {"
            "  width: 10px; height: 10px; margin: -3px 0;"
            "  border-radius: 5px; background: #80FFB0;"
            "  border: 1px solid #00C050;"
            "}"
        )
        lcd_lay.addWidget(self.mp3_seek)
        lay_mp3.addWidget(lcd)

        # transport Winamp: prev | play | pause | stop | next
        tr_mp3 = QHBoxLayout()
        tr_mp3.setSpacing(3)
        WA_BTN = (
            "QPushButton {"
            "  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "    stop:0 #4A4A58, stop:1 #2A2A34);"
            "  border: 1px solid #6A6A78; border-radius: 4px;"
            "  color: #E8E8F0; font-weight: 800; font-size: 13px;"
            "  min-width: 20px; min-height: 28px; padding: 2px 2px;"
            "}"
            "QPushButton:hover {"
            "  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "    stop:0 #5A5A6A, stop:1 #3A3A48);"
            "  border-color: #8A8A9A;"
            "}"
            "QPushButton:pressed {"
            "  background: #1A1A24; border-color: #00C050;"
            "}"
            "QPushButton:checked {"
            "  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "    stop:0 #2A6A3A, stop:1 #1A4A28);"
            "  border-color: #40E070; color: #A0FFC0;"
            "}"
        )
        self.btn_mp3_prev = QPushButton("⏮")
        self.btn_mp3_play = QPushButton("▶")
        self.btn_mp3_pause = QPushButton("⏸")
        self.btn_mp3_stop = QPushButton("⏹")
        self.btn_mp3_next = QPushButton("⏭")
        self.btn_mp3_prev.setToolTip(tr("tip_prev"))
        self.btn_mp3_play.setToolTip(tr("tip_play"))
        self.btn_mp3_pause.setToolTip(tr("tip_pause"))
        self.btn_mp3_stop.setToolTip(tr("tip_stop"))
        self.btn_mp3_next.setToolTip(tr("tip_next"))
        for b in (
            self.btn_mp3_prev, self.btn_mp3_play, self.btn_mp3_pause,
            self.btn_mp3_stop, self.btn_mp3_next,
        ):
            b.setStyleSheet(WA_BTN)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            tr_mp3.addWidget(b, 1)
        tr_mp3.addStretch(1)
        # loop cíclico: off → faixa → playlist
        self.btn_mp3_loop = QPushButton("⟳")
        self.btn_mp3_loop.setCheckable(True)
        self.btn_mp3_loop.setToolTip(tr("tip_loop"))
        self.btn_mp3_loop.setStyleSheet(WA_BTN)
        self.btn_mp3_loop.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        tr_mp3.addWidget(self.btn_mp3_loop, 1)
        self.lbl_loop_mode = QLabel("OFF")
        self.lbl_loop_mode.setStyleSheet(
            "color:#808890; font-size:9px; font-weight:800; min-width:24px;"
            "background:transparent; border:none;"
        )
        tr_mp3.addWidget(self.lbl_loop_mode)
        lay_mp3.addLayout(tr_mp3)

        # volume individual do Winamp (sincronizado com o player)
        vol_mp3 = QHBoxLayout()
        vol_mp3.setSpacing(4)
        self.lbl_mp3_vol = QLabel("VOL")
        self.lbl_mp3_vol.setStyleSheet(
            "color:#80C090; font-size:9px; font-weight:800; min-width:24px;"
            "background:transparent; border:none;"
        )
        vol_mp3.addWidget(self.lbl_mp3_vol)
        self.mp3_vol = QSlider(Qt.Horizontal)
        self.mp3_vol.setObjectName("winampVol")
        self.mp3_vol.setRange(0, 100)
        self.mp3_vol.setValue(100)
        self.mp3_vol.setFixedHeight(16)
        self.mp3_vol.setMinimumWidth(60)
        self.mp3_vol.setToolTip("Volume da playlist Winamp")
        self.mp3_vol.setStyleSheet(
            "QSlider#winampVol::groove:horizontal {"
            "  height: 6px; border-radius: 3px; background: #0A180A;"
            "  border: 1px solid #1A3A1A;"
            "}"
            "QSlider#winampVol::sub-page:horizontal {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "    stop:0 #008030, stop:1 #40FF80); border-radius: 3px;"
            "}"
            "QSlider#winampVol::handle:horizontal {"
            "  width: 12px; height: 12px; margin: -4px 0;"
            "  border-radius: 6px; background: #80FFB0;"
            "  border: 1px solid #00C050;"
            "}"
        )
        vol_mp3.addWidget(self.mp3_vol, 1)
        self.lbl_mp3_vol_pct = QLabel("100%")
        self.lbl_mp3_vol_pct.setStyleSheet(
            "color:#60A070; font-size:9px; font-weight:700; min-width:32px;"
            "background:transparent; border:none;"
        )
        vol_mp3.addWidget(self.lbl_mp3_vol_pct)
        lay_mp3.addLayout(vol_mp3)

        # lista de faixas
        self.list_mp3 = Mp3DropList()
        self.list_mp3.setObjectName("winampList")
        self.list_mp3.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list_mp3.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.list_mp3.setMinimumSize(0, 48)
        self.list_mp3.setAcceptDrops(True)
        self.list_mp3.setDragDropMode(QAbstractItemView.DropOnly)
        self.list_mp3.setToolTip(
            "Playlist só de MP3 (baixados ou convertidos).\n"
            "Duplo clique = tocar · Delete/Backspace = remove só da lista\n"
            "(o arquivo permanece na pasta de downloads)\n\n"
            "Solte aqui um vídeo de «Arquivos baixados» para converter → MP3 320k"
        )
        self.list_mp3.setStyleSheet(
            "QListWidget#winampList {"
            "  background: #080C08;"
            "  border: 1px solid #1A2A1A;"
            "  border-radius: 4px;"
            "  color: #30D060;"
            "  font-family: Consolas, Menlo, 'Courier New', monospace;"
            "  font-size: 11px;"
            "  outline: none;"
            "  padding: 2px;"
            "}"
            "QListWidget#winampList::item {"
            "  padding: 4px 6px;"
            "  border-radius: 2px;"
            "}"
            "QListWidget#winampList::item:selected {"
            "  background: #0A3A18;"
            "  color: #80FFB0;"
            "}"
            "QListWidget#winampList::item:hover {"
            "  background: #0A2010;"
            "  color: #60F090;"
            "}"
        )
        lay_mp3.addWidget(self.list_mp3, 1)

        # rodapé: converter (destaque)
        foot = QHBoxLayout()
        foot.setSpacing(4)
        self.btn_convert = QPushButton(tr("btn_convert"))
        self.btn_convert.setToolTip(
            "Escolher vídeo ou áudio local na máquina e converter para MP3 CBR 320 kbps"
        )
        self.btn_convert.setMinimumHeight(36)
        self.btn_convert.setMinimumWidth(0)
        self.btn_convert.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.btn_convert.setStyleSheet(
            "QPushButton {"
            "  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "    stop:0 #2ECC71, stop:0.5 #1E9A4A, stop:1 #147A38);"
            "  border: 2px solid #6AFF9A; border-radius: 7px;"
            "  color: #F0FFF4; font-weight: 900; font-size: 11px;"
            "  padding: 8px 4px;"
            "}"
            "QPushButton:hover {"
            "  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "    stop:0 #4AE88A, stop:0.5 #2ECC71, stop:1 #1E9A4A);"
            "  border-color: #B0FFD0; color: #FFFFFF;"
            "}"
            "QPushButton:pressed {"
            "  background: #0E5A28; border-color: #40C070;"
            "}"
            "QPushButton:disabled {"
            "  color: #406050; background: #12181A; border-color: #2A3A30;"
            "}"
        )
        foot.addWidget(self.btn_convert, 1)
        lay_mp3.addLayout(foot)
        self.split_lists.addWidget(col_mp3)

        self.split_lists.setStretchFactor(0, 1)
        self.split_lists.setStretchFactor(1, 1)
        self.split_lists.setSizes([200, 200])
        rl.addWidget(self.split_lists, 1)
        self.split_body.addWidget(right)

        # proporção inicial ~ 65% PVW / 35% lista
        self.split_body.setStretchFactor(0, 3)
        self.split_body.setStretchFactor(1, 2)
        self.split_body.setSizes([640, 520])

        self.split_main.addWidget(self.split_body)

        # rodapé: progresso + log (também redimensionável)
        bottom = QWidget()
        bottom.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(4)
        # marcadores do download/conversão: %, tamanho, velocidade,
        # tempo decorrido e restante — atualizados a cada 0,5s (v1.1.0)
        self.lbl_prog = QLabel("")
        self.lbl_prog.setStyleSheet(
            "color:#CFE8FF; font-size:13px; font-weight:700; padding:2px 4px;"
        )
        self.lbl_prog.setWordWrap(True)
        bl.addWidget(self.lbl_prog)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("")
        self.progress.setMinimumHeight(16)
        self.progress.setMaximumHeight(24)
        bl.addWidget(self.progress)
        self._prog_state = None
        self._prog_timer = QTimer(self)
        self._prog_timer.setInterval(500)
        self._prog_timer.timeout.connect(self._prog_tick)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(40)
        self.log.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        bl.addWidget(self.log, 1)
        self.split_main.addWidget(bottom)

        self.split_main.setStretchFactor(0, 5)
        self.split_main.setStretchFactor(1, 1)
        self.split_main.setSizes([560, 120])

        self._root_lay.addWidget(self.split_main, 1)

        self._apply_logo()
        self._restore_window_geometry()
        self._layout_ready = True
        self.apply_ui_language()
        # após mostrar, reaplica proporções ao monitor atual
        QTimer.singleShot(80, self._apply_responsive_layout)
        QTimer.singleShot(350, self._apply_responsive_layout)

        # player após winId
        QTimer.singleShot(50, self._init_player)
        QTimer.singleShot(80, lambda: self._on_vol(self.vol.value()))

        # signals
        self.btn_info.clicked.connect(self.do_info)
        self.btn_dl.clicked.connect(self.do_download)
        self.btn_cancel.clicked.connect(self.do_cancel)
        self.btn_play.clicked.connect(self.on_play)
        self.btn_pause.clicked.connect(self.on_pause)
        self.btn_stop.clicked.connect(self.on_stop)
        self.timeline.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.timeline.sliderReleased.connect(self._seek_release)
        self.vol.valueChanged.connect(self._on_vol)
        self.url_edit.returnPressed.connect(self.do_info)
        self.url_edit.textChanged.connect(
            lambda t: self.lbl_plat.setText(platform_of(t) if looks_like_media_url(t) else "")
        )
        self.btn_open.clicked.connect(self.open_selected)
        self.btn_folder.clicked.connect(self.open_folder)
        self.btn_refresh.clicked.connect(self.clear_lists)
        self.btn_change.clicked.connect(self.change_folder)
        self.list.itemClicked.connect(self._on_list_click)
        self.list.itemDoubleClicked.connect(lambda _: self.open_selected())
        self.list_mp3.itemClicked.connect(self._on_mp3_click)
        self.list_mp3.pathDropped.connect(self._on_drop_to_winamp)
        self.list_mp3.itemDoubleClicked.connect(self._on_mp3_dbl)
        self.btn_mp3_play.clicked.connect(self.playlist_play)
        self.btn_mp3_pause.clicked.connect(self.playlist_pause)
        self.btn_mp3_stop.clicked.connect(self.playlist_stop)
        self.btn_mp3_next.clicked.connect(self.playlist_next)
        self.btn_mp3_prev.clicked.connect(self.playlist_prev)
        self.btn_mp3_loop.clicked.connect(self._cycle_loop_mode)
        self.mp3_seek.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.mp3_seek.sliderReleased.connect(self._mp3_seek_release)
        self.mp3_vol.valueChanged.connect(self._on_mp3_vol)
        self.btn_convert.clicked.connect(self.do_convert_local)
        self.btn_about.clicked.connect(self.mostrar_autor)
        self.btn_lang.clicked.connect(self._cycle_language)
        # F11 = tela cheia nativa
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        # Delete na playlist Winamp (com foco na lista)
        self._del_shortcut = QShortcut(QKeySequence(Qt.Key_Delete), self.list_mp3)
        self._del_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self._del_shortcut.activated.connect(self.playlist_delete_selected)
        # Backspace também remove (atalho extra)
        self._bk_shortcut = QShortcut(QKeySequence(Qt.Key_Backspace), self.list_mp3)
        self._bk_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self._bk_shortcut.activated.connect(self.playlist_delete_selected)

        # splitters: salva proporções quando o usuário arrasta
        try:
            self.split_body.splitterMoved.connect(lambda *_: self._schedule_geom_save())
            self.split_main.splitterMoved.connect(lambda *_: self._schedule_geom_save())
            self.split_lists.splitterMoved.connect(lambda *_: self._schedule_geom_save())
        except Exception:
            pass

        self._ui = QTimer(self)
        self._ui.setInterval(50)
        self._ui.timeout.connect(self._tick)
        self._ui.start()

        self.refresh_list()
        self._log("A Media Download pronto.")
        self._log(f"Pasta: {downloads_dir()}")
        ytd = find_ytdlp_cmd()
        self._log("yt-dlp: OK" if ytd else "yt-dlp: NÃO ENCONTRADO — pip install -U yt-dlp")
        try:
            ff = find_ffmpeg_cmd()
            self._log("ffmpeg: OK (MP3 320 kbps disponível)" if ff else "ffmpeg: NÃO ENCONTRADO — necessário para Somente áudio 320 kbps")
        except Exception:
            pass

    def _init_player(self):
        self._player = PvwPlayer(self.video_host)
        # VU = mesma estratégia do A Media Presenter
        #   1) FileVuProbe (envelope RMS do arquivo via ffmpeg)
        #   2) Loopback WASAPI / monitor
        #   3) MPV af-metadata (astats)
        try:
            if not hasattr(self, "_file_vu") or self._file_vu is None:
                self._file_vu = FileVuProbe()
            self._player._file_vu = self._file_vu
            if not hasattr(self, "_vu_engine") or self._vu_engine is None:
                self._vu_engine = RealAudioVu()
            self._player._vu_engine = self._vu_engine
            modes = []
            if getattr(self._file_vu, "_ok_ffmpeg", False):
                modes.append("FileRMS")
            if self._player.backend == "mpv":
                modes.append("MPV-astats")
            if getattr(self._vu_engine, "_ok", False):
                modes.append(f"loopback({getattr(self._vu_engine, '_mode', 'ok')})")
            self._log(
                "VU: " + (" + ".join(modes) if modes
                          else "indisponível — instale ffmpeg + python-mpv / sounddevice")
            )
        except Exception as e:
            self._log(f"VU: {e}")
        self.lbl_meta.setText(f"Player: {self._player.backend.upper()}")
        self._log(f"PVW backend: {self._player.backend}")
        self._player.on_error = self._on_pvw_error
        self._proxy_worker = None
        self._proxy_pending = None  # (path, autoplay) aguardando proxy
        # diagnostico/watchdog do preview
        self._pvw_route = ""        # direta | proxy | frames...
        self._pvw_codec = ""
        self._pvw_has_video = False
        self._pvw_loaded_at = 0.0
        self._pvw_watchdog_done = True
        self._pvw_diag_t = 0.0
        self._update_pvw_diag()

    def _log(self, msg: str):
        try:
            self.log.append(str(msg))
        except Exception:
            pass

    def _tick(self):
        p = self._player
        if p is None:
            return
        playing = False
        try:
            playing = bool(p.is_playing())
        except Exception:
            playing = False
        if not self._seeking:
            dur = p.duration_ms()
            pos = p.position_ms()
            if dur > 0:
                self.timeline.blockSignals(True)
                self.timeline.setValue(int(1000 * pos / dur))
                self.timeline.blockSignals(False)
                try:
                    self.mp3_seek.blockSignals(True)
                    self.mp3_seek.setValue(int(1000 * pos / dur))
                    self.mp3_seek.blockSignals(False)
                except Exception:
                    pass
            self.lbl_time.setText(f"{fmt_ms(pos)} / {fmt_ms(dur)}")
            # LCD Winamp: tempo decorrido + regressivo (− restante)
            try:
                if self._playlist_mode:
                    rem = max(0, dur - pos) if dur > 0 else 0
                    self.lbl_mp3_time.setText(fmt_ms(pos))
                    if dur > 0:
                        self.lbl_mp3_time_total.setText(f"/ {fmt_ms(dur)}   −{fmt_ms(rem)}")
                    else:
                        self.lbl_mp3_time_total.setText("/ 0:00")
                    if playing:
                        self.lbl_mp3_status.setText("▶ PLAYING")
                        self.lbl_mp3_status.setStyleSheet(
                            "color:#00E060; font-family: Consolas, Menlo, 'Courier New', monospace;"
                            "font-size:10px; font-weight:800; background:transparent; border:none;"
                        )
                    else:
                        if pos > 200:
                            self.lbl_mp3_status.setText("⏸ PAUSED")
                            self.lbl_mp3_status.setStyleSheet(
                                "color:#E0C040; font-family: Consolas, Menlo, 'Courier New', monospace;"
                                "font-size:10px; font-weight:800; background:transparent; border:none;"
                            )
                        else:
                            self.lbl_mp3_status.setText("⏹ STOPPED")
                            self.lbl_mp3_status.setStyleSheet(
                                "color:#60A070; font-family: Consolas, Menlo, 'Courier New', monospace;"
                                "font-size:10px; font-weight:800; background:transparent; border:none;"
                            )
            except Exception:
                pass
            # auto-avanço / loop da playlist MP3 quando a faixa termina
            if (
                self._playlist_mode
                and self._was_playing
                and not playing
                and dur > 1500
                and pos >= max(0, dur - 400)
            ):
                self._was_playing = False
                QTimer.singleShot(80, self._playlist_auto_next)
        self._was_playing = playing
        try:
            self._pvw_watchdog_tick(playing)
            self._update_pvw_diag()
        except Exception:
            pass
        try:
            self.vu.set_level(p.vu_level())
        except Exception:
            pass

    # ---- info ----
    def do_info(self):
        url = self.url_edit.text().strip()
        if not looks_like_media_url(url):
            QMessageBox.information(self, APP_NAME, tr("msg_need_url"))
            return
        if self._info_w and self._info_w.isRunning():
            return
        self.lbl_title.setText("Consultando metadados…")
        self._info_w = InfoWorker(url, self)
        self._info_w.finished_ok.connect(self._on_info)
        self._info_w.failed.connect(self._on_info_fail)
        self._info_w.start()

    def _on_info(self, info: dict):
        self.lbl_title.setText(info.get("title") or "—")
        h = int(info.get("height") or 0)
        w = int(info.get("width") or 0)
        res = f"{w}×{h}" if h else "—"
        self.lbl_meta.setText(
            f"{info.get('platform','')} · {fmt_sec(info.get('duration'))} · ~{res} · {info.get('uploader') or ''}"
        )
        self._log(f"Info OK: {info.get('title')}")

    def _on_info_fail(self, err: str):
        self.lbl_title.setText("Falha ao ler o link")
        self.lbl_meta.setText(err[:300])
        self._log(f"ERRO info: {err[:400]}")

    # ---- download ----
    def do_download(self):
        url = self.url_edit.text().strip()
        if not looks_like_media_url(url):
            QMessageBox.information(self, APP_NAME, tr("msg_need_url"))
            return
        if self._dl_w and self._dl_w.isRunning():
            QMessageBox.information(self, APP_NAME, tr("msg_dl_running"))
            return
        q = self.quality.currentData() or "best"
        self.btn_dl.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self._prog_start("Preparando download (lendo o link)…")
        self._dl_w = DownloadWorker(url, str(downloads_dir()), q, self)
        self._dl_w.progress_detail.connect(self._on_prog_detail)
        self._dl_w.finished_ok.connect(self._on_dl_ok)
        self._dl_w.failed.connect(self._on_dl_fail)
        self._dl_w.start()
        self._log(f"Download → {downloads_dir()}")

    # ---- rodapé de progresso (marcadores + contador de tempo) ----
    def _prog_start(self, msg):
        self._prog_state = {
            "t0": time.monotonic(), "phase": "preparando", "pct": None,
            "downloaded": None, "total": None, "speed": None,
            "eta": None, "eta_at": None, "msg": msg,
            "parte_i": 1, "parte_n": 1, "item_i": None, "item_n": None,
            "frag_i": None, "frag_n": None, "last_log": "",
        }
        self.progress.setRange(0, 0)  # indeterminado até chegar % real
        self.progress.setFormat("")
        self._prog_timer.start()
        self._prog_render()

    def _prog_stop(self, final_msg, pct=100.0):
        st = self._prog_state
        elapsed = (time.monotonic() - st["t0"]) if st else 0
        self._prog_timer.stop()
        self._prog_state = None
        self.progress.setRange(0, 1000)
        self.progress.setValue(int(max(0.0, min(100.0, pct)) * 10))
        self.progress.setFormat(f"{pct:.0f}%")
        self.lbl_prog.setText(f"{final_msg} • tempo total {fmt_clock(elapsed)}")

    def _on_prog_detail(self, d: dict):
        st = self._prog_state
        if st is None:
            self._prog_start(d.get("msg") or "Trabalhando…")
            st = self._prog_state
        for k in ("phase", "pct", "downloaded", "total", "speed",
                  "parte_i", "parte_n", "item_i", "item_n", "frag_i", "frag_n"):
            if d.get(k) is not None:
                st[k] = d[k]
        if d.get("eta") is not None:
            st["eta"] = d["eta"]
            st["eta_at"] = time.monotonic()
        if d.get("msg"):
            st["msg"] = d["msg"]
        # log só nas trocas de fase (não a cada atualização de %)
        log_key = f"{st['phase']}|{st['msg']}|{st['parte_i']}"
        if log_key != st["last_log"] and st["phase"] in ("preparando", "pos", "concluido"):
            st["last_log"] = log_key
            if st["msg"]:
                self._log(st["msg"])
        self._prog_render()

    def _prog_tick(self):
        # contador de tempo: decorrido sempre anda, mesmo sem evento novo
        if self._prog_state is not None:
            self._prog_render()

    def _prog_render(self):
        st = self._prog_state
        if st is None:
            return
        elapsed = time.monotonic() - st["t0"]
        pct = st.get("pct")
        if pct is not None:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(max(0.0, min(100.0, pct)) * 10))
            self.progress.setFormat(f"{pct:.1f}%".replace(".", ","))
        else:
            self.progress.setRange(0, 0)  # atividade indeterminada honesta
            self.progress.setFormat("")
        partes = []
        if st.get("item_i") and st.get("item_n"):
            partes.append(f"item {st['item_i']} de {st['item_n']}")
        if st.get("parte_n") and st["parte_n"] > 1 and st["phase"] == "baixando":
            nome = "vídeo" if st["parte_i"] == 1 else "áudio"
            partes.append(f"parte {st['parte_i']} de {st['parte_n']} ({nome})")
        titulo = st.get("msg") or "Baixando…"
        if st["phase"] == "baixando" and not titulo.startswith("Baixando"):
            titulo = "Baixando…"
        cab = "⬇ " + titulo
        if partes:
            cab += " (" + " • ".join(partes) + ")"
        trechos = [cab]
        if pct is not None:
            trechos.append(f"{pct:.1f}%".replace(".", ","))
        if st.get("downloaded") is not None and st.get("total"):
            trechos.append(f"{fmt_bytes(st['downloaded'])} de {fmt_bytes(st['total'])}")
        elif st.get("downloaded") is not None:
            trechos.append(fmt_bytes(st["downloaded"]))
        if st.get("frag_i") and st.get("frag_n"):
            trechos.append(f"fragmento {int(st['frag_i'])} de {int(st['frag_n'])}")
        if st.get("speed"):
            trechos.append(f"{fmt_bytes(st['speed'])}/s")
        trechos.append(f"decorrido {fmt_clock(elapsed)}")
        if st.get("eta") is not None and st.get("eta_at") is not None:
            restante = max(0.0, st["eta"] - (time.monotonic() - st["eta_at"]))
            trechos.append(f"restante ~{fmt_clock(restante)}")
        elif st["phase"] in ("baixando", "convertendo"):
            trechos.append("restante calculando…")
        self.lbl_prog.setText(" • ".join(trechos))

    def _on_prog(self, msg, pct):
        # compatibilidade: o rodapé é alimentado por _on_prog_detail
        pass

    def _on_dl_ok(self, path: str):
        self.btn_dl.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self._prog_stop("✅ Download concluído", 100.0)
        self._log(f"OK → {path}")
        self.refresh_list()
        self._load_in_pvw(path)
        QMessageBox.information(self, APP_NAME, tr("msg_dl_done", path=path))

    def _on_dl_fail(self, err: str):
        self.btn_dl.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self._prog_stop("⛔ Download interrompido", 0.0)
        self._log(f"ERRO: {err}")
        QMessageBox.warning(self, APP_NAME, err)

    def do_cancel(self):
        cancelled = False
        if self._dl_w and self._dl_w.isRunning():
            self._dl_w.cancel()
            cancelled = True
        if self._conv_w and self._conv_w.isRunning():
            self._conv_w.cancel()
            cancelled = True
        if getattr(self, "_convert_queue", None):
            self._convert_queue = []
            cancelled = True
        if cancelled:
            self._log("Cancelando…")
            self.btn_convert.setEnabled(True)

    # ---- PVW transport ----
    def _on_pvw_error(self, msg: str):
        self.lbl_meta.setText(msg)
        self._log(msg)
        self._update_pvw_diag(force=True)

    def _update_pvw_diag(self, force: bool = False):
        """Linha pequena sob o PVW: codec, rota, tamanho e frames
        apresentados. E o que torna decisiva uma foto do Alan se a
        imagem nao aparecer."""
        try:
            now = time.monotonic()
            if not force and now - self._pvw_diag_t < 0.5:
                return
            self._pvw_diag_t = now
            p = self._player
            if p is None:
                self.lbl_pvw_diag.setText("")
                return
            partes = [f"player {p.backend}"]
            if self._pvw_codec:
                partes.append(f"codec {self._pvw_codec}")
            if self._pvw_route:
                partes.append(f"rota {self._pvw_route}")
            if p.frame_size[0]:
                partes.append(f"{p.frame_size[0]}×{p.frame_size[1]}")
            if p.backend == "qtmm" and preview_frames_platform():
                partes.append(f"frames {p.frames_received}")
                if p.frame_luminance >= 0:
                    partes.append(f"lum {int(p.frame_luminance * 100)}%")
            self.lbl_pvw_diag.setText("PVW: " + " · ".join(partes))
        except Exception:
            pass

    def _pvw_arm_watchdog(self, route: str, codec: str, has_video: bool):
        self._pvw_route = route
        self._pvw_codec = codec or ""
        self._pvw_has_video = bool(has_video)
        self._pvw_loaded_at = time.monotonic()
        # watchdog onde a apresentacao e nossa (Mac/Windows Qt Multimedia)
        self._pvw_watchdog_done = not (
            self._player is not None
            and self._player.backend == "qtmm"
            and preview_frames_platform()
            and has_video)
        self._update_pvw_diag(force=True)

    def _pvw_watchdog_tick(self, playing: bool):
        """Tocando (ou carregado) sem nenhum frame apresentado: tenta a
        rota alternativa sozinho em vez de ficar preto em silencio."""
        if self._pvw_watchdog_done or self._player is None:
            return
        if self._player.frames_received > 0:
            self._pvw_watchdog_done = True
            return
        if self._proxy_pending:
            return
        elapsed = time.monotonic() - self._pvw_loaded_at
        # tocando: 2,5s sem frame ja e defeito; pausado, espera o
        # primeiro-frame e um pouco mais (4s)
        limite = 2.5 if playing else 4.0
        if elapsed < limite:
            return
        self._pvw_watchdog_done = True
        original = self._current_path
        if self._pvw_route.startswith("direta") and original:
            self._log("PVW: som sem imagem (nenhum frame em "
                      f"{elapsed:.0f}s) — gerando proxy de preview…")
            self.lbl_meta.setText(
                "Preview sem imagem — preparando cópia compatível… 0%")
            self._start_proxy(original, autoplay=playing,
                              probe=probe_media(original))
        else:
            self._on_pvw_error(
                "Preview: o player tocou o áudio mas não "
                "apresentou nenhum frame de vídeo "
                f"(codec {self._pvw_codec or '?'}, rota {self._pvw_route})")

    def _start_proxy(self, path: str, autoplay: bool, probe: dict):
        proxy = preview_proxy_path(path)
        self._current_path = path
        self.lbl_title.setText(Path(path).name)
        self._pvw_arm_watchdog("proxy (gerando)", probe.get("video"),
                               probe.get("video") is not None)
        self._pvw_watchdog_done = True  # rearma quando o proxy carregar
        self._proxy_pending = (path, autoplay)
        worker = PreviewProxyWorker(path, proxy, probe.get("duration", 0))
        worker.progress.connect(self._on_proxy_progress)
        worker.done.connect(self._on_proxy_done)
        worker.failed.connect(self._on_proxy_failed)
        self._proxy_worker = worker
        worker.start()

    def _load_in_pvw(self, path: str, autoplay: bool = False):
        if not path or not Path(path).is_file():
            self._on_pvw_error("Preview: arquivo não encontrado")
            return
        if self._player is None:
            self._init_player()
        original = path
        route, codec, has_video = "direta", "", False
        # Mac/Windows sem libmpv: so H.264 8-bit comprovado toca
        # direto; o resto (VP9/AV1/HEVC/WebM/MKV/10-bit...) via proxy.
        if self._player.backend == "qtmm" and preview_frames_platform():
            probe = probe_media(path)
            codec = probe.get("video") or ""
            has_video = probe.get("video") is not None
            if preview_needs_proxy(path, probe):
                proxy = preview_proxy_path(path)
                if proxy.is_file() and proxy.stat().st_size > 0:
                    self._log(f"PVW: preview via proxy ({codec or 'formato'} "
                              f"não toca direto neste computador)")
                    path = str(proxy)
                    route = "proxy (cache)"
                else:
                    self.lbl_meta.setText(
                        "Preparando preview… 0% "
                        f"({codec or 'formato'} não toca direto)")
                    self._log("PVW: gerando proxy de preview…")
                    self._start_proxy(path, autoplay, probe)
                    return
            else:
                route = "direta (frames)"
        ok = self._player.load(path)
        self._current_path = original
        self.lbl_title.setText(Path(original).name)
        self.lbl_meta.setText(original)
        self._pvw_arm_watchdog(route, codec, has_video)
        if ok:
            if autoplay:
                self._player.play()
            else:
                self._player.pause()
            self._log(f"PVW: {Path(original).name}" + (" (play)" if autoplay else " (pausado)"))
        else:
            self._on_pvw_error("Preview: falha ao carregar no player")

    def _on_proxy_progress(self, pct: int):
        if self._proxy_pending:
            self.lbl_meta.setText(f"Preparando preview… {pct}%")

    def _on_proxy_done(self, original: str, proxy: str):
        pending, self._proxy_pending = self._proxy_pending, None
        if not pending or pending[0] != original:
            return
        self._log("PVW: proxy de preview pronto")
        # carrega o proxy mantendo titulo/caminho do arquivo original
        ok = self._player.load(proxy)
        self._current_path = original
        self.lbl_title.setText(Path(original).name)
        self.lbl_meta.setText(original)
        probe = probe_media(proxy)
        self._pvw_arm_watchdog("proxy (frames)", probe.get("video"),
                               probe.get("video") is not None)
        if ok:
            if pending[1]:
                self._player.play()
            else:
                self._player.pause()
        else:
            self._on_pvw_error("Preview: falha ao carregar o proxy gerado")

    def _on_proxy_failed(self, original: str, erro: str):
        self._proxy_pending = None
        self._on_pvw_error(f"Preview: {erro}")

    def on_play(self):
        if getattr(self, "_proxy_pending", None):
            path, _ = self._proxy_pending
            self._proxy_pending = (path, True)  # toca assim que o proxy ficar pronto
            return
        if self._player:
            self._player.play()

    def on_pause(self):
        if self._player:
            self._player.pause()

    def on_stop(self):
        self._pvw_watchdog_done = True
        if self._player:
            self._player.stop()
            self.timeline.setValue(0)
            self.vu.set_level(0)
        self._update_pvw_diag(force=True)

    def _seek_release(self):
        self._seeking = False
        if not self._player:
            return
        dur = self._player.duration_ms()
        if dur <= 0:
            return
        ms = int(dur * self.timeline.value() / 1000)
        self._player.seek_ms(ms)

    def _on_vol(self, v):
        if self._player:
            self._player.set_volume(v)
        # sincroniza o volume do Winamp sem reentrar
        try:
            if not getattr(self, "_vol_syncing", False) and hasattr(self, "mp3_vol"):
                self._vol_syncing = True
                self.mp3_vol.blockSignals(True)
                self.mp3_vol.setValue(int(v))
                self.mp3_vol.blockSignals(False)
                if hasattr(self, "lbl_mp3_vol_pct"):
                    self.lbl_mp3_vol_pct.setText(f"{int(v)}%")
                self._vol_syncing = False
        except Exception:
            self._vol_syncing = False
        # cor do volume quando acionado (nível > 0)
        try:
            if int(v) > 0:
                self.vol.setStyleSheet(
                    "QSlider#volSlider::groove:horizontal {"
                    "  height: 8px; border-radius: 4px; background: #1A2838;"
                    "}"
                    "QSlider#volSlider::sub-page:horizontal {"
                    "  background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                    "    stop:0 #FF8C00, stop:1 #FFCC66); border-radius: 4px;"
                    "}"
                    "QSlider#volSlider::handle:horizontal {"
                    "  width: 16px; height: 16px; margin: -5px 0;"
                    "  border-radius: 8px; background: #FFB040;"
                    "  border: 1px solid #FF8C00;"
                    "}"
                )
            else:
                self.vol.setStyleSheet(
                    "QSlider#volSlider::groove:horizontal {"
                    "  height: 8px; border-radius: 4px; background: #1A2838;"
                    "}"
                    "QSlider#volSlider::sub-page:horizontal {"
                    "  background: #3A4A5C; border-radius: 4px;"
                    "}"
                    "QSlider#volSlider::handle:horizontal {"
                    "  width: 16px; height: 16px; margin: -5px 0;"
                    "  border-radius: 8px; background: #6A7A8A;"
                    "  border: 1px solid #4A5A6A;"
                    "}"
                )
        except Exception:
            pass

    def _on_mp3_vol(self, v):
        """Volume individual do painel Winamp — aplica no player e sincroniza o slider principal."""
        if self._player:
            self._player.set_volume(v)
        try:
            if hasattr(self, "lbl_mp3_vol_pct"):
                self.lbl_mp3_vol_pct.setText(f"{int(v)}%")
        except Exception:
            pass
        try:
            if not getattr(self, "_vol_syncing", False) and hasattr(self, "vol"):
                self._vol_syncing = True
                self.vol.blockSignals(True)
                self.vol.setValue(int(v))
                self.vol.blockSignals(False)
                # atualiza estilo do slider principal
                self._on_vol(int(v))
                self._vol_syncing = False
        except Exception:
            self._vol_syncing = False

    # ---- lista / pasta ----
    def clear_lists(self):
        """Limpa as listas na tela — NÃO apaga arquivos da pasta de downloads."""
        # se estiver tocando algo da playlist, para
        try:
            if self._playlist_mode and self._player:
                self.playlist_stop()
        except Exception:
            pass
        # marca todos os MP3 atuais como fora da playlist da sessão
        try:
            for i in range(self.list_mp3.count()):
                it = self.list_mp3.item(i)
                if not it:
                    continue
                path = it.data(Qt.UserRole)
                if path:
                    try:
                        self._mp3_removed_paths.add(str(Path(path).resolve()))
                    except Exception:
                        self._mp3_removed_paths.add(str(path))
        except Exception:
            pass
        self.list.clear()
        self.list_mp3.clear()
        try:
            self.lbl_mp3_count.setText(tr("tracks_0"))
            self.lbl_mp3_track.setText(tr("no_track"))
            self.lbl_mp3_time.setText("0:00")
            self.lbl_mp3_time_total.setText("/ 0:00")
            self.lbl_mp3_status.setText("⏹ STOPPED")
            self.mp3_seek.setValue(0)
        except Exception:
            pass
        self._playlist_mode = False
        self._playlist_index = -1
        self._log(tr("log_lists_cleared"))

    def refresh_list(self):
        self.list.clear()
        d = downloads_dir()
        files = []
        try:
            for p in d.iterdir():
                if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
                    files.append(p)
        except Exception as e:
            self._log(f"Lista: {e}")
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for p in files[:200]:
            is_vid = p.suffix.lower() in VIDEO_ONLY_EXTS
            label = p.name
            if is_vid:
                label = f"🎬  {p.name}"
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, str(p.resolve()))
            it.setToolTip(str(p))
            if is_vid:
                # miniatura visível (ffmpeg + cache)
                try:
                    pix = video_thumbnail(str(p), size=72)
                    if pix is not None and not pix.isNull():
                        it.setIcon(QIcon(pix))
                        it.setSizeHint(QSize(200, 52))
                except Exception:
                    pass
            self.list.addItem(it)
        self.refresh_mp3_playlist()

    def refresh_mp3_playlist(self):
        """Preenche a playlist só com .mp3 da pasta de downloads (baixados ou convertidos)."""
        cur_path = None
        try:
            it = self.list_mp3.currentItem()
            if it:
                cur_path = it.data(Qt.UserRole)
        except Exception:
            pass
        self.list_mp3.clear()
        d = downloads_dir()
        mp3s = []
        try:
            for p in d.iterdir():
                if p.is_file() and p.suffix.lower() == ".mp3" and p.stat().st_size > 512:
                    mp3s.append(p)
        except Exception as e:
            self._log(f"Playlist MP3: {e}")
        # ordem alfabética estável (boa para playlist); mtime como critério secundário
        mp3s.sort(key=lambda p: (p.name.lower(), -p.stat().st_mtime))
        restore_row = -1
        excluded = getattr(self, "_mp3_removed_paths", set()) or set()
        idx = 0
        for p in mp3s[:500]:
            try:
                key = str(p.resolve())
            except Exception:
                key = str(p)
            if key in excluded:
                continue
            # numeração estilo Winamp: "01. nome.mp3"
            label = f"{idx + 1:02d}. {p.name}"
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, key)
            it.setToolTip(str(p))
            self.list_mp3.addItem(it)
            if cur_path and key == cur_path:
                restore_row = idx
            idx += 1
        n = self.list_mp3.count()
        self.lbl_mp3_count.setText(tr("tracks_0") if n == 0 else (tr("tracks_n", n=n) if n == 1 else tr("tracks_ns", n=n)))
        if restore_row >= 0:
            self.list_mp3.setCurrentRow(restore_row)
            self._playlist_index = restore_row
            self._update_mp3_lcd_title()

    def _update_mp3_lcd_title(self):
        try:
            it = self.list_mp3.currentItem()
            if not it:
                self.lbl_mp3_track.setText(tr("no_track"))
                return
            path = it.data(Qt.UserRole) or ""
            name = Path(path).stem if path else it.text()
            row = self.list_mp3.currentRow()
            n = self.list_mp3.count()
            self.lbl_mp3_track.setText(f"{row + 1}/{n}  {name}")
        except Exception:
            pass

    def _on_list_click(self, item):
        path = item.data(Qt.UserRole)
        if path:
            self._playlist_mode = False
            self._load_in_pvw(path, autoplay=False)

    def _on_mp3_click(self, item):
        path = item.data(Qt.UserRole)
        if path:
            self._playlist_mode = True
            self._playlist_index = self.list_mp3.row(item)
            self._update_mp3_lcd_title()
            self._load_in_pvw(path, autoplay=False)
            # ao clicar: mostra duração e tempo regressivo (−total)
            self._show_mp3_duration_preview(path)

    def _on_mp3_dbl(self, item):
        path = item.data(Qt.UserRole)
        if path:
            self._playlist_mode = True
            self._playlist_index = self.list_mp3.row(item)
            self._update_mp3_lcd_title()
            self._load_in_pvw(path, autoplay=True)
            self._was_playing = True

    def _show_mp3_duration_preview(self, path: str):
        """No clique: exibe duração e contador regressivo (− restante = duração inteira)."""
        try:
            dur = 0
            if self._player:
                dur = int(self._player.duration_ms() or 0)
            if dur <= 0:
                dur = media_duration_ms(path)
            self.lbl_mp3_time.setText("0:00")
            if dur > 0:
                self.lbl_mp3_time_total.setText(f"/ {fmt_ms(dur)}   −{fmt_ms(dur)}")
                self.lbl_mp3_status.setText("⏹ READY")
            else:
                self.lbl_mp3_time_total.setText("/ —")
        except Exception:
            pass

    def playlist_delete_selected(self):
        """Remove a faixa só da playlist Winamp — NÃO apaga o arquivo na pasta de downloads."""
        it = self.list_mp3.currentItem()
        if not it:
            return
        path = it.data(Qt.UserRole)
        if not path:
            return
        p = Path(path)
        row = self.list_mp3.currentRow()
        name = p.name
        # se estava tocando esta faixa, para (libera o handle no player)
        try:
            if self._current_path and Path(self._current_path).resolve() == p.resolve():
                self.playlist_stop()
                self._playlist_mode = False
                self._current_path = None
        except Exception:
            pass
        # marca como removida da sessão (refresh não a reintroduz)
        try:
            self._mp3_removed_paths.add(str(p.resolve()))
        except Exception:
            self._mp3_removed_paths.add(str(path))
        self.list_mp3.takeItem(row)
        self._log(f"Playlist: removido da lista (arquivo preservado): {name}")
        # renumerar labels
        for i in range(self.list_mp3.count()):
            item = self.list_mp3.item(i)
            if not item:
                continue
            fp = item.data(Qt.UserRole) or ""
            item.setText(f"{i + 1:02d}. {Path(fp).name}")
        n = self.list_mp3.count()
        self.lbl_mp3_count.setText(tr("tracks_0") if n == 0 else (tr("tracks_n", n=n) if n == 1 else tr("tracks_ns", n=n)))
        if n > 0:
            self.list_mp3.setCurrentRow(min(row, n - 1))
            self._update_mp3_lcd_title()
        else:
            self.lbl_mp3_track.setText(tr("no_track"))
            self.lbl_mp3_time.setText("0:00")
            self.lbl_mp3_time_total.setText("/ 0:00")
            self.lbl_mp3_status.setText("⏹ STOPPED")

    def playlist_play(self):
        """Play — se já carregado e pausado, retoma; senão carrega e toca."""
        n = self.list_mp3.count()
        if n <= 0:
            QMessageBox.information(
                self, APP_NAME,
                tr("msg_playlist_empty"),
            )
            return
        row = self.list_mp3.currentRow()
        if row < 0:
            row = 0 if self._playlist_index < 0 else self._playlist_index
            row = max(0, min(row, n - 1))
            self.list_mp3.setCurrentRow(row)
        it = self.list_mp3.item(row)
        if not it:
            return
        path = it.data(Qt.UserRole)
        self._playlist_mode = True
        self._playlist_index = row
        self._update_mp3_lcd_title()
        # se já é a faixa atual no player e estava pausada → só resume
        same = (
            self._current_path
            and path
            and Path(self._current_path).resolve() == Path(path).resolve()
        )
        if same and self._player is not None:
            self._player.play()
            self._was_playing = True
            return
        self._load_in_pvw(path, autoplay=True)
        self._was_playing = True

    def playlist_pause(self):
        if not self._playlist_mode:
            # ainda assim pausa o PVW se estiver tocando algo da lista
            pass
        if self._player:
            self._player.pause()
        self._was_playing = False

    def playlist_stop(self):
        if self._player:
            self._player.stop()
        try:
            self.mp3_seek.blockSignals(True)
            self.mp3_seek.setValue(0)
            self.mp3_seek.blockSignals(False)
            self.lbl_mp3_time.setText("0:00")
            self.lbl_mp3_status.setText("⏹ STOPPED")
            self.lbl_mp3_status.setStyleSheet(
                "color:#60A070; font-family: Consolas, Menlo, 'Courier New', monospace;"
                "font-size:10px; font-weight:800; background:transparent; border:none;"
            )
        except Exception:
            pass
        self._was_playing = False

    def playlist_next(self):
        n = self.list_mp3.count()
        if n <= 0:
            return
        row = self.list_mp3.currentRow()
        if row < 0:
            row = self._playlist_index if self._playlist_index >= 0 else -1
        nxt = row + 1
        if nxt >= n:
            if self._loop_mode == 2:  # loop playlist
                nxt = 0
            else:
                self._playlist_mode = True
                self.playlist_stop()
                self._log("Playlist MP3: fim da lista.")
                try:
                    self.lbl_mp3_status.setText("⏹ END")
                except Exception:
                    pass
                return
        self.list_mp3.setCurrentRow(nxt)
        it = self.list_mp3.item(nxt)
        if not it:
            return
        path = it.data(Qt.UserRole)
        self._playlist_mode = True
        self._playlist_index = nxt
        self._update_mp3_lcd_title()
        self._load_in_pvw(path, autoplay=True)
        self._was_playing = True

    def playlist_prev(self):
        n = self.list_mp3.count()
        if n <= 0:
            return
        # se já passou >3s da faixa, reinicia a atual (comportamento clássico de player)
        try:
            if self._player and self._player.position_ms() > 3000:
                self._player.seek_ms(0)
                self._player.play()
                self._was_playing = True
                return
        except Exception:
            pass
        row = self.list_mp3.currentRow()
        if row < 0:
            row = self._playlist_index if self._playlist_index >= 0 else 0
        prv = row - 1
        if prv < 0:
            prv = n - 1 if self._loop_mode == 2 else 0
        self.list_mp3.setCurrentRow(prv)
        it = self.list_mp3.item(prv)
        if not it:
            return
        path = it.data(Qt.UserRole)
        self._playlist_mode = True
        self._playlist_index = prv
        self._update_mp3_lcd_title()
        self._load_in_pvw(path, autoplay=True)
        self._was_playing = True

    def _cycle_loop_mode(self):
        """OFF → FAIXA (1) → PLAYLIST (all) → OFF."""
        self._loop_mode = (int(self._loop_mode) + 1) % 3
        labels = {
            0: (tr("loop_off"), "⟳", "#808890", False),
            1: (tr("loop_1"), "🔂", "#E0C040", True),
            2: (tr("loop_all"), "🔁", "#40E070", True),
        }
        txt, icon, color, checked = labels.get(self._loop_mode, labels[0])
        self.btn_mp3_loop.setChecked(checked)
        self.btn_mp3_loop.setText(icon)
        self.lbl_loop_mode.setText(txt)
        self.lbl_loop_mode.setStyleSheet(
            f"color:{color}; font-size:9px; font-weight:800; min-width:28px;"
            "background:transparent; border:none;"
        )
        tips = {
            0: tr("loop_tip_0"),
            1: tr("loop_tip_1"),
            2: tr("loop_tip_2"),
        }
        self.btn_mp3_loop.setToolTip(tips.get(self._loop_mode, ""))
        self._log(f"Loop: {txt}")

    def _mp3_seek_release(self):
        self._seeking = False
        if not self._player:
            return
        dur = self._player.duration_ms()
        if dur <= 0:
            return
        ms = int(dur * self.mp3_seek.value() / 1000)
        self._player.seek_ms(ms)
        # mantém o timeline principal sincronizado
        try:
            self.timeline.blockSignals(True)
            self.timeline.setValue(self.mp3_seek.value())
            self.timeline.blockSignals(False)
        except Exception:
            pass

    def _playlist_auto_next(self):
        if not self._playlist_mode:
            return
        # loop de faixa única
        if self._loop_mode == 1:
            if self._player:
                try:
                    self._player.seek_ms(0)
                    self._player.play()
                    self._was_playing = True
                    return
                except Exception:
                    pass
            # fallback: recarrega a mesma
            row = self.list_mp3.currentRow()
            if row < 0:
                row = self._playlist_index
            it = self.list_mp3.item(row) if row >= 0 else None
            if it:
                path = it.data(Qt.UserRole)
                self._load_in_pvw(path, autoplay=True)
                self._was_playing = True
            return
        self.playlist_next()

    def open_selected(self):
        it = self.list.currentItem()
        if not it:
            it = self.list_mp3.currentItem()
        if not it:
            return
        path = it.data(Qt.UserRole)
        if path and Path(path).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_folder(self):
        d = str(downloads_dir())
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def change_folder(self):
        cur = str(downloads_dir())
        d = QFileDialog.getExistingDirectory(self, tr("dlg_dest_title"), cur)
        if d:
            save_config({"out_dir": d})
            self._log(f"Destino: {d}")
            self.refresh_list()

    # ---- conversão local → MP3 320 kbps ----
    def _on_drop_to_winamp(self, path: str):
        """Arrastar de Arquivos baixados → Winamp: MP3 entra na lista; vídeo converte 320k."""
        if not path:
            return
        p = Path(path)
        if not p.is_file():
            self._log(f"Drop ignorado (arquivo inexistente): {path}")
            return
        suf = p.suffix.lower()
        # já é MP3 → só adiciona à playlist (e tira da exclusão da sessão)
        if suf == ".mp3":
            try:
                key = str(p.resolve())
                self._mp3_removed_paths.discard(key)
            except Exception:
                key = str(p)
                self._mp3_removed_paths.discard(key)
            self._add_mp3_to_playlist(key if Path(key).exists() else str(p))
            self._log(f"Winamp: adicionado {p.name}")
            return
        if suf not in CONVERT_EXTS:
            QMessageBox.information(self, APP_NAME, tr("msg_ext_unsupported", suf=suf))
            return
        # enfileira conversão → MP3 320 kbps
        try:
            src = str(p.resolve())
        except Exception:
            src = str(p)
        q = list(getattr(self, "_convert_queue", None) or [])
        if src not in q:
            q.append(src)
        self._convert_queue = q
        self._log(f"Winamp: converter → MP3 320k: {p.name}")
        if self._dl_w and self._dl_w.isRunning():
            QMessageBox.information(self, APP_NAME, tr("msg_wait_dl"))
            return
        if not (self._conv_w and self._conv_w.isRunning()):
            self._start_next_convert()

    def _add_mp3_to_playlist(self, path: str):
        """Insere/seleciona um MP3 na playlist Winamp sem reler a pasta inteira."""
        if not path:
            return
        try:
            key = str(Path(path).resolve())
        except Exception:
            key = str(path)
        # já está na lista?
        for i in range(self.list_mp3.count()):
            it = self.list_mp3.item(i)
            if it and it.data(Qt.UserRole) == key:
                self.list_mp3.setCurrentRow(i)
                self._playlist_index = i
                self._update_mp3_lcd_title()
                return
        n = self.list_mp3.count()
        label = f"{n + 1:02d}. {Path(path).name}"
        it = QListWidgetItem(label)
        it.setData(Qt.UserRole, key)
        it.setToolTip(path)
        self.list_mp3.addItem(it)
        self.list_mp3.setCurrentRow(n)
        self._playlist_index = n
        self.lbl_mp3_count.setText(tr("tracks_n", n=n+1) if n + 1 == 1 else tr("tracks_ns", n=n+1))
        self._update_mp3_lcd_title()

    def do_convert_local(self):
        if self._conv_w and self._conv_w.isRunning():
            QMessageBox.information(self, APP_NAME, tr("msg_conv_running"))
            return
        if self._dl_w and self._dl_w.isRunning():
            QMessageBox.information(self, APP_NAME, tr("msg_wait_dl"))
            return
        filt = (
            f"{tr('filter_media')} ("
            "*.mp4 *.mkv *.webm *.mov *.m4v *.avi *.wmv *.flv *.ts "
            "*.mp3 *.wav *.m4a *.aac *.ogg *.opus *.flac *.wma);;"
            f"{tr('filter_all')} (*.*)"
        )
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("dlg_convert_title"),
            str(Path.home()),
            filt,
        )
        if not paths:
            return
        # fila simples: converte o primeiro; ao terminar, processa o resto
        self._convert_queue = list(paths)
        self._start_next_convert()

    def _start_next_convert(self):
        q = getattr(self, "_convert_queue", None) or []
        if not q:
            self.btn_convert.setEnabled(True)
            self.btn_cancel.setEnabled(False)
            return
        src = q.pop(0)
        self._convert_queue = q
        self.btn_convert.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        if self._prog_state is None:
            self._prog_start(f"Convertendo → {Path(src).stem}.mp3")
        self._conv_w = ConvertWorker(src, str(downloads_dir()), self)
        self._conv_w.progress_detail.connect(self._on_prog_detail)
        self._conv_w.finished_ok.connect(self._on_conv_ok)
        self._conv_w.failed.connect(self._on_conv_fail)
        self._conv_w.start()
        self._log(f"Convertendo → MP3 320k: {Path(src).name}")

    def _on_conv_ok(self, path: str):
        self._log(f"MP3 OK → {path}")
        # garante que o MP3 novo não fique excluído da playlist
        try:
            self._mp3_removed_paths.discard(str(Path(path).resolve()))
        except Exception:
            self._mp3_removed_paths.discard(str(path))
        self.refresh_list()
        try:
            self._add_mp3_to_playlist(path)
        except Exception:
            pass
        remaining = getattr(self, "_convert_queue", None) or []
        if remaining:
            self._start_next_convert()
            return
        self._prog_stop("✅ Conversão concluída", 100.0)
        self.btn_convert.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self._load_in_pvw(path, autoplay=False)
        QMessageBox.information(self, APP_NAME, tr("msg_conv_done", path=path))

    def _on_conv_fail(self, err: str):
        self._log(f"ERRO conversão: {err}")
        remaining = getattr(self, "_convert_queue", None) or []
        if remaining:
            self._log(f"Pulando para o próximo ({len(remaining)} restante(s))…")
            self._start_next_convert()
            return
        self._prog_stop("⛔ Conversão interrompida", 0.0)
        self.btn_convert.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        QMessageBox.warning(self, APP_NAME, err)

    
    def _logo_candidates(self):
        """Locais possíveis do logo da marca A Media Download Studio."""
        names = (
            "a_media_download_logo.png",
            "Logo download Studio.jpg",
            "a_media_download_logo.jpg",
            "logo.jpg",
            "logo.png",
            "a_media_presenter_logo.png",
        )
        bases = []
        try:
            bases.append(Path.cwd())
        except Exception:
            pass
        try:
            bases.append(Path(__file__).resolve().parent)
        except Exception:
            pass
        try:
            bases.append(Path(__file__).resolve().parent / "resources")
        except Exception:
            pass
        try:
            bases.append(Path(sys.executable).resolve().parent)
        except Exception:
            pass
        try:
            bases.append(Path(sys.executable).resolve().parent / "resources")
        except Exception:
            pass
        if getattr(sys, "frozen", False):
            try:
                bases.append(Path(getattr(sys, "_MEIPASS", "")))
                bases.append(Path(getattr(sys, "_MEIPASS", "")) / "resources")
            except Exception:
                pass
            try:
                bases.append(Path(sys.executable).resolve().parent.parent)
            except Exception:
                pass
        bases.append(Path.home() / "Documents" / "A_Media_Download")
        bases.append(Path.home() / "Documents" / "A_Media_Download" / "resources")
        # caminhos de desenvolvimento / sandbox
        bases.append(Path("/home/workdir/artifacts"))
        bases.append(Path("/home/workdir/artifacts/resources"))
        bases.append(Path("/home/workdir/attachments"))
        out = []
        seen = set()
        for b in bases:
            if not b:
                continue
            for n in names:
                path = Path(b) / n
                key = str(path)
                if key not in seen:
                    seen.add(key)
                    out.append(path)
        return out

    def _apply_logo(self):
        """Logo da marca A Media Download Studio — arquivo ao lado do app / resources / embutido."""
        try:
            _alvo_h = int(self.logo_lbl.maximumHeight() or 110)
        except Exception:
            _alvo_h = 110
        if self._logo_pix_cache is not None and abs(_alvo_h - self._logo_applied_h) <= 4:
            return
        self._logo_applied_h = _alvo_h
        pix = self._logo_pix_cache if self._logo_pix_cache is not None else QPixmap()
        found = ""
        for c in (() if not pix.isNull() else self._logo_candidates()):
            try:
                if c.is_file():
                    pix = QPixmap(str(c))
                    if not pix.isNull():
                        found = str(c)
                        break
            except Exception:
                continue
        # fallback: logo JPEG embutido (sempre disponível)
        if pix.isNull():
            try:
                from PySide6.QtCore import QByteArray
                raw = base64.b64decode(_LOGO_JPG_B64)
                if pix.loadFromData(QByteArray(raw), "JPEG") and not pix.isNull():
                    found = "embutido"
                else:
                    pix = QPixmap()
            except Exception:
                pix = QPixmap()
        # fallback legado PNG
        if pix.isNull() and _LOGO_PNG_B64:
            try:
                from PySide6.QtCore import QByteArray
                raw = base64.b64decode(_LOGO_PNG_B64)
                if pix.loadFromData(QByteArray(raw), "PNG") and not pix.isNull():
                    found = "embutido-png"
                else:
                    pix = QPixmap()
            except Exception:
                pix = QPixmap()
        if pix.isNull():
            self.logo_lbl.setText("A Media Download Studio")
            self.logo_lbl.setStyleSheet(
                "color:#FF8C00; font-size:22px; font-weight:900;"
                "background:#05080C; border:1px solid #1A2838; border-radius:10px; padding:12px;"
            )
            self.logo_lbl.setToolTip("A Media Download Studio — marca")
            return
        try:
            max_h = int(self.logo_lbl.maximumHeight() or 110) - 8
        except Exception:
            max_h = 110
        max_h = max(36, min(120, max_h))
        try:
            max_w = max(200, self.logo_lbl.width() - 8) if self.logo_lbl.width() > 50 else max(320, self.width() - 40)
        except Exception:
            max_w = max(320, self.width() - 40)
        try:
            self.setWindowIcon(QIcon(pix))
            app = QApplication.instance()
            if app is not None:
                app.setWindowIcon(QIcon(pix))
        except Exception:
            pass
        self._logo_pix_cache = pix
        scaled = pix.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.logo_lbl.setPixmap(scaled)
        self.logo_lbl.setMinimumHeight(min(scaled.height() + 10, max_h + 16))
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        self.logo_lbl.setToolTip("A Media Download Studio")
        self.logo_lbl.setStyleSheet(
            "background:#05080C; border:1px solid #1A2838; border-radius:10px; padding:6px;"
        )
        if found:
            LOG.debug("logo: %s", found)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # debounce: reaplicar o layout responsivo (e reescalar o logo) a
        # cada resizeEvent deixava o arrastar da janela pesado/sem resposta
        try:
            if getattr(self, "_layout_ready", False):
                if self._responsive_timer is None:
                    self._responsive_timer = QTimer(self)
                    self._responsive_timer.setSingleShot(True)
                    self._responsive_timer.timeout.connect(
                        self._apply_responsive_layout
                    )
                self._responsive_timer.start(60)
        except Exception:
            pass
        # debounced save geometry
        try:
            if self._geom_save_timer is None:
                self._geom_save_timer = QTimer(self)
                self._geom_save_timer.setSingleShot(True)
                self._geom_save_timer.timeout.connect(self._save_window_geometry)
            self._geom_save_timer.start(600)
        except Exception:
            pass

    def _screen_work_area(self):
        """Área útil do monitor onde a janela está (ou primário)."""
        try:
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is None:
                return 1280, 720
            g = screen.availableGeometry()
            return max(640, g.width()), max(480, g.height())
        except Exception:
            return 1280, 720

    def _apply_responsive_layout(self, force=False):
        """Readequa logo, tipografia, mínimas e splitters ao tamanho atual."""
        if not getattr(self, "_layout_ready", False) and not force:
            return
        try:
            w = max(1, self.width())
            h = max(1, self.height())
        except Exception:
            return

        # margens: mais apertadas em tela pequena
        m = 6 if w < 900 or h < 600 else (10 if w < 1400 else 14)
        try:
            self._root_lay.setContentsMargins(m, max(4, m - 2), m, max(4, m - 2))
            self._root_lay.setSpacing(max(4, m - 2))
        except Exception:
            pass

        # logo: altura proporcional (teto 92 — topo nao pode comer o corpo
        # numa tela de 900px; v1.1.0 usava ate 126px e espremia o resto)
        try:
            logo_h = max(40, min(92, int(h * 0.105)))
            self.logo_lbl.setMaximumHeight(logo_h + 16)
            self.logo_lbl.setMinimumHeight(max(36, logo_h // 2))
            self._apply_logo()
        except Exception:
            pass

        # tipografia título / subtítulo
        try:
            title_px = 16 if w < 900 else (18 if w < 1280 else 20)
            self.lbl_app_title.setStyleSheet(
                f"font-size:{title_px}px; font-weight:800; color:#F2F7FF;"
            )
            self.lbl_app_sub.setVisible(h >= 520)
        except Exception:
            pass

        # video host mínimo: ~35–45% da altura útil do body
        try:
            body_h = max(120, self.split_body.height() if self.split_body.height() > 50 else int(h * 0.55))
            vmin = max(90, min(260, int(body_h * 0.34)))
            self.video_host.setMinimumHeight(vmin)
        except Exception:
            pass

        # VU width proporcional
        try:
            vu_w = 28 if w < 900 else (36 if w < 1400 else 44)
            self.vu.setMinimumWidth(max(24, vu_w - 4))
            self.vu.setMaximumWidth(vu_w + 12)
        except Exception:
            pass

        # volume slider largura
        try:
            vw = 70 if w < 900 else (110 if w < 1280 else 140)
            self.vol.setMinimumWidth(max(50, vw - 20))
            self.vol.setMaximumWidth(vw + 40)
        except Exception:
            pass

        # log mínimo
        try:
            log_min = 32 if h < 600 else (40 if h < 800 else 48)
            self.log.setMinimumHeight(log_min)
        except Exception:
            pass

        # em telas muito estreitas, lista mínima menor
        try:
            self.split_body.widget(1).setMinimumWidth(140 if w < 900 else 180)
        except Exception:
            pass

    def _restore_window_geometry(self):
        """Restaura tamanho/posição e estados dos splitters; senão encaixa no monitor."""
        cfg = load_config()
        geo = cfg.get("window_geometry")
        restored = False
        if isinstance(geo, dict):
            try:
                x, y = int(geo.get("x", 80)), int(geo.get("y", 60))
                ww, hh = int(geo.get("w", 1100)), int(geo.get("h", 720))
                # garante que ainda cabe em algum monitor
                ok = False
                for sc in QGuiApplication.screens() or []:
                    ag = sc.availableGeometry()
                    if ag.adjusted(-40, -40, 40, 40).contains(x + 40, y + 40):
                        ok = True
                        break
                if not ok:
                    sc = QGuiApplication.primaryScreen()
                    if sc:
                        ag = sc.availableGeometry()
                        x, y = ag.x() + 40, ag.y() + 40
                # nunca restaurar maior que a area util da tela atual
                # (config salva em monitor maior cortava a janela no Mac)
                try:
                    _sw, _sh = self._screen_work_area()
                except Exception:
                    _sw, _sh = 4000, 3000
                ww = max(640, min(ww, _sw))
                hh = max(420, min(hh, _sh))
                self.setGeometry(x, y, ww, hh)
                restored = True
            except Exception:
                restored = False
        if not restored:
            try:
                sw, sh = self._screen_work_area()
                ww = max(720, min(int(sw * 0.88), 1600))
                hh = max(500, min(int(sh * 0.88), 1000))
                self.resize(ww, hh)
            except Exception:
                self.resize(1100, 720)
        # splitters: guarda as PROPORCOES salvas e aplica depois que a
        # janela assentar; proporcao degenerada (ex.: painel espremido
        # salvo pela v1.1.0) volta ao padrao em vez de cortar conteudo
        self._saved_split_ratios = {}
        for _key, _padrao in (
            ("split_body_sizes", 0.55),
            ("split_main_sizes", 0.82),
            ("split_lists_sizes", 0.5),
        ):
            try:
                _v = cfg.get(_key)
                if isinstance(_v, list) and len(_v) >= 2:
                    _a, _b = float(_v[0]), float(_v[1])
                    _r = _a / (_a + _b) if (_a + _b) > 0 else _padrao
                    if not (0.25 <= _r <= 0.85):
                        _r = _padrao
                    self._saved_split_ratios[_key] = _r
            except Exception:
                pass
        QTimer.singleShot(120, self._apply_saved_split_ratios)
        if cfg.get("window_maximized") or sys.platform == "darwin":
            # Mac: abre sempre em tela cheia (maximizada ocupando a tela),
            # padrao que o Alan exige nos programas da familia
            QTimer.singleShot(30, self.showMaximized)

    def _apply_saved_split_ratios(self):
        """Aplica proporcoes salvas dos splitters sobre o tamanho atual."""
        ratios = getattr(self, "_saved_split_ratios", {}) or {}
        for splitter, key, padrao in (
            (self.split_body, "split_body_sizes", 0.55),
            (self.split_main, "split_main_sizes", 0.82),
            (self.split_lists, "split_lists_sizes", 0.5),
        ):
            try:
                total = sum(splitter.sizes())
                if total <= 0:
                    continue
                r = float(ratios.get(key, padrao))
                r = max(0.25, min(0.85, r))
                splitter.setSizes([int(total * r), int(total * (1 - r))])
            except Exception:
                pass

    def _schedule_geom_save(self):
        try:
            if self._geom_save_timer is None:
                self._geom_save_timer = QTimer(self)
                self._geom_save_timer.setSingleShot(True)
                self._geom_save_timer.timeout.connect(self._save_window_geometry)
            self._geom_save_timer.start(500)
        except Exception:
            pass

    def _save_window_geometry(self):
        try:
            if self.isFullScreen():
                return
            data = {
                "window_maximized": bool(self.isMaximized()),
            }
            if not self.isMaximized():
                g = self.geometry()
                data["window_geometry"] = {
                    "x": int(g.x()), "y": int(g.y()),
                    "w": int(g.width()), "h": int(g.height()),
                }
            try:
                data["split_body_sizes"] = [int(x) for x in self.split_body.sizes()]
                data["split_main_sizes"] = [int(x) for x in self.split_main.sizes()]
                data["split_lists_sizes"] = [int(x) for x in self.split_lists.sizes()]
            except Exception:
                pass
            save_config(data)
        except Exception:
            pass

    def closeEvent(self, event):
        try:
            self._save_window_geometry()
        except Exception:
            pass
        try:
            eng = getattr(self, "_vu_engine", None)
            if eng is not None and hasattr(eng, "close"):
                eng.close()
        except Exception:
            pass
        super().closeEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        try:
            from PySide6.QtCore import QEvent
            et = event.type()
            # WindowStateChange = maximizar/restaurar; outros = troca de tela
            if et == QEvent.WindowStateChange or int(et) in (216, 217, 232):
                QTimer.singleShot(60, self._apply_responsive_layout)
                self._schedule_geom_save()
        except Exception:
            pass

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showMaximized()
            QTimer.singleShot(80, self._apply_responsive_layout)
        else:
            self.showFullScreen()

    
    def _cycle_language(self):
        """Alterna entre os 5 idiomas principais (pt → en → es → fr → de → pt)."""
        order = list(LANG_CODES)
        try:
            idx = order.index(get_language())
        except ValueError:
            idx = 0
        nxt = order[(idx + 1) % len(order)]
        set_language(nxt)
        try:
            save_config({"language": nxt, "language_explicit": True})
        except Exception:
            pass
        self.apply_ui_language()
        try:
            self._log(tr("lang_changed", lang=LANG_LABELS.get(nxt, nxt)))
        except Exception:
            pass

    def apply_ui_language(self):
        """Reaplica textos traduzíveis da interface sem reconstruir o layout."""
        try:
            if hasattr(self, "lbl_app_sub"):
                self.lbl_app_sub.setText(tr("app_sub"))
            if hasattr(self, "url_edit"):
                self.url_edit.setPlaceholderText(tr("url_placeholder"))
            if hasattr(self, "btn_info"):
                self.btn_info.setText(tr("btn_info"))
            if hasattr(self, "btn_dl"):
                self.btn_dl.setText(tr("btn_download"))
            if hasattr(self, "btn_cancel"):
                self.btn_cancel.setText(tr("btn_cancel"))
            if hasattr(self, "lbl_quality"):
                self.lbl_quality.setText(tr("quality"))
            if hasattr(self, "quality"):
                cur = self.quality.currentData()
                self.quality.blockSignals(True)
                self.quality.clear()
                self.quality.addItem(tr("q_best"), "best")
                self.quality.addItem(tr("q_1080"), "1080")
                self.quality.addItem(tr("q_720"), "720")
                self.quality.addItem(tr("q_audio"), "audio")
                # restaura seleção
                for i in range(self.quality.count()):
                    if self.quality.itemData(i) == cur:
                        self.quality.setCurrentIndex(i)
                        break
                self.quality.blockSignals(False)
            if hasattr(self, "btn_open"):
                self.btn_open.setText(tr("btn_open_ext"))
                self.btn_open.setToolTip(tr("tip_open_ext"))
            if hasattr(self, "btn_folder"):
                self.btn_folder.setText(tr("btn_folder"))
            if hasattr(self, "btn_refresh"):
                self.btn_refresh.setText(tr("btn_clear_list"))
                self.btn_refresh.setToolTip(tr("tip_clear_list"))
            if hasattr(self, "btn_change"):
                self.btn_change.setText(tr("btn_dest"))
            if hasattr(self, "lbl_list_hdr"):
                self.lbl_list_hdr.setText(tr("files_header"))
            if hasattr(self, "list"):
                self.list.setToolTip(tr("list_drag_tip"))
            if hasattr(self, "btn_convert"):
                self.btn_convert.setText(tr("btn_convert"))
            if hasattr(self, "btn_about"):
                self.btn_about.setToolTip(tr("tip_about"))
            if hasattr(self, "btn_lang"):
                self.btn_lang.setToolTip(
                    tr("tip_lang") + f" — {LANG_LABELS.get(get_language(), get_language())}"
                )
            if hasattr(self, "btn_mp3_prev"):
                self.btn_mp3_prev.setToolTip(tr("tip_prev"))
            if hasattr(self, "btn_mp3_play"):
                self.btn_mp3_play.setToolTip(tr("tip_play"))
            if hasattr(self, "btn_mp3_pause"):
                self.btn_mp3_pause.setToolTip(tr("tip_pause"))
            if hasattr(self, "btn_mp3_stop"):
                self.btn_mp3_stop.setToolTip(tr("tip_stop"))
            if hasattr(self, "btn_mp3_next"):
                self.btn_mp3_next.setToolTip(tr("tip_next"))
            if hasattr(self, "btn_mp3_loop"):
                # atualiza texto do modo de loop sem mudar o índice
                labels = {
                    0: (tr("loop_off"), "⟳", "#808890", False),
                    1: (tr("loop_1"), "🔂", "#E0C040", True),
                    2: (tr("loop_all"), "🔁", "#40E070", True),
                }
                mode = int(getattr(self, "_loop_mode", 0) or 0)
                txt, icon, color, checked = labels.get(mode, labels[0])
                self.btn_mp3_loop.setChecked(checked)
                self.btn_mp3_loop.setText(icon)
                if hasattr(self, "lbl_loop_mode"):
                    self.lbl_loop_mode.setText(txt)
                    self.lbl_loop_mode.setStyleSheet(
                        f"color:{color}; font-size:9px; font-weight:800; min-width:28px;"
                        "background:transparent; border:none;"
                    )
                tips = {0: tr("loop_tip_0"), 1: tr("loop_tip_1"), 2: tr("loop_tip_2")}
                self.btn_mp3_loop.setToolTip(tips.get(mode, tr("tip_loop")))
            # contagem de faixas
            if hasattr(self, "list_mp3") and hasattr(self, "lbl_mp3_count"):
                n = self.list_mp3.count()
                if n == 0:
                    self.lbl_mp3_count.setText(tr("tracks_0"))
                elif n == 1:
                    self.lbl_mp3_count.setText(tr("tracks_n", n=1))
                else:
                    self.lbl_mp3_count.setText(tr("tracks_ns", n=n))
            if hasattr(self, "lbl_title") and self.lbl_title.text().startswith("PVW"):
                self.lbl_title.setText(tr("pvw_idle"))
        except Exception as e:
            LOG.debug("apply_ui_language: %s", e)

    def mostrar_autor(self):

        texto = (
            "<div style='min-width:480px; max-width:560px;'>"
            "<h2 style='color:#ff8c00; margin:0 0 8px 0;'>Alan Hércules Alves Ferreira</h2>"
            "<p style='color:#b388ff; margin:0 0 12px 0;'>"
            "<b>Autor / Proprietário</b> — A Media Download Studio · 2026</p>"
            "<p style='margin:0 0 10px 0; line-height:1.45;'>"
            "Brasileiro<br>"
            "Nascido em 10 de maio de 1980<br>"
            "Niterói — RJ</p>"
            "<p style='margin:0 0 6px 0;'><b>Formação e atuação</b></p>"
            "<ul style='margin:0 0 12px 18px; padding:0; line-height:1.55;'>"
            "<li>Professor de Educação Digital</li>"
            "<li>Professor de Matemática</li>"
            "<li>Técnico de Áudio Visual</li>"
            "<li>Tecnólogo em Redes de Computadores</li>"
            "<li>Telecomunicação</li>"
            "<li>Técnico em Informática</li>"
            "</ul>"
            "<p style='margin:0 0 10px 0; line-height:1.45;'>"
            "Instagram: <b>@alan.coruja</b><br>"
            "TikTok: <b>@corujaxsoundentertainment</b></p>"
            "<hr style='border:none; border-top:1px solid #4a3560; margin:12px 0;'>"
            "<p style='color:#C0C8D0; margin:0; line-height:1.5;'>"
            "Produto comercializado sob valor simbólico de apoio ao desenvolvedor.<br>"
            "Obrigado por contribuir com o projeto.</p>"
            "</div>"
        )
        box = QMessageBox(self)
        box.setWindowTitle(tr("about_title"))
        box.setTextFormat(Qt.RichText)
        box.setText(texto)
        box.setStyleSheet(
            "QMessageBox { background:#12081f; min-width:520px; }"
            "QLabel { color:#eee; min-width:480px; max-width:560px; }"
            "QPushButton { background:#4a235a; color:#ff8c00; border:1px solid #7b2cbf;"
            " border-radius:6px; padding:8px 18px; font-weight:bold; min-width:80px; }"
        )
        # garante que o texto não fique cortado (desenvolvedor, etc.)
        try:
            for lbl in box.findChildren(QLabel):
                lbl.setWordWrap(True)
                lbl.setMinimumWidth(480)
                lbl.setMinimumHeight(280)
                lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        except Exception:
            pass
        box.exec()


def main():
    ensure_dirs()
    # High DPI
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    if sys.platform == "darwin":
        # Mac: abre em tela cheia (maximizada ocupando a tela do MacBook,
        # mesmo comportamento aprovado nos outros programas da familia;
        # nao e o fullscreen nativo de espaco proprio sem barra de menu)
        w.showMaximized()
    elif w.isMaximized():
        w.showMaximized()
    else:
        w.show()
    QTimer.singleShot(100, w._apply_responsive_layout)
    sys.exit(app.exec())


if __name__ == "__main__":
    if "--ytdlp-worker" in sys.argv:
        # yt-dlp embutido: o próprio executável roda o yt-dlp (Windows/Mac)
        sys.argv.remove("--ytdlp-worker")
        try:
            from yt_dlp import main as _ytdlp_main
        except Exception as e:
            print(f"ERROR: yt-dlp embutido indisponível: {e}", flush=True)
            sys.exit(1)
        sys.exit(_ytdlp_main())
    if any(a in sys.argv for a in ("--versao", "--version", "-V")):
        print(f"{APP_NAME} {APP_VERSION}")
        sys.exit(0)
    main()
