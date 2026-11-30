"""Chạy dịch / nghe giọng cho một danh sách file (không dùng Qt).

Dùng chung cho tab Dịch (gui.Worker bọc lại bằng QThread + signal), tab Tự động và `python -m app.cli`."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from . import srt
from .providers import ProviderError
from .transcribe import Transcriber, is_media
from .translator import Stopped, Translator, needs_retranslation

LANG_CODE = {"Tiếng Việt": "vi", "Tiếng Anh": "en", "Tiếng Trung": "zh", "Tiếng Nhật": "ja",
             "Tiếng Hàn": "ko", "Tiếng Thái": "th", "Tiếng Indonesia": "id", "Tiếng Pháp": "fr",
             "Tiếng Tây Ban Nha": "es", "Tiếng Nga": "ru"}
STOPPED_MSG = "Đã dừng."


def output_path_for(inp: str, out_dir: str, target_lang: str) -> str:
    p = Path(inp)
    folder = Path(out_dir) if out_dir else p.parent
    return str(folder / f"{p.stem}.{LANG_CODE.get(target_lang, 'out')}.srt")


def source_srt_for(inp: str, out_dir: str, source_lang: str) -> str:
    """File phụ đề gốc tạo ra từ video (vd: tap1.zh.srt)."""
    return output_path_for(inp, out_dir, source_lang)


def cli_output_path(inp: str, out_dir: str, source_lang: str, target_lang: str) -> str:
    """Như output_path_for nhưng 'tap1.zh.srt' -> 'tap1.vi.srt' (giữ quy ước <tên>.<ngôn ngữ>.srt)."""
    p = Path(inp)
    code = LANG_CODE.get(source_lang, "")
    if p.suffix.lower() == ".srt" and code and p.stem.lower().endswith("." + code):
        p = p.with_name(p.stem[: -len(code) - 1] + ".srt")
    folder = Path(out_dir) if out_dir else Path(inp).parent
    return str(folder / f"{p.stem}.{LANG_CODE.get(target_lang, 'out')}.srt")


def _nop(*_a, **_k):
    pass


class TranslateRun:
    """mode: "translate" (dịch mới) | "fix" (chỉ dịch lại câu sót trong file đã dịch).

    Các hàm báo tiến độ giống signal của gui.Worker: log(str), event(dict), progress(done, total),
    file_progress(i, n). run() trả về thông báo kết thúc như "Xong 1/1 file." / "Đã dừng." / "Lỗi: …"."""

    def __init__(self, mode, files, out_dir, providers, settings, only_transcribe=False, asr_engine="",
                 stop_event: threading.Event | None = None, log=_nop, event=_nop, progress=_nop, file_progress=_nop,
                 out_for=None):
        self.mode, self.files, self.out_dir = mode, files, out_dir
        self.providers, self.settings = providers, settings
        self.only_transcribe, self.asr_engine = only_transcribe, asr_engine
        self.stop_event = stop_event or threading.Event()
        self.log, self.event, self.progress, self.file_progress = log, event, progress, file_progress
        self.out_for = out_for or (lambda path: output_path_for(path, self.out_dir, self.settings.target_lang))
        self.ok = 0
        self.left: dict[str, list[int]] = {}   # file -> các câu còn chưa dịch được

    def _source_cues(self, path: str) -> list:
        """Phụ đề gốc: đọc file .srt, hoặc nghe giọng từ video (có sẵn .zh.srt thì dùng lại)."""
        if not is_media(path):
            return srt.parse(srt.read_text(path))
        src = source_srt_for(path, self.out_dir, self.settings.source_lang)
        if os.path.exists(src) and (self.mode == "fix" or not self.only_transcribe):
            if self.mode == "fix" or os.path.getmtime(src) >= os.path.getmtime(path):
                self.log(f"  Dùng lại phụ đề gốc đã nghe: {Path(src).name}")
                return srt.parse(srt.read_text(src))
        if self.mode == "fix":
            return []
        tc = Transcriber(self.providers, self.settings.source_lang, self.settings.custom_prompt,
                         threads=min(self.settings.threads, 8), stop=self.stop_event, engine=self.asr_engine,
                         log=self.log, progress=self.progress, event=self.event)
        cues = tc.run(path)
        if self.stop_event.is_set():
            raise Stopped()
        if cues:
            Path(src).parent.mkdir(parents=True, exist_ok=True)
            with open(src, "w", encoding="utf-8-sig", newline="\r\n") as f:
                f.write(srt.compose(cues))
            self.log(f"  ✔ Đã nghe xong {len(cues)} câu → {src}")
        return cues

    def run(self) -> str:
        tr = Translator(self.providers, self.settings, self.stop_event)
        tr.cb.log = self.log
        tr.cb.progress = self.progress
        tr.cb.event = self.event
        try:
            for fi, path in enumerate(self.files, 1):
                if self.stop_event.is_set():
                    break
                self.file_progress(fi, len(self.files))
                self.event({"type": "file", "name": Path(path).name, "i": fi, "n": len(self.files)})
                self.log(f"━━ [{fi}/{len(self.files)}] {Path(path).name}")
                cues = self._source_cues(path)
                if not cues:
                    self.log("  ✖ Không có câu phụ đề nào (file rỗng hoặc video không có lời thoại)")
                    continue
                if self.only_transcribe and is_media(path) and self.mode == "translate":
                    self.ok += 1
                    continue
                out = self.out_for(path)
                if self.mode == "translate":
                    res = tr.translate_cues(cues)
                else:  # fix: chỉ dịch lại câu sót trong file output đã có
                    if not os.path.exists(out):
                        self.log(f"  ✖ Chưa có file kết quả: {out}")
                        continue
                    old = {i + 1: c.text for i, c in enumerate(srt.parse(srt.read_text(out)))}
                    if len(old) != len(cues):
                        self.log(f"  ⚠ Số câu khác nhau (gốc {len(cues)}, đã dịch {len(old)}) — so theo thứ tự")
                    self.event({"type": "stage", "stage": "fix", "text": "Đang so file gốc với file đã dịch"})
                    miss = [c.index for c in cues
                            if needs_retranslation(c.text, old.get(c.index), self.settings.source_lang)]
                    self.log(f"  Tìm thấy {len(miss)} câu dịch sót")
                    if not miss:
                        self.ok += 1
                        continue
                    res = tr.translate_cues(cues, only_ids=miss, existing=old)
                left = [c.index for c in cues
                        if needs_retranslation(c.text, res.get(c.index), self.settings.source_lang)]
                new_cues = [srt.Cue(c.index, c.start, c.end, res.get(c.index) or c.text, c.extra)
                            for c in cues]
                self.event({"type": "stage", "stage": "save", "text": f"Đang lưu {Path(out).name}"})
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                with open(out, "w", encoding="utf-8-sig", newline="\r\n") as f:
                    f.write(srt.compose(new_cues))
                msg = f"  ✔ Đã lưu {out}"
                if left:
                    self.left[path] = left
                    preview = ", ".join(map(str, left[:15])) + ("…" if len(left) > 15 else "")
                    msg += f"\n  ⚠ Còn {len(left)} câu chưa dịch được (giữ nguyên bản gốc): {preview}"
                self.log(msg)
                self.ok += 1
        except Stopped:
            return STOPPED_MSG
        except ProviderError as e:
            return f"Lỗi API (không thử lại được): {e}"
        except Exception as e:  # noqa: BLE001
            return f"Lỗi: {type(e).__name__}: {e}"
        return STOPPED_MSG if self.stop_event.is_set() else f"Xong {self.ok}/{len(self.files)} file."
