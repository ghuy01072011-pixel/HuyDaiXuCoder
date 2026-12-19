#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Co so du lieu SQLite ben vung cho HUYDAIXUVN CODERX VIP AI v4.0:
- file_versions: luu lich su phien ban file truoc khi ghi de / xoa (ho tro diff & khoi phuc)
- agent_tasks: luu lich su tac vu AI Coding Agent
- chat_sessions: dong bo lich su chat len server
"""

import json
import os
import sqlite3
import threading
import time

import config

DB_PATH = os.path.join(config.APP_DIR, "studio.db")
_LOCK = threading.RLock()
_READY = False
MAX_VERSION_BYTES = 1024 * 1024  # 1MB / snapshot
MAX_VERSIONS_PER_FILE = 25


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    global _READY
    with _LOCK:
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        with _conn() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS file_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    content TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    note TEXT DEFAULT '',
                    created_at INTEGER NOT NULL
                )
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_fv_path ON file_versions(path, id DESC)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS agent_tasks (
                    id TEXT PRIMARY KEY,
                    project TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL,
                    phase TEXT DEFAULT '',
                    round INTEGER DEFAULT 0,
                    max_rounds INTEGER DEFAULT 24,
                    progress INTEGER DEFAULT 0,
                    written_files TEXT DEFAULT '[]',
                    log_json TEXT DEFAULT '[]',
                    error TEXT DEFAULT '',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    done INTEGER DEFAULT 0
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    messages_json TEXT NOT NULL,
                    project TEXT DEFAULT '',
                    updated_at INTEGER NOT NULL
                )
            """)
            c.commit()
        _READY = True


def _ensure():
    if not _READY:
        init_db()


# ---------- File versions ----------
def save_file_version(rel_path, content_bytes, note="before_write"):
    if not rel_path or not isinstance(content_bytes, (bytes, bytearray)):
        return
    if len(content_bytes) > MAX_VERSION_BYTES:
        return
    try:
        text = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return  # bo qua file binary
    _ensure()
    now = int(time.time())
    with _LOCK:
        with _conn() as c:
            row = c.execute(
                "SELECT content FROM file_versions WHERE path = ? ORDER BY id DESC LIMIT 1",
                (rel_path,),
            ).fetchone()
            if row and row["content"] == text:
                return
            c.execute(
                "INSERT INTO file_versions(path, content, size, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (rel_path, text, len(content_bytes), str(note or "")[:64], now),
            )
            # Don bot snapshot cu vuot qua gioi han
            c.execute(
                """DELETE FROM file_versions WHERE path = ? AND id NOT IN (
                       SELECT id FROM file_versions WHERE path = ? ORDER BY id DESC LIMIT ?
                   )""",
                (rel_path, rel_path, MAX_VERSIONS_PER_FILE),
            )
            c.commit()


def list_file_versions(rel_path, limit=25):
    _ensure()
    with _LOCK:
        with _conn() as c:
            rows = c.execute(
                "SELECT id, path, size, note, created_at FROM file_versions WHERE path = ? ORDER BY id DESC LIMIT ?",
                (rel_path, max(1, min(int(limit or 25), 50))),
            ).fetchall()
    return [dict(r) for r in rows]


def get_file_version(version_id):
    _ensure()
    with _LOCK:
        with _conn() as c:
            row = c.execute(
                "SELECT id, path, content, size, note, created_at FROM file_versions WHERE id = ?",
                (int(version_id),),
            ).fetchone()
    return dict(row) if row else None


