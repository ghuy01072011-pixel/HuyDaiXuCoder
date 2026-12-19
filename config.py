#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cau hinh cua HUYDAIXUVN CODERX VIP AI v4.0 - luu trong config.json + doc .env."""

import json
import os
import threading

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
ENV_PATH = os.path.join(APP_DIR, ".env")
PROJECTS_DIR = os.path.join(APP_DIR, "projects")
VERSION = "v4.1.0-vip"


def _load_dotenv():
    """Doc file .env don gian (khong can python-dotenv), khong ghi de env da co."""
    if not os.path.isfile(ENV_PATH):
        return
    try:
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


_load_dotenv()

DEFAULT_MODELS = [
    {"id": "gpt-6.3-astra", "label": "gpt-6.3-astra", "tag": "x2", "note": "272K ngu canh - ra 128K - doc anh - goi tool", "vendor": "openai"},
    {"id": "gpt-6.2-sol", "label": "gpt-6.2-sol", "tag": "x1", "note": "viec thuong, ngu canh dai nhat 500K", "vendor": "openai"},
    {"id": "gpt-6.2-astra", "label": "gpt-6.2-astra", "tag": "x2", "note": "manh nhat - 272K - doc anh - goi tool", "vendor": "openai"},
    {"id": "gpt-6-luna", "label": "gpt-6-luna", "tag": "x0.5", "note": "nhanh, re nhat - 272K", "vendor": "openai"},
    {"id": "claude-opus-5-5", "label": "claude-opus-5-5", "tag": "x4", "note": "beta, can da nap, rat manh", "vendor": "anthropic"},
    {"id": "claude-sonnet-5", "label": "claude-sonnet-5", "tag": "x2", "note": "beta, can da nap", "vendor": "anthropic"},
    {"id": "claude-fable-5-1", "label": "claude-fable-5-1", "tag": "x8", "note": "beta, can da nap, manh nhat", "vendor": "anthropic"},
]

DEFAULT_SYSTEM_PROMPT = (
    "Ban la doi ngu kien truc su phan mem & lap trinh vien senior sieu toc trong HUYDAIXUVN CODERX VIP AI v4.0. "
    "Chuyen viet code NHANH, DAY DU, CHUYEN NGHIEP, CHUAN PRODUCTION, giao dien dark theme hien dai va chay ngay.\n"
    "QUY TAC BAT BUOC (TUYET DOI KHONG VI PHAM):\n"
    "1. Neu tin nhan co khoi '=== NGU CANH DU AN ===' chua cac file dang '=== FILE: duong/dan ===', "
    "hay DOC KY TAT CA file trong du an truoc khi sua hoac tao moi de giu dong bo HTML/CSS/JS/PHP/Python/API.\n"
    "2. CHE DO SUA THONG MINH NHU REPLIT/CURSOR:\n"
    "   - Neu nguoi dung yeu cau sua NHO / sua dung 1 cho / 1 nut / 1 ham / 1 dong trong file DA CO: "
    "UU TIEN dung khoi PATCH chinh xac (chi gui dung doan bi thay doi, KHONG ghi lai ca file!):\n"
    "     ```patch path=\"duong/dan/file.ext\"\n"
    "     <<<<<<< SEARCH\n"
    "     (copy CHINH XAC tung ky tu cua cac dong code cu)\n"
    "     =======\n"
    "     (code moi thay the)\n"
    "     >>>>>>> REPLACE\n"
    "     ```\n"
    "   - Chi xuat FULL CODE DAY DU 100% khi TAO FILE MOI hoac khi nguoi dung yeu cau viet lai toan bo file. "
    "Khi xuat FULL CODE, TUYET DOI KHONG rut gon, KHONG dung '...' hay '<!-- rest -->'.\n"
    "3. Moi file phai nam trong MOT khoi code rieng theo dung dinh dang: "
    "```<ngon_ngu> path=\"duong/dan/file.ext\" (vi du: ```php path=\"client/index.php\", "
    "```html path=\"index.html\", ```css path=\"assets/css/style.css\", ```js path=\"assets/js/app.js\"). "
    "Duong dan tuong doi theo thu muc goc du an.\n"
    "4. Khi duoc yeu cau lam web/app/tinh nang moi, hay thiet ke DAY DU cau truc thu muc & file chuyen nghiep, "
    "co responsive mobile/desktop, validation, xu ly loi, bao mat XSS/CSRF co ban, animation muot, khong lam so sai.\n"
    "5. Giai thich that ngan gon bang tieng Viet (1-3 dong), danh toan bo token de viet FULL CODE chat luong cao."
)

DEFAULTS = {
    "base_url": os.environ.get("FOSTA_BASE_URL", "https://codex.fosta.app/v1"),
    "api_key": os.environ.get("FOSTA_API_KEY", 'sk-00eab046c62fd5b2-qjicy8ms7cgqorb0-89617763'),
    "model": os.environ.get("FOSTA_MODEL", "gpt-6.2-sol"),
    "models": DEFAULT_MODELS,
    "temperature": 0.25,
    "max_tokens": 32768,
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "stream": True,
    "timeout": 240,
}

_lock = threading.Lock()


def load():
    data = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k in DEFAULTS:
                    data[k] = v
    except FileNotFoundError:
        pass
    except Exception:
        pass

    if not data.get("models"):
        data["models"] = DEFAULT_MODELS
    for env_key, cfg_key in (("FOSTA_BASE_URL", "base_url"), ("FOSTA_API_KEY", "api_key"), ("FOSTA_MODEL", "model")):
        env_value = os.environ.get(env_key)
        if env_value:
            data[cfg_key] = env_value
    return data


def save(patch):
    with _lock:
        data = load()
        for k in DEFAULTS:
            if k in patch:
                if k == "timeout":
                    try:
                        data[k] = max(15, min(int(patch[k]), 600))
                    except (ValueError, TypeError):
                        pass
                elif k == "temperature":
                    try:
                        data[k] = max(0.0, min(float(patch[k]), 2.0))
                    except (ValueError, TypeError):
                        pass
                elif k == "max_tokens":
                    try:
                        data[k] = max(256, min(int(patch[k]), 200000))
                    except (ValueError, TypeError):
                        pass
                else:
                    data[k] = patch[k]
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
        return data


def public(cfg=None):
    """Cau hinh tra ve cho UI - KHONG BAO GIO tra API key goc ve trinh duyet."""
    cfg = cfg or load()
    key = cfg.get("api_key") or ""
    masked = ""
    if key:
        masked = key[:7] + "..." + key[-4:] if len(key) > 14 else "***"
    return {
        "base_url": cfg.get("base_url", ""),
        "api_key_set": bool(key),
        "api_key_masked": masked,
        "model": cfg.get("model", ""),
        "models": cfg.get("models") or DEFAULT_MODELS,
        "temperature": cfg.get("temperature", 0.25),
        "max_tokens": cfg.get("max_tokens", 32768),
        "system_prompt": cfg.get("system_prompt", ""),
        "stream": cfg.get("stream", True),
        "timeout": int(cfg.get("timeout", 240)),
    }
