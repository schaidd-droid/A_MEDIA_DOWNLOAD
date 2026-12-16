#!/usr/bin/env python3
"""Teste headless de layout (v1.1.1): MacBook Air 1440x900 maximizado e
tamanhos menores, sem controle cortado/sobreposto.

Uso: QT_QPA_PLATFORM=offscreen HOME=/tmp/fakehome python test_layout_mac.py
"""
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
import A_Media_Download as M  # noqa: E402

app = QApplication(sys.argv)
app.setStyle("Fusion")
w = M.MainWindow()
falhas = []


def pump(ms=700):
    fim = time.time() + ms / 1000
    while time.time() < fim:
        app.processEvents()
        time.sleep(0.01)


def rect(widget):
    p = widget.mapTo(w, widget.rect().topLeft())
    return p.x(), p.y(), widget.width(), widget.height()


def checar(tag):
    pump()
    print(f"\n=== {tag}: janela {w.width()}x{w.height()} "
          f"minConteudo={w.minimumSizeHint().width()}x{w.minimumSizeHint().height()}")
    for nome in ("_top_wrap", "logo_lbl", "split_body", "split_lists",
                 "video_host", "list", "list_mp3", "lbl_prog", "progress", "log"):
        wd = getattr(w, nome)
        x, y, ww, hh = rect(wd)
        print(f"  {nome:12s} x={x:5d} y={y:5d} {ww:5d}x{hh:<5d} "
              f"min={wd.minimumSizeHint().width()}x{wd.minimumSizeHint().height()}")
    print("  splits body", w.split_body.sizes(), "main", w.split_main.sizes(),
          "lists", w.split_lists.sizes())
    # nenhum widget visivel fora da janela
    fora = []
    for wd in w.findChildren(QWidget):
        if not wd.isVisible() or wd.width() == 0:
            continue
        x, y, ww, hh = rect(wd)
        if x < -1 or y < -1 or x + ww > w.width() + 1 or y + hh > w.height() + 1:
            fora.append(type(wd).__name__)
    if fora:
        falhas.append(f"{tag}: widgets fora da janela: {fora[:8]}")
    # botoes nao podem estar espremidos abaixo do minimo (texto cortado)
    for nome in ("btn_open", "btn_folder", "btn_refresh", "btn_change",
                 "btn_mp3_prev", "btn_mp3_play", "btn_mp3_next",
                 "btn_mp3_loop", "btn_convert", "btn_dl", "btn_cancel"):
        b = getattr(w, nome)
        if b.width() < b.minimumSizeHint().width() - 2:
            falhas.append(f"{tag}: {nome} {b.width()}px < minimo "
                          f"{b.minimumSizeHint().width()}px")
    # colunas da direita cabem no painel alocado
    if w.split_lists.width() < w.split_lists.minimumSizeHint().width() - 2:
        falhas.append(f"{tag}: split_lists {w.split_lists.width()}px < minimo "
                      f"{w.split_lists.minimumSizeHint().width()}px")
    # logo inteiro dentro do rotulo
    pix = w.logo_lbl.pixmap()
    if pix is None or pix.isNull():
        falhas.append(f"{tag}: logo sem pixmap")
    elif pix.width() > w.logo_lbl.width() or pix.height() > w.logo_lbl.height():
        falhas.append(f"{tag}: logo {pix.width()}x{pix.height()} maior que "
                      f"rotulo {w.logo_lbl.width()}x{w.logo_lbl.height()}")
    # rodape de progresso visivel dentro da janela
    for nome in ("lbl_prog", "progress"):
        x, y, ww, hh = rect(getattr(w, nome))
        if y + hh > w.height() + 1:
            falhas.append(f"{tag}: {nome} fora da janela")
    for nome in ("list", "list_mp3", "log"):
        hb = getattr(w, nome).horizontalScrollBar()
        if hb.isVisible() and hb.maximum() > 0:
            falhas.append(f"{tag}: scrollbar horizontal em {nome}")


w.show()
pump()
# estado principal no Mac: maximizada ocupando a tela (1440x900 logico;
# area util com barra de menu ~1440x855)
for tamanho in ((1440, 855), (1440, 900), (1280, 800), (1024, 640), (1440, 855)):
    w.resize(*tamanho)
    checar(f"maximizada/resize {tamanho}")

# fonte maior (substituicao de fonte no Mac)
w.setStyleSheet(M.STYLE.replace("font-size: 13px", "font-size: 16px"))
w.resize(1440, 855)
checar("fonte 16px 1440x855")

print("\n" + ("FALHAS:\n- " + "\n- ".join(falhas) if falhas else "LAYOUT OK"))
sys.exit(1 if falhas else 0)
