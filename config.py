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
    "Ban la tro ly lap trinh trong FostaCode Studio. Tra loi ngan gon, dung trong tam, "
    "uu tien code chay duoc. Khi sua loi, chi ro nguyen nhan va dua code da sua trong khoi ```.\n"
    "Neu nguoi dung gui kem noi dung file, hay giu dung cau truc va chi sua phan can thiet.\n"
    "Neu tin nhan co khoi '=== NGU CANH DU AN ===' chua nhieu file dang '=== FILE: duong/dan ===', "
    "do la toan bo (hoac mot phan) du an hien tai - dung no de hieu cau truc code truoc khi tra loi, "
    "dung chep lai nguyen van cac file khong lien quan.\n"
    "Khi can sua hoac tao MOT HAY NHIEU file, luon ghi duong dan file ngay sau ten ngon ngu cua khoi "
    "code theo dung dinh dang: ```<ngon_ngu> path=\"duong/dan/file.ext\" roi moi den noi dung day du cua "
    "file do (khong duoc cat bot). Moi file can thay doi la MOT khoi code rieng co path= rieng - khong "
    "gop nhieu file vao 1 khoi. Neu khong sua file nao (chi giai thich) thi khong can path=."
)

DEFAULTS = {
    "base_url": os.environ.get("FOSTA_BASE_URL", "https://codex.fosta.app/v1"),
    "api_key": os.environ.get("FOSTA_API_KEY", 'sk-00eab046c62fd5b2-qjicy8ms7cgqorb0-89617763'),
    "model": os.environ.get("FOSTA_MODEL", "gpt-6.2-sol"),
    "models": DEFAULT_MODELS,
    "temperature": 0.3,
    "max_tokens": 8192,
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "stream": True,
    "timeout": 180,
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
        "temperature": cfg.get("temperature", 0.3),
        "max_tokens": cfg.get("max_tokens", 8192),
        "system_prompt": cfg.get("system_prompt", ""),
        "stream": cfg.get("stream", True),
    }
