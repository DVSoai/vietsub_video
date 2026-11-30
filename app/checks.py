"""Kiểm tra phụ đề đã dịch (không dùng Qt): câu trống, còn chữ gốc, chưa dịch, đọc quá nhanh, chồng giờ,
và bảng tên sai → đúng (vd. "Kỷ Bạch" → "Quý Bạch") để tự sửa tên nhân vật trước cổng duyệt.

Dùng chung cho bảng sửa phụ đề (sub_editor.py) và lệnh `python -m app.cli check`."""
from __future__ import annotations

import json
import os
import re

from . import srt

CJK_LANGS = ("Tiếng Trung", "Tiếng Nhật", "Tiếng Hàn")
MAX_CPS = 20.0          # ký tự/giây: quá mức này người xem đọc không kịp
FIX_FILE = "sua_ten.json"   # <thư mục phim>/sua_ten.json: {"fix": [{"wrong": "Kỷ Bạch", "right": "Quý Bạch"}]}


def sec(t: str) -> float:
    return srt._ms(t) / 1000.0


def problems(text: str, src: str | None, start: str, end: str, next_start: str | None,
             target_lang: str = "Tiếng Việt") -> tuple[str, list[str]]:
    """('err' | 'warn' | '', các lý do)."""
    errs, warns = [], []
    t = (text or "").strip()
    dur = sec(end) - sec(start)
    if not t:
        errs.append("trống")
    elif target_lang not in CJK_LANGS and srt.has_cjk(t):
        errs.append("còn chữ gốc")
    elif src and t == src.strip() and srt.has_cjk(src):
        errs.append("chưa dịch")
    if dur <= 0:
        errs.append("thời gian sai")
    elif t and len(t.replace("\n", "")) / dur > MAX_CPS:
        warns.append(f"đọc nhanh {len(t.replace(chr(10), '')) / dur:.0f} ký tự/giây")
    if next_start and sec(end) > sec(next_start) + 0.001:
        warns.append("chồng câu sau")
    reasons = errs + warns
    return ("err" if errs else "warn" if warns else ""), reasons


# ---------------------------------------------------------------- bảng tên sai → đúng
def fix_path(folder: str) -> str:
    return os.path.join(folder, FIX_FILE)


def load_fixes(path: str) -> list[tuple[str, str]]:
    """[(sai, đúng)] từ sua_ten.json; không có file thì rỗng."""
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for d in data.get("fix", []):
        w, r = (d.get("wrong") or "").strip(), (d.get("right") or "").strip()
        if w and r and w != r:
            out.append((w, r))
    return out


def _word_re(wrong: str) -> re.Pattern:
    # Khớp nguyên cụm từ, không khớp giữa chừng một từ khác ("Kỷ Bạch" không dính vào "Kỷ Bạchh").
    return re.compile(r"(?<!\w)" + re.escape(wrong) + r"(?!\w)")


def apply_fixes(cues: list, fixes: list[tuple[str, str]]) -> tuple[list, list[dict]]:
    """Thay tên sai trong mọi câu. Trả về (câu mới, danh sách đã sửa [{i, wrong, right, n}])."""
    if not fixes:
        return cues, []
    pats = [(_word_re(w), w, r) for w, r in fixes]
    out, changed = [], []
    for i, c in enumerate(cues, 1):
        text = c.text
        for pat, w, r in pats:
            text, n = pat.subn(r, text)
            if n:
                changed.append({"i": i, "wrong": w, "right": r, "n": n})
        out.append(srt.Cue(c.index, c.start, c.end, text, c.extra) if text != c.text else c)
    return out, changed


# ---------------------------------------------------------------- báo cáo cả file
def check_cues(cues: list, src_cues: list | None = None, target_lang: str = "Tiếng Việt") -> dict:
    """Báo cáo cho cổng duyệt: số câu, lỗi, cảnh báo, từng câu có vấn đề."""
    src_text = [c.text for c in src_cues] if src_cues else None
    items, n_err, n_warn = [], 0, 0
    for i, c in enumerate(cues):
        nxt = cues[i + 1].start if i + 1 < len(cues) else None
        src = src_text[i] if src_text and i < len(src_text) else None
        level, reasons = problems(c.text, src, c.start, c.end, nxt, target_lang)
        if level == "err":
            n_err += 1
        elif level == "warn":
            n_warn += 1
        if level:
            items.append({"i": i + 1, "start": c.start, "end": c.end, "level": level,
                          "reasons": reasons, "text": c.text, "src": src})
    return {
        "cues": len(cues),
        "src_cues": len(src_cues) if src_cues is not None else None,
        "count_match": (len(src_cues) == len(cues)) if src_cues is not None else None,
        "errors": n_err,
        "warnings": n_warn,
        "items": items,
    }
