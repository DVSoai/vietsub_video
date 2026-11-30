"""Gợi ý đăng YouTube cho từng tập (không dùng Qt): tiêu đề, mô tả, hashtag, chữ + prompt thumbnail, khung hình đẹp.

- Phần chữ: AI (nguồn AI đang dùng để dịch) đọc phụ đề Việt của tập → JSON. Bám thể loại hút view (genres.py) và
  phong cách tiêu đề cũ của kênh nếu người dùng đưa ví dụ.
- Khung hình: lấy mẫu nhiều thời điểm, chấm điểm độ nét / độ tương phản / độ sáng, bỏ cảnh trùng nhau, xuất ảnh
  1280px. Nếu có cài đặt che chữ (cover/regions) thì ảnh đã che phụ đề Trung + logo cũ, để làm nền thumbnail.
Không tự vẽ ảnh: prompt được viết sẵn để dán vào công cụ tạo ảnh (ChatGPT, Gemini…) kèm thumbnail mẫu."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from . import srt

OUT_JSON = "goi_y.json"
OUT_TXT = "tieu_de_mo_ta.txt"
FRAMES_DIR = "khung_hinh"


class SuggestStopped(Exception):
    pass


def sample_script(cues, limit: int = 7000) -> str:
    """Lấy kịch bản rải đều cả tập (đầu, giữa, cuối) cho vừa `limit` ký tự."""
    lines = [c.text.replace("\n", " ").strip() for c in cues if c.text.strip()]
    full = "\n".join(lines)
    if len(full) <= limit:
        return full
    parts, n = 6, len(lines)
    per = limit // parts
    out = []
    for i in range(parts):
        seg = lines[i * n // parts:(i + 1) * n // parts]
        chunk, size = [], 0
        for l in seg:
            if size + len(l) > per:
                break
            chunk.append(l)
            size += len(l) + 1
        out.append("\n".join(chunk))
    return "\n…\n".join(out)


SYSTEM = (
    "Bạn là biên tập viên kênh YouTube vietsub truyện tranh động / phim Trung Quốc, giỏi đặt tiêu đề và thumbnail "
    "khiến người xem muốn bấm vào. {genres}\n"
    "Quy tắc:\n"
    "- Viết tiếng Việt có dấu, Hán Việt cho tên nhân vật / chiêu thức / môn phái (giống bản phụ đề).\n"
    "- Tiêu đề: viết hoa chữ đầu mỗi từ, 40–70 ký tự, gây tò mò, đúng nội dung tập (không bịa chuyện không có).\n"
    "- Chữ trên thumbnail: rất ngắn (3–8 từ), mạnh, có thể chia 2 dòng bằng ký tự \\n.\n"
    "- Prompt thumbnail viết bằng TIẾNG ANH cho công cụ tạo ảnh: khung 16:9, phong cách hoạt hình Trung Quốc "
    "(donghua) chất lượng cao, mô tả nhân vật chính + nhân vật nữ nổi bật + cảnh cao trào, ánh sáng kịch tính, "
    "chừa khoảng trống lớn để đặt chữ tiêu đề tiếng Việt (KHÔNG tự viết chữ vào ảnh).\n"
    "Chỉ trả về JSON đúng dạng:\n"
    '{{"titles": ["5 tiêu đề"], "description": "mô tả 3–5 câu, câu cuối mời đăng ký kênh", '
    '"hashtags": ["#8-12 hashtag"], "thumbnail_text": ["3 lựa chọn chữ trên thumbnail"], '
    '"thumbnail_prompt": "prompt tiếng Anh", "thumbnail_prompt_vi": "giải thích ngắn bằng tiếng Việt", '
    '"characters": [{{"name": "tên", "role": "nam chính / sư tôn / sư tỷ / thánh nữ / nương tử / nữ đế / phản diện…"}}], '
    '"genres": ["thể loại của bộ phim, vd truyện tranh động, tu tiên"], '
    '"motifs": ["key các mô-típ trong danh sách trên mà tập này thật sự có, vd su_ton, he_thong"]}}'
)


def suggest_text(providers: list, vi_srt: str, examples: list[str] | None = None, note: str = "",
                 log=print, stop: threading.Event | None = None) -> dict:
    from .dub import _json_from
    from .genres import find, prompt_hint
    cues = srt.parse(srt.read_text(vi_srt))
    if not cues:
        raise ValueError("File phụ đề trống")
    system = SYSTEM.format(genres=prompt_hint())
    user = ""
    if examples:
        user += "Tiêu đề cũ của kênh (bắt chước phong cách, không chép):\n" + "\n".join(f"- {e}" for e in examples if e) + "\n\n"
    if note:
        user += f"Ghi chú của chủ kênh: {note}\n\n"
    user += f"Kịch bản tập phim (phụ đề tiếng Việt, {len(cues)} câu):\n{sample_script(cues)}"
    last = ""
    for prov in providers[:8]:
        if stop is not None and stop.is_set():
            raise SuggestStopped()
        try:
            data = _json_from(prov.chat(system, user))
        except Exception as e:  # noqa: BLE001  (key lỗi / quá tải / JSON hỏng: thử nguồn khác)
            last = str(e)[:200]
            log(f"  ⚠ {getattr(prov, 'label', 'AI')}: {last} — thử nguồn khác")
            continue
        titles = [str(t).strip() for t in data.get("titles") or [] if str(t).strip()]
        if not titles:
            last = "AI không trả tiêu đề"
            continue
        return {
            "titles": titles[:8],
            "description": str(data.get("description") or "").strip(),
            "hashtags": [h if str(h).startswith("#") else f"#{h}" for h in (data.get("hashtags") or []) if str(h).strip()][:15],
            "thumbnail_text": [str(t).replace("\\n", "\n").strip() for t in data.get("thumbnail_text") or [] if str(t).strip()][:5],
            "thumbnail_prompt": str(data.get("thumbnail_prompt") or "").strip(),
            "thumbnail_prompt_vi": str(data.get("thumbnail_prompt_vi") or "").strip(),
            "characters": [c for c in data.get("characters") or [] if isinstance(c, dict) and c.get("name")][:10],
            "genres": [str(g) for g in data.get("genres") or []][:8],
            "motifs": [m.key for m in find(data.get("motifs"))][:6],
            "motif_names": [m.name for m in find(data.get("motifs"))][:6],
        }
    raise RuntimeError("Không nguồn AI nào trả được gợi ý" + (f": {last}" if last else ""))


# ---------------------------------------------------------------- khung hình đẹp
def _score(gray, np):
    """Điểm 'ảnh đẹp để làm nền thumbnail': nét + tương phản tốt, không quá tối / cháy sáng."""
    g = gray.astype(np.float32)
    lap = np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]).mean()
    mean, std = float(g.mean()), float(g.std())
    s = lap * min(1.0, std / 45.0)
    if mean < 40 or mean > 215:
        s *= 0.3
    return float(s)


def pick_frames(video: str, out_dir: str, n: int = 8, ex_cfg: dict | None = None, log=print,
                stop: threading.Event | None = None) -> list[dict]:
    import numpy as np
    from .detect import _frame_gray, still
    from .render import preview_frame, probe
    info = probe(video)
    dur = info["duration"] or 0
    if dur <= 1:
        return []
    w = 192
    h = max(32, int(round(w * info["h"] / info["w"] / 2)) * 2)
    cands = []
    total = min(48, max(n * 4, 16))
    for i in range(total):
        if stop is not None and stop.is_set():
            raise SuggestStopped()
        t = dur * (0.05 + 0.9 * i / max(1, total - 1))
        raw = _frame_gray(video, t, w, h)
        if raw:
            a = np.frombuffer(raw, np.uint8).reshape(h, w)
            cands.append((_score(a, np), t, a[::8, ::8].astype(np.float32)))
    cands.sort(key=lambda c: -c[0])
    chosen = []
    for sc, t, small in cands:
        if all(float(np.abs(small - o[2]).mean()) > 14 for o in chosen):     # khác cảnh đã chọn
            chosen.append((sc, t, small))
        if len(chosen) >= n:
            break
    chosen.sort(key=lambda c: c[1])
    os.makedirs(out_dir, exist_ok=True)
    look = None
    if ex_cfg:
        from dataclasses import replace
        look = replace(ex_cfg["look"], logo="", speed=1.0, fade=0.0)
    out = []
    for i, (sc, t, _) in enumerate(chosen, 1):
        p = os.path.join(out_dir, f"khung_{i:02d}_{int(t) // 60:02d}m{int(t) % 60:02d}s.jpg")
        if ex_cfg:
            preview_frame(video, [], ex_cfg["style"], ex_cfg["cover"], t, p, info=info, max_w=1280, look=look, cancel=stop)
        else:
            still(video, t, p, max_w=1280)
        out.append({"at": round(float(t), 1), "path": p, "score": round(float(sc), 2)})
    log(f"  Chọn {len(out)} khung hình đẹp (nét, khác cảnh nhau) làm nền thumbnail")
    return out


def _txt(d: dict) -> str:
    L = ["TIÊU ĐỀ GỢI Ý"]
    L += [f"{i}. {t}" for i, t in enumerate(d.get("titles") or [], 1)]
    L += ["", "MÔ TẢ", d.get("description") or "", "", "HASHTAG", " ".join(d.get("hashtags") or []), ""]
    L += ["CHỮ TRÊN THUMBNAIL"] + [f"- {t.replace(chr(10), ' / ')}" for t in d.get("thumbnail_text") or []] + [""]
    L += ["PROMPT TẠO THUMBNAIL (dán vào ChatGPT / Gemini… kèm thumbnail mẫu của kênh + 1 khung hình trong thư mục khung_hinh)",
          d.get("thumbnail_prompt") or "", "", d.get("thumbnail_prompt_vi") or "", ""]
    if d.get("characters"):
        L += ["NHÂN VẬT"] + [f"- {c.get('name')}: {c.get('role', '')}" for c in d["characters"]] + [""]
    if d.get("genres"):
        L += ["THỂ LOẠI: " + ", ".join(d["genres"]), ""]
    if d.get("motifs"):
        from .genres import BY_KEY
        ms = [BY_KEY[k] for k in d["motifs"] if k in BY_KEY]
        L += ["MÔ-TÍP CỦA TẬP (dùng làm móc câu cho tiêu đề / thumbnail)"]
        for m in ms:
            L.append(f"- {m.name} ({m.zh}): {m.meaning}")
            L += [f"    mẫu tiêu đề: {h}" for h in m.hooks]
            if m.thumb:
                L.append(f"    thumbnail: {m.thumb}")
        L.append("")
    if d.get("frames"):
        L += ["KHUNG HÌNH ĐẸP"] + [f"- {Path(f['path']).name} (giây {f['at']})" for f in d["frames"]]
    return "\n".join(L).strip() + "\n"


def build_suggest(vi_srt: str, out_dir: str, providers: list | None, video: str = "", frames: int = 8,
                  ex_cfg: dict | None = None, examples: list[str] | None = None, note: str = "", log=print,
                  progress=lambda pct, info="": None, stop: threading.Event | None = None) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    res: dict = {}
    if providers:
        progress(5, "AI đang đọc phụ đề")
        res.update(suggest_text(providers, vi_srt, examples, note, log=log, stop=stop))
        log(f"  Gợi ý {len(res['titles'])} tiêu đề, {len(res.get('hashtags') or [])} hashtag, prompt thumbnail")
    progress(50, "chọn khung hình")
    if video and frames > 0:
        res["frames"] = pick_frames(video, os.path.join(out_dir, FRAMES_DIR), frames, ex_cfg, log=log, stop=stop)
    with open(os.path.join(out_dir, OUT_JSON), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, OUT_TXT), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(_txt(res))
    progress(100, "xong")
    return {**res, "dir": out_dir, "txt": os.path.join(out_dir, OUT_TXT), "json": os.path.join(out_dir, OUT_JSON)}
