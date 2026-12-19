#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Terminal tuong tac that su - giu 1 tien trinh shell song song, nguoi dung
go/dan lenh vao, thay output chay lien tuc, cd giua cac lenh van con hieu luc
(khac voi /api/run chi chay 1 file roi thoat).

Unix: dung pty那 that (pty.openpty) nen ho tro mau ANSI, prompt, chuong trinh
tuong tac (python, node repl, ssh...).
Windows: khong co pty chuan trong thu vien chuan nen dung ong dan (pipe) 2
chieu toi cmd.exe - van go/dan lenh va chay tuan tu duoc, chi khong co mau
ANSI/dieu khien con tro day du nhu pty that.
"""

import os
import sys
import threading
import time
import uuid

import security
import workspace

IS_WIN = sys.platform.startswith("win")
MAX_BUFFER = 400 * 1024       # giu toi da 400KB output moi phien trong RAM
READ_CHUNK = 4096
MAX_SESSIONS = 12
IDLE_TTL = 3 * 3600           # don phien khong dung sau 3 gio

_sessions = {}
_lock = threading.Lock()

if not IS_WIN:
    import fcntl
    import pty
    import signal
    import struct
    import termios


class Session:
    def __init__(self, sid, cwd, shell_cmd):
        self.id = sid
        self.cwd = cwd
        self.shell_cmd = shell_cmd
        self.lock = threading.Lock()
        self.buf = ""
        self.trim_offset = 0       # so ky tu da bi cat bot o dau buffer
        self.alive = True
        self.exit_code = None
        self.last_active = time.time()
        self.master_fd = None
        self.proc = None
        self.pid = None
        self._reader = None

    # ---------- ghi output vao buffer tron (co gioi han) ----------
    def _append(self, text):
        if not text:
            return
        with self.lock:
            self.buf += text
            if len(self.buf) > MAX_BUFFER:
                cut = len(self.buf) - MAX_BUFFER
                self.buf = self.buf[cut:]
                self.trim_offset += cut
            self.last_active = time.time()

    def read_since(self, cursor):
        with self.lock:
            cursor = int(cursor or 0)
            if cursor < self.trim_offset:
                # client da bi tut lai qua xa (buffer bi xoay vong) - gui lai het
                data = self.buf
                new_cursor = self.trim_offset + len(self.buf)
                return data, new_cursor
            local = cursor - self.trim_offset
            data = self.buf[local:]
            new_cursor = cursor + len(data)
            return data, new_cursor

    def write(self, data):
        self.last_active = time.time()
        if not self.alive:
            raise ValueError("Phien terminal da dong")
        raw = data.encode("utf-8", "replace")
        if IS_WIN:
            try:
                self.proc.stdin.write(raw)
                self.proc.stdin.flush()
            except Exception as e:
                raise ValueError("Khong ghi duoc vao terminal: %s" % e)
        else:
            try:
                os.write(self.master_fd, raw)
            except OSError as e:
                raise ValueError("Khong ghi duoc vao terminal: %s" % e)

    def resize(self, cols, rows):
        if IS_WIN or self.master_fd is None:
            return
        try:
            winsz = struct.pack("HHHH", int(rows), int(cols), 0, 0)
            fcntl.ioctl(self.master_fd, termios.TIOCSWINSZ, winsz)
        except Exception:
            pass

    def close(self):
        self.alive = False
        try:
            if IS_WIN:
                if self.proc and self.proc.poll() is None:
                    self.proc.terminate()
            else:
                if self.pid:
                    try:
                        os.killpg(self.pid, signal.SIGTERM)
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            if self.master_fd is not None:
                os.close(self.master_fd)
        except Exception:
            pass


def _spawn_unix(sess, cwd, env):
    master_fd, slave_fd = pty.openpty()
    try:
        winsz = struct.pack("HHHH", 32, 120, 0, 0)
        fcntl.ioctl(slave_fd, termios.TIOCSWINSZ, winsz)
    except Exception:
        pass

    shell = os.environ.get("SHELL") or ("/bin/bash" if os.path.exists("/bin/bash") else "/bin/sh")
    proc = __import__("subprocess").Popen(
        [shell, "-i"],
        stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
        cwd=cwd, env=env, preexec_fn=os.setsid, close_fds=True,
    )
    os.close(slave_fd)
    sess.master_fd = master_fd
    sess.proc = proc
    sess.pid = proc.pid

    def reader():
        while True:
            try:
                chunk = os.read(master_fd, READ_CHUNK)
            except OSError:
                break
            if not chunk:
                break
            sess._append(chunk.decode("utf-8", "replace"))
        sess.alive = False
        try:
            sess.exit_code = proc.poll()
        except Exception:
            pass
        sess._append("\n[phien terminal da ket thuc]\n")

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    sess._reader = t


def _spawn_windows(sess, cwd, env):
    import subprocess
    shell = os.environ.get("COMSPEC") or "cmd.exe"
    proc = subprocess.Popen(
        [shell],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        cwd=cwd, env=env, bufsize=0,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    sess.proc = proc
    sess.pid = proc.pid

    def reader():
        while True:
            try:
                chunk = proc.stdout.read(1)
            except Exception:
                break
            if not chunk:
                break
            sess._append(chunk.decode("utf-8", "replace"))
        sess.alive = False
        try:
            sess.exit_code = proc.poll()
        except Exception:
            pass
        sess._append("\n[phien terminal da ket thuc]\n")

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    sess._reader = t


def _sweep_idle():
    now = time.time()
    with _lock:
        dead = [sid for sid, s in _sessions.items() if (not s.alive) and (now - s.last_active > 60)]
        stale = [sid for sid, s in _sessions.items() if now - s.last_active > IDLE_TTL]
        for sid in set(dead + stale):
            s = _sessions.pop(sid, None)
            if s:
                s.close()


def open_session(rel_cwd="", init_cmd=None):
    """Mo 1 phien shell moi, cwd nam trong projects/ (hoac goc projects/ neu de trong)."""
    _sweep_idle()
    with _lock:
        if len(_sessions) >= MAX_SESSIONS:
            raise ValueError("Da dat gioi han %d phien terminal dang mo - dong bot phien cu" % MAX_SESSIONS)

    if rel_cwd:
        cwd = workspace.safe_path(rel_cwd)
        if not os.path.isdir(cwd):
            cwd = os.path.dirname(cwd)
    else:
        cwd = workspace.projects_root()
    os.makedirs(cwd, exist_ok=True)

    env = security.sanitize_env()
    env["PYTHONIOENCODING"] = "utf-8"
    env["TERM"] = env.get("TERM") or "xterm-256color"

    sid = uuid.uuid4().hex[:12]
    sess = Session(sid, cwd, None)
    if IS_WIN:
        _spawn_windows(sess, cwd, env)
    else:
        _spawn_unix(sess, cwd, env)

    with _lock:
        _sessions[sid] = sess

    if init_cmd:
        time.sleep(0.15)
        try:
            sess.write(init_cmd.rstrip("\n") + "\n")
        except Exception:
            pass

    return sess


def get(sid):
    with _lock:
        return _sessions.get(sid)


def list_sessions():
    with _lock:
        return [{"id": s.id, "cwd": workspace.rel_of(s.cwd) or ".", "alive": s.alive} for s in _sessions.values()]


def close_session(sid):
    with _lock:
        s = _sessions.pop(sid, None)
    if s:
        s.close()
    return bool(s)


def close_all():
    with _lock:
        ids = list(_sessions.keys())
    for sid in ids:
        close_session(sid)
