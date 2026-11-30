"""Đọc data/settings.json và dựng các đối tượng chạy việc mà không cần giao diện (không dùng Qt).

Giống hệt cách giao diện dựng (gui.MainWindow._sources/_make_translate_providers/translate_settings,
render_page._style/_cover/_opts/_look) để CLI chạy ra cùng kết quả với app."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import fields
from pathlib import Path

from . import srt
from .providers import PROVIDERS, ProviderError, make_provider
from .secure_store import restore_config_partial
from .translator import Settings, load_glossary

NO_PROMPT = "(Không dùng prompt riêng)"
GLOSSARY_FILE = "thuat_ngu.json"     # giống glossary_dialog.FILE_NAME


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """Thư mục data/ của app; biến môi trường VIETSUB_DATA ghi đè (dùng cho test / dashboard)."""
    env = os.environ.get("VIETSUB_DATA", "").strip()
    return Path(env) if env else app_dir() / "data"


def load_config(path: str | os.PathLike | None = None) -> tuple[dict, list[str]]:
    """(cấu hình đã giải mã key, các nhà không giải mã được key). Không có file thì ({}, [])."""
    p = Path(path) if path else data_dir() / "settings.json"
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, []
    return restore_config_partial(raw)


# ---------------------------------------------------------------- AI
def _keys_of(name: str, pc: dict) -> list[str]:
    if PROVIDERS[name]["kind"] == "hf_local":
        return ["local"]
    return [k.strip() for k in (pc.get("keys") or "").splitlines() if k.strip()]


def sources(cfg: dict) -> list[tuple[str, list[str], str, dict]]:
    """Các nguồn AI sẽ dùng: [(tên, keys, model, cấu hình nhà)].
    Không bật nhà nào -> chỉ dùng nhà đang chọn (cfg["provider"])."""
    per = cfg.get("per_provider", {})
    out = []
    for name in PROVIDERS:
        pc = per.get(name, {})
        keys = _keys_of(name, pc)
        if pc.get("enabled") and keys and pc.get("model"):
            out.append((name, keys, pc["model"], pc))
    cur = cfg.get("provider", "")
    if not out and cur in PROVIDERS:
        pc = per.get(cur, {})
        out.append((cur, _keys_of(cur, pc), pc.get("model", ""), pc))
    return out


def make_providers(cfg: dict) -> list:
    provs = []
    for name, keys, model, pc in sources(cfg):
        if not keys:
            raise ProviderError(f"{name}: chưa nhập API key")
        if not model:
            raise ProviderError(f"{name}: chưa chọn mô hình")
        provs += [make_provider(name, k, model, pc.get("base_url", ""), pc.get("project", ""), pc.get("location", ""))
                  for k in keys]
    if not provs:
        raise ProviderError("Chưa nhập API key (mở app → Cài đặt AI để thêm key)")
    return provs


def prompt_text(cfg: dict, name: str | None = None) -> str:
    name = name if name is not None else cfg.get("prompt", NO_PROMPT)
    if not name or name == NO_PROMPT:
        return ""
    try:
        text = srt.read_text(str(data_dir() / "prompts" / name))
    except OSError:
        return ""
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))


def glossary_for(video_or_srt: str) -> str:
    """Bảng thuật ngữ dùng chung của bộ phim: <thư mục phim>/thuat_ngu.json."""
    return os.path.join(str(Path(video_or_srt).resolve().parent), GLOSSARY_FILE)


def translate_settings(cfg: dict, gloss_path: str = "", prompt: str | None = None, **over) -> Settings:
    st = Settings(
        source_lang=cfg.get("source", "Tiếng Trung"), target_lang=cfg.get("target", "Tiếng Việt"),
        threads=cfg.get("threads", 10), batch_size=cfg.get("batch", 40), rpm=cfg.get("rpm", 0),
        custom_prompt=prompt_text(cfg, prompt),
        glossary=(load_glossary(gloss_path) or None) if gloss_path and os.path.exists(gloss_path) else None,
        refine=cfg.get("refine", False),
    )
    for k, v in over.items():
        if v is not None and hasattr(st, k):
            setattr(st, k, v)
    return st


# ---------------------------------------------------------------- Bilibili
def make_bili(cfg: dict):
    from .bilibili import Bili
    b = Bili()
    login = (cfg.get("bili_login") or {}).get("cookies") or ""
    if login:
        try:
            b.set_login(json.loads(login))
        except (ValueError, TypeError):
            pass
    return b


# ---------------------------------------------------------------- xuất video
def _pick(cls, d: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in (d or {}).items() if k in names})


def export_settings(cfg: dict, audio_file: str = "") -> dict:
    """{style, cover, opts, look} như tab Xuất video đang lưu (cfg["render"])."""
    from .render import Cover, EditRegion, ExportOpts, Look, SubStyle, font_catalog
    r = cfg.get("render", {})
    style = _pick(SubStyle, r.get("style"))
    if not r.get("style"):
        style.font_family = "Arial" if sys.platform == "win32" else "DejaVu Sans"
    try:
        style.font_files = font_catalog().get(style.font_family, [])
    except Exception:  # noqa: BLE001  (thiếu font thì ffmpeg dùng font mặc định)
        style.font_files = []
    cover = _pick(Cover, r.get("cover"))
    look = _pick(Look, r.get("look"))
    look.regions = [_pick(EditRegion, x) if isinstance(x, dict) else x for x in (look.regions or [])]
    crf = [18, 20, 23][min(max(int(r.get("quality", 1)), 0), 2)]
    opts = ExportOpts(encoder="nvenc" if r.get("encoder", 0) == 1 else "x264", crf=crf, audio_file=audio_file)
    return {"style": style, "cover": cover, "opts": opts, "look": look}
