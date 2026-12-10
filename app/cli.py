"""Chạy engine không cần giao diện — mỗi lệnh là một bước (node) của quy trình trên dashboard.

    python -m app.cli info
    python -m app.cli episodes <link>
    python -m app.cli download <link> [--out DIR] [--quality "Tối đa 720p"] [--no-subs]
    python -m app.cli translate <video|.srt> [--mode translate|fix] [--asr ENGINE] [--prompt TÊN] ...
    python -m app.cli check <file.vi.srt> [--src file.zh.srt] [--fix-names auto|PATH] [--apply]
    python -m app.cli render <video> <file.vi.srt> [--out PATH] [--audio FILE] [--overrides F.json]
    python -m app.cli cut <video> --remove "10:25-hết" [--srt F]...
    python -m app.cli detect-logo <video> [--samples 24]
    python -m app.cli preview <video> [--sub file.vi.srt] [--overrides F.json] [--at 30,95] --out DIR
    python -m app.cli capcut-pack <video> <file.vi.srt> [--speed 0.8] [--voice none|auto] [--bgm]
    python -m app.cli suggest <file.vi.srt> [--video V] [--examples "tiêu đề cũ|…"] [--frames 8]
    python -m app.cli ask --system-file S.txt --user-file U.txt
    python -m app.cli ai-keys | ai-key-add <key> [--provider auto] | ai-key-set <nhà> [--enable] [--remove N] | ai-key-test [nhà]

Giao thức (xem docs/CLI.md): stdout chỉ in JSON Lines, mỗi dòng một object có "type":
log | progress | event | result | error. Mọi thứ khác (print của thư viện) bị đẩy sang stderr.
Mã thoát: 0 xong · 1 lỗi khi chạy · 2 sai tham số · 3 thiếu cấu hình (chưa có key AI…) · 130 bị dừng.
Dừng êm: tạo file ở --stop-file, hoặc gửi Ctrl+C / CTRL_BREAK_EVENT."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

PROTOCOL = 1
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_CONFIG, EXIT_STOPPED = 0, 1, 2, 3, 130


class _Out:
    """Ghi JSON Lines ra stdout thật (an toàn khi nhiều luồng cùng ghi)."""

    def __init__(self, stream):
        self.stream = stream
        self.lock = threading.Lock()
        self._last_progress = 0.0

    def emit(self, type_: str, **data):
        rec = {"type": type_, "ts": round(time.time(), 3), **data}
        line = json.dumps(rec, ensure_ascii=False, default=str)
        with self.lock:
            self.stream.write(line + "\n")
            self.stream.flush()

    def log(self, msg: str):
        for line in str(msg).splitlines() or [""]:
            self.emit("log", msg=line)

    def progress(self, pct: float, **extra):
        now = time.monotonic()
        if pct < 100 and now - self._last_progress < 0.25:      # đừng làm ngập dashboard
            return
        self._last_progress = now
        self.emit("progress", pct=round(float(pct), 1), **extra)


class Failed(Exception):
    def __init__(self, msg: str, code: int = EXIT_FAIL):
        super().__init__(msg)
        self.code = code


class Stop:
    """Cờ dừng chung: Ctrl+C / CTRL_BREAK / file --stop-file."""

    def __init__(self, stop_file: str = ""):
        self.event = threading.Event()
        self.hooks: list = []
        for sig in ("SIGINT", "SIGBREAK", "SIGTERM"):
            if hasattr(signal, sig):
                try:
                    signal.signal(getattr(signal, sig), lambda *_: self.set())
                except (ValueError, OSError):
                    pass
        if stop_file:
            threading.Thread(target=self._watch, args=(stop_file,), daemon=True).start()

    def _watch(self, path: str):
        while not self.event.is_set():
            if os.path.exists(path):
                self.set()
                return
            time.sleep(0.5)

    def set(self):
        if not self.event.is_set():
            self.event.set()
            for h in list(self.hooks):
                try:
                    h()
                except Exception:  # noqa: BLE001
                    pass

    def check(self):
        if self.event.is_set():
            raise Failed("Đã dừng", EXIT_STOPPED)


# ====================================================================== các lệnh
def cmd_info(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from .config import data_dir, sources
    from .providers import PROVIDERS
    srcs = [{"name": n, "keys": len(k), "model": m} for n, k, m, _ in sources(cfg)]
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        ffmpeg = ""
    return {
        "protocol": PROTOCOL,
        "engine_dir": str(Path(__file__).resolve().parent.parent),
        "data_dir": str(data_dir()),
        "config_found": bool(cfg),
        "providers": srcs,
        "providers_known": list(PROVIDERS),
        "keys_undecryptable": failed,
        "bili_login": bool((cfg.get("bili_login") or {}).get("cookies")),
        "ffmpeg": ffmpeg,
        "source_lang": cfg.get("source", "Tiếng Trung"),
        "target_lang": cfg.get("target", "Tiếng Việt"),
    }


def cmd_episodes(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Danh sách tập của một link: video nhiều phần (P1, P2…) hoặc tuyển tập (合集). Link trang khác = 1 tập."""
    from .bilibili import BiliError
    from .config import make_bili
    from .sources import extract
    try:
        url, site = extract(a.link)
    except ValueError as e:
        raise Failed(str(e), EXIT_USAGE)
    if site != "Bilibili":
        return {"site": site, "title": "", "kind": "single", "count": 1,
                "episodes": [{"n": 1, "url": url, "title": "", "duration": 0}]}
    bili = make_bili(cfg)
    try:
        bvid, p = bili.resolve(url)
        title, parts = bili.parts(bvid)
    except BiliError as e:
        raise Failed(str(e))
    kind = "single" if len(parts) <= 1 else ("pages" if "?p=" in parts[0].url else "season")
    eps = [{"n": x.index or i, "url": x.url, "title": x.title, "duration": x.duration} for i, x in enumerate(parts, 1)]
    cur = next((e["n"] for e in eps if bvid in e["url"] and (kind != "pages" or e["url"].endswith(f"?p={p or 1}"))), 1)
    out.log(f"{title}: {len(eps)} tập" + (f" (link đang ở tập {cur})" if len(eps) > 1 else ""))
    return {"site": site, "title": title, "kind": kind, "count": len(eps), "current": cur, "episodes": eps}