# ---------- Agent tasks ----------
def upsert_task(snap):
    if not snap or not snap.get("id"):
        return
    _ensure()
    with _LOCK:
        with _conn() as c:
            c.execute(
                """INSERT INTO agent_tasks(
                       id, project, prompt, status, phase, round, max_rounds, progress,
                       written_files, log_json, error, created_at, updated_at, done
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       status=excluded.status,
                       phase=excluded.phase,
                       round=excluded.round,
                       max_rounds=excluded.max_rounds,
                       progress=excluded.progress,
                       written_files=excluded.written_files,
                       log_json=excluded.log_json,
                       error=excluded.error,
                       updated_at=excluded.updated_at,
                       done=excluded.done
                """,
                (
                    snap["id"],
                    snap.get("project", ""),
                    snap.get("prompt", "")[:10000],
                    snap.get("status", "queued"),
                    snap.get("phase", ""),
                    int(snap.get("round") or 0),
                    int(snap.get("max_rounds") or 24),
                    int(snap.get("progress") or 0),
                    json.dumps(snap.get("written_files") or [], ensure_ascii=False),
                    json.dumps((snap.get("log") or [])[-120:], ensure_ascii=False),
                    str(snap.get("error") or "")[:2000],
                    int(snap.get("created") or time.time()),
                    int(snap.get("updated") or time.time()),
                    1 if snap.get("done") else 0,
                ),
            )
            c.commit()


def _row_to_task(row):
    try:
        wf = json.loads(row["written_files"] or "[]")
    except Exception:
        wf = []
    try:
        lg = json.loads(row["log_json"] or "[]")
    except Exception:
        lg = []
    return {
        "id": row["id"],
        "project": row["project"],
        "prompt": row["prompt"],
        "status": row["status"],
        "phase": row["phase"],
        "round": row["round"],
        "max_rounds": row["max_rounds"],
        "progress": row["progress"],
        "written_files": wf,
        "log": lg,
        "error": row["error"],
        "created": row["created_at"],
        "updated": row["updated_at"],
        "done": bool(row["done"]),
    }


def list_tasks(project=None, limit=40):
    _ensure()
    with _LOCK:
        with _conn() as c:
            if project:
                rows = c.execute(
                    "SELECT * FROM agent_tasks WHERE project = ? ORDER BY updated_at DESC LIMIT ?",
                    (project, max(1, min(int(limit or 40), 100))),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM agent_tasks ORDER BY updated_at DESC LIMIT ?",
                    (max(1, min(int(limit or 40), 100)),),
                ).fetchall()
    return [_row_to_task(r) for r in rows]


def get_task(task_id):
    _ensure()
    with _LOCK:
        with _conn() as c:
            row = c.execute("SELECT * FROM agent_tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row) if row else None


# ---------- Chat sessions ----------
def save_chat_session(sid, title, messages, project=""):
    if not sid:
        return
    _ensure()
    now = int(time.time())
    with _LOCK:
        with _conn() as c:
            c.execute(
                """INSERT INTO chat_sessions(id, title, messages_json, project, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       title=excluded.title,
                       messages_json=excluded.messages_json,
                       project=excluded.project,
                       updated_at=excluded.updated_at""",
                (str(sid)[:64], str(title or "Cuoc tro chuyen")[:120],
                 json.dumps(messages or [], ensure_ascii=False), str(project or "")[:64], now),
            )
            c.commit()


def list_chat_sessions(limit=50):
    _ensure()
    with _LOCK:
        with _conn() as c:
            rows = c.execute(
                "SELECT id, title, project, updated_at, length(messages_json) AS bytes FROM chat_sessions ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(int(limit or 50), 100)),),
            ).fetchall()
    return [dict(r) for r in rows]


def get_chat_session(sid):
    _ensure()
    with _LOCK:
        with _conn() as c:
            row = c.execute("SELECT * FROM chat_sessions WHERE id = ?", (str(sid),)).fetchone()
    if not row:
        return None
    try:
        msgs = json.loads(row["messages_json"] or "[]")
    except Exception:
        msgs = []
    return {
        "id": row["id"],
        "title": row["title"],
        "project": row["project"],
        "updated_at": row["updated_at"],
        "messages": msgs,
    }


def delete_chat_session(sid):
    _ensure()
    with _LOCK:
        with _conn() as c:
            cur = c.execute("DELETE FROM chat_sessions WHERE id = ?", (str(sid),))
            c.commit()
            return cur.rowcount > 0
