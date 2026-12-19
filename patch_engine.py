#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Surgical Search/Replace Patch Engine cho HUYDAIXUVN CODERX VIP AI v4.1.
Cho phep AI sua DUNG 1 DOAN / 1 DONG trong file thay vi ghi lai toan bo file.
Tu dong luu ban sao truoc khi sua vao SQLite (studio_db) de co the Hoan tac 1 click.
"""

import difflib
import os
import re

import studio_db
import workspace

_PATCH_BLOCK_RE = re.compile(
    r"<<<<<<<\s*SEARCH\r?\n(.*?)\r?\n=======\r?\n(.*?)\r?\n>>>>>>>\s*REPLACE",
    re.DOTALL,
)

_FENCE_PATH_RE = re.compile(r"```[a-zA-Z0-9_\-+]*\s+[^\n]*?path\s*=\s*[\"']?([^\"'\s]+)", re.IGNORECASE)


def parse_patches(text, default_project=""):
    """Trich xuat danh sach patch {path, search, replace} tu van ban tra loi cua AI."""
    src = (text or "").replace("\r\n", "\n")
    out = []
    # Duyet tung code fence co chua SEARCH/REPLACE
    lines = src.split("\n")
    open_fence = None
    for i, line in enumerate(lines):
        if open_fence is not None:
            close = re.match(r"^(`{3,})\s*$", line)
            if close and len(close.group(1)) >= open_fence["ticks"]:
                body = "\n".join(lines[open_fence["start"]:i])
                pm = re.search(r"(?:^|\s)path\s*=\s*[\"']?([^\"'\s]+)", open_fence["info"])
                if pm and "<<<<<<< SEARCH" in body:
                    raw_path = pm.group(1).replace("\\", "/").lstrip("/")
                    if default_project and not raw_path.startswith(default_project + "/"):
                        raw_path = default_project + "/" + raw_path
                    for m in _PATCH_BLOCK_RE.finditer(body):
                        out.append({
                            "path": raw_path,
                            "search": m.group(1),
                            "replace": m.group(2),
                        })
                open_fence = None
            continue
        start = re.match(r"^(`{3,})(.*)$", line)
        if start:
            open_fence = {"ticks": len(start.group(1)), "info": start.group(2), "start": i + 1}
    return out


def _find_span(content, search):
    """Tim vi tri (start, end) cua search trong content.
    1) Uu tien khop chinh xac.
    2) Fallback khop bo khoang trang cuoi moi dong (trailing spaces)."""
    idx = content.find(search)
    if idx != -1:
        return idx, idx + len(search), "exact"

    c_lines = content.split("\n")
    s_lines = search.split("\n")
    if not s_lines or len(s_lines) > len(c_lines):
        return -1, -1, "none"

    s_norm = [x.rstrip() for x in s_lines]
    for i in range(len(c_lines) - len(s_lines) + 1):
        window = [c_lines[i + j].rstrip() for j in range(len(s_lines))]
        if window == s_norm:
            start = sum(len(x) + 1 for x in c_lines[:i])
            end = start + sum(len(x) + 1 for x in c_lines[i:i + len(s_lines)]) - 1
            return start, end, "trimmed"
    return -1, -1, "none"


def apply_patch(rel_path, search_text, replace_text):
    """Ap dung 1 patch Search/Replace vao file thuc te tren dia."""
    rel_path = (rel_path or "").replace("\\", "/").lstrip("/")
    if not rel_path or ".." in rel_path.split("/"):
        raise ValueError("Duong dan file khong hop le: %s" % rel_path)

    full = workspace.safe_path(rel_path)
    if not os.path.isfile(full):
        raise ValueError("Khong tim thay file de sua: %s" % rel_path)

    with open(full, "r", encoding="utf-8") as f:
        original = f.read()

    orig_norm = original.replace("\r\n", "\n")
    srch_norm = (search_text or "").replace("\r\n", "\n")
    repl_norm = (replace_text or "").replace("\r\n", "\n")

    start, end, mode = _find_span(orig_norm, srch_norm)
    if start == -1:
        raise ValueError(
            "Khong tim thay doan code goc can thay trong '%s'. "
            "Hay kiem tra lai noi dung file hoac bao AI doc lai file truoc khi sua." % rel_path
        )

    # Luu snapshot truoc khi sua de co the Hoan tac 1 click
    try:
        studio_db.save_file_version(rel_path, original.encode("utf-8"), note="before_patch")
    except Exception:
        pass

    updated = orig_norm[:start] + repl_norm + orig_norm[end:]
    if "\r\n" in original:
        updated_write = updated.replace("\n", "\r\n")
    else:
        updated_write = updated

    with open(full, "w", encoding="utf-8") as f:
        f.write(updated_write)

    start_line = orig_norm[:start].count("\n") + 1
    end_line = start_line + max(0, srch_norm.count("\n"))

    diff_lines = list(difflib.unified_diff(
        orig_norm.splitlines(),
        updated.splitlines(),
        fromfile="a/" + rel_path,
        tofile="b/" + rel_path,
        lineterm="",
        n=2,
    ))
    added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))

    # Lay id phien ban vua sao luu de ho tro nut Hoan tac ngay
    vers = studio_db.list_file_versions(rel_path, limit=1)
    backup_id = vers[0]["id"] if vers else None

    return {
        "path": rel_path,
        "match_mode": mode,
        "start_line": start_line,
        "end_line": end_line,
        "added_lines": added,
        "removed_lines": removed,
        "diff": "\n".join(diff_lines[:120]),
        "backup_id": backup_id,
        "size": len(updated_write.encode("utf-8")),
    }
