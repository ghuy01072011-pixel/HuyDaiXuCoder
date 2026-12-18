#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quan ly may chu web PHP that (`php -S`) cho tung du an.

Khac voi runner.py (chi goi `php file.php` kieu CLI, in ra stdout/stderr),
module nay mo mot may chu web PHP that su (`php -S 127.0.0.1:PORT -t docroot`)
chay nen cho 1 du an, de xem duoc ca site nhieu trang, co routing, session,
$_SERVER, include giua cac file... giong het khi chay tren hosting that.

Moi du an chi chay 1 may chu tai 1 thoi diem (bam Start lan nua se tra ve
may chu dang chay san). Khi tat app, stop_all() duoc goi de don dep tien trinh.
"""

import os
import shutil
import socket
import subprocess
import threading
import time

import workspace

_lock = threading.Lock()
_servers = {}  # project_rel -> {"proc", "port", "docroot", "started", "log": [...]}


def php_available():
    return bool(shutil.which("php"))


def _free_port(preferred=8900):
    candidates = [preferred] + list(range(preferred + 1, preferred + 80))
    for port in candidates:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            s.close()
            return port
        except OSError:
            continue
    raise ValueError("Khong tim duoc cong trong de chay PHP server")


def _docroot_for(base):
    """Neu du an co san thu muc public/ www/ web/ htdocs/ thi dung lam webroot
    (thong le cua nhieu framework PHP), khong thi dung thang goc du an."""
    for sub in ("public", "www", "web", "htdocs"):
        cand = os.path.join(base, sub)
        if os.path.isdir(cand):
            return cand
    return base


def _pump_log(project_rel, proc):
    try:
        for raw in iter(proc.stdout.readline, b""):
            with _lock:
                entry = _servers.get(project_rel)
                if entry is None or entry["proc"] is not proc:
                    break
                text = raw.decode("utf-8", "replace").rstrip()
                if text:
                    entry["log"].append(text)
                    del entry["log"][:-200]
    except Exception:
        pass


def _info_locked(project_rel):
    """Goi khi dang giu _lock san."""
    entry = _servers.get(project_rel)
    if not entry:
        return {"running": False}
    if entry["proc"].poll() is not None:
        del _servers[project_rel]
        return {"running": False}
    return {
        "running": True,
        "project": project_rel,
        "port": entry["port"],
        "url": "http://127.0.0.1:%d/" % entry["port"],
        "docroot": workspace.rel_of(entry["docroot"]) or ".",
        "uptime": int(time.time() - entry["started"]),
        "log_tail": entry["log"][-20:],
    }


def start(project_rel, port=None):
    if not php_available():
        raise ValueError("May chua cai PHP - khong tim thay lenh 'php' trong PATH")
    base = workspace.safe_path(project_rel)
    if not os.path.isdir(base):
        raise ValueError("Du an khong ton tai")
    project_rel = workspace.rel_of(base)

    with _lock:
        info = _info_locked(project_rel)
        if info["running"]:
            return info

        docroot = _docroot_for(base)
        try:
            use_port = _free_port(int(port) if port else 8900)
        except (ValueError, TypeError):
            use_port = _free_port(8900)

        cmd = ["php", "-S", "127.0.0.1:%d" % use_port, "-t", docroot]
        try:
            proc = subprocess.Popen(
                cmd, cwd=docroot, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
        except OSError as e:
            raise ValueError("Khong khoi dong duoc PHP server: %s" % e)

        entry = {"proc": proc, "port": use_port, "docroot": docroot,
                 "started": time.time(), "log": []}
        _servers[project_rel] = entry

    threading.Thread(target=_pump_log, args=(project_rel, proc), daemon=True).start()
    time.sleep(0.3)

    with _lock:
        cur = _servers.get(project_rel)
        if cur is None or cur["proc"].poll() is not None:
            tail = "; ".join((cur or entry)["log"][-5:])
            _servers.pop(project_rel, None)
            raise ValueError("PHP server thoat ngay sau khi chay. %s" %
                              (("Log: " + tail) if tail else "Kiem tra cau hinh PHP."))
        return _info_locked(project_rel)


def stop(project_rel):
    base = workspace.safe_path(project_rel)
    project_rel = workspace.rel_of(base)
    with _lock:
        entry = _servers.pop(project_rel, None)
    if not entry:
        return {"stopped": False, "was_running": False}
    proc = entry["proc"]
    try:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
    except Exception:
        pass
    return {"stopped": True, "was_running": True}


def status(project_rel):
    base = workspace.safe_path(project_rel)
    project_rel = workspace.rel_of(base)
    with _lock:
        return _info_locked(project_rel)


def list_all():
    with _lock:
        out = []
        for proj in list(_servers.keys()):
            info = _info_locked(proj)
            if info.get("running"):
                out.append(info)
        return out


def stop_all():
    with _lock:
        projects = list(_servers.keys())
    for p in projects:
        stop(p)
