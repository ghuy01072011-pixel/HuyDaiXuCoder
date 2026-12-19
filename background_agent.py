#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI Coding Agent chay nen (server-side) - HUYDAIXUVN CODERX VIP AI v4.0.
Quy trinh:
  Analyze Request -> Read Project -> Plan -> Generate Files -> Write Source
  -> Syntax Check -> Auto-Fix Errors -> Verify -> Completed
Luu ben vung trong SQLite (studio_db.py), ho tro Retry / Continue / History / Cancel.
"""

import json
import os
import re
import threading
import time
import uuid

import api_client
import config
import runner
import studio_db
import workspace

_LOCK = threading.RLock()
_JOBS = {}
_JOB_DIR = os.path.join(config.APP_DIR, "agent_jobs")
_MAX_ROUNDS = 20
_MAX_FILES = 500
_MAX_CONTINUE = 6


def _clean_name(value):
    value = (value or "website").replace("\\", "/").split("/")[0].strip()
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-_")
    return (value or "website")[:48]


def _snapshot(job):
    return {
        "id": job.get("id"),
        "project": job.get("project"),
        "prompt": (job.get("prompt") or "")[:4000],
        "status": job.get("status"),
        "phase": job.get("phase"),
        "round": job.get("round", 0),
        "max_rounds": job.get("max_rounds", _MAX_ROUNDS),
        "progress": job.get("progress", 0),
        "written_files": list(job.get("written_files") or []),
        "log": list(job.get("log") or []),
        "error": job.get("error", ""),
        "created": job.get("created", 0),
        "updated": job.get("updated", 0),
        "done": bool(job.get("done")),
    }


def _save(job):
    job["updated"] = int(time.time())
    snap = _snapshot(job)
    os.makedirs(_JOB_DIR, exist_ok=True)
    tmp = os.path.join(_JOB_DIR, job["id"] + ".tmp")
    dst = os.path.join(_JOB_DIR, job["id"] + ".json")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False)
        os.replace(tmp, dst)
    except Exception:
        pass
    try:
        studio_db.upsert_task(snap)
    except Exception:
        pass


def _log(job, message):
    job["log"].append({"time": int(time.time()), "text": str(message)[:1200]})
    job["log"] = job["log"][-120:]
    _save(job)


def _parse_files(text, project):
    """Trich xuat moi khoi code co path=... va tu dong them prefix project/ neu thieu."""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    out, opened = [], None
    for i, line in enumerate(lines):
        if opened:
            close = re.match(r"^(`{3,})\s*$", line)
            if close and len(close.group(1)) >= opened["ticks"]:
                path_match = re.search(r"(?:^|\s)path\s*=\s*[\"']?([^\"'\s]+)", opened["info"])
                if path_match:
                    rel = path_match.group(1).replace("\\", "/").lstrip("/")
                    if ".." in rel.split("/"):
                        opened = None
                        continue
                    if not rel.startswith(project + "/"):
                        rel = project + "/" + rel
                    out.append({
                        "path": rel,
                        "content": "\n".join(lines[opened["start"]:i]).rstrip("\n") + "\n",
                    })
                opened = None
            continue
        start = re.match(r"^(`{3,})(.*)$", line)
        if start:
            opened = {"ticks": len(start.group(1)), "info": start.group(2), "start": i + 1}
    return out


def _system(project):
    return (
        "Ban la AI lap trinh full-stack & Coding Agent cap cao trong HUYDAIXUVN CODERX VIP AI v4.0.\n"
        "Hay tu phan tich yeu cau, doc cau truc du an hien co, lap ke hoach va tao/sua day du code san sang chay that.\n"
        "QUY TAC BAT BUOC:\n"
        "1. Moi file can tao/sua phai tra ve trong MOT code fence day du dinh dang:\n"
        "```<ngon_ngu> path=\"" + project + "/duong/dan/file.ext\"\n"
        "NOI_DUNG_DAY_DU_100_PHAN_TRAM\n```\n"
        "2. Tat ca duong dan bat buoc nam ben trong thu muc `" + project + "/`.\n"
        "3. TUYET DOI KHONG viet tat, KHONG dung '...', '// ...', placeholder hay bo file quan trong.\n"
        "4. Uu tien giao dien hien dai dark theme responsive mobile/desktop, validation, xu ly loi & bao mat.\n"
        "5. Neu co anh mau dinh kem, hay phan tich bo cuc, mau sac, chu, thanh phan va dung lai dung phong cach.\n"
        "6. Khi da tao/sua va kiem tra day du cac file can thiet, tra loi van ban thuong bat dau bang `XONG:` kem tom tat ngan."
    )


def _call_with_continue(cfg, messages, job):
    """Goi AI non-stream va tu dong noi tiep neu API cat do cham max_tokens."""
    local_msgs = list(messages)
    combined = ""
    for c in range(_MAX_CONTINUE + 1):
        if job.get("cancel"):
            return combined, True
        res = api_client.chat(
            cfg,
            local_msgs,
            model=cfg.get("model"),
            temperature=cfg.get("temperature", 0.25),
            max_tokens=cfg.get("max_tokens", 32768),
            stream=False,
            timeout=cfg.get("timeout", 240),
        )
        part = res.get("text") or ""
        combined += part
        if res.get("finish_reason") != "length" or not part.strip():
            break
        _log(job, "Phan hoi bi cat (finish_reason=length) -> tu dong yeu cau AI viet tiep (lan %d)..." % (c + 1))
        local_msgs.append({"role": "assistant", "content": part})
        local_msgs.append({"role": "user", "content": "Hay viet tiep ngay tu cho bi cat, khong lap lai noi dung da viet."})
    return combined, False


def _worker(job_id):
    with _LOCK:
        job = _JOBS.get(job_id)
    if not job:
        return
    try:
        project = job["project"]
        cfg = config.load()
        if not cfg.get("api_key"):
            raise RuntimeError("Chua cau hinh API key. Hay them FOSTA_API_KEY trong .env / Render Environment hoac Cai dat API.")

        # Buoc 1: Phan tich & doc du an hien co
        job["status"] = "running"
        job["phase"] = "Phan tich yeu cau & doc cau truc du an"
        job["progress"] = 8
        _log(job, "Bat dau tac vu cho du an '%s'" % project)

        ctx_text = ""
        try:
            ctx = workspace.project_context(project, budget_chars=120000, per_file_chars=20000)
            if ctx.get("included"):
                ctx_text = "\n\n=== NGU CANH DU AN HIEN CO ===\n" + ctx.get("text", "")
                _log(job, "Da doc %d file hien co trong '%s'" % (len(ctx["included"]), project))
        except Exception:
            pass

        user_text = job["prompt"]
        if job.get("input_files"):
            user_text += "\n\nTAI LIEU DINH KEM:\n" + "\n\n".join(
                "FILE " + str(f.get("name", "file")) + "\n```text\n" + str(f.get("content", ""))[:50000] + "\n```"
                for f in job["input_files"][:12]
            )
        if ctx_text:
            user_text += ctx_text

        content = user_text
        if job.get("images"):
            parts = [{"type": "text", "text": user_text}]
            for item in job["images"][:6]:
                url = (item or {}).get("dataUrl", "")
                if isinstance(url, str) and url.startswith("data:image/") and len(url) < 8 * 1024 * 1024:
                    parts.append({"type": "image_url", "image_url": {"url": url}})
            content = parts

        messages = [
            {"role": "system", "content": _system(project)},
            {"role": "user", "content": content},
        ]

        created = list(job.get("written_files") or [])
        fix_attempts = 0

        for rnd in range(1, _MAX_ROUNDS + 1):
            if job.get("cancel"):
                job["status"] = "cancelled"
                job["phase"] = "Da dung theo yeu cau"
                job["done"] = True
                _log(job, "Da dung agent theo yeu cau.")
                return

            job["round"] = rnd
            job["phase"] = "Vong %d/%d: AI dang thiet ke & viet code" % (rnd, _MAX_ROUNDS)
            job["progress"] = min(88, 12 + rnd * 10)
            _save(job)

            answer, cancelled = _call_with_continue(cfg, messages, job)
            if cancelled:
                job["status"] = "cancelled"
                job["phase"] = "Da dung theo yeu cau"
                job["done"] = True
                _log(job, "Da dung agent theo yeu cau.")
                return

            blocks = _parse_files(answer, project)
            if not blocks:
                # Kiem tra cu phap lan cuoi truoc khi bao hoan tat
                job["phase"] = "Kiem tra loi cu phap & xac minh du an"
                job["progress"] = 92
                _save(job)
                try:
                    chk = runner.check_syntax(project)
                    errs = chk.get("problems") or []
                except Exception:
                    errs = []

                if errs and fix_attempts < 2:
                    fix_attempts += 1
                    err_lines = "\n".join("- %s (dong %s): %s" % (e["file"], e["line"], e["message"]) for e in errs[:12])
                    _log(job, "Phat hien %d loi cu phap, yeu cau AI tu sua (lan %d):\n%s" % (len(errs), fix_attempts, err_lines))
                    messages.append({"role": "assistant", "content": answer[:3000]})
                    messages.append({
                        "role": "user",
                        "content": "Kiem tra cu phap phat hien loi sau, hay sua lai FULL CODE cua cac file bi loi:\n" + err_lines,
                    })
                    continue

                job["status"] = "completed"
                job["progress"] = 100
                job["phase"] = "Da hoan tat" if not errs else "Hoan tat (con %d canh bao cu phap)" % len(errs)
                job["done"] = True
                _log(job, (answer[:1000] if answer else "AI da hoan tat.") + (" | Da kiem tra cu phap OK." if not errs else ""))
                return

            job["phase"] = "Dang ghi %d file vao workspace" % len(blocks)
            written = []
            for block in blocks:
                if len(created) >= _MAX_FILES:
                    break
                workspace.write_file(block["path"], block["content"])
                if block["path"] not in created:
                    created.append(block["path"])
                written.append(block["path"])
            job["written_files"] = created[:]
            _log(job, "Da ghi %d file: %s" % (len(written), ", ".join(written[:15])))

            # Kiem tra cu phap ngay sau khi ghi
            try:
                chk = runner.check_syntax(project)
                errs = chk.get("problems") or []
            except Exception:
                errs = []

            if errs and fix_attempts < 2:
                fix_attempts += 1
                err_lines = "\n".join("- %s (dong %s): %s" % (e["file"], e["line"], e["message"]) for e in errs[:12])
                _log(job, "Phat hien %d loi cu phap sau khi ghi, yeu cau AI sua (lan %d)" % (len(errs), fix_attempts))
                messages.append({"role": "assistant", "content": "Da tao/ghi cac file: " + ", ".join(written)})
                messages.append({
                    "role": "user",
                    "content": "Kiem tra cu phap phat hien loi:\n" + err_lines + "\nHay sua lai FULL CODE cua cac file loi, roi tiep tuc neu con thieu file.",
                })
                continue

            if len(created) >= _MAX_FILES:
                job["status"] = "completed"
                job["progress"] = 100
                job["phase"] = "Dung an toan: dat gioi han file"
                job["done"] = True
                return

            if answer.lstrip().startswith("XONG:"):
                job["status"] = "completed"
                job["progress"] = 100
                job["phase"] = "Da hoan tat"
                job["done"] = True
                _log(job, answer[:1000])
                return

            messages.append({"role": "assistant", "content": "Da tao/ghi cac file: " + ", ".join(written)})
            messages.append({
                "role": "user",
                "content": (
                    "Hay tiep tuc hoan thien du an. Da co cac file: " + ", ".join(created)
                    + ". Hay tao cac file con thieu (khong lap lai file da xong neu khong can sua). "
                    "Khi da day du va chay duoc, chi tra loi van ban thuong bat dau bang XONG:."
                ),
            })

        job["status"] = "completed"
        job["progress"] = 100
        job["phase"] = "Da dat gioi han vong; co the bam Tiep tuc"
        job["done"] = True
        _log(job, "Da dat gioi han %d vong. Cac file da tao duoc giu nguyen." % _MAX_ROUNDS)
    except Exception as exc:
        job["status"] = "error"
        job["phase"] = "Gap loi"
        job["error"] = str(exc)
        job["done"] = True
        _log(job, "LOI: " + str(exc))
    finally:
        _save(job)


def start(data, extra_written=None):
    project = _clean_name(data.get("project"))
    workspace.ensure_project(project)
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Hay nhap mo ta yeu cau")
    jid = uuid.uuid4().hex[:16]
    now = int(time.time())
    job = {
        "id": jid,
        "project": project,
        "prompt": prompt[:30000],
        "images": data.get("images") or [],
        "input_files": data.get("files") or [],
        "written_files": list(extra_written or []),
        "status": "queued",
        "phase": "Dang xep hang",
        "round": 0,
        "max_rounds": _MAX_ROUNDS,
        "progress": 2,
        "log": [],
        "error": "",
        "created": now,
        "updated": now,
        "done": False,
        "cancel": False,
    }
    with _LOCK:
        _JOBS[jid] = job
    _save(job)
    threading.Thread(target=_worker, args=(jid,), name="coderx-agent-" + jid, daemon=True).start()
    return _snapshot(job)


def retry(job_id):
    old = get(job_id)
    if not old:
        raise ValueError("Khong tim thay job de thu lai")
    return start({"project": old["project"], "prompt": old.get("prompt") or "Tiep tuc hoan thien du an."})


def continue_job(job_id, note=""):
    old = get(job_id)
    if not old:
        raise ValueError("Khong tim thay job de tiep tuc")
    written = old.get("written_files") or []
    prompt = (
        (old.get("prompt") or "")
        + "\n\nTiep tuc hoan thien du an tu trang thai hien tai. "
        + ("Cac file da ghi: " + ", ".join(written[:50]) + ". " if written else "")
        + (str(note or "").strip())
    )
    return start({"project": old["project"], "prompt": prompt}, extra_written=written)


def get(job_id):
    with _LOCK:
        job = _JOBS.get(job_id)
    if job:
        return _snapshot(job)
    saved = studio_db.get_task(job_id)
    if saved:
        if saved.get("status") in ("queued", "running") and not saved.get("done"):
            saved["status"] = "interrupted"
            saved["done"] = True
            saved["phase"] = "Bi gian doan do server khoi dong lai"
            saved["error"] = "Co the bam Tiep tuc de chay lai."
        return saved
    path = os.path.join(_JOB_DIR, re.sub(r"[^a-f0-9]", "", job_id or "") + ".json")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("status") in ("queued", "running") and not saved.get("done"):
                saved["status"] = "interrupted"
                saved["done"] = True
                saved["phase"] = "Bi gian doan do server khoi dong lai"
            return saved
        except Exception:
            pass
    return None


def list_jobs(project=None, limit=40):
    items = []
    seen = set()
    with _LOCK:
        active = list(_JOBS.values())
    for j in sorted(active, key=lambda x: x.get("updated", 0), reverse=True):
        if project and j.get("project") != project:
            continue
        items.append(_snapshot(j))
        seen.add(j["id"])
    for db_item in studio_db.list_tasks(project=project, limit=limit):
        if db_item["id"] not in seen:
            items.append(db_item)
            seen.add(db_item["id"])
    items.sort(key=lambda x: x.get("updated", 0), reverse=True)
    return items[:limit]


def cancel(job_id):
    with _LOCK:
        job = _JOBS.get(job_id)
    if not job:
        return False
    job["cancel"] = True
    _save(job)
    return True
