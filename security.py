#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bao mat cho HUYDAIXUVN CODERX VIP AI v4.0:
- Header bao mat HTTP
- Rate limiter truot theo IP & nhom endpoint
- Kiem tra CSRF / Same-Origin cho request POST
- Loc lenh shell nguy hiem truoc khi thuc thi trong runner
- An toan moi truong (loai bo API key / mat khau khoi subprocess)
- Che khoa bi mat (redact) truoc khi ghi log
"""

import os
import re
import threading
import time
import urllib.parse

# Cac bien moi truong nhay cam KHONG BAO GIO duoc chuyen vao code/preview/terminal cua project
SENSITIVE_ENV_KEYS = {
    "FOSTA_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "STUDIO_PASSWORD",
    "SECRET_KEY",
    "API_KEY",
    "DATABASE_URL",
    "AWS_SECRET_ACCESS_KEY",
    "RENDER_API_KEY",
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS = {}  # (ip, group) -> [timestamps]

# Gioi han tan suat mac dinh (so request / cua so giay)
RATE_LIMITS = {
    "chat": (40, 60),
    "agent": (20, 60),
    "exec": (45, 60),
    "upload": (60, 60),
    "api": (240, 60),
}

# Mau lenh pha hoai nguy hiem cho he thong may chu chinh
_DANGEROUS_CMD_PATTERNS = [
    (re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+/(?:\s|$|\*)"), "Khong cho phep xoa thu muc goc he thong (rm -rf /)."),
    (re.compile(r"\bmkfs(?:\.[a-z0-9]+)?\b"), "Khong cho phep dinh dang o dia (mkfs)."),
    (re.compile(r"\bdd\s+if=/dev/"), "Khong cho phep ghi raw device (dd)."),
    (re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:"), "Phat hien fork bomb nguy hiem."),
    (re.compile(r"\b(?:shutdown|reboot|halt|poweroff|init\s+0)\b"), "Khong cho phep tat/khoi dong lai may chu."),
    (re.compile(r"/etc/shadow"), "Khong cho phep truy cap /etc/shadow."),
    (re.compile(r"\bprintenv\b|\benv\b.*\b(FOSTA_API_KEY|STUDIO_PASSWORD)\b"), "Khong cho phep xuat bien moi truong bi mat."),
    (re.compile(r"\bchmod\s+-R\s+777\s+/(?:\s|$)"), "Khong cho phep chmod 777 thu muc goc."),
    (re.compile(r"\bchown\s+-R\s+.+\s+/(?:\s|$)"), "Khong cho phep chown thu muc goc."),
]

_SECRET_LOG_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]{10,})", re.IGNORECASE)


def redact(text):
    """Che API key / Bearer token trong log hoac thong bao loi."""
    s = str(text or "")
    s = _SECRET_LOG_RE.sub("[REDACTED_SECRET]", s)
    api_key = os.environ.get("FOSTA_API_KEY", "").strip()
    if api_key and len(api_key) >= 8:
        s = s.replace(api_key, "[REDACTED_KEY]")
    pwd = os.environ.get("STUDIO_PASSWORD", "").strip()
    if pwd and len(pwd) >= 4:
        s = s.replace(pwd, "[REDACTED_PWD]")
    return s


def sanitize_env(base_env=None):
    """Tra ve ban sao moi truong da loai bo toan bo secret key cua server."""
    env = dict(os.environ if base_env is None else base_env)
    for k in list(env.keys()):
        ku = k.upper()
        if ku in SENSITIVE_ENV_KEYS or ku.endswith("_API_KEY") or ku.endswith("_SECRET_KEY"):
            env.pop(k, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def check_command(cmd_text):
    """Kiem tra nhanh lenh shell co dau hieu pha hoai may chu hay khong."""
    cmd = (cmd_text or "").strip()
    if not cmd:
        return False, "Thieu noi dung lenh."
    if len(cmd) > 4000:
        return False, "Lenh qua dai (toi da 4000 ky tu)."
    for pat, reason in _DANGEROUS_CMD_PATTERNS:
        if pat.search(cmd):
            return False, reason
    return True, ""


def allow_request(ip, group="api"):
    """Sliding-window rate limiter theo IP va nhom API."""
    limit, window = RATE_LIMITS.get(group, RATE_LIMITS["api"])
    now = time.time()
    key = (str(ip or "local"), group)
    with _RATE_LOCK:
        hits = _RATE_BUCKETS.get(key)
        if not hits:
            _RATE_BUCKETS[key] = [now]
            return True
        cutoff = now - window
        hits = [t for t in hits if t > cutoff]
        if len(hits) >= limit:
            _RATE_BUCKETS[key] = hits
            return False
        hits.append(now)
        _RATE_BUCKETS[key] = hits
        if len(_RATE_BUCKETS) > 1000:
            for k in list(_RATE_BUCKETS.keys())[:300]:
                if not _RATE_BUCKETS[k] or _RATE_BUCKETS[k][-1] < cutoff:
                    _RATE_BUCKETS.pop(k, None)
        return True


def check_same_origin(headers):
    """CSRF protection co ban: neu co Origin/Referer thi phai trung Host."""
    host = (headers.get("Host") or "").strip().lower()
    if not host:
        return True
    origin = (headers.get("Origin") or "").strip()
    if origin and origin != "null":
        try:
            o_host = urllib.parse.urlparse(origin).netloc.lower()
            if o_host and o_host != host:
                return False
        except Exception:
            return False
        return True
    referer = (headers.get("Referer") or "").strip()
    if referer:
        try:
            r_host = urllib.parse.urlparse(referer).netloc.lower()
            if r_host and r_host != host:
                return False
        except Exception:
            return False
    return True


def is_safe_upload_name(name):
    """Tu choi ten file nguy hiem hoac rong."""
    if not name or name in (".", ".."):
        return False
    if "\x00" in name:
        return False
    return True
