#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chay thu code va kiem tra cu phap (Problems/Lint) an toan trong workspace."""

import json
import os
import py_compile
import re
import shutil
import subprocess
import sys

import security
import workspace

MAX_OUTPUT = 200 * 1024   # 200KB
DEFAULT_TIMEOUT = 25
MAX_EXEC_TIMEOUT = 120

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
    env = security.sanitize_env()

    try:
        proc = subprocess.run(
            full_cmd,
            cwd=cwd,
            input=(stdin_text or "").encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=max(1, min(int(timeout or DEFAULT_TIMEOUT), MAX_EXEC_TIMEOUT)),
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

    out = security.redact(ANSI.sub("", out))
    err = security.redact(ANSI.sub("", err))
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


def _cwd_path(rel_cwd):
    if not rel_cwd:
        return workspace.projects_root()
    p = workspace.safe_path(rel_cwd)
    return p if os.path.isdir(p) else os.path.dirname(p)


def run_command(cmd_text, rel_cwd="", timeout=DEFAULT_TIMEOUT):
    """Chay 1 dong lenh shell co loc lenh nguy hiem va an env bi mat."""
    cmd_text = (cmd_text or "").strip()
    ok, reason = security.check_command(cmd_text)
    if not ok:
        raise ValueError("Lenh bi chan de bao ve may chu: %s" % reason)

    cwd = _cwd_path(rel_cwd)
    os.makedirs(cwd, exist_ok=True)

    if sys.platform.startswith("win"):
        full_cmd = ["cmd", "/c", cmd_text]
    else:
        shell = shutil.which("bash") or "/bin/sh"
        full_cmd = [shell, "-lc", cmd_text]

    env = security.sanitize_env()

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

    out = security.redact(ANSI.sub("", out))[:MAX_OUTPUT]
    return {"cmd": cmd_text, "cwd": workspace.rel_of(cwd) or ".", "output": out,
            "code": code, "ok": code == 0, "timed_out": timed_out}


def run_python(code_text, rel_cwd="", timeout=DEFAULT_TIMEOUT, keep=False):
    """Ghi 1 doan code Python vao file tam trong du an roi chay (da sanitize env)."""
    cwd = _cwd_path(rel_cwd)
    os.makedirs(cwd, exist_ok=True)
    tmp_dir = os.path.join(cwd, ".agent_tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    import uuid
    name = "snippet_%s.py" % uuid.uuid4().hex[:8]
    path = os.path.join(tmp_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code_text or "")

    env = security.sanitize_env()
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

    out = security.redact(ANSI.sub("", out))[:MAX_OUTPUT]
    return {"cmd": "python " + (name if keep else "(snippet tam)"), "cwd": workspace.rel_of(cwd) or ".",
            "output": out, "code": code_n, "ok": code_n == 0, "timed_out": timed_out}


def check_syntax(project_rel="", max_files=120):
    """Kiem tra loi cu phap THUC TE cho cac file .py, .json, .js, .php trong du an."""
    base = workspace.safe_path(project_rel)
    if not os.path.isdir(base):
        raise ValueError("Khong tim thay thu muc du an")

    node_bin = shutil.which("node")
    php_bin = shutil.which("php")
    problems = []
    checked = 0

    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in workspace.IGNORE_DIRS and not d.startswith(".agent_tmp")]
        for fn in sorted(files):
            if checked >= max_files:
                break
            full = os.path.join(root, fn)
            rel = workspace.rel_of(full)
            ext = os.path.splitext(fn)[1].lower()
            if ext == ".py":
                checked += 1
                try:
                    py_compile.compile(full, doraise=True)
                except py_compile.PyCompileError as e:
                    msg = str(e.msg if hasattr(e, "msg") else e)
                    line_no = getattr(e.exc_value, "lineno", None) or 0
                    problems.append({"file": rel, "line": line_no, "severity": "error", "lang": "python", "message": msg})
                except Exception as e:
                    problems.append({"file": rel, "line": 0, "severity": "error", "lang": "python", "message": str(e)})
            elif ext == ".json":
                checked += 1
                try:
                    with open(full, "r", encoding="utf-8") as f:
                        json.load(f)
                except json.JSONDecodeError as e:
                    problems.append({"file": rel, "line": e.lineno, "severity": "error", "lang": "json", "message": e.msg})
                except Exception:
                    pass
            elif ext in (".js", ".mjs", ".cjs") and node_bin:
                checked += 1
                try:
                    p = subprocess.run([node_bin, "--check", full], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6)
                    if p.returncode != 0:
                        err = p.stderr.decode("utf-8", "replace").strip()
                        m = re.search(r":(\d+)", err)
                        problems.append({
                            "file": rel,
                            "line": int(m.group(1)) if m else 0,
                            "severity": "error",
                            "lang": "javascript",
                            "message": err.splitlines()[0][:300] if err else "Syntax error",
                        })
                except Exception:
                    pass
            elif ext in (".php", ".phtml") and php_bin:
                checked += 1
                try:
                    p = subprocess.run([php_bin, "-l", full], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=6)
                    if p.returncode != 0:
                        err = p.stdout.decode("utf-8", "replace").strip()
                        m = re.search(r"on line (\d+)", err)
                        problems.append({
                            "file": rel,
                            "line": int(m.group(1)) if m else 0,
                            "severity": "error",
                            "lang": "php",
                            "message": err.splitlines()[0][:300] if err else "PHP syntax error",
                        })
                except Exception:
                    pass
        if checked >= max_files:
            break

    return {"project": workspace.rel_of(base), "checked": checked, "problems": problems}
