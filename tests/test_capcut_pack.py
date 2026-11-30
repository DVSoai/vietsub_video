"""Kiểm tra Gói CapCut (app/capcut_pack.py): phụ đề giãn theo tốc độ, video đã che, nhạc nền, giọng đọc đúng thời điểm.

Chạy: python tests/run_check.py tests/test_capcut_pack.py
VieNeu được thay bằng bản giả (mỗi câu = 1 giây tiếng bíp) để kiểm tra phần ghép giọng mà không cần cài model."""
import os
import subprocess
import sys
import tempfile
import types
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ---- VieNeu giả: trả 1 giây tiếng bíp cho mỗi câu
fake = types.ModuleType("vieneu")


class Vieneu:
    sample_rate = 24000

    def list_preset_voices(self):
        return [("Nữ miền Bắc", "nu_bac"), ("Nam miền Nam", "nam_nam")]

    def infer(self, text, voice=None):
        t = np.arange(self.sample_rate, dtype=np.float32) / self.sample_rate
        return (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)


fake.Vieneu = Vieneu
sys.modules["vieneu"] = fake

from app import capcut_pack  # noqa: E402
from app.capcut_pack import MissingDeps, build_pack  # noqa: E402
from app.render import probe  # noqa: E402
from app.transcribe import ffmpeg_exe  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("[PASS] " if ok else "[FAIL] ") + name + ("" if ok else f" — {detail}"))


tmp = Path(tempfile.mkdtemp(prefix="capcut_pack_"))
video = tmp / "tap1.mp4"
subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=15",
                "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=44100", "-t", "20", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)], check=True, timeout=120)
vi = tmp / "tap1.vi.srt"
vi.write_text("1\n00:00:02,000 --> 00:00:04,000\nCâu một\n\n"
              "2\n00:00:08,000 --> 00:00:10,000\nCâu hai\n\n"
              "3\n00:00:14,000 --> 00:00:16,000\nCâu ba\n", encoding="utf-8")


def wav_info(p):
    with wave.open(str(p)) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch)[:, 0].astype(np.float32) / 32767
    return sr, a


def energy(a, sr, t0, t1):
    seg = a[int(t0 * sr):int(t1 * sr)]
    return float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0


# P1–P3: tốc độ 0.8, có video đã che, giọng VieNeu (giả)
out = tmp / "goi"
logs = []
try:
    r = build_pack(str(video), str(vi), str(out), speed=0.8, make_video=True, voice="", log=logs.append)
    err = ""
except Exception as e:  # noqa: BLE001
    r, err = None, repr(e)
srt_txt = (out / "tap1.vi.srt").read_text(encoding="utf-8-sig") if r else ""
check("P1 Phụ đề giãn theo tốc độ 0.8 (2s→2.5s, 8s→10s, 14s→17.5s)",
      r and "00:00:02,500 --> 00:00:05,000" in srt_txt and "00:00:10,000 --> 00:00:12,500" in srt_txt
      and "00:00:17,500 --> 00:00:20,000" in srt_txt, err or srt_txt[:200])
vd = probe(r["files"]["video"])["duration"] if r else 0
check("P2 Video đã che dài 20s / 0.8 ≈ 25s, chưa in phụ đề (gói có .capcut.mp4)",
      r and abs(vd - 25) < 0.8 and r["files"]["video"].endswith(".capcut.mp4"), f"{vd} {err}")
if r and r.get("files", {}).get("voice"):
    sr, a = wav_info(r["files"]["voice"])
    dur = len(a) / sr
    on = [energy(a, sr, s + 0.1, s + 0.8) for s in (2.5, 10.0, 17.5)]
    off = [energy(a, sr, 4.0, 9.5), energy(a, sr, 12.0, 17.0)]
    ok = abs(dur - 25) < 0.8 and min(on) > 0.1 and max(off) < 0.01
    check("P3 giong_viet.wav dài bằng video, mỗi câu nằm đúng thời điểm đã giãn, giữa các câu im lặng", ok,
          f"dài={dur:.2f}s có tiếng={on} im lặng={off}")
