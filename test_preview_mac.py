#!/usr/bin/env python3
"""Testes do preview no Mac (proxy + apresentacao por frames) — venv do projeto.
Gera arquivos reais com o ffmpeg do sistema: MP4 H.264, MP4 VP9, WebM VP9,
MKV H.264, MP4 HEVC, MP4 H.264 10-bit, MP3; confere probe (codec/perfil/
pix_fmt) + preview_needs_proxy(darwin) estrito da v1.2.0, o comando do
proxy, gera um proxy de verdade e prova a APRESENTACAO: frame extraido do
video desenhado no FrameWidget com luminancia medida nao-preta, e o
PvwPlayer contando frames via _on_video_frame/QVideoFrame."""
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
    # (arquivo, args ffmpeg, proxy esperado no Mac)
    ("h264.mp4",    ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], False),
    ("vp9.mp4",     ["-c:v","libvpx-vp9","-b:v","400k","-c:a","aac"], True),
    ("vp9.webm",    ["-c:v","libvpx-vp9","-b:v","400k","-c:a","libopus"], True),
    ("h264.mkv",    ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], True),
    # HEVC em MP4: tag hev1 do merge e recusada em silencio pelo
    # AVFoundation (som toca, imagem nao) -> proxy sempre
    ("hevc.mp4",    ["-c:v","libx265","-pix_fmt","yuv420p","-c:a","aac"], True),
    # H.264 10-bit: AVFoundation nao decodifica -> proxy
    ("h26410.mp4",  ["-c:v","libx264","-profile:v","high10",
                     "-pix_fmt","yuv420p10le","-c:a","aac"], True),
    ("audio.mp3",   ["-vn","-c:a","libmp3lame"], False),
]
for name, args, esperado in casos:
    path = gen(name, args)
    probe = app.probe_media(path)
    got = app.preview_needs_proxy(path, probe, platform="darwin")
    win = app.preview_needs_proxy(path, probe, platform="win32")
    print(f"{name}: probe={probe} proxy_mac={got} (esperado {esperado}) proxy_win={win}")
    assert got is esperado, name
    assert win is esperado, "Windows v1.2.1 = mesma protecao do Mac"

# probe que falhou (codec desconhecido) nao e prova: video -> proxy,
# audio puro conhecido -> direto
vazio = app.parse_ffmpeg_probe("")
assert app.preview_needs_proxy("video.mp4", vazio, platform="darwin") is True
assert app.preview_needs_proxy("musica.mp3", vazio, platform="darwin") is False
# MP4 com VP9 dentro e audio AAC (o caso do Alan): proxy, nao direto
assert app.preview_needs_proxy(
    "baixado.mp4", {"video": "vp9", "audio": "aac", "pix_fmt": "yuv420p"},
    platform="darwin") is True
print("decisao estrita OK")

# comando do proxy: H.264 High yuv420p avc1 + AAC + faststart
cmd = app.proxy_ffmpeg_cmd(ff, "entrada.webm", "saida.mp4")
juntos = " ".join(cmd)
for trecho in ("libx264", "-profile:v high", "-pix_fmt yuv420p",
               "-tag:v avc1", "-c:a aac", "+faststart", "fps=30"):
    assert trecho in juntos, (trecho, juntos)
print("comando do proxy OK:", juntos)

# proxy de verdade a partir do WebM
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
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
assert probe["pix_fmt"] == "yuv420p", probe
assert app.preview_needs_proxy(res["done"], probe, platform="darwin") is False

# ---- apresentacao provada: frame real do video no FrameWidget ----
frame_png = tmp / "frame.png"
r = subprocess.run([ff, "-hide_banner", "-nostdin", "-y", "-ss", "0.5",
                    "-i", res["done"], "-frames:v", "1", str(frame_png)],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-400:]
img = QImage(str(frame_png))
assert not img.isNull(), "frame extraido nulo"
lum = app.image_mean_luminance(img)
print(f"frame extraido {img.width()}x{img.height()} luminancia={lum:.3f}")
assert lum > 0.05, "frame deveria ter imagem, nao preto"

host = QWidget()
host.resize(640, 360)
player = app.PvwPlayer(host)
# forca a rota de frames (na VM nao e darwin) para provar o caminho
player._frame_widget = app.FrameWidget(host)
host.layout().addWidget(player._frame_widget) if host.layout() else None
player._frame_widget.resize(640, 360)
player._frame_widget.show()
player.reset_frame_stats()
for _ in range(5):
    player._on_video_frame(QVideoFrame(img))
qt.processEvents()
print(f"frames recebidos={player.frames_received} tamanho={player.frame_size} "
      f"lum={player.frame_luminance:.3f}")
assert player.frames_received == 5
assert player.frame_size == (img.width(), img.height())
assert player.frame_luminance > 0.05
# o que esta desenhado no widget nao e preto (grab do apresentado)
shot = player._frame_widget.grab().toImage()
lum_shot = app.image_mean_luminance(shot)
print(f"widget apresentado {shot.width()}x{shot.height()} luminancia={lum_shot:.3f}")
assert lum_shot > 0.05, "apresentado no widget esta preto"
# pausado mantem o ultimo frame; stop limpa
assert player._frame_widget.has_image()
player.reset_frame_stats()
assert not player._frame_widget.has_image()
print("TODOS OK")
