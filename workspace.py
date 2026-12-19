#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quan ly cay thu muc / doc ghi file / nen zip cho du an."""

import base64
import io
import os
import re
import shutil
import time
import zipfile

import config
import studio_db

IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".idea", ".vscode", "__pypackages__"}
MAX_READ = 2 * 1024 * 1024          # 2MB cho 1 file
# Nang gioi han cay thu muc / so file trong ZIP de du an lon (500+ file) khong bi
# cat ngang khi duyet cay hoac khi nhap/xuat ZIP.
MAX_TREE_NODES = 50000
MAX_ZIP_ENTRIES = 50000

# nhom danh muc (category) de xep du an - danh cho khung "danh muc" va phan tich ZIP
CATEGORY_LABEL = {
    "web": "WEB", "python": "PYTHON", "php": "PHP", "node": "NODE/JS",
    "sql": "SQL", "other": "KHAC",
}
CATEGORY_PRIORITY = ["web", "python", "php", "node", "sql", "other"]

EXT_LANG = {
    ".py": "python", ".pyw": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
    ".ts": "javascript", ".tsx": "javascript",
    ".php": "php", ".phtml": "php",
    ".html": "htmlmixed", ".htm": "htmlmixed", ".vue": "htmlmixed", ".svelte": "htmlmixed",
    ".css": "css", ".scss": "css", ".less": "css",
    ".json": "javascript", ".md": "markdown", ".txt": "null",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell",
    ".sql": "sql", ".yml": "yaml", ".yaml": "yaml",
    ".xml": "xml", ".svg": "xml",
    ".java": "clike", ".c": "clike", ".h": "clike", ".cpp": "clike", ".cs": "clike", ".go": "clike", ".rs": "clike", ".kt": "clike",
}


def projects_root():
    root = config.PROJECTS_DIR
    os.makedirs(root, exist_ok=True)
    return os.path.realpath(root)


def safe_path(rel):
    """Chong path traversal: moi duong dan phai nam trong projects/."""
    root = projects_root()
    rel = (rel or "").replace("\\", "/").strip()
    rel = rel.lstrip("/")
    target = os.path.realpath(os.path.join(root, rel))
    if target != root and not target.startswith(root + os.sep):
        raise ValueError("Duong dan khong hop le")
    return target


def rel_of(abs_path):
    root = projects_root()
    return os.path.relpath(abs_path, root).replace("\\", "/")


def lang_of(path):
    ext = os.path.splitext(path)[1].lower()
    return EXT_LANG.get(ext, "null")


def tree(rel="", limit=MAX_TREE_NODES):
    base = safe_path(rel)
    if not os.path.isdir(base):
        raise ValueError("Khong phai thu muc")

    count = [0]

    def walk(path):
        if count[0] >= limit:
            return []
        out = []
        try:
            entries = sorted(os.listdir(path), key=lambda x: (not os.path.isdir(os.path.join(path, x)), x.lower()))
        except PermissionError:
            return out
        for name in entries:
            full = os.path.join(path, name)
            if os.path.isdir(full):
                if name in IGNORE_DIRS:
                    continue
                count[0] += 1
                out.append({
                    "name": name,
                    "path": rel_of(full),
                    "type": "dir",
                    "children": walk(full),
                })
            else:
                count[0] += 1
                try:
                    size = os.path.getsize(full)
                except OSError:
                    size = 0
                try:
                    mtime = int(os.path.getmtime(full))
                except OSError:
                    mtime = 0
                out.append({
                    "name": name,
                    "path": rel_of(full),
                    "type": "file",
                    "size": size,
                    "mtime": mtime,
                    "ext": os.path.splitext(name)[1].lower(),
                    "lang": lang_of(name),
                })
            if count[0] >= limit:
                break
        return out

    top = []
    for item in walk(base):
        top.append(item)
    return top


