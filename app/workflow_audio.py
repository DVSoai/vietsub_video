"""Reusable narration stage for the automatic video workflow."""
import hashlib
import json
import os
from pathlib import Path

from .dub import (Character, MixOptions, Project, TTSEngine, fit_lines,
                  lines_from_srt, mix, synth_lines, _ffmpeg, _run_stoppable)
from .vocal import Stopped, load_audio, save_wav, separate_file


def narrate(video, subtitles, voice, stop, log, progress):
    def check():
        if stop.is_set():
            raise Stopped()

    source = Path(video).resolve()
    stat = source.stat()
    identity = f"{source}|{stat.st_size}|{stat.st_mtime_ns}"
    source_key = hashlib.sha256(identity.encode()).hexdigest()[:20]
    folder = source.parent / (source.stem + "_auto") / source_key
    folder.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(Path(subtitles).read_bytes() + voice.encode()).hexdigest()
    output = folder / (fingerprint + ".m4a")
    if output.is_file() and output.stat().st_size:
        log("  Dùng lại giọng đã tạo cho đúng bản dịch và giọng đã chọn")
        return str(output)
    check()
    engine = TTSEngine(log)
    voices = engine.voices()
    if voice and voice not in {item[0] for item in voices}:
        raise ValueError("Mã giọng VieNeu không tồn tại: " + voice)
    project = Project(str(source), str(folder))
    project.lines = lines_from_srt(subtitles)
    if not project.lines:
        raise ValueError("Phụ đề Việt trống")
    project.characters = [Character("Người kể", voice=voice)]
    for line in project.lines:
        line.speaker = "Người kể"
    project.save()
    check()
    instrumental, vocals = folder / "instrumental.wav", folder / "vocals.wav"
    marker = folder / "separated.json"
    if not (marker.exists() and instrumental.exists() and vocals.exists()):
        log("  Đang tách lời thoại gốc khỏi nhạc nền")
        separate_file(str(source), str(instrumental), str(vocals), log=log,
                      progress=lambda d, t: progress(d * 100 / t if t else 0), stop=stop)
        check()
        marker.write_text(json.dumps({"source": identity}), encoding="utf-8")
    wavs = synth_lines(engine, project, str(folder / "tts"), log=log, stop=stop,
                       progress=lambda d, t: progress(d * 100 / t if t else 0))
    check()
    fitted, starts = fit_lines(project.lines, wavs, 1.35, engine.sr, log=log)
    bg = load_audio(str(instrumental), sr=engine.sr)
    audio = mix(project.lines, fitted, bg, MixOptions(), engine.sr, starts=starts)
    check()
    temporary = folder / "mix.wav"
    partial = output.with_suffix(".partial.m4a")
    try:
        save_wav(str(temporary), audio, engine.sr)
        rc, error = _run_stoppable([_ffmpeg(), "-nostdin", "-v", "error", "-y", "-i",
                                   str(temporary), "-c:a", "aac", "-b:a", "192k", str(partial)], stop)
        check()
        if rc:
            raise RuntimeError(error[-1500:])
        os.replace(partial, output)
    finally:
        temporary.unlink(missing_ok=True)
        partial.unlink(missing_ok=True)
    return str(output)
