"""Kiểm tra `python -m app.cli` (engine chạy không giao diện cho dashboard).

Chạy: python tests/run_check.py tests/test_cli.py
Dùng server AI giả (chuẩn OpenAI) trên cổng ngẫu nhiên và thư mục data tạm — không đụng data/settings.json thật."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET = "k-secret-123"
STATE = {"delay": 0.0, "calls": 0, "first429": True}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj, headers=None):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send(200, {"data": [{"id": "mock"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        time.sleep(STATE["delay"])
        STATE["calls"] += 1
        if STATE["first429"]:                       # 1 lần 429 để chắc engine thử lại được
            STATE["first429"] = False
            return self._send(429, {"error": {"message": "rate limited"}}, {"retry-after": "0.1"})
        sys_msg = next((m["content"] for m in body["messages"] if m.get("role") == "system"), "")
        STATE.setdefault("systems", []).append(sys_msg)
        if sys_msg.startswith("TEST-ASK"):
            return self._send(200, {"choices": [{"message": {"content": "<think>nghĩ</think>Trả lời: " + body["messages"][-1]["content"]}}]})
        if "biên tập viên kênh YouTube" in sys_msg:            # lệnh suggest: trả JSON gợi ý
            STATE["suggest_user"] = body["messages"][-1]["content"]
            sug = {"titles": ["Bái Sư Tôn Tuyệt Sắc, Ta Vô Địch Từ Ngày Đầu", "Quý Bạch Tới Rồi, Cả Tông Môn Run Sợ"],
                   "description": "Quý Bạch trở về… Đăng ký kênh để xem tập mới!", "hashtags": ["tutien", "#vietsub"],
                   "thumbnail_text": ["QUÝ BẠCH\\nTỚI RỒI"], "thumbnail_prompt": "16:9 donghua style, young cultivator",
                   "thumbnail_prompt_vi": "Nam chính đứng giữa", "characters": [{"name": "Quý Bạch", "role": "nam chính"}],
                   "genres": ["tu tiên"], "motifs": ["su_ton", "Hệ thống", "khong_co"]}
            return self._send(200, {"choices": [{"message": {"content": "```json\n" + json.dumps(sug, ensure_ascii=False) + "\n```"}}]})
        user = body["messages"][-1]["content"]
        start = user.find("{")
        items = json.loads(user[start:user.rfind("}") + 1]) if start >= 0 else {}
        out = {}
        for k, v in items.items():
            text = v if isinstance(v, str) else str(v)
            out[k] = "Kỷ Bạch tới rồi" if "季白" in text else f"Câu dịch {k}"
        self._send(200, {"choices": [{"message": {"content": "```json\n" + json.dumps(out, ensure_ascii=False) + "\n```"}}]})


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}/v1"

tmp = Path(tempfile.mkdtemp(prefix="vs_cli_"))
data = tmp / "data"
data.mkdir()
CUSTOM = "Tùy chỉnh (chuẩn OpenAI)"
cfg = {"provider": CUSTOM, "threads": 2, "batch": 10, "source": "Tiếng Trung", "target": "Tiếng Việt",
       "per_provider": {CUSTOM: {"keys": SECRET, "model": "mock", "base_url": BASE, "enabled": True}}}
(data / "settings.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
(data / "empty.json").write_text("{}", encoding="utf-8")

film = tmp / "phim"
film.mkdir()
zh = film / "tap1.zh.srt"
zh.write_text("1\n00:00:01,000 --> 00:00:03,000\n季白来了\n\n"
              "2\n00:00:03,500 --> 00:00:05,000\n你好\n\n"
              "3\n00:00:05,500 --> 00:00:07,000\n走吧\n", encoding="utf-8")
(film / "sua_ten.json").write_text(json.dumps({"fix": [{"wrong": "Kỷ Bạch", "right": "Quý Bạch"}]}, ensure_ascii=False),
                                   encoding="utf-8")

ENV = dict(os.environ, VIETSUB_DATA=str(data), PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen")


def cli(*args, config=None, timeout=120, popen=False, env=None):
    cmd = [sys.executable, "-m", "app.cli", "--config", str(config or data / "settings.json"), *args]
    if popen:
        return subprocess.Popen(cmd, cwd=ROOT, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8")
    p = subprocess.run(cmd, cwd=ROOT, env={**ENV, **(env or {})}, capture_output=True, text=True, encoding="utf-8",
                       timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def records(stdout: str):
    return [json.loads(l) for l in stdout.splitlines() if l.strip()]


def result(stdout: str):
    r = [x for x in records(stdout) if x["type"] == "result"]
    return r[-1]["data"] if r else None


results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("[PASS] " if ok else "[FAIL] ") + name + ("" if ok else f" — {detail}"))


# C1 info: chạy được, không lộ key
code, so, se = cli("info")
info = result(so)
check("C1 info thoát 0 và thấy nguồn AI", code == 0 and info and info["providers"][0]["name"] == CUSTOM, so + se)
check("C1b info không in API key", SECRET not in so and SECRET not in se)

# C2 dịch .zh.srt -> .vi.srt (có 1 lần 429 giữa chừng)
code, so, se = cli("translate", str(zh))
r = result(so)
vi = film / "tap1.vi.srt"
try:
    all_json = all(isinstance(x, dict) and "type" in x for x in records(so))
except ValueError:
    all_json = False
check("C2 translate thoát 0, ra .vi.srt đủ 3 câu", code == 0 and r and r["cues"] == 3 and vi.exists(), so[-800:] + se[-800:])
check("C2b stdout chỉ toàn JSON Lines", all_json, so[:400])
check("C2c có thử lại sau 429", STATE["calls"] >= 2, str(STATE))

# C2e --prompt là đường dẫn đầy đủ: nội dung file (bỏ dòng #) vào hướng dẫn gửi AI
pf = tmp / "prompt_dashboard.txt"
pf.write_text("# ghi chú không gửi\nXưng hô huynh muội, giữ tên Hán Việt\n", encoding="utf-8")
z2 = film / "tap2.zh.srt"
z2.write_text(zh.read_text(encoding="utf-8"), encoding="utf-8")
STATE["systems"] = []
code, so, se = cli("translate", str(z2), "--prompt", str(pf))
check("C2e translate --prompt <đường dẫn đầy đủ> gửi đúng nội dung prompt (bỏ dòng #)",
      code == 0 and any("Xưng hô huynh muội" in s for s in STATE["systems"])
      and not any("ghi chú không gửi" in s for s in STATE["systems"]), so[-300:])

# C3 check: thấy tên sai, --apply sửa file và giữ .bak
code, so, se = cli("check", str(vi))
r = result(so)
check("C3 check thấy tên sai Kỷ Bạch (chưa ghi file)", code == 0 and r and r["names_fixed"] and not r["names_fixed_applied"]
      and "Kỷ Bạch" in vi.read_text(encoding="utf-8-sig"), so + se)
code, so, se = cli("check", str(vi), "--apply")
r = result(so)
text = vi.read_text(encoding="utf-8-sig")
check("C3b --apply sửa thành Quý Bạch và giữ .bak", code == 0 and "Quý Bạch" in text and "Kỷ Bạch" not in text
      and Path(str(vi) + ".bak").exists() and r["count_match"] is True, so + se)

# C4 check báo lỗi / cảnh báo
bad = film / "tap2.vi.srt"
bad.write_text("1\n00:00:01,000 --> 00:00:02,000\n\n\n"
               "2\n00:00:02,000 --> 00:00:02,500\nCâu này dài quá trời đất ơi đọc không kịp đâu\n\n"
               "3\n00:00:03,000 --> 00:00:04,000\n还没翻译\n", encoding="utf-8")
code, so, se = cli("check", str(bad), "--fix-names", "")
r = result(so)
check("C4 check đếm lỗi (trống, còn chữ gốc) và cảnh báo (đọc nhanh)",
      code == 0 and r and r["errors"] >= 1 and r["warnings"] >= 1
      and any("còn chữ gốc" in x["reasons"] for x in r["items"]), so + se)

# C5 thiếu key -> mã 3
code, so, se = cli("translate", str(zh), config=data / "empty.json")
check("C5 không có key AI -> thoát 3", code == 3 and records(so)[-1]["type"] == "error", f"{code} {so}")

# C6 dừng êm bằng --stop-file -> mã 130
zh2 = film / "tap3.zh.srt"
zh2.write_text("".join(f"{i}\n00:00:{i:02d},000 --> 00:00:{i:02d},800\n你好{i}\n\n" for i in range(1, 40)), encoding="utf-8")
STATE["delay"] = 1.5
stopf = tmp / "stop.flag"
p = subprocess.Popen([sys.executable, "-m", "app.cli", "--config", str(data / "settings.json"), "--stop-file", str(stopf),
                      "translate", str(zh2), "--batch", "5", "--threads", "1"],
                     cwd=ROOT, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
time.sleep(4)
stopf.write_text("1")
try:
    so, se = p.communicate(timeout=60)
    code = p.returncode
except subprocess.TimeoutExpired:
    p.kill()
    so, se, code = "", "timeout", -1
STATE["delay"] = 0.0
check("C6 --stop-file dừng êm, thoát 130", code == 130 and records(so)[-1].get("stopped") is True, f"{code} {so[-500:]} {se[-500:]}")

# C7 sai tham số -> mã 2
code, so, se = cli("render")
check("C7 sai tham số -> thoát 2", code == 2, f"{code} {so}")

# C8 render: video 2 giây do ffmpeg tự tạo
try:
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    vid = film / "tap1.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x240:d=8",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "8", "-c:v", "libx264", "-c:a", "aac",
                    "-shortest", str(vid)], check=True, timeout=60)
    code, so, se = cli("render", str(vid), str(vi), timeout=180)
    r = result(so)
    check("C8 render ra .vietsub.mp4", code == 0 and r and Path(r["out"]).exists() and r["out"].endswith(".vietsub.mp4"),
          so[-800:] + se[-800:])
    code, so, se = cli("render", str(vid), str(vi))
    check("C8b không ghi đè file đã có khi thiếu --overwrite", code == 2, f"{code}")
except Exception as e:  # noqa: BLE001
    check("C8 render ra .vietsub.mp4", False, repr(e))
    check("C8b không ghi đè file đã có khi thiếu --overwrite", False, "bỏ qua")

# C9 gui vẫn import được Worker + đường dẫn từ gui (giữ tương thích)
code = subprocess.run([sys.executable, "-c", "from app.gui import Worker, output_path_for, source_srt_for, LANG_CODE;"
                       "from app.sub_editor import problems, MAX_CPS;"
                       "assert output_path_for('a/b.mp4','', 'Tiếng Việt').replace('\\\\','/').endswith('a/b.vi.srt')"],
                      cwd=ROOT, env=ENV, capture_output=True, text=True).returncode
check("C9 gui/sub_editor vẫn import tên cũ", code == 0)

# C10–C12 dò logo, ảnh xem thử, xuất có ghi đè (video nền nhiễu + logo đứng yên góc trên phải)
try:
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    lv = film / "logo.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "nullsrc=s=640x360:r=10,geq=lum='random(1)*255':cb=128:cr=128,"
                    "drawbox=x=520:y=20:w=90:h=40:color=white:t=4,drawbox=x=535:y=30:w=60:h=20:color=black:t=3",
                    "-t", "12", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(lv)], check=True, timeout=120)
    mylogo = film / "mylogo.png"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x2457D6:s=200x80",
                    "-frames:v", "1", str(mylogo)], check=True, timeout=60)
    code, so, se = cli("detect-logo", str(lv), "--samples", "16", timeout=180)
    r = result(so)
    reg = (r or {}).get("regions") or []
    hit = any(g["x_pct"] <= 81 and g["x_pct"] + g["w_pct"] >= 95 and g["y_pct"] <= 6 and g["y_pct"] + g["h_pct"] >= 16
              for g in reg)
    check("C10 detect-logo tìm ra vùng bao logo đứng yên ở góc trên phải", code == 0 and hit, so[-600:] + se[-300:])
    ov = film / "ov.json"
    ov.write_text(json.dumps({"cover": {"mode": "blur", "y_pct": 80, "h_pct": 12, "x_pct": 5},
                              "regions": reg or [{"x_pct": 78, "y_pct": 0, "w_pct": 20, "h_pct": 22}],
                              "logo": {"path": str(mylogo), "pos": "tl", "size": 14}}), encoding="utf-8")
    pdir = film / "prev"
    code, so, se = cli("preview", str(lv), "--sub", str(vi), "--overrides", str(ov), "--at", "3,7", "--out", str(pdir), timeout=180)
    r = result(so)
    files_ok = r and len(r["frames"]) == 2 and all(Path(f[k]).exists() for f in r["frames"] for k in ("raw", "before", "after"))
    check("C11 preview ra ảnh gốc / trước (khung) / sau, đúng logo và số vùng áp dụng",
          code == 0 and files_ok and r["applied"]["regions"] >= 1 and r["applied"]["logo"]["pos"] == "tl"
          and r["applied"]["cover"]["mode"] == "blur", so[-600:] + se[-300:])
    code, so, se = cli("render", str(lv), str(vi), "--overrides", str(ov), "--out", str(film / "logo.vietsub.mp4"), timeout=300)
    r = result(so)
    bad = film / "bad.json"
    bad.write_text(json.dumps({"logo": {"path": str(film / "khong-co.png")}}), encoding="utf-8")
    code2, so2, _ = cli("render", str(lv), str(vi), "--overrides", str(bad), "--out", str(film / "x.mp4"))
    check("C12 render dùng --overrides ra video; logo không tồn tại thì báo lỗi tham số (mã 2)",
          code == 0 and r and Path(r["out"]).exists() and code2 == 2, f"{code} {code2} {so[-400:]} {se[-300:]}")
except Exception as e:  # noqa: BLE001
    for n in ("C10", "C11", "C12"):
        check(f"{n} dò logo / xem thử / overrides", False, repr(e))

# C13 suggest: tiêu đề / mô tả / hashtag / prompt từ AI + khung hình đẹp đã che chữ gốc
try:
    sdir = film / "goi_y"
    code, so, se = cli("suggest", str(vi), "--video", str(film / "logo.mp4"), "--frames", "4", "--out", str(sdir),
                       "--examples", "10 Đồ Đệ Phản Bội Đều Đã Thành Đại Đế|Ngủ Say Vạn Năm", "--overrides", str(ov),
                       timeout=240)
    r = result(so)
    txt = (sdir / "tieu_de_mo_ta.txt").read_text(encoding="utf-8-sig") if (sdir / "tieu_de_mo_ta.txt").exists() else ""
    ok = (code == 0 and r and r["titles"][0].startswith("Bái Sư Tôn") and r["hashtags"][0] == "#tutien"
          and r["thumbnail_text"][0] == "QUÝ BẠCH\nTỚI RỒI" and 1 <= len(r["frames"]) <= 4
          and all(Path(f["path"]).exists() for f in r["frames"]) and r.get("motifs") == ["su_ton", "he_thong"] and r.get("motif_names") == ["Sư tôn tuyệt sắc", "Hệ thống"] and "TIÊU ĐỀ GỢI Ý" in txt and "PROMPT TẠO THUMBNAIL" in txt and "Bái Sư Tôn Tuyệt Sắc, Ta Một Bước" in txt
          and "10 Đồ Đệ Phản Bội" in STATE.get("suggest_user", ""))
    check("C13 suggest ra tiêu đề, hashtag, mô-típ (bỏ key lạ), chữ + prompt thumbnail, khung hình đẹp và file tieu_de_mo_ta.txt",
          ok, so[-600:] + se[-300:])
    code, so, se = cli("suggest", str(vi), config=data / "empty.json")
    check("C13b suggest không có key AI -> thoát 3 (dùng --no-ai nếu chỉ cần khung hình)", code == 3, f"{code}")
except Exception as e:  # noqa: BLE001
    check("C13 suggest", False, repr(e))
    check("C13b suggest không có key AI", False, "bỏ qua")

# C14 episodes: link trang khác Bilibili = 1 tập (không gọi mạng); sai link -> thoát 2
code, so, se = cli("episodes", "https://www.douyin.com/video/7300000000000000000")
r = result(so)
check("C14 episodes: link Douyin -> 1 tập, giữ nguyên link",
      code == 0 and r and r["count"] == 1 and r["episodes"][0]["url"].startswith("https://www.douyin.com/video/"), so[-300:] + se[-200:])
code, so, se = cli("episodes", "không phải link")
check("C14b episodes: không có link -> thoát 2", code == 2, f"{code}")

# C15 key AI: liệt kê (không lộ key), thêm key qua biến môi trường (thử gọi AI rồi mới lưu), xoá / tắt, thử key
kf = data / "keys.json"
GROQ, NEW = "Groq (miễn phí)", "k-new-key-98765"
kf.write_text(json.dumps({"provider": "NVIDIA NIM (miễn phí)", "per_provider": {
    CUSTOM: {"keys": SECRET, "model": "mock", "base_url": BASE, "enabled": False},
    GROQ: {"keys": "gsk_old_plain_key_1111", "model": "llama-3.3-70b-versatile", "enabled": False}}},
    ensure_ascii=False), encoding="utf-8")
groq_before = json.loads(kf.read_text(encoding="utf-8"))["per_provider"][GROQ]
code, so, se = cli("ai-keys", config=kf)
r = result(so)
by = {p["name"]: p for p in (r or {}).get("providers", [])}
check("C15 ai-keys: đủ nhà, nhà miễn phí có link lấy key, chỉ lộ 4 ký tự cuối, báo chưa có nhà nào đang dùng",
      code == 0 and r and by[GROQ]["free"] and by[GROQ]["signup"].startswith("https://") and by[GROQ]["keys"][0]["tail"] == "1111"
      and by[GROQ]["model"] == "openai/gpt-oss-120b" and by[GROQ]["model_retired"] and r["problem"]
      and SECRET not in so and "gsk_old" not in so and by["Gemini"]["free"], so[-500:])
code, so, se = cli("ai-key-add", NEW, "--provider", "tùy chỉnh", config=kf)
r = result(so)
raw = json.loads(kf.read_text(encoding="utf-8"))
ok_enc = (NEW not in kf.read_text(encoding="utf-8")) if sys.platform == "win32" else True
check("C15b ai-key-add: thử gọi AI, lưu (mã hoá), bật nhà đó; nhà khác giữ nguyên",
      code == 0 and r and r["entry"]["enabled"] and [k["tail"] for k in r["entry"]["keys"]] == ["-123", "8765"]
      and CUSTOM in r["state"]["in_use"] and not r["state"]["problem"] and ok_enc
      and raw["per_provider"][GROQ] == groq_before and NEW not in so, so[-500:] + se[-200:])
code, so, se = cli("ai-key-test", "tùy chỉnh", config=kf)
r = result(so)
check("C15c ai-key-test thử từng key", code == 0 and r and r["total"] == 2 and r["ok"] == 2, so[-400:])
code, so, se = cli("ai-key-set", CUSTOM, "--remove", "1", "--disable", config=kf)
r = result(so)
check("C15d ai-key-set: xoá key số 1 + tắt",
      code == 0 and r and [k["tail"] for k in r["entry"]["keys"]] == ["8765"] and not r["entry"]["enabled"], so[-400:])
c1 = cli("ai-key-add", config=kf)[0]
c2 = cli("ai-key-set", "Không có nhà này", "--enable", config=kf)[0]
c3 = cli("ai-key-set", CUSTOM, "--remove", "5", config=kf)[0]
c4 = cli("ai-key-add", "xyz-khong-ro-nha", config=kf)[0]
c5 = cli("ai-key-set", "Cerebras", "--enable", config=kf)[0]
check("C15e thiếu key / sai tên nhà / sai số key / key không đoán được nhà / bật nhà chưa có key -> thoát 2",
      (c1, c2, c3, c4, c5) == (2, 2, 2, 2, 2), f"{(c1, c2, c3, c4, c5)}")
code, so, se = cli("ai-key-set", "groq", "--enable", config=kf)
r = result(so)
saved = json.loads(kf.read_text(encoding="utf-8"))["per_provider"][GROQ]
check("C15f bật Groq: model đã ngừng tự chuyển sang model còn chạy, key giữ nguyên",
      code == 0 and r and r["entry"]["enabled"] and saved["model"] == "openai/gpt-oss-120b"
      and [k["tail"] for k in r["entry"]["keys"]] == ["1111"], so[-400:])

# C17 ask: hỏi AI bằng key đã lưu, bỏ phần <think>; không có key -> thoát 3
(tmp / "ask_sys.txt").write_text("TEST-ASK hướng dẫn", encoding="utf-8")
(tmp / "ask_user.txt").write_text("bỏ đoạn cuối", encoding="utf-8")
code, so, se = cli("ask", "--system-file", str(tmp / "ask_sys.txt"), "--user-file", str(tmp / "ask_user.txt"))
r = result(so)
check("C17 ask trả lời bằng AI (đã bỏ <think>)", code == 0 and r and r["text"] == "Trả lời: bỏ đoạn cuối", so[-300:])
code = cli("ask", "--user-file", str(tmp / "ask_user.txt"), config=data / "empty.json")[0]
check("C17b ask không có key -> thoát 3", code == 3, str(code))

# C16 cut: bỏ đầu 2s + từ 15s tới hết -> video 13s, phụ đề dời giờ (câu trong đoạn bỏ thì mất, câu vắt qua thì cắt ngắn)
try:
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cdir = tmp / "cat"
    cdir.mkdir()
    cv = cdir / "ep.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:d=20:r=25",
                    "-f", "lavfi", "-i", "sine=f=440:d=20", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(cv)], check=True)

    def _srt(lines):
        return "\n".join(f"{i}\n{a} --> {b}\n{t}\n" for i, (a, b, t) in enumerate(lines, 1))

    T = [("00:00:00,500", "00:00:01,500"), ("00:00:03,000", "00:00:05,000"),
         ("00:00:14,000", "00:00:16,000"), ("00:00:17,000", "00:00:19,000")]
    (cdir / "ep.zh.srt").write_text(_srt([(*T[i], s) for i, s in enumerate(["片头", "第一句", "第二句", "广告"])]), encoding="utf-8")
    (cdir / "ep.vi.srt").write_text(_srt([(*T[i], s) for i, s in enumerate(["Mở đầu", "Câu một", "Câu hai", "Quảng cáo"])]),
                                    encoding="utf-8")
    code, so, se = cli("cut", str(cv), "--remove", "0-0:02, 15-hết", timeout=240)
    r = result(so)
    newv = cdir / "ep_cat.mp4"
    sys.path.insert(0, str(ROOT))
    from app.render import probe as _probe
    d = _probe(str(newv))["duration"] if newv.exists() else 0
    nv = cdir / "ep_cat.vi.srt"
    vt = nv.read_text(encoding="utf-8-sig").replace("\r\n", "\n") if nv.exists() else ""
    ok = (code == 0 and r and abs(d - 13) < 0.3 and r["removed"] == [[0, 2], [15, 20]] and len(r["subs"]) == 2
          and "00:00:01,000 --> 00:00:03,000\nCâu một" in vt and "00:00:12,000 --> 00:00:13,000\nCâu hai" in vt
          and "Mở đầu" not in vt and "Quảng cáo" not in vt and cv.exists())
    check("C16 cut: bỏ 0–2s và 15s–hết → video 13s, phụ đề gốc + dịch dời giờ, video gốc giữ nguyên", ok,
          f"{code} dài={d} {vt[:300]} {so[-300:]} {se[-300:]}")
    c1 = cli("cut", str(cv), "--remove", "5-3")[0]
    c2 = cli("cut", str(cv), "--remove", "0-hết")[0]
    c3 = cli("cut", str(cv), "--remove", "abc")[0]
    check("C16b cut: đoạn ngược / bỏ cả video / sai cú pháp -> thoát 2", (c1, c2, c3) == (2, 2, 2), f"{(c1, c2, c3)}")
except Exception as e:  # noqa: BLE001
    check("C16 cut", False, repr(e))

srv.shutdown()
print(f"{sum(results)}/{len(results)} PASS")
sys.exit(0 if all(results) else 1)
