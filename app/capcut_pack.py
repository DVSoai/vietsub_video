"""Gói CapCut: chuẩn bị sẵn mọi thứ để kéo vào CapCut và xuất ở bước cuối (không dùng Qt).

Không đụng vào file dự án của CapCut (bản mới mã hoá dự án), chỉ tạo file thường mà CapCut nhập được:
- <tên>.vi.srt         phụ đề Việt, đã giãn thời gian nếu giảm tốc video (vd 0.8) — CapCut: Nhập phụ đề
- <tên>.capcut.mp4     (tuỳ chọn) video đã che phụ đề gốc + làm mờ logo cũ + chèn logo của bạn, đã đổi tốc độ,
                       CHƯA in phụ đề Việt
- nhac_nen.wav         (tuỳ chọn) nhạc nền đã bỏ giọng gốc, đã đổi tốc độ — thay cho "remove vocal" của CapCut
- giong_viet.wav       (tuỳ chọn) giọng đọc VieNeu dài bằng cả video, mỗi câu nằm đúng thời điểm của nó
- HUONG_DAN.txt        các bước làm trong CapCut
Mọi file đều bắt đầu từ giây 0, nên kéo vào timeline ở 0:00 là khớp với nhau."""
from __future__ import annotations

import os
import threading
from dataclasses import replace
from pathlib import Path

from . import srt


class PackStopped(Exception):
    pass


class MissingDeps(RuntimeError):
    """Thiếu thư viện tuỳ chọn (onnxruntime / VieNeu) — CLI trả mã 3."""


def _check(stop: threading.Event | None):
    if stop is not None and stop.is_set():
        raise PackStopped()


def pack_dir_for(video: str) -> str:
    p = Path(video)
    return str(p.with_name(f"{p.stem}_capcut"))


