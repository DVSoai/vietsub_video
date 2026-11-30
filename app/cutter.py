"""Cắt bỏ đoạn video không phải nội dung phim (giới thiệu phim khác ở cuối, quảng cáo ở đầu…) — không dùng Qt.

Ra video mới `<tên>_cat.mp4` (file gốc giữ nguyên) và dời thời gian mọi phụ đề `<tên>.<ngôn ngữ>.srt` cho khớp:
`<tên>_cat.<ngôn ngữ>.srt`. Câu nằm trọn trong đoạn bị cắt thì bỏ, câu vắt qua chỗ cắt thì cắt ngắn lại.
Cắt bằng bộ lọc trim/concat rồi nén lại (cắt đúng từng khung hình, không lệch theo keyframe)."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path

from . import srt

END_WORDS = ("hết", "het", "end", "cuối", "cuoi", "")
MIN_CUE = 0.2          # giây: phần câu còn lại ngắn hơn thì bỏ


def parse_time(t: str) -> float:
    """"75" / "1:15" / "0:01:15" / "1:15.5" -> giây."""
    t = t.strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?(?::\d+(?:\.\d+)?){0,2}", t):
        raise ValueError(f"Không hiểu mốc thời gian “{t}” (viết kiểu 10:25 hoặc 625)")
    v = 0.0
    for part in t.split(":"):
        v = v * 60 + float(part)
    return v


def fmt(sec: float) -> str:
    sec = max(0.0, sec)
    m, s = divmod(sec, 60)
    h, m = divmod(int(m), 60)
    return (f"{h}:{m:02d}:{s:04.1f}" if h else f"{m}:{s:04.1f}").replace(".0", "")


def parse_ranges(spec: str, duration: float) -> list[tuple[float, float]]:
    """"0-0:05, 10:25-hết" -> các đoạn cần BỎ, đã sắp xếp và gộp chỗ chồng nhau."""
    out = []
    for part in re.split(r"[;,\n]", spec or ""):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(.+?)\s*(?:-|–|đến|den|to)\s*(.*)", part, flags=re.I)
        if not m:
            raise ValueError(f"Không hiểu “{part}” — viết kiểu 10:25-hết hoặc 0-0:05")
        a = parse_time(m.group(1))
        b = duration if m.group(2).strip().lower() in END_WORDS else parse_time(m.group(2))
        if duration:
            b = min(b, duration)
        if b - a < 0.1:
            raise ValueError(f"Đoạn “{part}” rỗng hoặc ngược (mốc sau phải lớn hơn mốc trước)")
        if duration and a >= duration:
            raise ValueError(f"Đoạn “{part}” bắt đầu sau khi video đã hết ({fmt(duration)})")
        out.append((a, b))
    if not out:
        raise ValueError("Chưa nhập đoạn cần bỏ")
    out.sort()
    merged = [out[0]]
    for a, b in out[1:]:
        if a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def keep_segments(remove: list[tuple[float, float]], duration: float) -> list[tuple[float, float]]:
    keep, t = [], 0.0
    for a, b in remove:
        if a - t > 0.05:
            keep.append((t, a))
        t = max(t, b)
    if duration - t > 0.05:
        keep.append((t, duration))
    if not keep:
        raise ValueError("Không thể bỏ cả video")
    return keep


def _ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def map_cues(cues: list, keep: list[tuple[float, float]]) -> list:
    """Dời thời gian câu theo các đoạn giữ lại."""
    out = []
    for c in cues:
        a, b = srt._ms(c.start) / 1000, srt._ms(c.end) / 1000
        offset = 0.0
        for ka, kb in keep:
            s, e = max(a, ka), min(b, kb)
            if e - s >= MIN_CUE:
                out.append(replace(c, start=_ts(s - ka + offset), end=_ts(e - ka + offset)))
                break
            offset += kb - ka
    return out


def subs_of(video: str) -> list[str]:
    """Mọi phụ đề <tên video>.<ngôn ngữ>.srt cạnh video."""
    p = Path(video)
    return sorted(str(f) for f in p.parent.glob(p.stem + ".*.srt") if f.is_file())


def out_name(video: str) -> str:
    p = Path(video)
    return str(p.with_name(f"{p.stem}_cat.mp4"))


def cut_video(video: str, keep: list[tuple[float, float]], out: str, has_audio: bool, encoder: str = "x264",
              crf: int = 18, progress=lambda pct: None, stop: threading.Event | None = None) -> str:
    from .render import ffmpeg_exe
    parts, cat = [], ""
    for i, (a, b) in enumerate(keep):
        parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
        cat += f"[v{i}]"
        if has_audio:
            parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]")
            cat += f"[a{i}]"
    parts.append(f"{cat}concat=n={len(keep)}:v=1:a={1 if has_audio else 0}[v]" + ("[a]" if has_audio else ""))
    vcodec = (["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", str(crf + 1), "-b:v", "0"] if encoder == "nvenc"
              else ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf)])
    args = [ffmpeg_exe(), "-hide_banner", "-y", "-i", os.path.abspath(video), "-filter_complex", ";".join(parts),
            "-map", "[v]", *vcodec, "-pix_fmt", "yuv420p",
            *(["-map", "[a]", "-c:a", "aac", "-b:a", "192k"] if has_audio else []),
            "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", os.path.abspath(out)]
    total = sum(b - a for a, b in keep)
    flags = 0x08000000 if sys.platform == "win32" else 0
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", creationflags=flags)
    err: list[str] = []
    threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True).start()
    if stop is not None:
        def watch():
            stop.wait()
            if proc.poll() is None:
                proc.kill()
        threading.Thread(target=watch, daemon=True).start()
    for line in proc.stdout:
        k, _, v = line.strip().partition("=")
        if k == "out_time_us" and v.isdigit() and total > 0:
            progress(min(99.0, int(v) / 1e6 / total * 100))
    code = proc.wait()
    if stop is not None and stop.is_set():
        Path(out).unlink(missing_ok=True)
        raise InterruptedError("Đã dừng")
    if code != 0:
        from .render import _ff_err
        Path(out).unlink(missing_ok=True)
        raise RuntimeError(_ff_err("".join(err)))
    return out


def cut(video: str, spec: str, subs: list[str] | None = None, encoder: str = "x264", log=print,
        progress=lambda pct: None, stop: threading.Event | None = None) -> dict:
    from .render import probe
    info = probe(video)
    remove = parse_ranges(spec, info["duration"])
    keep = keep_segments(remove, info["duration"])
    out = out_name(video)
    log("Bỏ " + ", ".join(f"{fmt(a)}–{fmt(b)}" for a, b in remove) + f" → giữ {fmt(sum(b - a for a, b in keep))}")
    cut_video(video, keep, out, info["has_audio"], encoder, progress=progress, stop=stop)
    new_stem = Path(out).stem
    mapped = {}
    for s in (subs if subs is not None else subs_of(video)):
        name = Path(s).name
        old_stem = Path(video).stem
        lang = name[len(old_stem) + 1:] if name.startswith(old_stem + ".") else Path(s).name.split(".", 1)[-1]
        dst = str(Path(out).with_name(f"{new_stem}.{lang}"))
        cues = map_cues(srt.parse(srt.read_text(s)), keep)
        with open(dst, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(srt.compose(cues))
        mapped[s] = dst
        log(f"  Phụ đề {name}: {len(cues)} câu → {Path(dst).name}")
    progress(100.0)
    return {"video": out, "subs": mapped, "removed": [[round(a, 2), round(b, 2)] for a, b in remove],
            "kept": [[round(a, 2), round(b, 2)] for a, b in keep], "duration": round(info["duration"], 2),
            "new_duration": round(sum(b - a for a, b in keep), 2)}
