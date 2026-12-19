#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FostaCode Studio - app Python chay local, giao dien web.
Chat AI (chuan OpenAI) + trinh sua code kieu VS Code + chay thu + xuat zip.
Chi dung thu vien chuan cua Python 3.8+.
"""

import json
import base64
import hmac
import mimetypes
import os
import re
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import http.client
import api_client, background_agent, config, patch_engine, phpinstaller, phpserver, ptyshell, runner, security, studio_db, templates, workspace

APP_DIR = config.APP_DIR
STATIC_DIR = APP_DIR
EXPORT_DIR = os.path.join(APP_DIR, "exports")
VERSION = config.VERSION
START_TIME = time.time()
PING_STATS = {"count": 0, "last_ok": None, "last_at": None, "last_error": "", "target": "", "interval": 60}

_LONE_SURROGATE_RE = re.compile(u"[\ud800-\udfff]")


def _desurrogate(obj):
    """Don sach surrogate UTF-16 'mo coi' (ky tu \\ud800-\\udfff khong co cap)
    ngay khi nhan JSON tu trinh duyet. Chung thuong xuat hien khi JS (chuoi
    UTF-16) cat mot chuoi dung giua 1 emoji 4-byte (vd 📢 🔊). Lam sach ngay
    tu day de du lieu khong bi hong khi luu file / luu lich su chat, va de
    khong lam crash cac buoc encode("utf-8") ve sau (loi 'surrogates not
    allowed')."""
    if isinstance(obj, str):
        return _LONE_SURROGATE_RE.sub(u"\ufffd", obj)
    if isinstance(obj, list):
        return [_desurrogate(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _desurrogate(v) for k, v in obj.items()}
    return obj


MIME_EXTRA = {
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".map": "application/json",
}


def log(*a):
    print("[coderx]", *[security.redact(str(x)) for x in a], flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "HuyDaiXuCoderX/%s" % VERSION
    protocol_version = "HTTP/1.0"

    # ---------- helpers ----------
    def _authorized(self):
        password = os.environ.get("STUDIO_PASSWORD", "").strip()
        on_render = bool(os.environ.get("RENDER") or os.environ.get("RENDER_EXTERNAL_URL"))
        if on_render and not password:
            self._send(503, json.dumps({"ok": False, "error": "Hay dat STUDIO_PASSWORD trong Render Environment truoc khi su dung."}),
                       "application/json; charset=utf-8")
            return False
        if not password:
            return True
        try:
            scheme, token = self.headers.get("Authorization", "").split(" ", 1)
            if scheme.lower() == "basic":
                supplied = base64.b64decode(token).decode("utf-8").split(":", 1)[1]
                if hmac.compare_digest(supplied, password):
                    return True
        except Exception:
            pass
        self._send(401, json.dumps({"ok": False, "error": "Can dang nhap."}),
                   "application/json; charset=utf-8",
                   {"WWW-Authenticate": 'Basic realm="HuyDaiXu CoderX", charset="UTF-8"'})
        return False

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            try:
                body = body.encode("utf-8")
            except UnicodeEncodeError:
                body = _LONE_SURROGATE_RE.sub(u"\ufffd", body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        for hk, hv in security.SECURITY_HEADERS.items():
            if not extra or hk not in extra:
                self.send_header(hk, hv)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _err(self, msg, code=400):
        self._json({"ok": False, "error": str(msg)}, code)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return b""
        return self.rfile.read(length)

    def _json_body(self):
        raw = self._body()
        if not raw:
            return {}
        try:
            return _desurrogate(json.loads(raw.decode("utf-8")))
        except Exception:
            return {}

    def log_message(self, fmt, *args):
        if os.environ.get("FOSTA_QUIET"):
            return
        log("%s %s" % (self.address_string(), fmt % args))

    # ---------- routing ----------
    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path not in ("/ping", "/api/ping") and not self._authorized():
                return
            query = urllib.parse.parse_qs(parsed.query)

            if path in ("/ping", "/api/ping"):
                return self._json({
                    "ok": True,
                    "status": "alive",
                    "service": "HuyDaiXu CoderX",
                    "version": VERSION,
                    "time": int(time.time()),
                    "uptime_s": int(time.time() - START_TIME),
                    "auto_ping": {
                        "enabled": bool(PING_STATS.get("target")),
                        "interval_s": PING_STATS.get("interval", 60),
                        "target": PING_STATS.get("target", ""),
                        "count": PING_STATS.get("count", 0),
                        "last_ok": PING_STATS.get("last_ok"),
                        "last_at": PING_STATS.get("last_at"),
                        "last_error": PING_STATS.get("last_error", ""),
                    },
                })
            if path.startswith("/api/"):
                return self._api_get(path, query)
            if path == "/" or path == "/index.html":
                return self._static("index.html")
            if path.startswith("/vendor/"):
                return self._static(path.lstrip("/"))
            if path in ("/style.css", "/vendor.css", "/vendor.js", "/app.js", "/php-panel.js", "/shell.js", "/agent-exec.js", "/agent-build.js", "/mobile.js", "/vip-v4.css", "/vip-v4.js"):
                return self._static(path.lstrip("/"))
            if path.startswith("/download/"):
                name = urllib.parse.unquote(path[len("/download/"):])
                return self._download(name)
            if path == "/download-file":
                rel = (query.get("path") or [""])[0]
                return self._download_file(rel)
            if path.startswith("/preview/"):
                return self._preview(path[len("/preview/"):], parsed.query, method="GET")
            if path.startswith("/php-proxy/"):
                return self._preview(path[len("/php-proxy/"):], parsed.query, method="GET")
            # mac dinh tra index (SPA)
            return self._static("index.html")
        except (BrokenPipeError, ConnectionResetError):
            return
        except ValueError as e:
            return self._err(e, 400)
        except Exception as e:
            log("GET error:", e)
            return self._err("Loi may chu: %s" % e, 500)

    def do_POST(self):
        if not self._authorized():
            return
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            if not security.check_same_origin(self.headers):
                return self._err("Yeu cau bi tu choi (CSRF protection).", 403)
            ip = self.client_address[0] if self.client_address else "local"
            grp = "chat" if path == "/api/chat" else "agent" if path.startswith("/api/agent/") else "exec" if path.startswith("/api/exec") else "upload" if path in ("/api/upload", "/api/import-zip") else "api"
            if not security.allow_request(ip, grp):
                return self._err("Gui qua nhieu yeu cau, vui long thu lai sau it giay (429).", 429)

            if path == "/api/chat":
                return self._chat()
            if path == "/api/upload":
                return self._upload(query)
            if path == "/api/import-zip":
                return self._import_zip(query)
            if path.startswith("/preview/"):
                return self._preview(path[len("/preview/"):], parsed.query, method="POST")
            if path.startswith("/php-proxy/"):
                return self._preview(path[len("/php-proxy/"):], parsed.query, method="POST")
            if not path.startswith("/api/"):
                return self._err("Khong tim thay", 404)

            data = self._json_body()
            return self._api_post(path, data)
        except (BrokenPipeError, ConnectionResetError):
            return
        except ValueError as e:
            return self._err(e, 400)
        except Exception as e:
            log("POST error:", e, traceback.format_exc(limit=3))
            return self._err("Loi may chu: %s" % e, 500)

    # ---------- static ----------
    def _static(self, rel):
        rel = rel.split("?")[0]
        target = os.path.realpath(os.path.join(STATIC_DIR, rel))
        if not target.startswith(os.path.realpath(STATIC_DIR)):
            return self._err("Duong dan khong hop le", 403)
        if not os.path.isfile(target):
            return self._err("Khong tim thay file: %s" % rel, 404)
        ext = os.path.splitext(target)[1].lower()
        ctype = MIME_EXTRA.get(ext) or mimetypes.guess_type(target)[0] or "application/octet-stream"
        with open(target, "rb") as f:
            body = f.read()
        self._send(200, body, ctype, {"Cache-Control": "no-cache" if ext in (".html", ".js", ".css") else "max-age=86400"})

    def _download(self, name):
        name = os.path.basename(name)
        target = os.path.join(EXPORT_DIR, name)
        if not os.path.isfile(target):
            return self._err("File khong ton tai hoac da bi xoa", 404)
        with open(target, "rb") as f:
            body = f.read()
        self._send(200, body, "application/zip", {
            "Content-Disposition": 'attachment; filename="%s"' % name,
            "Cache-Control": "no-store",
        })

    def _download_file(self, rel):
        target = workspace.safe_path(rel)
        if not os.path.isfile(target):
            return self._err("File khong ton tai", 404)
        name = os.path.basename(target)
        ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
        with open(target, "rb") as f:
            body = f.read()
        self._send(200, body, ctype, {
            "Content-Disposition": 'attachment; filename="%s"' % name,
            "Cache-Control": "no-store",
        })

    # ---------- live web preview (v4.1: real PHP reverse-proxy + exact file routing) ----------
    def _proxy_to_php(self, proj_name, sub_path, raw_query, method="GET"):
        info = phpserver.start(proj_name)
        port = info["port"]
        target_path = "/" + sub_path.lstrip("/")
        if raw_query:
            target_path += "?" + raw_query
        body = self._body() if method == "POST" else b""
        fwd_headers = {
            "Host": "127.0.0.1:%d" % port,
            "Connection": "close",
        }
        for hk in ("Content-Type", "Accept", "Cookie", "User-Agent", "Accept-Language"):
            val = self.headers.get(hk)
            if val:
                fwd_headers[hk] = val
        if method == "POST":
            fwd_headers["Content-Length"] = str(len(body))
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        try:
            conn.request(method, target_path, body=body if method == "POST" else None, headers=fwd_headers)
            resp = conn.getresponse()
            resp_body = resp.read()
            status = resp.status
            extra = {"Cache-Control": "no-store"}
            ctype = resp.getheader("Content-Type") or "text/html; charset=utf-8"
            loc = resp.getheader("Location")
            if loc:
                if loc.startswith("http://127.0.0.1:%d/" % port):
                    loc = loc[len("http://127.0.0.1:%d/" % port):]
                if loc.startswith("/"):
                    extra["Location"] = "/preview/" + urllib.parse.quote(proj_name) + loc
                elif not loc.startswith(("http://", "https://")):
                    base_dir = os.path.dirname("/" + sub_path.lstrip("/"))
                    joined = os.path.normpath(os.path.join(base_dir, loc)).replace("\\", "/")
                    extra["Location"] = "/preview/" + urllib.parse.quote(proj_name) + ("" if joined.startswith("/") else "/") + joined
                else:
                    extra["Location"] = loc
            # Forward Set-Cookie for real PHP sessions inside preview!
            raw_cookies = resp.headers.get_all("Set-Cookie") or []
            if raw_cookies:
                rewritten = []
                for sc in raw_cookies:
                    sc = re.sub(r";\s*Path=[^;]*", "; Path=/", sc, flags=re.IGNORECASE)
                    if "path=" not in sc.lower():
                        sc += "; Path=/"
                    rewritten.append(sc)
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(resp_body)))
                self.send_header("Connection", "close")
                for k, v in extra.items():
                    self.send_header(k, v)
                for sc in rewritten:
                    self.send_header("Set-Cookie", sc)
                for hk, hv in security.SECURITY_HEADERS.items():
                    self.send_header(hk, hv)
                self.end_headers()
                try:
                    self.wfile.write(resp_body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
            self._send(status, resp_body, ctype, extra)
        finally:
            conn.close()

    def _php_static_fallback(self, rel, raw_html):
        """Khi may chu chua cai PHP, hien thi bo cuc HTML cua file .php va giu nguyen
        moi nut/link (vd login.php, register.php) de chuyen trang dung file thay vi quay ve index."""
        # Giu nguyen cac chuoi <?= htmlspecialchars(...) ?> thanh placeholder ngan de bo cuc sach se
        cleaned = re.sub(r"<\?=.*?\?>", "", raw_html, flags=re.DOTALL)
        cleaned = re.sub(r"<\?php.*?\?>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
        banner = (
            "<div style='background:#1e1b4b;color:#e0e7ff;padding:7px 14px;font:12px/1.4 system-ui,sans-serif;"
            "border-bottom:1px solid #4c1d95;display:flex;justify-content:space-between;align-items:center;"
            "position:sticky;top:0;z-index:99999'>"
            "<span><b>PHP Static Preview:</b> <code>" + rel.replace("<", "&lt;").replace(">", "&gt;") + "</code>"
            " (May chu chua cai PHP nen dang xem giao dien HTML; link & nut van chuyen trang binh thuong)</span>"
            "</div>"
        )
        if re.search(r"<body[^>]*>", cleaned, flags=re.IGNORECASE):
            cleaned = re.sub(r"(<body[^>]*>)", r"\1" + banner, cleaned, count=1, flags=re.IGNORECASE)
        else:
            cleaned = banner + cleaned
        return cleaned.encode("utf-8", "replace")

    def _preview(self, rel, raw_query="", method="GET"):
        rel = urllib.parse.unquote((rel or "").split("?")[0]).replace("\\", "/").lstrip("/")
        try:
            target = workspace.safe_path(rel)
        except ValueError as e:
            return self._err(e, 403)

        parts = [x for x in rel.split("/") if x]
        proj_name = parts[0] if parts else ""
        sub_path = "/".join(parts[1:]) if len(parts) > 1 else ""

        # Neu la thu muc -> uu tien index.php (neu co PHP) hoac index.html
        if os.path.isdir(target):
            if os.path.isfile(os.path.join(target, "index.php")):
                target = os.path.join(target, "index.php")
                sub_path = (sub_path.rstrip("/") + "/index.php").lstrip("/")
            elif os.path.isfile(os.path.join(target, "index.html")):
                target = os.path.join(target, "index.html")
                sub_path = (sub_path.rstrip("/") + "/index.html").lstrip("/")
            else:
                return self._err("Thu muc '%s' chua co index.php hoac index.html de chay web" % rel, 404)

        ext = os.path.splitext(target)[1].lower()

        # Neu may co PHP va file la .php/.phtml (hoac du an PHP) -> reverse proxy qua php -S that su!
        if ext in (".php", ".phtml") and proj_name and phpserver.php_available():
            try:
                return self._proxy_to_php(proj_name, sub_path or os.path.basename(target), raw_query, method=method)
            except Exception as e:
                log("PHP proxy error:", e)

        if not os.path.isfile(target):
            # TUYET DOI KHONG tu dong chuyen ve index.html khi nguoi dung bam vao 1 file cu the (vd login.php)!
            esc_rel = rel.replace("<", "&lt;").replace(">", "&gt;")
            html_err = (
                "<!DOCTYPE html><html lang='vi'><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>Khong tim thay " + esc_rel + "</title>"
                "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#090b10;color:#f3f4f6;"
                "font-family:system-ui,-apple-system,sans-serif;padding:24px;box-sizing:border-box}"
                ".card{max-width:520px;background:#121620;border:1px solid #31394f;border-radius:16px;padding:28px}"
                "h1{margin:0 0 10px;font-size:20px;color:#f472b6}p{margin:8px 0;line-height:1.6;color:#cbd5e1}"
                "code{background:#090b10;padding:2px 6px;border-radius:6px;color:#c4b5fd}"
                "button{margin-top:14px;padding:9px 16px;border:0;border-radius:9px;background:#8b5cf6;color:#fff;font-size:13px;font-weight:600;cursor:pointer;margin-right:8px}"
                "</style></head><body><div class='card'>"
                "<h1>404 - Khong tim thay file</h1>"
                "<p>Khong tim thay <code>" + esc_rel + "</code> trong du an.</p>"
                "<p>He thong giu nguyen duong dan (khong tu dong quay ve index) de ban de kiem tra loi lien ket.</p>"
                "<button onclick='history.back()'>&#8592; Quay lai</button>"
                "<button onclick='location.reload()'>&#8635; Tai lai</button>"
                "</div></body></html>"
            ).encode("utf-8")
            return self._send(404, html_err, "text/html; charset=utf-8", {"Cache-Control": "no-store"})

        if ext in (".php", ".phtml"):
            with open(target, "r", encoding="utf-8", errors="replace") as f:
                raw_php = f.read()
            return self._send(200, self._php_static_fallback(rel, raw_php), "text/html; charset=utf-8", {"Cache-Control": "no-store"})

        ctype = MIME_EXTRA.get(ext) or mimetypes.guess_type(target)[0] or "application/octet-stream"
        with open(target, "rb") as f:
            body = f.read()
        self._send(200, body, ctype, {"Cache-Control": "no-store"})

    # ---------- API GET ----------
    def _api_get(self, path, query):
        cfg = config.load()

        if path == "/api/projects":
            return self._json({"ok": True, "items": workspace.list_projects()})

        if path == "/api/state":
            projects = []
            try:
                root = workspace.projects_root()
                for name in sorted(os.listdir(root)):
                    if os.path.isdir(os.path.join(root, name)):
                        projects.append(name)
            except Exception:
                pass
            return self._json({
                "ok": True,
                "version": VERSION,
                "python": sys.version.split()[0],
                "settings": config.public(cfg),
                "projects": projects,
                "runtimes": {
                    "python": sys.version.split()[0],
                    "node": _which_version(["node", "-v"]),
                    "php": _which_version(["php", "-v"], first_line=True),
                },
                "php_available": phpserver.php_available(),
            })

        if path == "/api/tree":
            rel = (query.get("path") or [""])[0]
            return self._json({"ok": True, "path": rel, "items": workspace.tree(rel)})

        if path == "/api/file":
            rel = (query.get("path") or [""])[0]
            return self._json({"ok": True, **workspace.read_file(rel)})

        if path == "/api/agent/job":
            jid = (query.get("id") or [""])[0]
            job = background_agent.get(jid)
            return self._json({"ok": True, "job": job} if job else {"ok": False, "error": "Khong tim thay job"}, 200 if job else 404)

        if path == "/api/project-context":
            rel = (query.get("path") or [""])[0]
            budget = (query.get("budget") or ["400000"])[0]
            try:
                budget = max(2000, min(int(budget), 1500000))
            except ValueError:
                budget = 400000
            ctx = workspace.project_context(rel, budget_chars=budget)
            return self._json({"ok": True, **ctx})

        # ---------- nen ca du an thanh ZIP roi doc lai tu ZIP de gui AI ----------
        # Dung cho du an lon (500+ file): khong bi gioi han/ngat boi so node khi
        # duyet cay thu muc nhu /api/project-context, vi doc thang tu file .zip.
        if path == "/api/project-context-zip":
            rel = (query.get("path") or [""])[0]
            try:
                ctx = workspace.project_context_zip(rel)
            except ValueError as e:
                return self._err(e)
            zip_name = ctx.pop("zip_name")
            return self._json({"ok": True, "zip_name": zip_name,
                               "zip_url": "/download/" + urllib.parse.quote(zip_name), **ctx})

        if path == "/api/find-tests":
            rel = (query.get("path") or [""])[0]
            return self._json({"ok": True, "items": workspace.find_test_files(rel)})

        if path == "/api/php/status":
            rel = (query.get("path") or [""])[0]
            try:
                info = phpserver.status(rel)
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, **info, "available": phpserver.php_available()})

        if path == "/api/php/list":
            return self._json({"ok": True, "items": phpserver.list_all(),
                               "available": phpserver.php_available()})

        if path == "/api/php/detect":
            return self._json({"ok": True, **phpinstaller.detect()})

        if path == "/api/term/list":
            return self._json({"ok": True, "items": ptyshell.list_sessions()})

        if path == "/api/term/read":
            sid = (query.get("id") or [""])[0]
            cursor = (query.get("cursor") or ["0"])[0]
            sess = ptyshell.get(sid)
            if not sess:
                return self._err("Phien terminal khong ton tai hoac da dong", 404)
            data, new_cursor = sess.read_since(cursor)
            return self._json({"ok": True, "data": data, "cursor": new_cursor,
                               "alive": sess.alive, "exit_code": sess.exit_code})

        if path == "/api/export-list":
            items = []
            if os.path.isdir(EXPORT_DIR):
                for n in sorted(os.listdir(EXPORT_DIR), reverse=True)[:20]:
                    full = os.path.join(EXPORT_DIR, n)
                    if os.path.isfile(full):
                        items.append({"name": n, "size": os.path.getsize(full),
                                      "time": int(os.path.getmtime(full))})
            return self._json({"ok": True, "items": items})

        if path == "/api/search":
            proj = (query.get("project") or [""])[0]
            q = (query.get("q") or [""])[0]
            content_flag = (query.get("content") or ["0"])[0] in ("1", "true", "yes")
            return self._json({"ok": True, **workspace.search_files(proj, q, search_content=content_flag)})

        if path == "/api/problems":
            proj = (query.get("path") or [""])[0]
            return self._json({"ok": True, **runner.check_syntax(proj)})

        if path == "/api/history":
            rel = (query.get("path") or [""])[0]
            return self._json({"ok": True, "items": studio_db.list_file_versions(rel)})

        if path == "/api/templates":
            return self._json({"ok": True, "items": templates.list_templates()})

        if path == "/api/agent/jobs":
            proj = (query.get("project") or [""])[0] or None
            return self._json({"ok": True, "items": background_agent.list_jobs(project=proj)})

        if path == "/api/chat-sessions":
            return self._json({"ok": True, "items": studio_db.list_chat_sessions()})

        if path == "/api/chat-session":
            sid = (query.get("id") or [""])[0]
            sess = studio_db.get_chat_session(sid)
            return self._json({"ok": True, "session": sess} if sess else {"ok": False, "error": "Khong tim thay phien chat"}, 200 if sess else 404)

        return self._err("Khong tim thay API: %s" % path, 404)

    # ---------- API POST ----------
    def _api_post(self, path, data):
        cfg = config.load()

        if path == "/api/agent/start":
            try:
                job = background_agent.start(data)
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, "job": job})

        if path == "/api/agent/stop":
            jid = str(data.get("id") or "")
            return self._json({"ok": background_agent.cancel(jid)})

        if path == "/api/settings":
            patch = {}
            for k in ("base_url", "model", "temperature", "max_tokens", "system_prompt", "stream", "models", "timeout"):
                if k in data:
                    patch[k] = data[k]
            if data.get("api_key"):
                patch["api_key"] = str(data["api_key"]).strip()
            if data.get("clear_api_key"):
                patch["api_key"] = ""
            saved = config.save(patch)
            return self._json({"ok": True, "settings": config.public(saved)})

        if path == "/api/models":
            try:
                models = api_client.list_models(cfg)
            except api_client.ApiError as e:
                return self._json({"ok": False, "error": e.message}, 200)
            if models:
                merged = []
                seen = set()
                for m in cfg.get("models") or []:
                    if m["id"] not in {x["id"] for x in models}:
                        merged.append(m)
                for m in models:
                    if m["id"] not in seen:
                        seen.add(m["id"])
                        merged.append(m)
                config.save({"models": merged})
            return self._json({"ok": True, "models": models})

        if path == "/api/test-connection":
            started = time.time()
            try:
                models = api_client.list_models(cfg)
                return self._json({"ok": True, "count": len(models), "models": models,
                                   "ms": int((time.time() - started) * 1000)})
            except api_client.ApiError as e:
                return self._json({"ok": False, "error": e.message, "status": e.status,
                                   "ms": int((time.time() - started) * 1000)}, 200)

        if path == "/api/tree":
            return self._json({"ok": True, "items": workspace.tree(data.get("path", ""))})

        if path == "/api/files-batch":
            files = data.get("files") or []
            if not isinstance(files, list) or not files:
                return self._err("Thieu danh sach file")
            results, errors = [], []
            for item in files:
                p = (item or {}).get("path", "")
                c = (item or {}).get("content", "")
                try:
                    results.append(workspace.write_file(p, c, bool((item or {}).get("binary"))))
                except Exception as e:
                    errors.append({"path": p, "error": str(e)})
            return self._json({"ok": not errors or bool(results), "written": results, "errors": errors})

        if path == "/api/file":
            if data.get("action") == "read":
                return self._json({"ok": True, **workspace.read_file(data.get("path", ""))})
            return self._json({"ok": True, **workspace.write_file(
                data.get("path", ""), data.get("content", ""), bool(data.get("binary")))})

        if path == "/api/mkdir":
            return self._json({"ok": True, **workspace.mkdir(data.get("path", ""))})

        if path == "/api/rename":
            return self._json({"ok": True, **workspace.rename(data.get("path", ""), data.get("newPath", ""))})

        if path == "/api/delete":
            return self._json({"ok": True, **workspace.delete(data.get("path", ""))})

        if path == "/api/project":
            name = workspace.ensure_project(data.get("name"))
            return self._json({"ok": True, "name": name, **workspace.detect_category(name)})

        # ---------- xoa toan bo 1 du an ----------
        if path == "/api/project-delete":
            name = data.get("name", "")
            try:
                phpserver.stop(name)
            except Exception:
                pass
            try:
                info = workspace.delete_project(name)
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, **info})

        if path == "/api/run":
            res = runner.run(
                data.get("path", ""),
                args=data.get("args") or [],
                stdin_text=data.get("stdin", ""),
                timeout=data.get("timeout") or runner.DEFAULT_TIMEOUT,
            )
            return self._json({"ok": True, "result": res})

        if path == "/api/zip":
            zip_path, name = workspace.make_zip(data.get("path", ""))
            return self._json({"ok": True, "name": name, "size": os.path.getsize(zip_path),
                               "url": "/download/" + urllib.parse.quote(name)})

        if path == "/api/php/start":
            try:
                info = phpserver.start(data.get("path", ""), data.get("port"))
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, **info})

        if path == "/api/php/stop":
            return self._json({"ok": True, **phpserver.stop(data.get("path", ""))})

        if path == "/api/ai-fix":
            return self._json({"ok": True})

        # ---------- terminal tuong tac (PTY that - go/dan lenh nhu VS Code) ----------
        if path == "/api/term/open":
            try:
                sess = ptyshell.open_session(data.get("path", ""), init_cmd=data.get("init_cmd"))
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, "id": sess.id, "cwd": workspace.rel_of(sess.cwd) or "."})

        if path == "/api/term/write":
            sid = data.get("id", "")
            sess = ptyshell.get(sid)
            if not sess:
                return self._err("Phien terminal khong ton tai hoac da dong", 404)
            try:
                sess.write(data.get("data", ""))
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True})

        if path == "/api/term/resize":
            sess = ptyshell.get(data.get("id", ""))
            if sess:
                sess.resize(data.get("cols") or 120, data.get("rows") or 32)
            return self._json({"ok": True})

        if path == "/api/term/close":
            ok = ptyshell.close_session(data.get("id", ""))
            return self._json({"ok": ok})

        # ---------- tu cai dat PHP ----------
        if path == "/api/php/install":
            info = phpinstaller.detect()
            if info["installed"]:
                return self._json({"ok": True, "already_installed": True, **info})
            plan = phpinstaller.plan()
            if not plan["ok"]:
                return self._json({"ok": False, "error": plan["note"], "manager": None})
            try:
                sess = ptyshell.open_session("", init_cmd=plan["shell_cmd"])
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, "session_id": sess.id, "manager": plan["manager"],
                               "cmd": plan["shell_cmd"], "note": plan["note"]})

        # ---------- AI tu chay lenh / chay snippet python (vong agent) ----------
        if path == "/api/exec":
            try:
                res = runner.run_command(data.get("cmd", ""), data.get("cwd", ""),
                                         timeout=data.get("timeout") or runner.DEFAULT_TIMEOUT)
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, "result": res})

        if path == "/api/exec-python":
            try:
                res = runner.run_python(data.get("code", ""), data.get("cwd", ""),
                                        timeout=data.get("timeout") or runner.DEFAULT_TIMEOUT,
                                        keep=bool(data.get("keep")))
            except ValueError as e:
                return self._err(e)
            return self._json({"ok": True, "result": res})

        if path == "/api/copy":
            return self._json({"ok": True, **workspace.copy_item(data.get("path", ""), data.get("dstPath", ""))})

        if path == "/api/move":
            return self._json({"ok": True, **workspace.move_item(data.get("path", ""), data.get("dstPath", ""))})

        if path == "/api/history/restore":
            vid = data.get("id")
            ver = studio_db.get_file_version(vid)
            if not ver:
                return self._err("Khong tim thay phien ban file", 404)
            info = workspace.write_file(ver["path"], ver["content"], binary=False, note="before_restore")
            return self._json({"ok": True, **info, "restored_from": ver["id"]})

        if path == "/api/project-rename":
            return self._json({"ok": True, **workspace.rename_project(data.get("oldName", ""), data.get("newName", ""))})

        if path == "/api/project-duplicate":
            return self._json({"ok": True, **workspace.duplicate_project(data.get("name", ""), data.get("newName"))})

        if path == "/api/template-apply":
            return self._json({"ok": True, **templates.apply_template(data.get("template", ""), data.get("project", "website"))})

        if path == "/api/agent/retry":
            return self._json({"ok": True, "job": background_agent.retry(str(data.get("id") or ""))})

        if path == "/api/agent/continue":
            return self._json({"ok": True, "job": background_agent.continue_job(str(data.get("id") or ""), data.get("note", ""))})

        if path == "/api/chat-session":
            studio_db.save_chat_session(data.get("id"), data.get("title"), data.get("messages"), data.get("project", ""))
            return self._json({"ok": True})

        if path == "/api/apply-patch":
            rel_p = str(data.get("path") or "")
            srch = str(data.get("search") or "")
            repl = str(data.get("replace") or "")
            if not rel_p or not srch:
                return self._err("Thieu path hoac noi dung SEARCH")
            res = patch_engine.apply_patch(rel_p, srch, repl)
            return self._json({"ok": True, **res})

        if path == "/api/chat-session/delete":
            return self._json({"ok": studio_db.delete_chat_session(data.get("id", ""))})

        return self._err("Khong tim thay API: %s" % path, 404)

    # ---------- upload (raw body) ----------
    def _upload(self, query):
        rel = (query.get("path") or [""])[0].strip().replace("\\", "/").strip("/")
        rel_sub = (query.get("rel_path") or [""])[0].strip().replace("\\", "/").lstrip("/")
        if rel_sub and ".." not in rel_sub.split("/"):
            clean_parts = [p for p in rel_sub.split("/") if p and p not in (".", "..")]
            if not clean_parts or not security.is_safe_upload_name(clean_parts[-1]):
                return self._err("Ten file khong hop le")
            target_rel = (rel + "/" + "/".join(clean_parts)) if rel else "/".join(clean_parts)
        else:
            name = os.path.basename((query.get("name") or ["upload.bin"])[0])
            if not security.is_safe_upload_name(name):
                return self._err("Thieu hoac sai ten file")
            target_rel = (rel + "/" + name) if rel else name
        raw = self._body()
        if len(raw) > 32 * 1024 * 1024:
            return self._err("File qua lon (toi da 32MB)")
        workspace.write_file(target_rel, _b64(raw), binary=True)
        return self._json({"ok": True, "path": target_rel, "size": len(raw)})

    # ---------- import ZIP (giai nen + phan tich danh muc) ----------
    def _import_zip(self, query):
        name = (query.get("name") or [""])[0]
        # "into": ten du an DANG CO - neu truyen vao, giai nen DE THANG vao du an
        # do (che do "sua source" bang ZIP moi hon) thay vi tao du an moi.
        into = (query.get("into") or [""])[0].strip()
        raw = self._body()
        if not raw:
            return self._err("Thieu noi dung file ZIP")
        if len(raw) > 64 * 1024 * 1024:
            return self._err("File ZIP qua lon (toi da 64MB)")
        try:
            meta = workspace.import_zip(raw, name, into=into or None)
        except ValueError as e:
            return self._err(e)
        return self._json({"ok": True, **meta})

    # ---------- chat (SSE) ----------
    def _chat(self):
        data = self._json_body()
        cfg = config.load()
        messages = data.get("messages") or []
        if not isinstance(messages, list) or not messages:
            return self._err("Thieu noi dung tin nhan")

        model = data.get("model") or cfg.get("model")
        system_prompt = (data.get("system_prompt") or cfg.get("system_prompt") or "").strip()
        if system_prompt and not (messages and messages[0].get("role") == "system"):
            messages = [{"role": "system", "content": system_prompt}] + messages

        use_stream = bool(data.get("stream", cfg.get("stream", True)))
        stopped = {"v": False}

        if not use_stream:
            try:
                out = api_client.chat(cfg, messages, model=model,
                                      temperature=data.get("temperature"),
                                      max_tokens=data.get("max_tokens"))
            except api_client.ApiError as e:
                return self._json({"ok": False, "error": e.message, "status": e.status})
            return self._json({"ok": True, "text": out["text"], "usage": out.get("usage"),
                                "finish_reason": out.get("finish_reason")})

        # stream
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(obj):
            # Du lieu "delta" den tu AI (qua SSE) co the chua surrogate UTF-16
            # "mo coi" neu API nguon cat mot emoji 4-byte lam doi giua 2 chunk
            # stream khac nhau. Phai don sach truoc khi json.dumps + encode,
            # neu khong se nem UnicodeEncodeError ("surrogates not allowed")
            # va bi bat o except Exception ben duoi, hien thi loi "Loi khi
            # goi API" cho nguoi dung dau tien phai doc stacktrace nay.
            obj = _desurrogate(obj)
            try:
                payload = ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")
            except UnicodeEncodeError:
                payload = ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8", "replace")
            try:
                self.wfile.write(payload)
                self.wfile.flush()
                return True
            except (BrokenPipeError, ConnectionResetError):
                stopped["v"] = True
                return False

        try:
            gen = api_client.chat(cfg, messages, model=model,
                                  temperature=data.get("temperature"),
                                  max_tokens=data.get("max_tokens"),
                                  stream=True, stop_flag=lambda: stopped["v"])
            for chunk in gen:
                if not emit(chunk):
                    break
            emit({"done": True})
        except api_client.ApiError as e:
            emit({"error": e.message, "status": e.status})
            emit({"done": True})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            emit({"error": "Loi khi goi API: %s" % e})
            emit({"done": True})