def read_file(rel):
    path = safe_path(rel)
    if not os.path.isfile(path):
        raise ValueError("File khong ton tai")
    size = os.path.getsize(path)
    if size > MAX_READ:
        raise ValueError("File qua lon (%s MB), khong mo duoc trong editor" % round(size / 1048576.0, 1))
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8")
        binary = False
    except UnicodeDecodeError:
        text = base64.b64encode(raw).decode("ascii")
        binary = True
    return {
        "path": rel_of(path),
        "content": text,
        "binary": binary,
        "size": size,
        "lang": lang_of(path),
        "mtime": int(os.path.getmtime(path)),
    }


def write_file(rel, content, binary=False, note="before_write"):
    path = safe_path(rel)
    rp = rel_of(path)
    if os.path.isfile(path) and not binary:
        try:
            with open(path, "rb") as old_f:
                studio_db.save_file_version(rp, old_f.read(), note=note)
        except Exception:
            pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if binary:
        raw = base64.b64decode(content or "")
    else:
        raw = (content or "").encode("utf-8")
    with open(path, "wb") as f:
        f.write(raw)
    return {"path": rp, "size": len(raw)}


def mkdir(rel):
    path = safe_path(rel)
    os.makedirs(path, exist_ok=True)
    return {"path": rel_of(path)}


def rename(rel, new_rel):
    src = safe_path(rel)
    dst = safe_path(new_rel)
    if not os.path.exists(src):
        raise ValueError("Khong tim thay muc can doi ten")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.replace(src, dst)
    return {"from": rel_of(src), "to": rel_of(dst)}


def delete(rel):
    path = safe_path(rel)
    root = projects_root()
    if path == root:
        raise ValueError("Khong the xoa thu muc goc")
    if os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.exists(path):
        try:
            with open(path, "rb") as old_f:
                studio_db.save_file_version(rel_of(path), old_f.read(), note="before_delete")
        except Exception:
            pass
        os.remove(path)
    return {"deleted": rel}


def delete_project(name):
    """Xoa toan bo 1 du an (thu muc cap 1 ngay duoi projects/). Khac voi delete()
    (dung de xoa 1 file/thu muc con *ben trong* du an dang mo): ham nay chi nhan
    dung ten du an va luon kiem tra no la thu muc nam ngay duoi goc projects/
    (khong phai duong dan long nhau, khong phai chinh thu muc goc) truoc khi xoa,
    de tranh xoa nham do nhan sai tham so."""
    name = (name or "").strip().replace("\\", "/")
    if not name or name in (".", "..") or "/" in name:
        raise ValueError("Ten du an khong hop le")
    root = projects_root()
    path = safe_path(name)
    if path == root or os.path.dirname(path) != root:
        raise ValueError("Ten du an khong hop le")
    if not os.path.isdir(path):
        raise ValueError("Du an khong ton tai")
    shutil.rmtree(path)
    return {"deleted": name}


def ensure_project(name):
    """Tao thu muc du an moi (hoac tra ve cai co san)."""
    name = (name or "demo").strip().replace("\\", "/").split("/")[0]
    if not name or name.startswith("."):
        name = "demo"
    path = safe_path(name)
    os.makedirs(path, exist_ok=True)
    return rel_of(path)


def detect_category(rel):
    """Doc cac phan mo rong trong 1 du an va doan 'danh muc' no thuoc ve
    (web / python / php / node / sql / khac), dung cho the mau o UI va cho
    buoc phan tich sau khi giai nen ZIP."""
    base = safe_path(rel)
    exts = set()
    file_count = 0
    has_index_html = False
    if os.path.isdir(base):
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
            for fn in files:
                file_count += 1
                ext = os.path.splitext(fn)[1].lower()
                if ext:
                    exts.add(ext)
                if fn.lower() == "index.html":
                    has_index_html = True
                if file_count >= MAX_TREE_NODES:
                    break
            if file_count >= MAX_TREE_NODES:
                break

    tags = []
    if exts & {".html", ".htm"}:
        tags.append("web")
    if ".py" in exts:
        tags.append("python")
    if exts & {".php", ".phtml"}:
        tags.append("php")
    if exts & {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}:
        tags.append("node")
    if ".sql" in exts:
        tags.append("sql")
    if not tags:
        tags = ["other"]

    primary = next((p for p in CATEGORY_PRIORITY if p in tags), "other")
    return {
        "tags": tags,
        "primary": primary,
        "label": CATEGORY_LABEL.get(primary, "KHAC"),
        "file_count": file_count,
        "has_index_html": has_index_html,
    }