def scaled_srt(vi_srt: str, speed: float, out: str) -> int:
    from .render import scale_cues
    cues = srt.parse(srt.read_text(vi_srt))
    with open(out, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(srt.compose(scale_cues(cues, speed)))
    return len(cues)


def _instrumental(video: str, log, stop) -> str:
    """Nhạc nền đã tách của video: dùng lại bản tab Lồng tiếng đã tách (<tên>_long_tieng/instrumental.wav) nếu có."""
    from .dub import workdir_for
    wd = workdir_for(video)
    inst = os.path.join(wd, "instrumental.wav")
    if os.path.exists(inst):
        log("  Dùng lại nhạc nền đã tách ở tab Lồng tiếng")
        return inst
    try:
        import onnxruntime  # noqa: F401
        from .vocal import separate_file
    except ImportError as e:
        raise MissingDeps("Chưa cài phần tách giọng (onnxruntime). Chạy cai_long_tieng_gpu.bat hoặc "
                          "cai_long_tieng_cpu.bat trong thư mục app, hoặc bỏ tuỳ chọn nhạc nền.") from e
    os.makedirs(wd, exist_ok=True)
    dev = separate_file(video, inst, os.path.join(wd, "vocals.wav"), log=log, stop=stop)
    log(f"  Đã tách nhạc nền ({dev})")
    return inst


def make_bgm(video: str, speed: float, out: str, log=print, stop=None) -> str:
    from .dub import SR, speed_bg
    from .vocal import load_audio, save_wav
    inst = _instrumental(video, log, stop)
    _check(stop)
    bg = load_audio(inst, sr=SR)
    save_wav(out, speed_bg(bg, speed, SR), SR)
    return out


def make_voice(video_duration: float, vi_srt: str, speed: float, out: str, voice: str = "", voice_speed: float = 1.0,
               max_speed: float = 1.35, log=print, stop=None, progress=lambda d, t: None) -> dict:
    """Giọng đọc VieNeu cho cả video: đọc từng câu (cache theo nội dung), tăng tốc theo voice_speed (như 120% CapCut),
    khớp vào thời gian câu trên timeline đã đổi tốc độ, ghép thành một file dài bằng video."""
    import numpy as np
    from .dub import TTSEngine, fit_lines, line_key, lines_from_srt, normalize, scale_lines, tempo
    from .vocal import save_wav
    try:
        import vieneu  # noqa: F401
    except ImportError as e:
        raise MissingDeps("Chưa cài VieNeu-TTS để tạo giọng đọc. Chạy cai_long_tieng_gpu.bat (card NVIDIA) hoặc "
                          "cai_long_tieng_cpu.bat, hoặc dùng giọng đọc của CapCut Pro (xem HUONG_DAN.txt).") from e
    eng = TTSEngine(log=log)
    eng.load()
    sr = eng.sr
    if not voice:
        voices = eng.voices()
        voice = voices[0][1] if voices and isinstance(voices[0], tuple) else (voices[0] if voices else "")
    lines = scale_lines(lines_from_srt(vi_srt), speed)
    cache = os.path.join(os.path.dirname(out), ".tts_cache")
    os.makedirs(cache, exist_ok=True)
    wavs = {}
    for i, l in enumerate(lines, 1):
        _check(stop)
        if not l.text.strip():
            continue
        cf = os.path.join(cache, line_key(l.text, voice) + ".npy")
        if os.path.exists(cf):
            w = np.load(cf)
        else:
            w = eng.synth(l.text, voice)
            np.save(cf, w)
        if abs(voice_speed - 1) > 0.01:
            w = tempo(w, voice_speed, sr)
        wavs[l.index] = w
        progress(i, len(lines))
    fitted, starts = fit_lines(lines, wavs, max_speed, sr=sr, log=log)
    n = int((video_duration / speed + 0.5) * sr)
    track = np.zeros(n, np.float32)
    for l in lines:
        w = fitted.get(l.index)
        if w is None:
            continue
        a = int(starts.get(l.index, l.start) * sr)
        if a >= n:
            continue
        b = min(n, a + len(w))
        track[a:b] += normalize(w[:b - a])
    peak = float(np.abs(track).max() or 1.0)
    if peak > 0.99:
        track = track / peak * 0.99
    save_wav(out, np.stack([track, track]), sr)
    return {"voice": voice, "lines": len(wavs), "sample_rate": sr}


GUIDE = """GÓI CAPCUT — {name}
Tạo bởi vietsub_video. Mọi file bắt đầu từ giây 0: kéo vào timeline ở 0:00 là khớp.

1. Mở CapCut → Dự án mới → nhập {video_file}{video_note}.
2. Phụ đề: Văn bản → Nhập phụ đề (Import captions) → chọn {srt_file} ({cues} câu). Chọn tất cả phụ đề để đổi font / hiệu ứng.
3. Giọng đọc:
   {voice_step}
4. Nhạc nền: {bgm_step}
5. Xem lại một lượt rồi Xuất (Export).
"""


def build_pack(video: str, vi_srt: str, out_dir: str, ex_cfg: dict | None = None, speed: float = 1.0,
               make_video: bool = True, bgm: bool = False, voice: str | None = None, voice_speed: float = 1.0,
               max_speed: float = 1.35, log=print, progress=lambda pct, info="": None,
               stop: threading.Event | None = None) -> dict:
    """voice: None = không tạo giọng (dùng giọng CapCut Pro) · "" = giọng VieNeu mặc định · "<id>" = giọng VieNeu đó."""
    from .render import Exporter, probe
    if not 0.5 <= speed <= 2.0:
        raise ValueError("Tốc độ video phải trong khoảng 0.5 – 2.0")
    if not 0.5 <= voice_speed <= 2.0:
        raise ValueError("Tốc độ giọng đọc phải trong khoảng 0.5 – 2.0 (vd 1.2 = 120%)")
    os.makedirs(out_dir, exist_ok=True)
    stem = Path(video).stem
    info = probe(video)
    files: dict[str, str] = {}

    srt_out = os.path.join(out_dir, f"{stem}.vi.srt")
    cues = scaled_srt(vi_srt, speed, srt_out)
    files["srt"] = srt_out
    log(f"  Phụ đề: {cues} câu → {Path(srt_out).name}" + (f" (đã giãn theo tốc độ {speed:g})" if abs(speed - 1) > 0.005 else ""))
    progress(10, "phụ đề")

    video_file = video
    if make_video:
        _check(stop)
        from .render import Cover, ExportOpts, Look, SubStyle
        ex = ex_cfg or {"style": SubStyle(), "cover": Cover(), "opts": ExportOpts(), "look": Look()}
        look = replace(ex["look"], speed=speed, fade=0.0, music="")
        vout = os.path.join(out_dir, f"{stem}.capcut.mp4")
        exp = Exporter(video, [], ex["style"], ex["cover"], replace(ex["opts"], audio_file=""), vout,
                       progress=lambda p, s: progress(10 + p * 0.5, "video"), log=log, look=look)
        if stop is not None:
            threading.Thread(target=lambda: (stop.wait(), exp.stop()), daemon=True).start()
        r = exp.run()
        if r == "stopped":
            raise PackStopped()
        video_file = r or vout
        files["video"] = video_file
        log(f"  Video đã che (chưa in phụ đề Việt): {Path(video_file).name}")
    progress(60, "video")

    if bgm:
        _check(stop)
        files["bgm"] = make_bgm(video, speed, os.path.join(out_dir, "nhac_nen.wav"), log=log, stop=stop)
        log("  Nhạc nền (đã bỏ giọng gốc): nhac_nen.wav")
    progress(75, "nhạc nền")

    voice_info = None
    if voice is not None:
        _check(stop)
        voice_info = make_voice(info["duration"], vi_srt, speed, os.path.join(out_dir, "giong_viet.wav"), voice=voice,
                                voice_speed=voice_speed, max_speed=max_speed, log=log, stop=stop,
                                progress=lambda d, t: progress(75 + 24 * d / max(1, t), "giọng đọc"))
        files["voice"] = os.path.join(out_dir, "giong_viet.wav")
        log(f"  Giọng đọc VieNeu ({voice_info['voice']}): giong_viet.wav")

    guide = GUIDE.format(
        name=stem, video_file=Path(video_file).name, cues=cues, srt_file=Path(srt_out).name,
        video_note=("" if make_video else
                    (f" — nhớ chỉnh Tốc độ video = {speed:g}x vì phụ đề đã giãn theo tốc độ này" if abs(speed - 1) > 0.005
                     else "") + " — rồi che phụ đề gốc (nhân đôi lớp video + hiệu ứng Blur + Mask)"),
        voice_step=("Kéo giong_viet.wav vào timeline ở 0:00 (đã khớp từng câu, không cần gộp đoạn)."
                    if voice is not None else
                    "Chọn tất cả phụ đề → Text to speech (Văn bản thành giọng nói) → chọn giọng (vd “Cô gái hoạt ngôn”) "
                    "→ Áp dụng; chỉnh Tốc độ giọng (vd 120%) nếu câu đọc không kịp. Rồi tắt tiếng video gốc."),
        bgm_step=("kéo nhac_nen.wav vào timeline ở 0:00 và tắt tiếng lớp video gốc." if bgm else
                  "chuột phải video → Remove vocals (Tách giọng) nếu muốn bỏ giọng gốc."),
    )
    gpath = os.path.join(out_dir, "HUONG_DAN.txt")
    with open(gpath, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(guide)
    files["guide"] = gpath
    progress(100, "xong")
    return {"dir": out_dir, "files": files, "cues": cues, "speed": speed, "duration": info["duration"] / speed,
            "voice": voice_info}

