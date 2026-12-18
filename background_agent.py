#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI build jobs chạy ở server; tiếp tục khi người dùng đóng trình duyệt."""
import json, os, re, threading, time, uuid
import api_client, config, workspace

_LOCK = threading.RLock()
_JOBS = {}
_JOB_DIR = os.path.join(config.APP_DIR, "agent_jobs")
_MAX_ROUNDS = 24
_MAX_FILES = 500


def _clean_name(value):
    value = (value or "website").replace("\\", "/").split("/")[0].strip()
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-_")
    return (value or "website")[:48]


def _snapshot(job):
    return {k: job.get(k) for k in ("id", "project", "status", "phase", "round", "max_rounds", "written_files", "log", "error", "created", "updated", "done")}


def _save(job):
    job["updated"] = int(time.time())
    os.makedirs(_JOB_DIR, exist_ok=True)
    tmp = os.path.join(_JOB_DIR, job["id"] + ".tmp")
    dst = os.path.join(_JOB_DIR, job["id"] + ".json")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_snapshot(job), f, ensure_ascii=False)
    os.replace(tmp, dst)


def _log(job, message):
    job["log"].append({"time": int(time.time()), "text": str(message)[:1200]})
    job["log"] = job["log"][-100:]
    _save(job)


def _parse_files(text, project):
    lines = (text or "").replace("\r\n", "\n").split("\n")
    out, opened = [], None
    for i, line in enumerate(lines):
        if opened:
            close = re.match(r"^(`{3,})\s*$", line)
            if close and len(close.group(1)) >= opened["ticks"]:
                path_match = re.search(r"(?:^|\s)path\s*=\s*[\"']?([^\"'\s]+)", opened["info"])
                if path_match:
                    rel = path_match.group(1).replace("\\", "/").lstrip("/")
                    if rel.startswith(project + "/") and ".." not in rel.split("/"):
                        out.append({"path": rel, "content": "\n".join(lines[opened["start"]:i]).rstrip("\n")})
                opened = None
            continue
        start = re.match(r"^(`{3,})(.*)$", line)
        if start:
            opened = {"ticks": len(start.group(1)), "info": start.group(2), "start": i + 1}
    return out


def _system(project):
    return ("Ban la AI lap trinh full-stack va agent tao website trong HuyDaiXu CoderX. "
            "Hay tu phan tich yeu cau, thiet ke va tao mot website hoan chinh co cau truc thu muc/file ro rang. "
            "Moi file can tao/sua phai tra ve mot code fence day du, dinh dang: "
            "```html path=\"" + project + "/index.html\"\nNOI_DUNG_DAY_DU\n```. "
            "Tat ca path bat buoc nam ben trong thu muc " + project + "/. "
            "Khong viet tat, khong bo file quan trong, khong dung placeholder. "
            "Uu tien responsive mobile, giao dien chuyen nghiep, truy cap duoc, lien ket asset dung duong dan. "
            "Neu co anh mau dinh kem, phai phan tich bo cuc, mau sac, chu, thanh phan va lam theo. "
            "Neu da tao du cac file can thiet, tra loi van ban thuong bat dau bang XONG: va tom tat.")


