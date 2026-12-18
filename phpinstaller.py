#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tu phat hien PHP da cai chua, va dung goi lenh cai dat dung voi he dieu
hanh + trinh quan ly goi dang co san (apt/dnf/yum/pacman/zypper/apk/brew/
choco/winget). Lenh cai dat thuc su duoc chay qua 1 phien terminal that
(core/ptyshell) de nguoi dung thay tien trinh cai va go duoc mat khau sudo
neu he thong hoi."""

import os
import re
import shutil
import subprocess
import sys


def detect():
    path = shutil.which("php")
    if not path:
        return {"installed": False, "path": None, "version": None}
    version = None
    try:
        out = subprocess.run([path, "-v"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
        text = out.stdout.decode("utf-8", "replace")
        m = re.search(r"PHP\s+([0-9.]+)", text)
        version = m.group(1) if m else text.splitlines()[0].strip() if text else None
    except Exception:
        pass
    return {"installed": True, "path": path, "version": version}


def plan():
    """Tra ve {ok, shell_cmd, manager, note} - shell_cmd la chuoi lenh se go
    vao terminal that. Neu khong tim duoc trinh quan ly goi nao, ok=False va
    note huong dan cai thu cong."""

    plat = sys.platform

    if plat.startswith("linux"):
        managers = [
            ("apt-get", "sudo apt-get update && sudo apt-get install -y php-cli php-mbstring php-xml"),
            ("dnf", "sudo dnf install -y php-cli"),
            ("yum", "sudo yum install -y php-cli"),
            ("pacman", "sudo pacman -Sy --noconfirm php"),
            ("zypper", "sudo zypper install -y php8"),
            ("apk", "sudo apk add --no-cache php83 php83-cli || sudo apk add --no-cache php-cli"),
        ]
        for bin_name, cmd in managers:
            if shutil.which(bin_name):
                return {"ok": True, "manager": bin_name, "shell_cmd": cmd,
                        "note": "Dang cai qua %s - he thong co the hoi mat khau sudo ngay trong o terminal ben duoi." % bin_name}
        return {"ok": False, "manager": None, "shell_cmd": None,
                "note": "Khong tim thay apt-get/dnf/yum/pacman/zypper/apk tren may. "
                        "Hay tu cai PHP theo huong dan ban phan phoi Linux dang dung roi mo lai app."}

    if plat == "darwin":
        if shutil.which("brew"):
            return {"ok": True, "manager": "brew", "shell_cmd": "brew install php",
                     "note": "Dang cai qua Homebrew."}
        return {"ok": False, "manager": None, "shell_cmd": None,
                "note": "Chua co Homebrew. Cai Homebrew truoc tai https://brew.sh roi bam Cai dat PHP lai, "
                        "hoac tu tai PHP tai https://www.php.net/downloads"}

    if plat.startswith("win"):
        if shutil.which("winget"):
            return {"ok": True, "manager": "winget", "shell_cmd": "winget install -e --id PHP.PHP --accept-source-agreements --accept-package-agreements",
                     "note": "Dang cai qua winget. Sau khi cai xong co the can mo lai app de PATH duoc cap nhat."}
        if shutil.which("choco"):
            return {"ok": True, "manager": "choco", "shell_cmd": "choco install php -y",
                     "note": "Dang cai qua Chocolatey."}
        return {"ok": False, "manager": None, "shell_cmd": None,
                "note": "Khong co winget hoac choco tren may. Cai dat tu https://windows.php.net/download/ "
                        "roi them thu muc PHP vao PATH, hoac cai Chocolatey (https://chocolatey.org) roi thu lai."}

    return {"ok": False, "manager": None, "shell_cmd": None,
            "note": "He dieu hanh chua duoc ho tro tu dong cai PHP. Tai thu cong tai https://www.php.net/downloads"}
