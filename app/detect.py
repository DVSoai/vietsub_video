"""Dò logo / watermark đứng yên trong video và tạo ảnh xem thử trước-sau (không dùng Qt).

Ý tưởng dò logo: lấy mẫu nhiều khung hình rải đều cả video, ở cỡ nhỏ, đen trắng.
- Nền phim chuyển động nên mỗi điểm ảnh thay đổi nhiều theo thời gian (độ lệch chuẩn cao).
- Logo đứng yên nên gần như không đổi (độ lệch chuẩn thấp) nhưng có nét (ảnh trung bình có cạnh rõ).
- Phụ đề in sẵn đổi theo câu nên KHÔNG bị nhận là logo; viền đen (letterbox) không có nét nên cũng bị bỏ.
Gom các ô 8×8 đạt điều kiện thành cụm, chỉ giữ cụm gần mép khung (logo thường ở góc / mép trên dưới)."""
from __future__ import annotations

import os
import subprocess
from collections import deque

from .render import probe
from .transcribe import ffmpeg_exe

SAMPLE_W = 480
BLOCK = 8


def _frame_gray(video: str, at: float, w: int, h: int) -> bytes | None:
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", video,
                        "-frames:v", "1", "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    return r.stdout if r.returncode == 0 and len(r.stdout) == w * h else None


