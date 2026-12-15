#!/usr/bin/env python3
"""Testes headless v1.1.0: parser, worker download local, conversão, UI."""
import os, sys, time, threading, http.server, pathlib
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["HOME"] = "/tmp/amd-test-home"
pathlib.Path("/tmp/amd-test-home").mkdir(exist_ok=True)
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import A_Media_Download as amd
from PySide6.QtWidgets import QApplication

fails = []
def check(name, cond, extra=""):
    print(("OK  " if cond else "FALHOU ") + name + (f" | {extra}" if extra else ""))
    if not cond:
        fails.append(name)

# ---------- parser ----------
d = amd.parse_ytdlp_line("AMD_PROG|5242880|10485760|NA|2097152|3|NA|NA")
check("template pct", d and abs(d["pct"] - 50.0) < 0.01 and d["speed"] == 2097152 and d["eta"] == 3, str(d))
d = amd.parse_ytdlp_line("AMD_PROG|1048576|NA|NA|NA|NA|3|10")
check("template sem total = indeterminado", d and d["pct"] is None and d["frag_i"] == 3 and d["frag_n"] == 10, str(d))
d = amd.parse_ytdlp_line("[download]  45.3% of   27.34MiB at    2.10MiB/s ETA 00:07 (frag 3/10)")
check("clássico", d and abs(d["pct"] - 45.3) < 0.01 and d["eta"] == 7 and d["frag_n"] == 10, str(d))
d = amd.parse_ytdlp_line("[download] Downloading item 3 of 10")
check("playlist item", d and d["item_i"] == 3 and d["item_n"] == 10, str(d))
d = amd.parse_ytdlp_line("AMD_PP|started|Merger")
check("merge", d and d["phase"] == "pos" and "Juntando" in d["msg"], str(d))
d = amd.parse_ytdlp_line("AMD_PP|started|ExtractAudio")
check("extract mp3", d and "MP3" in d["msg"], str(d))
check("linha comum ignorada", amd.parse_ytdlp_line("[youtube] abc: Downloading webpage") is None)
check("fmt_bytes", amd.fmt_bytes(27.34 * 1024**2) == "27,3 MB", amd.fmt_bytes(27.34 * 1024**2))
check("fmt_clock", amd.fmt_clock(65) == "01:05" and amd.fmt_clock(3725) == "1:02:05")
check("ffmpeg_location renomeado",
      amd.ffmpeg_location_arg("/x/ffmpeg-win-x86_64-v7.1.exe").endswith("ffmpeg-win-x86_64-v7.1.exe"))
check("ffmpeg_location normal", amd.ffmpeg_location_arg("/usr/bin/ffmpeg") == "/usr/bin")

# ---------- download real (arquivo local, servidor lento) ----------
work = pathlib.Path("/tmp/amd-test"); work.mkdir(exist_ok=True)
src = work / "video.mp4"
if not src.exists() or src.stat().st_size != 40_000_000:
    src.write_bytes(os.urandom(40_000_000))
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = src.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            for i in range(0, len(data), 262144):
                self.wfile.write(data[i:i+262144]); self.wfile.flush(); time.sleep(0.04)
        except Exception:
            pass
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 8941), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

app = QApplication(sys.argv)
events = []
out = work / "downloads"; out.mkdir(exist_ok=True)
for f in out.glob("*"): f.unlink()
w = amd.DownloadWorker("http://127.0.0.1:8941/video.mp4", str(out), "best")
w.progress_detail.connect(lambda d: events.append((time.monotonic(), dict(d))))
done = {}
w.finished_ok.connect(lambda p: done.setdefault("ok", p))
w.failed.connect(lambda e: done.setdefault("err", e))
t0 = time.monotonic(); w.start()
while w.isRunning() and time.monotonic() - t0 < 60:
    app.processEvents(); time.sleep(0.02)
app.processEvents()
pcts = [d["pct"] for _, d in events if d.get("pct") is not None]
mid = [p for p in pcts if 5 < p < 95]
check("download local concluiu", "ok" in done, str(done))
check("progresso contínuo (não 1%->100%)", len(mid) >= 10, f"{len(pcts)} eventos, meio={len(mid)}, amostra={[round(p) for p in pcts[::max(1,len(pcts)//8)]]}")
check("progresso monotônico", all(b >= a - 0.01 for a, b in zip(pcts, pcts[1:])))
spd = [d for _, d in events if d.get("speed")]
check("velocidade presente", len(spd) >= 5)
eta = [d for _, d in events if d.get("eta") is not None]
check("ETA presente", len(eta) >= 5)

# ---------- conversão MP3 local ----------
wav = work / "tom.wav"
os.system(f"ffmpeg -y -v error -f lavfi -i anoisesrc=d=600:c=pink:duration=600 {wav}")
cev = []
cw = amd.ConvertWorker(str(wav), str(out))
cw.progress_detail.connect(lambda d: cev.append(dict(d)))
cdone = {}
cw.finished_ok.connect(lambda p: cdone.setdefault("ok", p))
cw.failed.connect(lambda e: cdone.setdefault("err", e))
t0 = time.monotonic(); cw.start()
while cw.isRunning() and time.monotonic() - t0 < 60:
    app.processEvents(); time.sleep(0.02)
app.processEvents()
cpcts = [d["pct"] for d in cev if d.get("pct") is not None]
check("conversão MP3 concluiu", "ok" in cdone and pathlib.Path(cdone.get("ok", "")).suffix == ".mp3", str(cdone))
check("conversão com % real", len(cpcts) >= 3 and max(cpcts) > 50, f"pcts={[round(p) for p in cpcts]}")

# ---------- UI offscreen ----------
for (W, Hh) in [(1440, 900), (1024, 640)]:
    win = amd.MainWindow()
    win.resize(W, Hh); win.show(); app.processEvents()
    pix = win.logo_lbl.pixmap()
    check(f"logo no topo {W}x{Hh}", pix is not None and not pix.isNull() and win.logo_lbl.y() < 60,
          f"pix={pix.width() if pix else 0}x{pix.height() if pix else 0} y={win.logo_lbl.y()}")
    check(f"título com versão {W}x{Hh}", "1.1.0" in win.windowTitle(), win.windowTitle())
    win._prog_start("Preparando download (lendo o link)…")
    win._on_prog_detail({"phase": "baixando", "pct": 45.3, "downloaded": 12.4*1024**2,
                         "total": 27.3*1024**2, "speed": 2.1*1024**2, "eta": 42,
                         "parte_i": 1, "parte_n": 2, "msg": "Baixando…"})
    app.processEvents()
    txt = win.lbl_prog.text()
    check(f"rodapé marcadores {W}x{Hh}",
          all(k in txt for k in ("45,3%", "12,4 MB", "27,3 MB", "MB/s", "decorrido", "restante", "parte 1 de 2")), txt)
    check(f"barra % visível {W}x{Hh}", win.progress.value() == 453 and "45,3%" in win.progress.format(),
          f"val={win.progress.value()} fmt={win.progress.format()}")
    e1 = win.lbl_prog.text()
    time.sleep(1.2); app.processEvents()
    check(f"contador decorrido anda {W}x{Hh}", win.lbl_prog.text() != e1, win.lbl_prog.text())
    win._prog_stop("✅ Download concluído", 100.0)
    check(f"rodapé final {W}x{Hh}", "tempo total" in win.lbl_prog.text(), win.lbl_prog.text())
    win.close(); app.processEvents()

srv.shutdown()
print("\nRESULTADO:", "TODOS OK" if not fails else f"FALHAS: {fails}")
sys.exit(1 if fails else 0)