else:
    check("P3 giong_viet.wav dài bằng video, mỗi câu nằm đúng thời điểm đã giãn", False, err or str(r))

guide = (out / "HUONG_DAN.txt").read_text(encoding="utf-8-sig") if r else ""
check("P4 HUONG_DAN.txt chỉ đúng file trong gói (video đã che, phụ đề, giọng)",
      "tap1.capcut.mp4" in guide and "tap1.vi.srt" in guide and "giong_viet.wav" in guide, guide[:300])

# P5: không xuất video, dùng giọng CapCut Pro -> hướng dẫn nhắc chỉnh tốc độ và Text to speech
out2 = tmp / "goi2"
r2 = build_pack(str(video), str(vi), str(out2), speed=0.8, make_video=False, voice=None, log=logs.append)
g2 = (out2 / "HUONG_DAN.txt").read_text(encoding="utf-8-sig")
check("P5 Không xuất video + giọng CapCut: chỉ có phụ đề + hướng dẫn (nhắc Tốc độ 0.8x và Text to speech)",
      set(r2["files"]) == {"srt", "guide"} and "0.8x" in g2 and "Text to speech" in g2, f"{r2['files']} {g2[:200]}")

# P6: nhạc nền dùng lại bản tab Lồng tiếng đã tách, đổi tốc độ theo video (không cần onnxruntime)
wd = tmp / "tap1_long_tieng"
wd.mkdir()
subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000",
                "-t", "20", "-ac", "2", str(wd / "instrumental.wav")], check=True, timeout=60)
r3 = build_pack(str(video), str(vi), str(tmp / "goi3"), speed=0.8, make_video=False, bgm=True, log=logs.append)
sr, a = wav_info(r3["files"]["bgm"])
check("P6 Nhạc nền dùng lại instrumental.wav đã tách, giãn theo tốc độ (20s → 25s)", abs(len(a) / sr - 25) < 0.8,
      f"{len(a) / sr:.2f}s")

# P7: thiếu thư viện tách giọng -> MissingDeps (CLI trả mã 3)
(wd / "instrumental.wav").unlink()
saved = sys.modules.get("onnxruntime")
sys.modules["onnxruntime"] = None                      # giả lập chưa cài
try:
    build_pack(str(video), str(vi), str(tmp / "goi4"), make_video=False, bgm=True, log=logs.append)
    m = ""
except MissingDeps as e:
    m = str(e)
finally:
    if saved is not None:
        sys.modules["onnxruntime"] = saved
    else:
        sys.modules.pop("onnxruntime", None)
check("P7 Chưa cài tách giọng: báo rõ cần chạy cai_long_tieng_*.bat", "cai_long_tieng" in m, m)

# P8: tham số sai
try:
    build_pack(str(video), str(vi), str(tmp / "goi5"), speed=3, make_video=False)
    bad = False
except ValueError:
    bad = True
check("P8 Tốc độ ngoài 0.5–2.0 bị từ chối", bad)

# P9: hộp thoại Gói CapCut trong app (Qt offscreen)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
from app.capcut_dialog import PackDialog  # noqa: E402
qapp = QApplication.instance() or QApplication([])
d = PackDialog(None, {"speed": 0.8, "voice": "", "voice_speed": 1.2, "bgm": True})
o = d.options()
d2 = PackDialog(None, {})
check("P9 Hộp thoại Gói CapCut nhớ lựa chọn (0.8, VieNeu 120%, nhạc nền) và mặc định dùng giọng CapCut Pro",
      o == {"speed": 0.8, "make_video": True, "bgm": True, "voice": "", "voice_speed": 1.2}
      and d2.options()["voice"] is None and not d2.sp_vspeed.isEnabled(), f"{o} {d2.options()}")

print(f"{sum(results)}/{len(results)} PASS")
sys.stdout.flush()
os._exit(0 if all(results) else 1)