def _components(hot, score, bh, bw):
    """Gom ô nóng thành cụm (nở 1 ô để nối các chữ trong cùng logo) -> [(y1, y2, x1, x2, độ mạnh)] theo ô."""
    import numpy as np
    grow = hot.copy()
    grow[1:, :] |= hot[:-1, :]; grow[:-1, :] |= hot[1:, :]
    grow[:, 1:] |= hot[:, :-1]; grow[:, :-1] |= hot[:, 1:]
    seen = np.zeros_like(grow)
    out = []
    for y0 in range(bh):
        for x0 in range(bw):
            if not grow[y0, x0] or seen[y0, x0]:
                continue
            q, cells = deque([(y0, x0)]), []
            seen[y0, x0] = True
            while q:
                y, x = q.popleft()
                cells.append((y, x))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < bh and 0 <= nx < bw and grow[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
            if sum(1 for c in cells if hot[c]) < 3:
                continue
            yy = [c[0] for c in cells]; xx = [c[1] for c in cells]
            y1, y2, x1, x2 = min(yy), max(yy) + 1, min(xx), max(xx) + 1
            if (y2 - y1) < 2 or (x2 - x1) < 2:                 # đường kẻ mảnh (mép viền đen…) không phải logo
                continue
            if (y2 - y1) * (x2 - x1) / (bh * bw) > 0.12:        # quá to: cảnh đứng yên chứ không phải logo
                continue
            out.append((y1, y2, x1, x2, float(score[y1:y2, x1:x2].mean())))
    return out


def _iou(a, b):
    ix = max(0.0, min(a["x_pct"] + a["w_pct"], b["x_pct"] + b["w_pct"]) - max(a["x_pct"], b["x_pct"]))
    iy = max(0.0, min(a["y_pct"] + a["h_pct"], b["y_pct"] + b["h_pct"]) - max(a["y_pct"], b["y_pct"]))
    inter = ix * iy
    union = a["w_pct"] * a["h_pct"] + b["w_pct"] * b["h_pct"] - inter
    return inter / union if union > 0 else 0.0


def detect_logos(video: str, samples: int = 36, max_regions: int = 4, stop=None, log=print) -> dict:
    """{"regions": [{x_pct, y_pct, w_pct, h_pct, start, end, score}], "frames", "static_ratio", "note"}.

    Toạ độ % khung gốc. Xét theo nhiều đoạn thời gian chồng nhau: logo chỉ có một đoạn, hoặc đổi chỗ giữa các
    đoạn (kiểu chống cắt logo), vẫn bắt được; start/end = giây có logo (0/0 = cả video)."""
    import numpy as np
    info = probe(video)
    dur = info["duration"] or 0
    if dur < 3:
        return {"regions": [], "frames": 0, "static_ratio": 0, "note": "Video quá ngắn để dò logo"}
    w = SAMPLE_W
    h = max(BLOCK * 4, int(round(SAMPLE_W * info["h"] / info["w"] / 2)) * 2)
    frames, times = [], []
    for i in range(samples):
        if stop is not None and stop.is_set():
            raise InterruptedError()
        t = dur * (0.03 + 0.94 * i / max(1, samples - 1))
        raw = _frame_gray(video, t, w, h)
        if raw:
            frames.append(np.frombuffer(raw, dtype=np.uint8).reshape(h, w))
            times.append(t)
    n = len(frames)
    if n < 8:
        return {"regions": [], "frames": n, "static_ratio": 0, "note": "Không đọc đủ khung hình để dò"}
    f = np.stack(frames).astype(np.float32)
    bh, bw = h // BLOCK, w // BLOCK
    ys, xs = np.mgrid[0:bh, 0:bw]
    cy, cx = (ys + 0.5) / bh, (xs + 0.5) / bw
    edge = (cy < 0.28) | (cy > 0.72) | (cx < 0.22) | (cx > 0.78)   # logo thường ở mép / góc
    size = max(8, n // 3)
    step = max(4, size // 2)
    starts = list(range(0, max(1, n - size + 1), step))
    if starts[-1] + size < n:
        starts.append(n - size)
    gap = dur * 0.94 / max(1, n - 1)
    cands, used, static_ratios = [], 0, []
    for a in starts:
        win = f[a:a + size]
        std = win.std(axis=0)
        mean = win.mean(axis=0)
        gx = np.zeros_like(mean); gx[:, 1:] = np.abs(np.diff(mean, axis=1))
        gy = np.zeros_like(mean); gy[1:, :] = np.abs(np.diff(mean, axis=0))
        grad = np.maximum(gx, gy)
        sr = float((std < 6).mean())
        static_ratios.append(sr)
        if sr > 0.6:                                          # đoạn gần như ảnh tĩnh: không phân biệt được
            continue
        used += 1
        mask = (std < 16) & (grad > 18)
        score = mask[:bh * BLOCK, :bw * BLOCK].reshape(bh, BLOCK, bw, BLOCK).mean(axis=(1, 3))
        hot = (score > 0.06) & edge
        t0, t1 = times[a], times[min(n, a + size) - 1]
        for y1, y2, x1, x2, strength in _components(hot, score, bh, bw):
            cands.append({"x_pct": 100 * x1 / bw, "y_pct": 100 * y1 / bh, "w_pct": 100 * (x2 - x1) / bw,
                          "h_pct": 100 * (y2 - y1) / bh, "t0": t0, "t1": t1, "score": strength, "wins": 1})
    if not used:
        return {"regions": [], "frames": n, "static_ratio": round(max(static_ratios), 2),
                "note": "Video ít chuyển động (ảnh tĩnh / slide) nên không phân biệt được logo — hãy khoanh tay"}
    merged: list[dict] = []
    for c in sorted(cands, key=lambda c: -c["score"]):
        m = next((x for x in merged if _iou(x, c) > 0.3), None)
        if not m:
            merged.append(dict(c))
            continue
        x1 = min(m["x_pct"], c["x_pct"]); y1 = min(m["y_pct"], c["y_pct"])
        x2 = max(m["x_pct"] + m["w_pct"], c["x_pct"] + c["w_pct"]); y2 = max(m["y_pct"] + m["h_pct"], c["y_pct"] + c["h_pct"])
        m.update(x_pct=x1, y_pct=y1, w_pct=x2 - x1, h_pct=y2 - y1, t0=min(m["t0"], c["t0"]), t1=max(m["t1"], c["t1"]),
                 score=max(m["score"], c["score"]), wins=m["wins"] + 1)
    regions = []
    MIN_SCORE = 0.04                                            # yếu hơn mức này thường là phụ đề / cảnh sót lại
    for m in sorted((m for m in merged if m["score"] >= MIN_SCORE), key=lambda m: (-m["wins"], -m["score"]))[:max_regions]:
        whole = m["t0"] <= times[0] + gap and m["t1"] >= times[-1] - gap
        pad = 0.8                                               # chừa thêm chút viền quanh logo (%)
        x1, y1 = max(0.0, m["x_pct"] - pad), max(0.0, m["y_pct"] - pad)
        x2, y2 = min(100.0, m["x_pct"] + m["w_pct"] + pad), min(100.0, m["y_pct"] + m["h_pct"] + pad)
        regions.append({"x_pct": round(x1, 2), "y_pct": round(y1, 2), "w_pct": round(x2 - x1, 2),
                        "h_pct": round(y2 - y1, 2),
                        "start": 0.0 if whole else round(max(0.0, m["t0"] - gap), 1),
                        "end": 0.0 if whole else round(min(dur, m["t1"] + gap), 1),
                        "score": round(m["score"], 3)})
    log(f"Dò logo: {n} khung hình, {used} đoạn, tìm thấy {len(regions)} vùng đứng yên")
    return {"regions": regions, "frames": n, "static_ratio": round(min(static_ratios), 2),
            "note": "" if regions else "Không thấy logo đứng yên ở mép khung — nếu có, hãy khoanh tay"}


def boxes_filter(cover, regions, color_cover="orange", color_region="red") -> str:
    """drawbox cho ảnh 'trước': khung cam = dải che phụ đề gốc, khung đỏ = vùng logo sẽ xoá/làm mờ."""
    parts = []
    if cover is not None and getattr(cover, "mode", "none") != "none" and cover.h_pct > 0:
        parts.append(f"drawbox=x=iw*{cover.x_pct}/100:y=ih*{cover.y_pct}/100:w=iw*{100 - 2 * cover.x_pct}/100:"
                     f"h=ih*{cover.h_pct}/100:color={color_cover}@0.95:t=4")
    for r in regions or []:
        if getattr(r, "enabled", True):
            parts.append(f"drawbox=x=iw*{r.x_pct}/100:y=ih*{r.y_pct}/100:w=iw*{r.w_pct}/100:h=ih*{r.h_pct}/100:"
                         f"color={color_region}@0.95:t=4")
    return ",".join(parts)


def still(video: str, at: float, out: str, vf: str = "", max_w: int = 960) -> str:
    chain = f"scale='min({max_w},iw)':-2" + (f",{vf}" if vf else "")
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(0.0, at):.3f}",
                        "-i", os.path.abspath(video), "-frames:v", "1", "-vf", chain, "-q:v", "3", os.path.abspath(out)],
                       capture_output=True, text=True, timeout=120,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError((r.stderr or "ffmpeg lỗi").strip().splitlines()[-1])
    return out