def list_projects():
    """Danh sach du an kem danh muc - dung cho modal 'Danh muc du an'."""
    root = projects_root()
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        names = []
    for name in names:
        if name.startswith("."):
            continue
        full = os.path.join(root, name)
        if not os.path.isdir(full):
            continue
        meta = detect_category(name)
        out.append({"name": name, **meta})
    return out


def _safe_project_name(name):
    name = (name or "import").strip().replace("\\", "/").split("/")[0]
    name = re.sub(r"[^a-zA-Z0-9_\-.]+", "-", name).strip("-._") or "import"
    return name[:60]


def import_zip(raw, name=None, into=None):
    """Giai nen 1 file ZIP (bytes).
    - Mac dinh (into=None): giai nen thanh 1 du an MOI trong projects/, tu dong
      bo ten neu trung.
    - Che do "sua source" (into=<ten du an dang mo>): giai nen DE THANG vao du
      an da co do (tao du an do neu chua co) - cac file trung duong dan se bi
      GHI DE bang noi dung moi trong ZIP, file nao du an cu dang co ma ZIP
      khong co se duoc GIU NGUYEN (khong xoa) - dung de cap nhat/sua source
      1 du an dang lam dang do bang ban zip moi hon, thay vi tao du an rac.
    - Neu ZIP co dung 1 thu muc goc boc toan bo noi dung, tu 'lot' lop do ra
      (truong hop zip kieu 'ten-du-an/...' export tu GitHub).
    - Chong zip-slip (duong dan thoat ra ngoai thu muc du an).
    - Sau khi giai nen, phan tich va tra ve danh muc (category) cua du an."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("File khong phai ZIP hop le")

    names = [n for n in zf.namelist() if not n.startswith("__MACOSX") and not os.path.basename(n).startswith(".DS_Store")]
    if not names:
        raise ValueError("ZIP rong, khong co gi de giai nen")

    tops = {n.split("/")[0] for n in names if n}
    strip_prefix = None
    if len(tops) == 1:
        only = next(iter(tops))
        if only and all(n == only or n.startswith(only + "/") for n in names):
            strip_prefix = only + "/"

    edit_mode = bool(into)
    if edit_mode:
        candidate = _safe_project_name(into)
    else:
        root = projects_root()
        base_name = _safe_project_name(name or (strip_prefix[:-1] if strip_prefix else "import"))
        candidate = base_name
        i = 1
        while os.path.exists(os.path.join(root, candidate)):
            i += 1
            candidate = "%s-%d" % (base_name, i)
    target = safe_path(candidate)
    os.makedirs(target, exist_ok=True)
    target_real = os.path.realpath(target)

    extracted = 0
    extracted_files = []
    for n in names:
        if n.endswith("/"):
            continue
        rel_n = n[len(strip_prefix):] if strip_prefix and n.startswith(strip_prefix) else n
        rel_n = rel_n.replace("\\", "/").lstrip("/")
        if not rel_n or ".." in rel_n.split("/"):
            continue
        dest = os.path.realpath(os.path.join(target, rel_n))
        if dest != target_real and not dest.startswith(target_real + os.sep):
            continue  # zip-slip: bo qua muc thoat ra ngoai du an
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        try:
            with zf.open(n) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
        except OSError:
            continue
        extracted += 1
        extracted_files.append(candidate + "/" + rel_n)
        if extracted >= MAX_ZIP_ENTRIES:
            break

    meta = detect_category(candidate)
    meta.update({"project": candidate, "extracted": extracted, "mode": "edit" if edit_mode else "new",
                 "files": extracted_files})
    return meta


TEXT_EXTS = set(EXT_LANG.keys()) | {".txt", ".env", ".gitignore", ".cfg", ".ini", ".toml"}
CONTEXT_SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}


def _looks_text(name, size):
    ext = os.path.splitext(name)[1].lower()
    if name in CONTEXT_SKIP_NAMES:
        return False
    if size > 300 * 1024:  # > 300KB: bo qua, qua to cho ngu canh chat
        return False
    if ext in TEXT_EXTS:
        return True
    # file khong co duoi mo rong (Dockerfile, Makefile...) - thu doc nhu text
    return ext == ""


def _collect_candidates(base):
    """Duyet toan bo du an (khong gioi han so file - du an 500+ file van duyet het),
    tra ve danh sach (priority, rel_path, size, full_path) da sap xep uu tien."""
    candidates = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for fn in files:
            full = os.path.join(root, fn)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            rp = rel_of(full)
            prio = 0
            low = fn.lower()
            if low in ("readme.md", "main.py", "index.html", "app.py", "package.json"):
                prio = -2
            elif low.startswith("test") or "/test" in rp.lower() or low.endswith((".md",)):
                prio = -1
            candidates.append((prio, rp, size, full))
    candidates.sort(key=lambda c: (c[0], c[1]))
    return candidates


def project_context(rel, budget_chars=400000, per_file_chars=40000):
    """Doc noi dung text cua 1 du an, ghep lai thanh 1 khoi de gui cho AI lam
    ngu canh ('AI doc ca du an'). budget_chars la tong ngan sach ky tu, con
    per_file_chars la gioi han rieng cho TUNG file: truoc day 1 file lon se
    'nuot' het ngan sach con lai roi dung luon (lam cac du an nhieu file bi
    'ngat' rat som) - gio moi file chi lay toi da per_file_chars ky tu, con
    thieu bi cat rieng file do thoi, cac file khac van duoc doc tiep binh
    thuong. Uu tien file nho/quan trong truoc (README, main.py, index.html...)."""
    base = safe_path(rel)
    if not os.path.isdir(base):
        raise ValueError("Khong phai thu muc du an")

    candidates = _collect_candidates(base)
    included, skipped_big, skipped_binary = [], [], []
    used = 0
    parts = []
    any_file_truncated = False
    total_files = len(candidates)
    for prio, rp, size, full in candidates:
        fn = os.path.basename(rp)
        if not _looks_text(fn, size):
            skipped_binary.append(rp)
            continue
        remaining = budget_chars - used
        if remaining <= 200:
            skipped_big.append(rp)
            continue
        cap = min(remaining, per_file_chars)
        try:
            with open(full, "r", encoding="utf-8") as f:
                content = f.read(cap + 1)
        except (UnicodeDecodeError, OSError):
            skipped_binary.append(rp)
            continue
        truncated_file = len(content) > cap
        if truncated_file:
            content = content[:cap] + "\n...(da cat bot, file dai hon)"
            any_file_truncated = True
        block = "=== FILE: %s ===\n%s\n" % (rp, content.rstrip("\n"))
        parts.append(block)
        used += len(block)
        included.append(rp)
        # Khong "break": du file nay bi cat, van tiep tuc doc cac file khac
        # (sua loi cu khien du an nhieu file bi dung giua chung).

    text = "\n".join(parts)
    return {
        "project": rel_of(base),
        "text": text,
        "total_files": total_files,
        "included": included,
        "skipped_binary": skipped_binary[:200],
        "skipped_big": skipped_big[:200],
        "chars": len(text),
        "truncated": bool(skipped_big) or any_file_truncated,
    }


def project_context_zip(rel, budget_chars=3000000, per_file_chars=120000):
    """'Nen du an thanh ZIP roi doc lai tu ZIP' - dung cho du an lon (500+ file):
    1) Nen toan bo du an thanh 1 file .zip that su (de nguoi dung co the tai ve,
       va de buoc doc khong bi gioi han boi so node khi duyet cay thu muc).
    2) Mo lai chinh file .zip do, doc toan bo noi dung text ben trong (ngan sach
       rat lon + gioi han rieng tung file nhu project_context) de ghep thanh
       1 khoi ngu canh day du gui cho AI phan tich / tu sua ca du an.
    Tra ve ca duong dan tai ZIP (de nguoi dung giu lai / gui noi khac neu muon)
    lan khoi text ngu canh cho AI."""
    base = safe_path(rel)
    if not os.path.isdir(base):
        raise ValueError("Khong phai thu muc du an")

    zip_path, zip_name = make_zip(rel)

    included, skipped_big, skipped_binary = [], [], []
    used = 0
    parts = []
    any_file_truncated = False

    with zipfile.ZipFile(zip_path) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        infos.sort(key=lambda i: i.filename.lower())
        total_files = len(infos)
        for info in infos:
            rp = info.filename
            fn = os.path.basename(rp)
            size = info.file_size
            if not _looks_text(fn, size):
                skipped_binary.append(rp)
                continue
            remaining = budget_chars - used
            if remaining <= 200:
                skipped_big.append(rp)
                continue
            cap = min(remaining, per_file_chars)
            try:
                raw = zf.read(info)
                # Decode TOAN BO byte truoc roi moi cat theo so KY TU (khong cat
                # theo byte) - cat kieu cu "raw[:(cap+1)*4]" co the dut giua 1
                # ky tu UTF-8 nhieu byte (vd emoji 4-byte nhu 📢 🔊), khien
                # decode("utf-8") nem UnicodeDecodeError va file bi loai nham
                # thanh "binary" du no hoan toan la file text hop le.
                content = raw.decode("utf-8")
            except (UnicodeDecodeError, OSError, KeyError):
                skipped_binary.append(rp)
                continue
            truncated_file = len(content) > cap
            if truncated_file:
                content = content[:cap] + "\n...(da cat bot, file dai hon)"
                any_file_truncated = True
            block = "=== FILE: %s ===\n%s\n" % (rp, content.rstrip("\n"))
            parts.append(block)
            used += len(block)
            included.append(rp)

    text = "\n".join(parts)
    return {
        "project": rel_of(base),
        "text": text,
        "total_files": total_files,
        "included": included,
        "skipped_binary": skipped_binary[:200],
        "skipped_big": skipped_big[:200],
        "chars": len(text),
        "truncated": bool(skipped_big) or any_file_truncated,
        "zip_name": zip_name,
        "zip_size": os.path.getsize(zip_path),
    }


TEST_NAME_RE = re.compile(r"(^|[_.-])tests?([_.-]|$)", re.IGNORECASE)
TEST_RUNNABLE_EXT = {".py", ".js", ".mjs", ".cjs", ".php", ".sh"}


def find_test_files(rel):
    """Tim cac file co kha nang la 'file test' trong 1 du an (ten chua
    test/spec, nam trong thu muc test/tests/__tests__, va co duoi chay duoc).
    Dung cho nut 'Agent: tu sua & test' de tu chon file chay thay vi bat
    nguoi dung phai chi dinh."""
    base = safe_path(rel)
    out = []
    if not os.path.isdir(base):
        return out
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        in_test_dir = os.path.basename(root).lower() in ("test", "tests", "__tests__")
        for fn in files:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in TEST_RUNNABLE_EXT:
                continue
            name_hits = bool(TEST_NAME_RE.search(fn))
            if in_test_dir or name_hits:
                full = os.path.join(root, fn)
                out.append({"path": rel_of(full), "lang": lang_of(fn),
                            "priority": 0 if in_test_dir and name_hits else 1})
    out.sort(key=lambda x: (x["priority"], x["path"]))
    return out[:200]


def make_zip(rel=""):
    """Nen thu muc thanh zip, tra ve (duong dan file zip, ten file)."""
    base = safe_path(rel)
    if not os.path.exists(base):
        raise ValueError("Khong tim thay thu muc")
    out_dir = os.path.join(config.APP_DIR, "exports")
    os.makedirs(out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base_name = os.path.basename(base) or "project"
    zip_path = os.path.join(out_dir, "%s-%s.zip" % (base_name, stamp))
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if os.path.isfile(base):
            zf.write(base, os.path.basename(base))
        else:
            for root, dirs, files in os.walk(base):
                dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
                for fn in files:
                    full = os.path.join(root, fn)
                    arc = os.path.relpath(full, base)
                    try:
                        zf.write(full, arc)
                    except OSError:
                        continue
    return zip_path, os.path.basename(zip_path)


def copy_item(rel, dst_rel):
    """Sao chep file hoac thu muc ben trong projects/."""
    src = safe_path(rel)
    dst = safe_path(dst_rel)
    if not os.path.exists(src):
        raise ValueError("Khong tim thay file/thu muc nguon")
    if os.path.abspath(src) == os.path.abspath(dst):
        raise ValueError("Duong dan dich trung duong dan nguon")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isdir(src):
        if os.path.realpath(dst).startswith(os.path.realpath(src) + os.sep):
            raise ValueError("Khong the sao chep thu muc vao chinh no")
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)
    return {"from": rel_of(src), "to": rel_of(dst)}


def move_item(rel, dst_rel):
    """Di chuyen file hoac thu muc ben trong projects/."""
    src = safe_path(rel)
    dst = safe_path(dst_rel)
    if not os.path.exists(src):
        raise ValueError("Khong tim thay file/thu muc nguon")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isdir(src) and os.path.realpath(dst).startswith(os.path.realpath(src) + os.sep):
        raise ValueError("Khong the di chuyen thu muc vao chinh no")
    shutil.move(src, dst)
    return {"from": rel_of(src), "to": rel_of(dst)}


def rename_project(old_name, new_name):
    old_name = (old_name or "").strip().replace("\\", "/")
    new_name = _safe_project_name(new_name)
    if not old_name or "/" in old_name or old_name in (".", ".."):
        raise ValueError("Ten du an cu khong hop le")
    root = projects_root()
    src = safe_path(old_name)
    dst = safe_path(new_name)
    if os.path.dirname(src) != root or not os.path.isdir(src):
        raise ValueError("Du an khong ton tai")
    if os.path.exists(dst):
        raise ValueError("Ten du an moi da ton tai")
    os.replace(src, dst)
    return {"from": old_name, "to": new_name, **detect_category(new_name)}


def duplicate_project(name, new_name=None):
    name = (name or "").strip().replace("\\", "/")
    if not name or "/" in name or name in (".", ".."):
        raise ValueError("Ten du an khong hop le")
    root = projects_root()
    src = safe_path(name)
    if os.path.dirname(src) != root or not os.path.isdir(src):
        raise ValueError("Du an khong ton tai")
    base_new = _safe_project_name(new_name or (name + "-copy"))
    cand = base_new
    i = 1
    while os.path.exists(os.path.join(root, cand)):
        i += 1
        cand = "%s-%d" % (base_new, i)
    dst = safe_path(cand)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*IGNORE_DIRS))
    return {"from": name, "project": cand, **detect_category(cand)}


def search_files(project_rel, query, search_content=False, limit=120):
    """Tim file theo ten hoac tim chuoi ben trong noi dung source code."""
    q = (query or "").strip()
    if not q:
        return {"project": project_rel, "query": "", "items": []}
    ql = q.lower()
    base = safe_path(project_rel)
    if not os.path.isdir(base):
        raise ValueError("Khong tim thay thu muc du an")

    items = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rp = rel_of(full)
            if not search_content:
                if ql in fn.lower() or ql in rp.lower():
                    try:
                        sz = os.path.getsize(full)
                    except OSError:
                        sz = 0
                    items.append({"path": rp, "name": fn, "size": sz, "lang": lang_of(fn), "line": 0, "snippet": ""})
            else:
                try:
                    sz = os.path.getsize(full)
                except OSError:
                    continue
                if not _looks_text(fn, sz):
                    continue
                try:
                    with open(full, "r", encoding="utf-8", errors="ignore") as f:
                        for idx, line in enumerate(f, 1):
                            if ql in line.lower():
                                items.append({
                                    "path": rp,
                                    "name": fn,
                                    "size": sz,
                                    "lang": lang_of(fn),
                                    "line": idx,
                                    "snippet": line.strip()[:180],
                                })
                                if len(items) >= limit:
                                    return {"project": rel_of(base), "query": q, "items": items}
                                break
                except OSError:
                    continue
            if len(items) >= limit:
                return {"project": rel_of(base), "query": q, "items": items}
    return {"project": rel_of(base), "query": q, "items": items}