def _b64(raw):
    import base64
    return base64.b64encode(raw).decode("ascii")


def _which_version(cmd, first_line=False):
    import shutil
    import subprocess
    if not shutil.which(cmd[0]):
        return ""
    try:
        out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
        text = out.stdout.decode("utf-8", "replace").strip()
        line = text.splitlines()[0] if text else ""
        if first_line:
            m = re.search(r"PHP\s+([0-9.]+)", line)
            return m.group(1) if m else line
        return line
    except Exception:
        return ""


def free_port(preferred=8688):
    for port in [preferred, preferred + 1, preferred + 2, preferred + 3, preferred + 5, 8799, 8089, 0]:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            p = s.getsockname()[1]
            s.close()
            return p
        except OSError:
            continue
    return 8688


def _keep_alive(port=8688):
    """Auto ping /ping moi 60 giay (1 phut) de giam sleep tren Render."""
    enabled = os.environ.get("AUTO_PING_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
    if not enabled:
        return
    try:
        interval = max(15, int(os.environ.get("AUTO_PING_INTERVAL", "60")))
    except ValueError:
        interval = 60

    base = (
        os.environ.get("KEEP_ALIVE_URL")
        or os.environ.get("AUTO_PING_URL")
        or os.environ.get("RENDER_EXTERNAL_URL")
        or ""
    ).strip().rstrip("/")
    if not base:
        base = "http://127.0.0.1:%d" % int(port)

    ping_url = base if base.endswith("/ping") else (base + "/ping")
    PING_STATS["target"] = ping_url
    PING_STATS["interval"] = interval

    import urllib.request

    def loop():
        # Ping lan dau sau 10s de server khoi dong xong han
        time.sleep(10)
        while True:
            PING_STATS["count"] += 1
            PING_STATS["last_at"] = int(time.time())
            try:
                req = urllib.request.Request(ping_url, headers={"User-Agent": "CoderX-KeepAlive/2.0"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    resp.read(256)
                PING_STATS["last_ok"] = True
                PING_STATS["last_error"] = ""
            except Exception as exc:
                PING_STATS["last_ok"] = False
                PING_STATS["last_error"] = str(exc)[:200]
                log("keep-alive:", exc)
            time.sleep(interval)

    threading.Thread(target=loop, daemon=True, name="coderx-keep-alive").start()
    print("Auto-ping active: %s (every %ds)" % (ping_url, interval), flush=True)

def main():
    render_port = os.environ.get("PORT")
    no_open = "--no-open" in sys.argv or bool(render_port)
    port = int(render_port) if render_port else 8688
    for i, a in enumerate(sys.argv):
        if a in ("--port", "-p") and i + 1 < len(sys.argv) and not render_port:
            try: port = int(sys.argv[i + 1])
            except ValueError: pass

    os.makedirs(EXPORT_DIR, exist_ok=True)
    studio_db.init_db()
    os.makedirs(config.PROJECTS_DIR, exist_ok=True)
    if not os.listdir(config.PROJECTS_DIR):
        workspace.ensure_project("demo")
        demo = os.path.join(config.PROJECTS_DIR, "demo", "hello.py")
        if not os.path.exists(demo):
            with open(demo, "w", encoding="utf-8") as f:
                f.write('# -*- coding: utf-8 -*-\nprint("Xin chao tu HuyDaiXu CoderX!")\n')
        demo_html = os.path.join(config.PROJECTS_DIR, "demo", "index.html")
        if not os.path.exists(demo_html):
            with open(demo_html, "w", encoding="utf-8") as f:
                f.write(
                    '<!DOCTYPE html>\n<html lang="vi">\n<head>\n'
                    '<meta charset="utf-8">\n'
                    '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">\n'
                    '<title>HuyDaiXu CoderX Demo</title>\n'
                    '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;'
                    'background:linear-gradient(135deg,#0f172a,#1e293b);color:#f8fafc;'
                    'font-family:system-ui,-apple-system,sans-serif;padding:24px;box-sizing:border-box}'
                    '.box{max-width:520px;text-align:center;background:rgba(30,41,59,.85);'
                    'border:1px solid #334155;border-radius:20px;padding:32px;box-shadow:0 20px 60px rgba(0,0,0,.45)}'
                    'h1{margin:0 0 12px;color:#38bdf8}p{color:#cbd5e1;line-height:1.6}</style>\n'
                    '</head>\n<body><div class="box">'
                    '<h1>HUYDAIXUVN CODERX VIP AI v4.0</h1>'
                    '<p>Trang demo mac dinh da san sang. Hay nhan AI: <b>"Update file index.html sieu dep"</b> '
                    'hoac bam <b>Tao full web mau</b> de AI tu viet full code!</p>'
                    '</div></body>\n</html>\n'
                )

    if render_port:
        host = "0.0.0.0"
    else:
        port = free_port(port) if "--strict-port" not in sys.argv else port
        host = "127.0.0.1"
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    url = "http://localhost:%d" % port
    print("\nHUYDAIXUVN CODERX VIP AI %s | bind %s:%s" % (VERSION, host, port), flush=True)
    if not no_open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    _keep_alive(port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nDa dung.")
    finally:
        phpserver.stop_all()
        ptyshell.close_all()
        httpd.server_close()


if __name__ == "__main__":
    main()