def cmd_download(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from .bilibili import QUALITIES, DownloadJob, Downloader
    from .config import make_bili
    from .sources import extract
    if a.quality not in QUALITIES:
        raise Failed(f"--quality phải là một trong: {', '.join(QUALITIES)}", EXIT_USAGE)
    try:
        url, site = extract(a.link)
    except ValueError as e:
        raise Failed(str(e), EXIT_USAGE)
    out_dir = a.out or (cfg.get("search", {}).get("out_dir") or str(Path.home() / "Videos" / "Bilibili"))
    bili = make_bili(cfg)
    title = ""
    if site == "Bilibili":
        bvid, p = bili.resolve(url)
        meta = bili.video_meta(bvid)
        title = meta.get("title") or bvid
        pages = meta.get("pages") or []
        if len(pages) > 1:
            p = p or 1
            part = next((x for x in pages if x.get("page") == p), {})
            title = f"{title} - P{p} {part.get('part', '')}".strip()
            if "?p=" not in url:
                out.log(f"Video có {len(pages)} phần, lấy phần {p}. Muốn phần khác thì dùng link có ?p=số phần.")
        job = DownloadJob(f"{bili.web}/video/{bvid}" + (f"?p={p}" if p else ""), title, out_dir, a.quality,
                          subs=not a.no_subs)
    else:
        job = DownloadJob(url, f"{site}: {url[:60]}", os.path.join(out_dir, site.split(" (")[0]), a.quality,
                          auto_title=True, cookies_browser=a.cookies or "")

    def on_update(j):
        if j.state == "running":
            out.progress(j.pct, info=j.info)

    dl = Downloader(on_update=on_update, log=out.log, bili=bili)
    stop.hooks.append(dl.stop_event.set)
    stop.check()
    dl.run(job)
    stop.check()
    if job.state != "done" or not job.file:
        raise Failed(f"Tải video lỗi: {job.info}")
    stem = Path(job.file).with_suffix("")
    subs = sorted(str(f) for f in Path(job.file).parent.glob(stem.name + ".*.srt"))
    return {"video": job.file, "title": title or Path(job.file).stem, "site": site, "subs": subs}


def cmd_translate(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from .config import glossary_for, make_providers, translate_settings
    from .pipeline import STOPPED_MSG, TranslateRun, cli_output_path, source_srt_for
    from .providers import ProviderError
    from .transcribe import is_media
    from . import srt
    inp = a.input
    if not os.path.exists(inp):
        raise Failed(f"Không thấy file: {inp}", EXIT_USAGE)
    try:
        providers = make_providers(cfg)
    except ProviderError as e:
        raise Failed(str(e), EXIT_CONFIG)
    gloss = a.glossary if a.glossary is not None else glossary_for(inp)
    st = translate_settings(cfg, gloss, prompt=a.prompt, batch_size=a.batch, threads=a.threads,
                            rpm=a.rpm, source_lang=a.source, target_lang=a.target)
    if st.glossary:
        out.log(f"Bảng thuật ngữ: {len(st.glossary)} mục ({gloss})")
    names = sorted({p.label.split(" · ")[0] for p in providers})
    out.log(f"Nguồn dịch: {', '.join(names)} — tổng {len(providers)} key")
    state = {"stage": ""}

    def on_event(e):
        if e.get("type") == "stage":
            state["stage"] = e.get("stage", "")
        out.emit("event", data=e)

    def on_progress(d, t):
        out.progress(d * 100.0 / t if t else 0, done=d, total=t, stage=state["stage"])

    vi = cli_output_path(inp, a.out_dir or "", st.source_lang, st.target_lang)
    job = TranslateRun(a.mode, [inp], a.out_dir or "", providers, st, only_transcribe=a.only_transcribe,
                       asr_engine=a.asr if a.asr is not None else cfg.get("asr", ""), stop_event=stop.event,
                       log=out.log, event=on_event, progress=on_progress, out_for=lambda _p: vi)
    msg = job.run()
    out.log(msg)
    if msg == STOPPED_MSG or stop.event.is_set():
        raise Failed("Đã dừng", EXIT_STOPPED)
    if job.ok < 1:
        raise Failed(msg)
    src = inp if not is_media(inp) else source_srt_for(inp, a.out_dir or "", st.source_lang)
    res = {"src": src if os.path.exists(src) else "", "message": msg}
    if not (a.only_transcribe and is_media(inp)):
        res["vi"] = vi
        res["cues"] = len(srt.parse(srt.read_text(vi))) if os.path.exists(vi) else 0
        res["untranslated"] = job.left.get(inp, [])
    return res


def cmd_check(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from . import srt
    from .checks import apply_fixes, check_cues, fix_path, load_fixes
    if not os.path.exists(a.sub):
        raise Failed(f"Không thấy file: {a.sub}", EXIT_USAGE)
    cues = srt.parse(srt.read_text(a.sub))
    src_path = a.src
    if src_path is None:       # tự tìm .zh.srt cạnh .vi.srt
        from .config import translate_settings
        from .pipeline import LANG_CODE
        code = LANG_CODE.get(translate_settings(cfg).source_lang, "zh")
        p = Path(a.sub)
        base = p.name.rsplit(".", 2)[0] if p.name.count(".") >= 2 else p.stem
        cand = p.with_name(f"{base}.{code}.srt")
        src_path = str(cand) if cand.exists() and cand.resolve() != p.resolve() else ""
    src_cues = srt.parse(srt.read_text(src_path)) if src_path and os.path.exists(src_path) else None

    fixes_file = ""
    if a.fix_names == "auto":
        fixes_file = fix_path(str(Path(a.sub).resolve().parent))
    elif a.fix_names:
        fixes_file = a.fix_names
    fixes = load_fixes(fixes_file) if fixes_file else []
    cues, changed = apply_fixes(cues, fixes)
    if changed and a.apply:
        bak = a.sub + ".bak"
        if not os.path.exists(bak):
            shutil.copy2(a.sub, bak)
        with open(a.sub, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(srt.compose(cues))
        out.log(f"Đã sửa {sum(c['n'] for c in changed)} chỗ tên sai trong {Path(a.sub).name} (bản cũ: {Path(bak).name})")
    target = a.target or cfg.get("target", "Tiếng Việt")
    rep = check_cues(cues, src_cues, target)
    rep.update(sub=a.sub, src=src_path or "", fixes_file=fixes_file if fixes else "",
               names_fixed=changed, names_fixed_applied=bool(changed and a.apply))
    if a.limit is not None and len(rep["items"]) > a.limit:
        rep["items_truncated"] = len(rep["items"]) - a.limit
        rep["items"] = rep["items"][:a.limit]
    return rep


def cmd_social_clip(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from types import SimpleNamespace
    from tempfile import TemporaryDirectory
    from .render import PreviewCancelled, probe
    from .social_clip import choose_clip, export_clip

    if not Path(a.video).is_file() or not 1 <= a.length <= 900:
        raise Failed("Cần MP4 đã xuất và thời lượng clip từ 1 đến 900 giây.", EXIT_USAGE)
    start, choices = a.start, []
    if start is None:
        if not a.sub or not Path(a.sub).is_file():
            raise Failed("Cần phụ đề Việt để tìm đoạn hay. Bạn cũng có thể nhập mốc thủ công.", EXIT_USAGE)
        with TemporaryDirectory() as temp:
            prompt = Path(temp) / "prompt.txt"

            def ask(text):
                prompt.write_text(text, encoding="utf-8")
                params = SimpleNamespace(user_file=str(prompt), system_file=None, timeout=60)
                return cmd_ask(params, out, stop, cfg, failed)["text"]

            choices = choose_clip(a.sub, probe(a.video)["duration"], a.length, ask)
            start = choices[0]["start"]
    stop.check()
    try:
        result = export_clip(a.video, a.out, start, a.length, stop.event)
    except PreviewCancelled:
        stop.check()
        raise
    return {**result, "choices": choices}


def cmd_dub(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    import asyncio

    try:
        import edge_tts
    except ImportError as e:
        raise Failed("Chưa cài edge-tts cho Python của engine. Chạy python -m pip install edge-tts.", EXIT_CONFIG) from e
    from .online_voice import make_dub

    if not -50 <= a.rate <= 50 or not 0 <= a.original_volume <= 100:
        raise Failed("Tốc độ phải từ -50 đến 50, âm lượng gốc từ 0 đến 100.", EXIT_USAGE)
    for path in (a.video, a.sub):
        if not Path(path).is_file():
            raise Failed(f"Không thấy file: {path}", EXIT_USAGE)
        if Path(a.out).resolve() == Path(path).resolve():
            raise Failed("File tiếng lồng phải khác file đầu vào.", EXIT_USAGE)
    return asyncio.run(make_dub(a.video, a.sub, a.out, voice=a.voice, rate=a.rate,
                                original_volume=a.original_volume, stop=stop.check, progress=out.progress, tts=edge_tts))


def cmd_render(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from . import srt
    from .render import Exporter
    for f in (a.video, a.sub):
        if not os.path.exists(f):
            raise Failed(f"Không thấy file: {f}", EXIT_USAGE)
    dst = a.out or str(Path(a.video).with_name(Path(a.video).stem + ".vietsub.mp4"))
    if os.path.exists(dst) and not a.overwrite:
        raise Failed(f"File đã có: {dst} (thêm --overwrite để ghi đè, hoặc chọn --out khác)", EXIT_USAGE)
    ex_cfg = _export_cfg(cfg, a)
    cues = srt.parse(srt.read_text(a.sub))
    ex = Exporter(a.video, cues, ex_cfg["style"], ex_cfg["cover"], ex_cfg["opts"], dst,
                  progress=lambda p, s: out.progress(p, speed=s or ""), log=out.log, look=ex_cfg["look"])
    stop.hooks.append(ex.stop)
    stop.check()
    r = ex.run()
    if r == "stopped" or stop.event.is_set():
        raise Failed("Đã dừng", EXIT_STOPPED)
    path = r or dst
    if not os.path.exists(path):
        raise Failed("Xuất video lỗi (xem log)")
    return {"out": path, "size_mb": round(os.path.getsize(path) / 1e6, 1)}


def cmd_cut(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Bỏ đoạn không phải nội dung phim (vd giới thiệu phim khác ở cuối) → <tên>_cat.mp4 + phụ đề đã dời giờ."""
    from .config import export_settings
    from .cutter import cut
    if not os.path.exists(a.video):
        raise Failed(f"Không thấy file: {a.video}", EXIT_USAGE)
    subs = [s for s in a.srt if s] if a.srt else None
    for s in subs or []:
        if not os.path.exists(s):
            raise Failed(f"Không thấy file: {s}", EXIT_USAGE)
    enc = export_settings(cfg)["opts"].encoder
    try:
        return cut(a.video, a.remove, subs, encoder=enc, log=out.log,
                   progress=lambda p: out.progress(p), stop=stop.event)
    except ValueError as e:
        raise Failed(str(e), EXIT_USAGE)
    except InterruptedError:
        raise Failed("Đã dừng", EXIT_STOPPED)


def _export_cfg(cfg: dict, a) -> dict:
    """Cài đặt xuất của app + ghi đè từ --overrides (nếu có)."""
    from .config import apply_overrides, export_settings, load_overrides
    ex = export_settings(cfg, audio_file=getattr(a, "audio", None) or "")
    try:
        return apply_overrides(ex, load_overrides(getattr(a, "overrides", None)))
    except (OSError, ValueError) as e:
        raise Failed(f"Overrides không dùng được: {e}", EXIT_USAGE)


def cmd_detect_logo(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from .detect import detect_logos
    if not os.path.exists(a.video):
        raise Failed(f"Không thấy file: {a.video}", EXIT_USAGE)
    try:
        return detect_logos(a.video, samples=a.samples, max_regions=a.max, stop=stop.event, log=out.log)
    except InterruptedError:
        raise Failed("Đã dừng", EXIT_STOPPED)


def cmd_preview(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Ảnh xem thử ở vài thời điểm: raw (gốc), before (khung cam = dải che phụ đề gốc, khung đỏ = vùng logo),
    after (đã che, đã làm mờ, có phụ đề Việt + logo của bạn — đúng như khi xuất)."""
    from . import srt
    from .detect import boxes_filter, still
    from .render import preview_frame, probe
    if not os.path.exists(a.video):
        raise Failed(f"Không thấy file: {a.video}", EXIT_USAGE)
    if a.sub and not os.path.exists(a.sub):
        raise Failed(f"Không thấy file: {a.sub}", EXIT_USAGE)
    ex = _export_cfg(cfg, a)
    info = probe(a.video)
    dur = info["duration"] or 0
    if a.at:
        try:
            times = [float(x) for x in a.at.split(",") if x.strip()]
        except ValueError:
            raise Failed("--at phải là các số giây, cách nhau dấu phẩy", EXIT_USAGE)
    else:
        times = [round(dur * 0.25, 1), round(dur * 0.6, 1)] if dur > 4 else [0.0]
    cues = srt.parse(srt.read_text(a.sub)) if a.sub else []
    os.makedirs(a.out, exist_ok=True)
    boxes = boxes_filter(ex["cover"], ex["look"].regions)
    frames = []
    for i, t in enumerate(times, 1):
        stop.check()
        p = {k: os.path.join(a.out, f"{k}_{i}.jpg") for k in ("raw", "before", "after")}
        still(a.video, t, p["raw"])
        still(a.video, t, p["before"], boxes)
        preview_frame(a.video, cues, ex["style"], ex["cover"], t, p["after"], info=info, look=ex["look"],
                      cancel=stop.event)
        frames.append({"at": t, **p})
        out.progress(100 * i / len(times))
    lk = ex["look"]
    return {"frames": frames, "width": info["w"], "height": info["h"], "duration": dur,
            "applied": {"cover": {k: getattr(ex["cover"], k) for k in ("mode", "x_pct", "y_pct", "h_pct", "blur")},
                        "regions": len([r for r in lk.regions if r.enabled]),
                        "logo": {"path": lk.logo, "pos": lk.logo_pos, "size": lk.logo_size, "opacity": lk.logo_opacity}}}


def cmd_capcut_pack(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Gói CapCut: phụ đề (giãn theo tốc độ), video đã che chưa in phụ đề, nhạc nền, giọng VieNeu, hướng dẫn."""
    from .capcut_pack import MissingDeps, PackStopped, build_pack, pack_dir_for
    for f in (a.video, a.sub):
        if not os.path.exists(f):
            raise Failed(f"Không thấy file: {f}", EXIT_USAGE)
    ex = _export_cfg(cfg, a) if not a.no_video else None
    voice = None if a.voice in (None, "none", "capcut") else ("" if a.voice == "auto" else a.voice)
    try:
        return build_pack(a.video, a.sub, a.out or pack_dir_for(a.video), ex_cfg=ex, speed=a.speed,
                          make_video=not a.no_video, bgm=a.bgm, voice=voice, voice_speed=a.voice_speed,
                          max_speed=a.max_speed, log=out.log, progress=lambda p, info="": out.progress(p, stage=info),
                          stop=stop.event)
    except PackStopped:
        raise Failed("Đã dừng", EXIT_STOPPED)
    except MissingDeps as e:
        raise Failed(str(e), EXIT_CONFIG)
    except ValueError as e:
        raise Failed(str(e), EXIT_USAGE)


def cmd_ask(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Hỏi AI một câu bằng key đã lưu (dashboard dùng cho ô chat của job). Lần lượt thử các key đến khi được."""
    import random
    from .config import make_providers
    from .providers import ProviderError, strip_thinking
    try:
        system = Path(a.system_file).read_text(encoding="utf-8-sig") if a.system_file else ""
        user = Path(a.user_file).read_text(encoding="utf-8-sig")
    except OSError as e:
        raise Failed(f"Không đọc được file: {e}", EXIT_USAGE)
    try:
        provs = make_providers(cfg)
    except ProviderError as e:
        raise Failed(str(e), EXIT_CONFIG)
    random.shuffle(provs)
    errors = []
    for p in provs[:6]:
        stop.check()
        p.timeout = a.timeout
        try:
            text = strip_thinking(p.chat(system, user) or "").strip()
            if text:
                return {"text": text, "provider": p.label.split(" · key")[0]}
            errors.append(f"{p.label}: trả lời rỗng")
        except Exception as e:  # noqa: BLE001
            from .ai_keys import friendly_error
            errors.append(f"{p.label.split(' · key')[0]}: {friendly_error(e, p.api_key)}")
            out.log(f"⚠ {errors[-1]} — thử key khác")
    raise Failed("AI không trả lời được: " + "; ".join(errors[-3:]))


def cmd_suggest(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Gợi ý đăng YouTube: tiêu đề, mô tả, hashtag, chữ + prompt thumbnail (AI) và khung hình đẹp (không cần AI)."""
    from .capcut_pack import pack_dir_for
    from .config import make_providers
    from .providers import ProviderError
    from .suggest import SuggestStopped, build_suggest
    for f in [a.sub] + ([a.video] if a.video else []):
        if not os.path.exists(f):
            raise Failed(f"Không thấy file: {f}", EXIT_USAGE)
    providers = None
    if not a.no_ai:
        try:
            providers = make_providers(cfg)
        except ProviderError as e:
            raise Failed(str(e), EXIT_CONFIG)
    ex = _export_cfg(cfg, a) if (a.video and a.overrides) else None
    out_dir = a.out or (os.path.join(pack_dir_for(a.video), "goi_y") if a.video
                        else str(Path(a.sub).with_name(Path(a.sub).name.split(".")[0] + "_goi_y")))
    examples = [x.strip() for x in (a.examples or "").split("|") if x.strip()]
    try:
        return build_suggest(a.sub, out_dir, providers, video=a.video or "", frames=0 if a.no_frames else a.frames,
                             ex_cfg=ex, examples=examples, note=a.note or "", log=out.log,
                             progress=lambda p, info="": out.progress(p, stage=info), stop=stop.event)
    except SuggestStopped:
        raise Failed("Đã dừng", EXIT_STOPPED)
    except ValueError as e:
        raise Failed(str(e), EXIT_USAGE)


# ---------------------------------------------------------------- key AI (trang Key AI của dashboard)
def _cfg_path(a) -> str:
    from .config import data_dir
    return a.config or str(data_dir() / "settings.json")


def _provider_name(name: str) -> str:
    from .providers import PROVIDERS
    if name in PROVIDERS:
        return name
    low = name.strip().lower()
    hits = [n for n in PROVIDERS if n.lower().startswith(low) or n.split(" (")[0].lower() == low]
    if len(hits) == 1:
        return hits[0]
    raise Failed(f"Không có nhà cung cấp “{name}”. Có: {', '.join(PROVIDERS)}", EXIT_USAGE)


def cmd_ai_keys(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    from .ai_keys import state
    return state(cfg, failed)


def cmd_ai_key_add(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Thêm một key, thử gọi AI một lần rồi lưu + bật nhà đó."""
    from .ai_keys import check_key, entry, guess_provider, keys_of, state, tail, update_provider
    key = (a.key or "").strip()
    if not key:
        raise Failed("Chưa có key", EXIT_USAGE)
    if any(c.isspace() for c in key):
        raise Failed("Mỗi lần chỉ thêm một key (key không được có dấu cách / xuống dòng)", EXIT_USAGE)
    name = _provider_name(a.provider) if a.provider and a.provider != "auto" else guess_provider(key)
    if not name:
        raise Failed("Không đoán được key của nhà nào — hãy chọn nhà cung cấp", EXIT_USAGE)
    pc = (cfg.get("per_provider") or {}).get(name, {})
    msg, model = "không kiểm tra", a.model or pc.get("model", "")
    if not a.no_check:
        out.log(f"Thử gọi {name} bằng key …{tail(key)}")
        ok, msg, used = check_key(name, key, a.model or pc.get("model", ""), pc.get("base_url", ""))
        if not ok:
            raise Failed(f"{name}: {msg}", EXIT_CONFIG)
        model = used or model

    def mutate(p):
        ks = keys_of(p)
        if key not in ks:
            ks.append(key)
        p["keys"] = "\n".join(ks)
        p["enabled"] = True
        if model:
            p["model"] = model

    new, failed2 = update_provider(_cfg_path(a), name, mutate)
    return {"provider": name, "check": msg,
            "entry": entry(name, new["per_provider"][name], new, failed2), "state": state(new, failed2)}


def cmd_ai_key_set(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Bật/tắt, đổi model / Base URL, xoá key thứ N hoặc xoá hết key của một nhà."""
    from .ai_keys import DEFAULT_MODEL, entry, keys_of, state, update_provider
    from .providers import PROVIDERS, current_model
    name = _provider_name(a.provider)
    if a.enable and a.disable:
        raise Failed("Chọn --enable hoặc --disable, không chọn cả hai", EXIT_USAGE)
    have = keys_of((cfg.get("per_provider") or {}).get(name, {}))
    bad = [n for n in a.remove if n < 1 or n > len(have)]
    if bad:
        raise Failed(f"Không có key số {bad[0]} (nhà này có {len(have)} key)", EXIT_USAGE)
    if a.enable and not have and PROVIDERS[name]["kind"] != "hf_local":
        raise Failed(f"{name} chưa có key — thêm key trước rồi mới bật", EXIT_USAGE)

    def mutate(p):
        if a.remove_all:
            p["keys"] = ""
            p["enabled"] = False
        elif a.remove:
            ks = keys_of(p)
            p["keys"] = "\n".join(k for i, k in enumerate(ks, 1) if i not in a.remove)
            if not keys_of(p):
                p["enabled"] = False
        if a.model is not None:
            p["model"] = a.model.strip()
        if a.base_url is not None:
            p["base_url"] = a.base_url.strip()
        if a.enable:
            p["enabled"] = True
        if a.disable:
            p["enabled"] = False
        if p.get("enabled"):            # bật mà chưa có model / model đã ngừng -> model gợi ý còn chạy
            p["model"] = current_model(name, p.get("model") or (PROVIDERS[name]["models"] or [DEFAULT_MODEL.get(name, "")])[0])

    new, failed2 = update_provider(_cfg_path(a), name, mutate)
    return {"provider": name, "entry": entry(name, new["per_provider"][name], new, failed2),
            "state": state(new, failed2)}


def cmd_ai_key_test(a, out: _Out, stop: Stop, cfg: dict, failed: list) -> dict:
    """Thử từng key đã lưu của một nhà (hoặc mọi nhà đang dùng): gọi AI một câu ngắn."""
    from .ai_keys import check_key, keys_of, tail
    from .config import sources
    per = cfg.get("per_provider") or {}
    names = [_provider_name(a.provider)] if a.provider else [n for n, k, m, _ in sources(cfg) if k]
    res = []
    for name in names:
        pc = per.get(name, {})
        ks = keys_of(pc)
        if not ks:
            res.append({"provider": name, "n": 0, "tail": "", "ok": False, "msg": "chưa có key"})
        for i, k in enumerate(ks, 1):
            stop.check()
            out.log(f"Thử {name} key {i} (…{tail(k)})")
            ok, msg, used = check_key(name, k, pc.get("model", ""), pc.get("base_url", ""))
            res.append({"provider": name, "n": i, "tail": tail(k), "ok": ok, "msg": msg, "model": used})
    return {"results": res, "ok": sum(r["ok"] for r in res), "total": len(res)}


# ====================================================================== khung chạy
def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m app.cli", description="Engine vietsub_video chạy không giao diện")
    ap.add_argument("--config", help="đường dẫn settings.json (mặc định: data/settings.json của app)")
    ap.add_argument("--stop-file", default="", help="tạo file này để yêu cầu dừng êm")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("info", help="kiểm tra engine, cấu hình, nguồn AI (không in key)")

    p = sub.add_parser("episodes", help="liệt kê các tập của link (nhiều phần P1, P2… hoặc tuyển tập 合集)")
    p.add_argument("link")

    p = sub.add_parser("download", help="tải video (kèm phụ đề có sẵn của Bilibili)")
    p.add_argument("link")
    p.add_argument("--out", help="thư mục lưu")
    p.add_argument("--quality", default="Cao nhất có thể")
    p.add_argument("--no-subs", action="store_true", help="không tải phụ đề có sẵn")
    p.add_argument("--cookies", choices=["firefox", "edge", "chrome"], help="lấy cookie trình duyệt (Douyin hay cần)")

    p = sub.add_parser("translate", help="nghe giọng (nếu là video và chưa có .zh.srt) rồi dịch")
    p.add_argument("input", help="video hoặc file .srt gốc")
    p.add_argument("--mode", choices=["translate", "fix"], default="translate", help="fix = chỉ dịch lại câu sót")
    p.add_argument("--out-dir", default="")
    p.add_argument("--only-transcribe", action="store_true", help="chỉ nghe giọng ra .zh.srt, không dịch")
    p.add_argument("--asr", default=None, help='engine nghe giọng ("" = Gemini/Vertex; mặc định theo app)')
    p.add_argument("--prompt", default=None, help="tên file prompt trong data/prompts, hoặc đường dẫn đầy đủ tới file .txt")
    p.add_argument("--glossary", default=None, help='bảng thuật ngữ (mặc định <thư mục phim>/thuat_ngu.json, "" = không dùng)')
    p.add_argument("--batch", type=int, default=None)
    p.add_argument("--threads", type=int, default=None)
    p.add_argument("--rpm", type=int, default=None)
    p.add_argument("--source", default=None, help='vd "Tiếng Trung"')
    p.add_argument("--target", default=None, help='vd "Tiếng Việt"')

    p = sub.add_parser("check", help="kiểm tra phụ đề đã dịch + sửa tên sai (báo cáo cho cổng duyệt)")
    p.add_argument("sub", help="file .vi.srt")
    p.add_argument("--src", default=None, help="file phụ đề gốc (mặc định tự tìm .zh.srt cạnh bên)")
    p.add_argument("--fix-names", default="auto", help='"auto" = <thư mục phim>/sua_ten.json · đường dẫn · "" = tắt')
    p.add_argument("--apply", action="store_true", help="ghi bản đã sửa tên vào file (giữ .bak)")
    p.add_argument("--target", default=None)
    p.add_argument("--limit", type=int, default=200, help="tối đa số câu liệt kê trong báo cáo")

    p = sub.add_parser("render", help="in phụ đề vào video theo cài đặt tab Xuất video")
    p.add_argument("video")
    p.add_argument("sub")
    p.add_argument("--out", default=None, help="mặc định <tên>.vietsub.mp4")
    p.add_argument("--audio", default=None, help="file tiếng thay thế (vd .vi.dub.m4a)")
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--overrides", default=None, help="file JSON ghi đè vùng che / vùng logo / logo / kiểu chữ")

    p = sub.add_parser("cut", help="bỏ đoạn không phải nội dung phim → <tên>_cat.mp4 + phụ đề đã dời giờ")
    p.add_argument("video")
    p.add_argument("--remove", required=True, help='đoạn cần bỏ, vd "10:25-hết" hoặc "0-0:05, 10:25-hết"')
    p.add_argument("--srt", action="append", default=[],
                   help="phụ đề cần dời giờ (lặp lại được; mặc định: mọi <tên>.<ngôn ngữ>.srt cạnh video)")

    p = sub.add_parser("detect-logo", help="dò logo / watermark đứng yên ở mép khung hình")
    p.add_argument("video")
    p.add_argument("--samples", type=int, default=36, help="số khung hình lấy mẫu")
    p.add_argument("--max", type=int, default=4, help="tối đa số vùng trả về")

    p = sub.add_parser("preview", help="ảnh xem thử trước/sau khi che chữ, làm mờ logo, chèn phụ đề + logo")
    p.add_argument("video")
    p.add_argument("--sub", default=None, help="file .vi.srt để in phụ đề vào ảnh 'sau'")
    p.add_argument("--overrides", default=None)
    p.add_argument("--at", default="", help="các giây cần chụp, vd 30,95 (mặc định 25%% và 60%% thời lượng)")
    p.add_argument("--out", required=True, help="thư mục lưu ảnh")

    p = sub.add_parser("social-clip", help="xuất bản dọc từ MP4 đã dựng")
    p.add_argument("video")
    p.add_argument("--sub")
    p.add_argument("--out", required=True)
    p.add_argument("--start", type=float, help="giây bắt đầu; để trống để AI chọn")
    p.add_argument("--length", type=float, default=600)

    p = sub.add_parser("dub", help="tạo giọng Việt online theo phụ đề và trộn tiếng gốc")
    p.add_argument("video")
    p.add_argument("sub")
    p.add_argument("--out", required=True)
    p.add_argument("--voice", default="vi-VN-HoaiMyNeural")
    p.add_argument("--rate", type=int, default=12)
    p.add_argument("--original-volume", type=int, default=15)

    p = sub.add_parser("capcut-pack", help="gói kéo-thả vào CapCut: phụ đề, video đã che, nhạc nền, giọng đọc")
    p.add_argument("video")
    p.add_argument("sub", help="file .vi.srt")
    p.add_argument("--out", default=None, help="thư mục gói (mặc định <tên>_capcut cạnh video)")
    p.add_argument("--speed", type=float, default=1.0, help="tốc độ video, vd 0.8 (phụ đề/giọng/nhạc nền giãn theo)")
    p.add_argument("--no-video", action="store_true", help="không xuất video đã che (tự che trong CapCut)")
    p.add_argument("--overrides", default=None, help="vùng che / vùng logo / logo cho video đã che")
    p.add_argument("--bgm", action="store_true", help="tách nhạc nền bỏ giọng gốc (cần onnxruntime)")
    p.add_argument("--voice", default="none",
                   help='"none"/"capcut" = dùng giọng CapCut Pro (mặc định) · "auto" = giọng VieNeu mặc định · id giọng VieNeu')
    p.add_argument("--voice-speed", type=float, default=1.0, help="tốc độ giọng VieNeu, vd 1.2 = 120%%")
    p.add_argument("--max-speed", type=float, default=1.35, help="câu dài hơn chỗ trống được đọc nhanh tối đa bao nhiêu")

    p = sub.add_parser("suggest", help="gợi ý đăng YouTube: tiêu đề, mô tả, hashtag, prompt thumbnail, khung hình đẹp")
    p.add_argument("sub", help="file .vi.srt của tập")
    p.add_argument("--video", default=None, help="video để chọn khung hình đẹp")
    p.add_argument("--out", default=None, help="thư mục lưu (mặc định <tên>_capcut/goi_y cạnh video)")
    p.add_argument("--frames", type=int, default=8, help="số khung hình đẹp")
    p.add_argument("--no-frames", action="store_true")
    p.add_argument("--no-ai", action="store_true", help="chỉ chọn khung hình, không gọi AI")
    p.add_argument("--overrides", default=None, help="che phụ đề gốc / logo cũ trên khung hình (như render)")
    p.add_argument("--examples", default="", help="tiêu đề cũ của kênh để bắt chước, cách nhau dấu |")
    p.add_argument("--note", default="", help="ghi chú cho AI (vd: nhấn mạnh sư tôn)")

    p = sub.add_parser("ask", help="hỏi AI một câu bằng key đã lưu (ô chat của dashboard)")
    p.add_argument("--system-file", default="", help="file .txt chứa hướng dẫn hệ thống")
    p.add_argument("--user-file", required=True, help="file .txt chứa câu hỏi")
    p.add_argument("--timeout", type=float, default=90, help="giây chờ mỗi lần gọi")

    sub.add_parser("ai-keys",help="danh sách nhà cung cấp AI + key đã lưu (chỉ 4 ký tự cuối) + link lấy key miễn phí")

    p = sub.add_parser("ai-key-add", help="thêm key, kiểm tra rồi lưu + bật")
    p.add_argument("key", nargs="?", default="", help="API key (mỗi lần một key)")
    p.add_argument("--provider", default="auto", help="tên nhà cung cấp; auto = đoán theo tiền tố key")
    p.add_argument("--model", default="", help="model muốn dùng (mặc định: model đang lưu / gợi ý)")
    p.add_argument("--no-check", action="store_true", help="lưu luôn, không thử gọi AI")

    p = sub.add_parser("ai-key-set", help="bật/tắt, đổi model, xoá key của một nhà cung cấp")
    p.add_argument("provider")
    p.add_argument("--enable", action="store_true")
    p.add_argument("--disable", action="store_true")
    p.add_argument("--model", default=None)
    p.add_argument("--base-url", default=None, help="chỉ cho nhà tùy chỉnh (chuẩn OpenAI)")
    p.add_argument("--remove", type=int, action="append", default=[], help="xoá key số N (lặp lại được)")
    p.add_argument("--remove-all", action="store_true", help="xoá hết key của nhà này và tắt")

    p = sub.add_parser("ai-key-test", help="thử từng key đã lưu (mặc định: mọi nhà đang dùng)")
    p.add_argument("provider", nargs="?", default="")
    return ap


COMMANDS = {"info": cmd_info, "episodes": cmd_episodes, "download": cmd_download, "translate": cmd_translate,
            "check": cmd_check, "render": cmd_render, "dub": cmd_dub, "social-clip": cmd_social_clip,
            "detect-logo": cmd_detect_logo, "preview": cmd_preview,
            "capcut-pack": cmd_capcut_pack, "suggest": cmd_suggest, "cut": cmd_cut, "ask": cmd_ask,
            "ai-keys": cmd_ai_keys, "ai-key-add": cmd_ai_key_add, "ai-key-set": cmd_ai_key_set,
            "ai-key-test": cmd_ai_key_test}


def main(argv: list[str] | None = None) -> int:
    real = sys.stdout
    try:
        real.reconfigure(encoding="utf-8", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    out = _Out(real)
    ap = _parser()
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        if e.code not in (0, None):
            out.emit("error", msg="Sai tham số (xem --help)", code=EXIT_USAGE)
            return EXIT_USAGE
        return EXIT_OK
    sys.stdout = sys.stderr                  # print lạc của thư viện không làm hỏng JSON Lines
    stop = Stop(a.stop_file)
    t0 = time.monotonic()
    out.emit("start", cmd=a.cmd, protocol=PROTOCOL, pid=os.getpid())
    try:
        from .config import load_config
        try:
            cfg, failed = load_config(a.config)
        except (OSError, ValueError) as e:
            raise Failed(f"Không đọc được cấu hình: {e}", EXIT_CONFIG)
        if failed:
            out.log("⚠ Không giải mã được key của: " + ", ".join(failed) + " (mở app trên đúng tài khoản Windows để nhập lại)")
        res = COMMANDS[a.cmd](a, out, stop, cfg, failed)
        out.emit("result", cmd=a.cmd, ok=True, seconds=round(time.monotonic() - t0, 1), data=res)
        return EXIT_OK
    except Failed as e:
        out.emit("error", msg=str(e), code=e.code, stopped=e.code == EXIT_STOPPED)
        return e.code
    except KeyboardInterrupt:
        out.emit("error", msg="Đã dừng", code=EXIT_STOPPED, stopped=True)
        return EXIT_STOPPED
    except Exception as e:  # noqa: BLE001
        out.emit("error", msg=f"{type(e).__name__}: {e}", code=EXIT_FAIL)
        return EXIT_FAIL
    finally:
        sys.stdout = real


if __name__ == "__main__":
    sys.exit(main())
