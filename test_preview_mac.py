#!/usr/bin/env python3
"""Testes da decisao de preview no Mac (proxy) — rodar com o venv do projeto.
Gera arquivos reais com o ffmpeg do sistema: MP4 H.264, MP4 VP9, WebM VP9,
MKV H.264, MP3; confere probe + preview_needs_proxy(darwin) e gera um
proxy de verdade a partir do WebM, conferindo que sai H.264/AAC."""
import os, subprocess, sys, tempfile
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent))
import A_Media_Download as app

tmp = Path(tempfile.mkdtemp(prefix="pvw-test-"))
ff = app.find_ffmpeg_cmd(); assert ff, "ffmpeg nao encontrado"
def gen(name, args):
    out = tmp / name
    r = subprocess.run([ff, "-hide_banner", "-nostdin", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-shortest", *args, str(out)], capture_output=True, text=True)
    assert r.returncode == 0, (name, r.stderr[-400:])
    return str(out)

casos = [
    ("h264.mp4",  ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], False),
    ("vp9.mp4",   ["-c:v","libvpx-vp9","-b:v","400k","-c:a","aac"], True),
    ("vp9.webm",  ["-c:v","libvpx-vp9","-b:v","400k","-c:a","libopus"], True),
    ("h264.mkv",  ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], True),
    ("audio.mp3", ["-vn","-c:a","libmp3lame"], False),
]
for name, args, esperado in casos:
    path = gen(name, args)
    probe = app.probe_media(path)
    got = app.preview_needs_proxy(path, probe, platform="darwin")
    win = app.preview_needs_proxy(path, probe, platform="win32")
    print(f"{name}: probe={probe} proxy_mac={got} (esperado {esperado}) proxy_win={win}")
    assert got is esperado, name
    assert win is False, "Windows nao pode mudar"

# proxy de verdade a partir do WebM
from PySide6.QtWidgets import QApplication
qt = QApplication([])
src = str(tmp / "vp9.webm")
dst = tmp / "cache" / "proxy.mp4"
res = {}
w = app.PreviewProxyWorker(src, dst, app.probe_media(src)["duration"])
w.done.connect(lambda o, p: res.update(done=p))
w.failed.connect(lambda o, e: res.update(failed=e))
w.start(); assert w.wait(60000), "proxy timeout"
qt.processEvents()
assert "done" in res, res
probe = app.probe_media(res["done"])
print("proxy gerado:", res["done"], probe)
assert probe["video"] == "h264" and probe["audio"] == "aac"
assert app.preview_needs_proxy(res["done"], probe, platform="darwin") is False
print("TODOS OK")
