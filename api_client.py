#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Client goi API chuan OpenAI (chat completions) - chi dung thu vien chuan.
Ho tro streaming, thinking/reasoning_content, vision, retry nhe khi 429/502/503/504."""

import json
import re
import ssl
import time
import urllib.error
import urllib.request

import security

_LONE_SURROGATE_RE = re.compile(u"[\ud800-\udfff]")


def _desurrogate(obj):
    if isinstance(obj, str):
        return _LONE_SURROGATE_RE.sub(u"\ufffd", obj)
    if isinstance(obj, list):
        return [_desurrogate(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _desurrogate(v) for k, v in obj.items()}
    return obj


class ApiError(Exception):
    def __init__(self, message, status=0, body=""):
        super().__init__(message)
        self.message = security.redact(message)
        self.status = status
        self.body = security.redact(body)


def _join(base, path):
    base = (base or "").rstrip("/")
    if base.endswith("/v1") and path.startswith("/v1"):
        path = path[3:]
    if not path.startswith("/"):
        path = "/" + path
    return base + path


def _request(url, api_key, data=None, timeout=60, method=None, retries=1):
    headers = {
        "Authorization": "Bearer " + (api_key or ""),
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "HuyDaiXuCoderX/4.0",
    }
    body = None
    if data is not None:
        text = json.dumps(_desurrogate(data), ensure_ascii=False)
        try:
            body = text.encode("utf-8")
        except UnicodeEncodeError:
            body = text.encode("utf-8", "replace")
    ctx = ssl.create_default_context()
    last_err = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url, data=body, headers=headers,
            method=method or ("POST" if body else "GET"),
        )
        try:
            return urllib.request.urlopen(req, timeout=timeout, context=ctx)
        except urllib.error.HTTPError as e:
            raw = b""
            try:
                raw = e.read()
            except Exception:
                pass
            text = raw.decode("utf-8", "replace")
            msg = _human_error(e.code, text)
            last_err = ApiError(msg, e.code, text)
            if e.code in (429, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise last_err
        except urllib.error.URLError as e:
            last_err = ApiError("Khong ket noi duoc toi API: %s" % getattr(e, "reason", e), 0, "")
            if attempt < retries:
                time.sleep(1.0)
                continue
            raise last_err
        except Exception as e:
            raise ApiError("Loi goi API: %s" % security.redact(str(e)), 0, "")
    raise last_err


def _human_error(code, text):
    detail = ""
    try:
        obj = json.loads(text)
        err = obj.get("error")
        if isinstance(err, dict):
            detail = err.get("message") or ""
        elif isinstance(err, str):
            detail = err
        if not detail:
            detail = obj.get("message") or ""
    except Exception:
        detail = (text or "")[:300]

    if code == 401:
        head = "API key khong hop le hoac da het han (401)"
    elif code == 402:
        head = "Tai khoan khong du so du (402)"
    elif code == 403:
        head = "Khong co quyen dung model nay (403)"
    elif code == 404:
        head = "Khong tim thay endpoint hoac model (404)"
    elif code == 429:
        head = "Bi gioi han tan suat, thu lai sau it giay (429)"
    elif code >= 500:
        head = "May chu API dang loi (%d)" % code
    else:
        head = "API tra loi %d" % code
    if detail:
        head += ": " + security.redact(detail.splitlines()[0][:400])
    return head


def list_models(cfg):
    url = _join(cfg.get("base_url"), "/models")
    resp = _request(url, cfg.get("api_key"), timeout=min(int(cfg.get("timeout", 30)), 45), retries=1)
    raw = resp.read().decode("utf-8", "replace")
    try:
        obj = json.loads(raw)
    except Exception:
        raise ApiError("API tra ve du lieu khong phai JSON khi lay danh sach model")
    items = obj.get("data") if isinstance(obj, dict) else obj
    out = []
    if isinstance(items, list):
        for it in items:
            if isinstance(it, dict) and it.get("id"):
                out.append({"id": it["id"], "label": it.get("id"), "vendor": _guess_vendor(it["id"])})
            elif isinstance(it, str):
                out.append({"id": it, "label": it, "vendor": _guess_vendor(it)})
    return out


def _guess_vendor(model_id):
    m = (model_id or "").lower()
    if "claude" in m or "anthropic" in m:
        return "anthropic"
    if "gemini" in m or "google" in m:
        return "google"
    if "llama" in m or "meta" in m:
        return "meta"
    if "deepseek" in m:
        return "deepseek"
    if "gpt" in m or "o1" in m or "o3" in m or "o4" in m or "codex" in m:
        return "openai"
    return "other"


def chat(cfg, messages, model=None, temperature=None, max_tokens=None, stream=False, stop_flag=None, timeout=None):
    """Goi chat completions. Neu stream=True -> generator yield dict {"delta": str} / {"thinking": str}."""
    payload = {
        "model": model or cfg.get("model"),
        "messages": messages,
        "temperature": float(temperature if temperature is not None else cfg.get("temperature", 0.25)),
        "max_tokens": int(max_tokens or cfg.get("max_tokens", 32768)),
        "stream": bool(stream),
    }
    url = _join(cfg.get("base_url"), "/chat/completions")
    use_timeout = max(15, min(int(timeout or cfg.get("timeout", 240)), 600))

    if not stream:
        resp = _request(url, cfg.get("api_key"), data=payload, timeout=use_timeout, retries=1)
        raw = resp.read().decode("utf-8", "replace")
        try:
            obj = json.loads(raw)
        except Exception:
            raise ApiError("API tra ve du lieu khong phai JSON", 0, raw[:500])
        text, usage, finish_reason = _extract_text(obj)
        return {"text": text, "usage": usage, "raw": obj, "finish_reason": finish_reason}

    resp = _request(url, cfg.get("api_key"), data=payload, timeout=use_timeout, retries=1)
    return _stream_iter(resp, stop_flag)


def _extract_text(obj):
    usage = obj.get("usage") if isinstance(obj, dict) else None
    choices = obj.get("choices") if isinstance(obj, dict) else None
    if not choices:
        if isinstance(obj, dict):
            if isinstance(obj.get("output_text"), str):
                return obj["output_text"], usage, None
            if isinstance(obj.get("content"), list):
                parts = [p.get("text", "") for p in obj["content"] if isinstance(p, dict)]
                return "".join(parts), usage, None
        return "", usage, None
    c = choices[0]
    msg = c.get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    if not content:
        content = c.get("text") or ""
    finish_reason = c.get("finish_reason")
    return content or "", usage, finish_reason


def _stream_iter(resp, stop_flag=None):
    """Doc SSE, yield {'thinking': ...}, {'delta': ...}, cuoi cung {'usage': ..., 'finish_reason': ...}."""
    usage = None
    finish_reason = None
    while True:
        if stop_flag is not None and stop_flag():
            break
        try:
            line = resp.readline()
        except Exception:
            break
        if not line:
            break
        line = line.decode("utf-8", "replace").strip()
        if not line or line.startswith(":"):
            continue
        if not line.startswith("data:"):
            maybe = line.strip()
            if maybe.startswith("{"):
                try:
                    obj = json.loads(maybe)
                    t, u, fr = _extract_text(obj)
                    if u:
                        usage = u
                    if fr:
                        finish_reason = fr
                    if t:
                        yield {"delta": t}
                    if obj.get("choices") and (obj["choices"][0].get("finish_reason")):
                        break
                except Exception:
                    pass
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            obj = json.loads(data)
        except Exception:
            continue
        if isinstance(obj, dict) and obj.get("usage"):
            usage = obj["usage"]
        choices = obj.get("choices") if isinstance(obj, dict) else None
        if not choices:
            continue
        ch = choices[0] or {}
        delta = ch.get("delta") or {}
        thinking = delta.get("reasoning_content") or delta.get("thinking")
        if thinking:
            yield {"thinking": thinking}
        piece = delta.get("content")
        if isinstance(piece, list):
            piece = "".join(p.get("text", "") for p in piece if isinstance(p, dict))
        if piece:
            yield {"delta": piece}
        if ch.get("finish_reason"):
            finish_reason = ch.get("finish_reason")
    yield {"usage": usage, "finish_reason": finish_reason}
