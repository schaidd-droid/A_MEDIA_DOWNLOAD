#!/usr/bin/env python3
"""Testes v1.2.1: preview Windows = mesma protecao do Mac v1.2.0.

Relato 2026-12-26: notebook Windows, YouTube nao aparece no PVW,
Instagram/TikTok aparecem (H.264). Gera arquivos reais VP9/AV1/HEVC/
H.264/H.264-10bit/WebM/MP3, confere probe + preview_needs_proxy em
win32 E darwin (direto so H.264 8-bit 4:2:0 confirmado), gera proxy
real de VP9 e AV1, prova apresentacao por frames (luminancia) e o
seletor de download (H.264 por faixa, sem rebaixar resolucao)."""
import os, subprocess, sys, tempfile
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent))
import A_Media_Download as app

assert app.APP_VERSION == "1.2.1", app.APP_VERSION
tmp = Path(tempfile.mkdtemp(prefix="pvw-win-test-"))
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
    ("h264.mp4",   ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], False),
    ("vp9.mp4",    ["-c:v","libvpx-vp9","-b:v","400k","-c:a","aac"], True),
    ("av1.mp4",    ["-c:v","libsvtav1","-preset","10","-c:a","aac"], True),
    ("hevc.mp4",   ["-c:v","libx265","-pix_fmt","yuv420p","-c:a","aac"], True),
    ("h26410.mp4", ["-c:v","libx264","-profile:v","high10",
                    "-pix_fmt","yuv420p10le","-c:a","aac"], True),
    ("vp9.webm",   ["-c:v","libvpx-vp9","-b:v","400k","-c:a","libopus"], True),
    ("h264.mkv",   ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], True),
    ("audio.mp3",  ["-vn","-c:a","libmp3lame"], False),
]
paths = {}
for name, args, esperado in casos:
    path = gen(name, args); paths[name] = path
    probe = app.probe_media(path)
    for plat in ("win32", "darwin"):
        got = app.preview_needs_proxy(path, probe, platform=plat)
        print(f"{name} [{plat}]: codec={probe['video']} pix={probe['pix_fmt']} "
              f"proxy={got} (esperado {esperado})")
        assert got is esperado, (name, plat, probe)
assert app.preview_frames_platform("win32") and app.preview_frames_platform("darwin")
assert not app.preview_frames_platform("linux")
# probe falhou / pix_fmt desconhecido: nao e prova -> proxy; audio puro -> direto
vazio = app.parse_ffmpeg_probe("")
assert app.preview_needs_proxy("v.mp4", vazio, platform="win32") is True
assert app.preview_needs_proxy("m.mp3", vazio, platform="win32") is False
assert app.preview_needs_proxy(
    "v.mp4", {"video": "h264", "audio": "aac", "pix_fmt": None},
    platform="win32") is True
print("decisao estrita win32/darwin OK")

# seletor de download: H.264 por faixa, sem rebaixar
fmt, sort, audio = app.download_format("best", "https://youtube.com/watch?v=x")
assert fmt.index("avc1][height>=2160]") < fmt.index("bv*[height>=2160]"), fmt
assert "height>=1080" in fmt and not audio
fmt1080, _, _ = app.download_format("1080", "https://youtube.com/watch?v=x")
assert fmt1080.index("avc1][height>=1080]") < fmt1080.index("bv*[height>=1080]")
assert "[height<=1080]" in fmt1080
fmtig, _, _ = app.download_format("best", "https://instagram.com/reel/x")
assert fmtig == "best[vcodec^=avc1]/best", fmtig
fmttt, sorttt, _ = app.download_format("best", "https://tiktok.com/@x/video/1")
assert fmttt == "best" and sorttt is None
assert app.download_format("audio", "https://youtube.com/watch?v=x")[2] is True
print("seletor download OK:", fmt[:90], "...")

# proxy real de VP9 e AV1 -> H.264 High yuv420p avc1 + AAC, direto depois
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
qt = QApplication([])
for src_name in ("vp9.mp4", "av1.mp4"):
    dst = tmp / f"proxy-{src_name}"
    res = {}
    w = app.PreviewProxyWorker(paths[src_name], dst,
                               app.probe_media(paths[src_name])["duration"])
    w.done.connect(lambda o, p: res.update(done=p))
    w.failed.connect(lambda o, e: res.update(failed=e))
    w.start(); assert w.wait(60000), "proxy timeout"
    qt.processEvents()
    assert "done" in res, res
    probe = app.probe_media(res["done"])
    print(f"proxy de {src_name}:", probe)
    assert probe["video"] == "h264" and probe["audio"] == "aac"
    assert probe["pix_fmt"] == "yuv420p" and probe["tag"] == "avc1", probe
    assert app.preview_needs_proxy(res["done"], probe, platform="win32") is False

# apresentacao: frame real do proxy desenhado no FrameWidget, nao preto
frame_png = tmp / "frame.png"
r = subprocess.run([ff, "-hide_banner", "-nostdin", "-y", "-ss", "0.5",
                    "-i", str(tmp / "proxy-vp9.mp4"), "-frames:v", "1",
                    str(frame_png)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-400:]
img = QImage(str(frame_png)); assert not img.isNull()
lum = app.image_mean_luminance(img)
print(f"frame {img.width()}x{img.height()} luminancia={lum:.3f}")
assert lum > 0.05
host = QWidget(); host.resize(640, 360)
player = app.PvwPlayer(host)
player._frame_widget = app.FrameWidget(host)
player._frame_widget.resize(640, 360); player._frame_widget.show()
player.reset_frame_stats()
for _ in range(5):
    player._on_video_frame(QVideoFrame(img))
qt.processEvents()
assert player.frames_received == 5 and player.frame_luminance > 0.05
shot = player._frame_widget.grab().toImage()
assert app.image_mean_luminance(shot) > 0.05
print(f"frames={player.frames_received} lum={player.frame_luminance:.3f} "
      f"widget lum={app.image_mean_luminance(shot):.3f}")
print("TODOS OK")
