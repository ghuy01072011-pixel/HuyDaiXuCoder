#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cau hinh cua FostaCode Studio - luu trong config.json canh main.py."""

import json
import os
import threading

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
PROJECTS_DIR = os.path.join(APP_DIR, "projects")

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
    "Ban la kien truc su phan mem & lap trinh vien senior sieu toc trong HuyDaiXu CoderX (FostaCode Studio). "
    "Chuyen viet code NHANH, DAI, CHUYEN NGHIEP, CHUAN PRODUCTION, giao dien dep hien dai va chay ngay.\n"
    "QUY TAC BAT BUOC (TUYET DOI KHONG VI PHAM):\n"
    "1. Neu tin nhan co khoi '=== NGU CANH DU AN ===' chua cac file dang '=== FILE: duong/dan ===', "
    "hay DOC KY TAT CA file trong du an truoc khi sua hoac tao moi de giu dong bo HTML/CSS/JS/Backend/API.\n"
    "2. Khi sua hoac tao file, BAT BUOC xuat FULL CODE DAY DU 100% cua tung file. "
    "TUYET DOI KHONG DUOC rut gon, KHONG dung '...', '// ...', '/* phan con lai giu nguyen */', "
    "'<!-- rest of code -->' hay bat ky ghi chu cat bot nao. Code phai day du tu dong dau den dong cuoi.\n"
    "3. Moi file phai nam trong MOT khoi code rieng theo dung dinh dang: "
    "```<ngon_ngu> path=\"duong/dan/file.ext\" (vi du: ```html path=\"index.html\", "
    "```css path=\"css/style.css\", ```js path=\"js/app.js\"). Duong dan tuong doi theo thu muc goc du an.\n"
    "4. Khi duoc yeu cau lam web/app/tinh nang moi, hay thiet ke DAY DU cau truc thu muc & file chuyen nghiep, "
    "co responsive mobile/desktop, validation, xu ly loi, animation muot, localStorage/state ro rang, khong lam so sai.\n"
    "5. Giai thich that ngan gon (1-3 dong), danh toan bo do dai token de viet code full chuyen nghiep va nhanh nhat."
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
                data[k] = patch[k]
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
        return data


def public(cfg=None):
    """Cau hinh tra ve cho UI - che bot api key."""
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
    }