def _worker(job_id):
    with _LOCK:
        job = _JOBS.get(job_id)
    if not job:
        return
    try:
        project = job["project"]
        cfg = config.load()
        if not cfg.get("api_key"):
            raise RuntimeError("Chua cau hinh API key. Hay them FOSTA_API_KEY trong Render Environment hoac Cai dat API.")
        content = job["prompt"]
        if job.get("input_files"):
            content += "\n\nTAI LIEU DINH KEM:\n" + "\n\n".join("FILE " + f["name"] + "\n```text\n" + f["content"][:50000] + "\n```" for f in job["input_files"][:12])
        if job.get("images"):
            parts = [{"type": "text", "text": content}]
            for item in job["images"][:6]:
                url = item.get("dataUrl", "")
                if isinstance(url, str) and url.startswith("data:image/") and len(url) < 8 * 1024 * 1024:
                    parts.append({"type": "image_url", "image_url": {"url": url}})
            content = parts
        messages = [{"role": "user", "content": content}]
        created = []
        for rnd in range(1, _MAX_ROUNDS + 1):
            if job.get("cancel"):
                job["status"] = "cancelled"; job["phase"] = "Da dung theo yeu cau"; job["done"] = True
                _log(job, "Da dung agent theo yeu cau."); return
            job["round"] = rnd; job["phase"] = "AI dang thiet ke / viet code"; job["status"] = "running"
            _save(job)
            result = api_client.chat(cfg, messages, model=cfg.get("model"), temperature=cfg.get("temperature", 0.3), max_tokens=cfg.get("max_tokens", 8192), stream=False)
            answer = result.get("text") or ""
            blocks = _parse_files(answer, project)
            if not blocks:
                job["status"] = "completed"; job["phase"] = "Da hoan tat"; job["done"] = True
                _log(job, answer[:1000] or "AI khong tra ve file moi; co the da hoan tat.")
                return
            job["phase"] = "Dang ghi " + str(len(blocks)) + " file vao workspace"
            written = []
            for block in blocks:
                if len(created) >= _MAX_FILES: break
                workspace.write_file(block["path"], block["content"])
                if block["path"] not in created: created.append(block["path"])
                written.append(block["path"])
            job["written_files"] = created[:]
            _log(job, "Da ghi " + str(len(written)) + " file: " + ", ".join(written[:15]))
            if len(created) >= _MAX_FILES:
                job["status"] = "completed"; job["phase"] = "Dung an toan: dat gioi han file"; job["done"] = True
                return
            messages.append({"role": "assistant", "content": "Da tao/ghi cac file: " + ", ".join(written)})
            messages.append({"role": "user", "content": "Hay tiep tuc hoan thien website. Da co cac file: " + ", ".join(created) + ". Hay tao cac file con thieu, khong lap lai file da co neu khong can sua. Khi da hoan chinh, chi tra loi van ban thuong bat dau bang XONG:."})
        job["status"] = "completed"; job["phase"] = "Da het gioi han vong; co the tiep tuc bang yeu cau moi"; job["done"] = True
        _log(job, "Da dat gioi han " + str(_MAX_ROUNDS) + " vong. Cac file da tao van duoc giu lai.")
    except Exception as exc:
        job["status"] = "error"; job["phase"] = "Gap loi"; job["error"] = str(exc); job["done"] = True
        _log(job, "LOI: " + str(exc))
    finally:
        _save(job)


def start(data):
    project = _clean_name(data.get("project"))
    workspace.ensure_project(project)
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Hay nhap mo ta website")
    jid = uuid.uuid4().hex[:16]
    job = {"id": jid, "project": project, "prompt": prompt[:30000], "images": data.get("images") or [],
           "input_files": data.get("files") or [], "written_files": [], "status": "queued", "phase": "Dang xep hang", "round": 0,
           "max_rounds": _MAX_ROUNDS, "files_written": [], "log": [], "error": "", "created": int(time.time()),
           "updated": int(time.time()), "done": False, "cancel": False}
    with _LOCK: _JOBS[jid] = job
    _save(job)
    threading.Thread(target=_worker, args=(jid,), name="coderx-agent-" + jid, daemon=True).start()
    return _snapshot(job)


def get(job_id):
    with _LOCK:
        job = _JOBS.get(job_id)
    if job: return _snapshot(job)
    path = os.path.join(_JOB_DIR, re.sub(r"[^a-f0-9]", "", job_id or "") + ".json")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f: saved = json.load(f)
            if saved.get("status") in ("queued", "running") and not saved.get("done"):
                saved["status"] = "interrupted"; saved["done"] = True
                saved["phase"] = "Tien trinh bi gian doan do may chu khoi dong lai"
                saved["error"] = "Render/VPS da khoi dong lai; job dang chay khong the tu tiep tuc sau restart."
                return saved
            return saved
        except Exception: pass
    return None


def cancel(job_id):
    with _LOCK: job = _JOBS.get(job_id)
    if not job: return False
    job["cancel"] = True; _save(job); return True
