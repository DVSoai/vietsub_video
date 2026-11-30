"""Quản lý API key AI không cần giao diện: danh sách nhà cung cấp + trạng thái key, kiểm tra key, thêm/xoá/bật/tắt.

Dùng chung cho hộp thoại “Kết nối AI miễn phí” của app và các lệnh `ai-*` của CLI (trang Key AI trên dashboard).
Không import Qt. Không bao giờ trả key ra ngoài: chỉ trả 4 ký tự cuối.

Ghi cấu hình chỉ đụng đúng một nhà cung cấp trong settings.json (giải mã → sửa → mã hoá DPAPI lại), các nhà khác
giữ nguyên từng byte — kể cả key không giải mã được trên tài khoản Windows hiện tại."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests

from .providers import PROVIDERS, ProviderError, current_model, make_provider, model_gone
from .secure_store import protect_config, restore_config_partial

# tiền tố key để tự nhận ra nhà cung cấp
KEY_PATTERNS = {
    "Groq (miễn phí)": r"^gsk_[A-Za-z0-9]{20,}$",
    "Cerebras (miễn phí)": r"^csk-[A-Za-z0-9]{20,}$",
    "NVIDIA NIM (miễn phí)": r"^nvapi-[A-Za-z0-9_\-]{20,}$",
    "Zhipu GLM (miễn phí)": r"^[0-9a-f]{32}\.[A-Za-z0-9]{10,}$",
    "SiliconFlow (miễn phí)": r"^sk-[a-z]{40,}$",
    "OpenRouter": r"^sk-or-v1-[0-9a-f]{40,}$",
    "Gemini": r"^AIza[0-9A-Za-z_\-]{30,}$",
}
EXTRA = {   # nhà cung cấp có gói miễn phí sẵn trong app nhưng không thuộc nhóm "(miễn phí)"
    "Gemini": ("https://aistudio.google.com/apikey", "Google AI Studio: Gemini Flash có hạn mức miễn phí mỗi ngày."),
    "OpenRouter": ("https://openrouter.ai/keys", "Các model có đuôi :free gọi miễn phí (giới hạn lượt/ngày)."),
}
DEFAULT_MODEL = {"OpenRouter": "openai/gpt-oss-20b:free"}
CHECK_TIMEOUT = 20      # giây: kiểm tra key không được treo lâu


def free_names() -> list[str]:
    return [n for n, p in PROVIDERS.items() if p.get("free")] + list(EXTRA)


def signup(name: str) -> tuple[str, str]:
    """(link lấy key, ghi chú) của nhà có gói miễn phí; nhà khác -> ("", "")."""
    p = PROVIDERS.get(name, {})
    if p.get("free"):
        return p.get("signup", ""), p.get("note", "")
    return EXTRA.get(name, ("", ""))


def guess_provider(text: str) -> str:
    t = (text or "").strip()
    for name, pat in KEY_PATTERNS.items():
        if re.match(pat, t):
            return name
    return ""


def tail(key: str) -> str:
    k = (key or "").strip()
    return k[-4:] if len(k) >= 8 else "…"


def friendly_error(e: Exception | str, key: str = "") -> str:
    """Thông báo lỗi ngắn, dễ hiểu, không bao giờ chứa key."""
    msg = str(e) or type(e).__name__
    if key:
        msg = msg.replace(key, "…")
    m = re.search(r"HTTP (\d{3})", msg)
    if m:
        code = int(m.group(1))
        why = {400: "yêu cầu không hợp lệ (kiểm tra tên model)", 401: "key không đúng hoặc đã bị thu hồi",
               403: "key không có quyền dùng model/dịch vụ này", 404: "không tìm thấy model hoặc địa chỉ",
               429: "hết lượt miễn phí lúc này, thử lại sau"}.get(code)
        if why is None:
            why = "máy chủ nhà cung cấp đang lỗi, thử lại sau" if code >= 500 else "bị từ chối"
        return f"HTTP {code}: {why}"
    low = msg.lower()
    if "timed out" in low or "timeout" in low or isinstance(e, requests.Timeout):
        return f"Không có phản hồi sau {CHECK_TIMEOUT} giây (mạng chậm hoặc nhà cung cấp quá tải)"
    if "lỗi mạng" in low or isinstance(e, requests.ConnectionError):
        return "Không kết nối được tới nhà cung cấp (kiểm tra mạng)"
    return msg[:160]


def _available(name: str, key: str) -> set | None:
    """Danh sách model nhà cung cấp trả về (None nếu không hỏi được). Key sai thì ném lỗi ngay."""
    cfg = PROVIDERS[name]
    if cfg.get("kind") != "openai" or not cfg.get("base_url"):
        return None
    try:
        r = requests.get(cfg["base_url"].rstrip("/") + "/models", headers={"Authorization": "Bearer " + key},
                         timeout=CHECK_TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None
    if r.status_code in (401, 403):
        raise ProviderError(f"HTTP {r.status_code}")
    if r.status_code != 200:
        return None
    try:
        return {m.get("id") for m in r.json().get("data", []) if m.get("id")}
    except ValueError:
        return None


def check_key(name: str, key: str, model: str = "", base_url: str = "") -> tuple[bool, str, str]:
    """Thử gọi AI một lần bằng key. -> (được không, mô tả / lỗi dễ hiểu, model dùng được).
    Model đã ngừng thì tự thử model gợi ý kế tiếp."""
    try:
        wanted = current_model(name, model or (PROVIDERS[name]["models"] or [DEFAULT_MODEL.get(name, "")])[0])
        cands = [m for m in dict.fromkeys([wanted] + list(PROVIDERS[name].get("models") or [])) if m]
        avail = _available(name, key) if not base_url else None
        if avail:
            cands = [m for m in cands if m in avail] or cands   # danh sách có thể còn ghi model đã tắt
        last = None
        for m in cands[:4] or [""]:
            p = make_provider(name, key, m, base_url or None)
            p.timeout = CHECK_TIMEOUT
            try:
                r = p.chat("Trả lời đúng một từ tiếng Việt.", "Dịch: 你好")
            except Exception as e:  # noqa: BLE001
                if model_gone(e):
                    last = e
                    continue                                   # model đã tắt: thử model kế tiếp
                raise
            note = "" if m == wanted else f" (model cũ {wanted} đã ngừng, tự chuyển)"
            return True, f"model {m}{note} · trả lời: {(r or '').strip()[:30] or 'OK'}", m
        return False, "Key đúng nhưng không model nào dùng được: " + friendly_error(
            last or Exception("không có model"), key), ""
    except Exception as e:  # noqa: BLE001
        return False, friendly_error(e, key), ""


# ---------------------------------------------------------------- đọc / ghi settings.json
def keys_of(pc: dict) -> list[str]:
    return [k.strip() for k in (pc.get("keys") or "").splitlines() if k.strip()]


def entry(name: str, pc: dict, cfg: dict, failed: list[str]) -> dict:
    """Trạng thái một nhà cung cấp cho dashboard (không có key, chỉ 4 ký tự cuối)."""
    p = PROVIDERS[name]
    url, note = signup(name)
    keys = keys_of(pc)
    local = p["kind"] == "hf_local"
    model = current_model(name, pc.get("model", ""))
    return {
        "name": name, "kind": p["kind"], "free": name in free_names(), "signup": url, "note": note,
        "local": local, "needs_base_url": not p.get("base_url") and p["kind"] == "openai",
        "base_url": pc.get("base_url", "") or p.get("base_url", ""),
        "enabled": bool(pc.get("enabled")), "model": model,
        "model_retired": bool(pc.get("model")) and model != pc.get("model"),
        "models": list(dict.fromkeys((pc.get("models_cache") or []) + list(p.get("models") or [])))[:60],
        "keys": [{"n": i + 1, "tail": tail(k)} for i, k in enumerate(keys)],
        "selected": cfg.get("provider") == name,
        "undecryptable": name in failed,
        "in_use": False,
    }


def state(cfg: dict, failed: list[str]) -> dict:
    """Mọi nhà cung cấp (nhà có gói miễn phí lên trước) + nhà nào đang được dùng khi dịch."""
    from .config import sources
    per = cfg.get("per_provider", {})
    order = free_names() + [n for n in PROVIDERS if n not in free_names()]
    items = [entry(n, per.get(n, {}), cfg, failed) for n in order]
    used = {n for n, k, m, _ in sources(cfg) if k and m}
    for it in items:
        it["in_use"] = it["name"] in used
    problem = ""
    if not used:
        problem = "Chưa có nhà cung cấp nào bật kèm key + model: dịch / gợi ý tiêu đề sẽ báo lỗi"
    return {"providers": items, "in_use": sorted(used), "problem": problem}


def update_provider(path: str | os.PathLike, name: str, mutate) -> tuple[dict, list[str]]:
    """Sửa đúng một nhà trong settings.json: mutate(pc) nhận cấu hình đã giải mã key. Ghi nguyên tử.
    -> (cấu hình đầy đủ sau khi sửa (đã giải mã), danh sách nhà không giải mã được)."""
    if name not in PROVIDERS:
        raise KeyError(name)
    p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raw = {}
    per = raw.setdefault("per_provider", {})
    one, failed = restore_config_partial({"per_provider": {name: per.get(name, {})}})
    pc = one["per_provider"][name]
    mutate(pc)
    if not keys_of(pc):
        pc.pop("keys", None)
    per[name] = protect_config({"per_provider": {name: pc}})["per_provider"][name]
    if not raw.get("provider"):
        raw["provider"] = name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return restore_config_partial(raw)
