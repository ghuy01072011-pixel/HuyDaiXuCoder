#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chay thu code trong du an: python / node / php / shell."""

import os
import re
import shutil
import subprocess
import sys

import workspace

MAX_OUTPUT = 200 * 1024   # 200KB
DEFAULT_TIMEOUT = 25

ANSI = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")

RUNNERS = {
    ".py": ["python"], ".pyw": ["python"],
    ".js": ["node"], ".mjs": ["node"], ".cjs": ["node"],
    ".php": ["php"],
    ".sh": ["bash"], ".bash": ["bash"],
}


def _python_bin():
    return sys.executable or shutil.which("python3") or shutil.which("python") or "python"


def detect(rel):
    path = workspace.safe_path(rel)
    if not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    return RUNNERS.get(ext)


def run(rel, args=None, stdin_text="", timeout=DEFAULT_TIMEOUT):
    path = workspace.safe_path(rel)
    if not os.path.isfile(path):
        raise ValueError("File khong ton tai")
    ext = os.path.splitext(path)[1].lower()
    cmd = RUNNERS.get(ext)
    if not cmd:
        raise ValueError("Dinh dang %s chua ho tro chay truc tiep (ho tro: .py .js .php .sh)" % (ext or "nay"))

    if cmd[0] == "python":
        exe = _python_bin()
    else:
        exe = shutil.which(cmd[0])
        if not exe:
            raise ValueError("May chua cai %s nen khong chay duoc file nay" % cmd[0])

    full_cmd = [exe, path] + list(args or [])
    cwd = os.path.dirname(path)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    try:
        proc = subprocess.run(
            full_cmd,
            cwd=cwd,
            input=(stdin_text or "").encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=max(1, min(int(timeout or DEFAULT_TIMEOUT), 120)),
            env=env,
        )
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        code = proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        code = -1
        timed_out = True
        err += "\n[qua thoi gian cho phep - da dung]"

    out = ANSI.sub("", out)
    err = ANSI.sub("", err)
    combined = (out + (("\n" + err) if err else ""))[:MAX_OUTPUT]

    shown = [os.path.basename(full_cmd[0]), workspace.rel_of(path)] + list(args or [])
    return {
        "cmd": " ".join(shown),
        "cwd": workspace.rel_of(cwd) or ".",
        "stdout": out[:MAX_OUTPUT],
        "stderr": err[:MAX_OUTPUT],
        "output": combined,
        "code": code,
        "ok": code == 0,
        "timed_out": timed_out,
    }


# ---------------------------------------------------------------------------
# Thuc thi tuy y (dung cho AI agent tu go lenh / tu chay snippet python) -
# cung mot trust-tier voi run() o tren: khong sandbox, chay voi quyen cua
# nguoi dang mo app, gioi han trong projects/ bang cwd.
# ---------------------------------------------------------------------------

MAX_EXEC_TIMEOUT = 120


def _cwd_path(rel_cwd):
    if not rel_cwd:
        return workspace.projects_root()
    p = workspace.safe_path(rel_cwd)
    return p if os.path.isdir(p) else os.path.dirname(p)


def run_command(cmd_text, rel_cwd="", timeout=DEFAULT_TIMEOUT):
    """Chay 1 dong lenh shell (nhu go vao terminal) va tra ve ngay sau khi
    xong - dung cho AI tu dong goi lenh trong 1 vong agent khong tuong tac."""
    cmd_text = (cmd_text or "").strip()
    if not cmd_text:
        raise ValueError("Thieu noi dung lenh")
    cwd = _cwd_path(rel_cwd)
    os.makedirs(cwd, exist_ok=True)

    if sys.platform.startswith("win"):
        full_cmd = ["cmd", "/c", cmd_text]
    else:
        shell = shutil.which("bash") or "/bin/sh"
        full_cmd = [shell, "-lc", cmd_text]

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    try:
        proc = subprocess.run(
            full_cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=max(1, min(int(timeout or DEFAULT_TIMEOUT), MAX_EXEC_TIMEOUT)), env=env,
        )
        out = proc.stdout.decode("utf-8", "replace")
        code = proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        code = -1
        timed_out = True
        out += "\n[qua thoi gian cho phep - da dung]"

    out = ANSI.sub("", out)[:MAX_OUTPUT]
    return {"cmd": cmd_text, "cwd": workspace.rel_of(cwd) or ".", "output": out,
            "code": code, "ok": code == 0, "timed_out": timed_out}


def run_python(code_text, rel_cwd="", timeout=DEFAULT_TIMEOUT, keep=False):
    """Ghi 1 doan code Python vao file tam trong du an roi chay - dung khi AI
    muon chay thu 1 doan code chua gan voi file nao."""
    cwd = _cwd_path(rel_cwd)
    os.makedirs(cwd, exist_ok=True)
    tmp_dir = os.path.join(cwd, ".agent_tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    import uuid
    name = "snippet_%s.py" % uuid.uuid4().hex[:8]
    path = os.path.join(tmp_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code_text or "")

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    try:
        proc = subprocess.run(
            [_python_bin(), path], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=max(1, min(int(timeout or DEFAULT_TIMEOUT), MAX_EXEC_TIMEOUT)), env=env,
        )
        out = proc.stdout.decode("utf-8", "replace")
        code_n = proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        code_n = -1
        timed_out = True
        out += "\n[qua thoi gian cho phep - da dung]"
    finally:
        if not keep:
            try:
                os.remove(path)
            except OSError:
                pass

    out = ANSI.sub("", out)[:MAX_OUTPUT]
    return {"cmd": "python " + (name if keep else "(snippet tam)"), "cwd": workspace.rel_of(cwd) or ".",
            "output": out, "code": code_n, "ok": code_n == 0, "timed_out": timed_out}
