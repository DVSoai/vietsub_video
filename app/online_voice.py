"""Tạo tiếng lồng từ SRT bằng Edge TTS và trộn với tiếng gốc."""
from __future__ import annotations

import asyncio
import math
import re
import subprocess
import tempfile
import wave
from pathlib import Path

from . import srt
from .render import probe
from .transcribe import ffmpeg_exe

SAMPLE_RATE = 24000


def _silence(wav, frames):
    chunk = bytes(SAMPLE_RATE * 2)
    while frames > 0:
        count = min(frames, SAMPLE_RATE)
        wav.writeframesraw(chunk[:count * 2])
        frames -= count


def _ffmpeg(exe, args, data=None):
    return subprocess.run(
        [exe, "-hide_banner", "-loglevel", "error", "-y", *args],
        input=data, capture_output=True, check=True,
    ).stdout


async def make_dub(video, subtitle, output, *, voice, rate, original_volume, stop, progress, tts):
    exe = ffmpeg_exe()
    if not exe:
        raise ValueError("Cần FFmpeg để ghép giọng Việt")
    info = probe(video)
    if not info["duration"]:
        raise ValueError("Không đọc được thời lượng video")
    total_frames = round(info["duration"] * SAMPLE_RATE)
    cues = []
    for cue in srt.parse(srt.read_text(subtitle)):
        text = " ".join(re.sub(r"<[^>]*>", "", cue.text).split())
        start = srt._ms(cue.start) * SAMPLE_RATE // 1000
        end = min(total_frames, srt._ms(cue.end) * SAMPLE_RATE // 1000)
        if text and end > start:
            cues.append((start, end, text))
    cues.sort(key=lambda cue: cue[0])
    if not cues:
        raise ValueError("Phụ đề Việt không có câu để đọc")
    destination = Path(output).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vietsub-voice-", dir=destination.parent) as temp:
        folder = Path(temp)
        track, clip, mixed = folder / "voice.wav", folder / "cue.mp3", folder / "dub.m4a"
        frames = 0
        spoken = 0
        raw_format = ["-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE)]
        with wave.open(str(track), "wb") as wav:
            wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for i, (start, end, text) in enumerate(cues):
                stop()
                start = max(start, frames)
                if i + 1 < len(cues) and cues[i + 1][0] > start:
                    end = min(end, cues[i + 1][0])
                slot = end - start
                if slot <= 0:
                    continue
                await asyncio.wait_for(tts.Communicate(text, voice, rate=f"{rate:+d}%").save(str(clip)), 25)
                samples = _ffmpeg(exe, ["-i", str(clip), *raw_format, "pipe:1"])
                if not samples:
                    raise ValueError(f"Dịch vụ đọc giọng trả audio rỗng ở câu {i + 1}")
                ratio = len(samples) / (2 * slot)
                if ratio > 1:
                    stages = max(1, math.ceil(math.log2(ratio)))
                    tempo = ",".join([f"atempo={ratio ** (1 / stages):.8f}"] * stages)
                    samples = _ffmpeg(exe, [*raw_format, "-i", "pipe:0", "-af", tempo,
                                            *raw_format, "pipe:1"], samples)
                samples = samples[:slot * 2]
                _silence(wav, start - frames)
                wav.writeframesraw(samples)
                frames = start + len(samples) // 2
                spoken += 1
                progress(100 * spoken / len(cues), info=f"Đã đọc {spoken}/{len(cues)} câu")
            _silence(wav, total_frames - frames)
        stop()
        args = ["-i", str(track)]
        if info["has_audio"] and original_volume:
            args += ["-i", video, "-filter_complex",
                     f"[1:a:0]volume={original_volume / 100}[original];"
                     "[0:a][original]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=0:latency=1[a]",
                     "-map", "[a]"]
        _ffmpeg(exe, [*args, "-c:a", "aac", "-b:a", "128k", str(mixed)])
        stop()
        mixed.replace(destination)
    return {"audio": str(destination), "cues": spoken, "voice": voice}
