#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mau du an khoi tao nhanh (Project Templates) day du code thuc te."""

import os
import workspace

TEMPLATES = {
    "html-landing": {
        "id": "html-landing",
        "name": "Landing Page VIP (HTML/CSS/JS)",
        "category": "web",
        "desc": "Website gioi thieu hien dai nen toi + accent tim #8B5CF6, responsive desktop/mobile, co tuong tac JS.",
        "files": {
            "index.html": """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>HuyDaiXu VIP Web Template</title>
  <link rel="stylesheet" href="assets/css/style.css">
</head>
<body>
  <header class="nav">
    <div class="brand">HUYDAIXU <span>VIP</span></div>
    <nav>
      <a href="#features">Tinh nang</a>
      <a href="#pricing">Bang gia</a>
      <a href="#contact" class="btn-sm">Lien he</a>
    </nav>
  </header>

  <main>
    <section class="hero">
      <div class="badge">HUYDAIXUVN CODERX VIP AI v4.0</div>
      <h1>Xay dung website <span>chuyen nghiep</span> chi trong vai phut</h1>
      <p>Giao dien dark theme hien dai, toc do nhanh, toi uu mobile va san sang tuy bien bang AI.</p>
      <div class="hero-actions">
        <button class="btn-primary" id="btnStart">Bat dau ngay</button>
        <a href="#features" class="btn-ghost">Xem tinh nang</a>
      </div>
    </section>

    <section class="grid" id="features">
      <article class="card">
        <h3>Toc do vuot troi</h3>
        <p>Cau truc HTML/CSS/JS sach se, khong phu thuoc framework nang ne.</p>
      </article>
      <article class="card">
        <h3>Responsive 100%</h3>
        <p>Hien thi sac net tren may tinh, may tinh bang va dien thoai di dong.</p>
      </article>
      <article class="card">
        <h3>De mo rong</h3>
        <p>Tach biet ro rang HTML, CSS va JavaScript de bao tri va nang cap.</p>
      </article>
    </section>

    <section class="grid pricing" id="pricing">
      <article class="card">
        <h3>Starter</h3>
        <div class="price">0d</div>
        <p>Phu hop thu nghiem va website ca nhan.</p>
      </article>
      <article class="card featured">
        <h3>Pro VIP</h3>
        <div class="price">199.000d</div>
        <p>Day du giao dien cao cap, bao mat va ho tro uu tien.</p>
      </article>
      <article class="card">
        <h3>Enterprise</h3>
        <div class="price">Lien he</div>
        <p>Tuy bien rieng cho doanh nghiep va he thong lon.</p>
      </article>
    </section>

    <section class="contact" id="contact">
      <h2>Dang ky nhan tu van</h2>
      <form id="contactForm">
        <input type="text" id="nameInput" placeholder="Ho va ten" required>
        <input type="email" id="emailInput" placeholder="Email cua ban" required>
        <button type="submit" class="btn-primary">Gui yeu cau</button>
      </form>
      <p id="formMsg" class="msg"></p>
    </section>
  </main>

  <footer>© 2026 HuyDaiXu CoderX VIP AI</footer>
  <script src="assets/js/app.js"></script>
</body>
</html>
""",
            "assets/css/style.css": """:root {
  --bg: #0b0d14;
  --card: #141824;
  --border: #252b3d;
  --text: #f3f4f6;
  --muted: #9ca3af;
  --accent: #8b5cf6;
  --pink: #ec4899;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
}
.nav {
  display: flex; align-items: center; justify-content: space-between;
  padding: 16px 6%; border-bottom: 1px solid var(--border);
  position: sticky; top: 0; background: #0b0d14; z-index: 10;
}
.brand { font-weight: 800; font-size: 18px; letter-spacing: .5px; }
.brand span { color: var(--accent); }
.nav nav { display: flex; gap: 18px; align-items: center; }
.nav a { color: var(--muted); text-decoration: none; font-size: 14px; }
.nav a:hover { color: #fff; }
.btn-sm { padding: 7px 14px; border-radius: 8px; background: var(--accent); color: #fff !important; }
.hero {
  max-width: 820px; margin: 72px auto 48px; padding: 0 24px; text-align: center;
}
.badge {
  display: inline-block; padding: 6px 14px; border-radius: 999px;
  background: rgba(139,92,246,.16); border: 1px solid rgba(139,92,246,.45);
  color: #c4b5fd; font-size: 12px; font-weight: 600; margin-bottom: 20px;
}
.hero h1 { font-size: clamp(32px, 5vw, 52px); line-height: 1.15; margin-bottom: 16px; }
.hero h1 span { color: var(--accent); }
.hero p { color: var(--muted); font-size: 17px; margin-bottom: 28px; }
.hero-actions { display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }
.btn-primary {
  background: var(--accent); color: #fff; border: 0; border-radius: 10px;
  padding: 12px 24px; font-size: 15px; font-weight: 600; cursor: pointer;
}
.btn-primary:hover { filter: brightness(1.1); }
.btn-ghost {
  color: var(--text); text-decoration: none; border: 1px solid var(--border);
  border-radius: 10px; padding: 11px 22px; font-size: 15px;
}
.grid {
  max-width: 1060px; margin: 32px auto; padding: 0 24px;
  display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 18px;
}
.card {
  background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 24px;
}
.card.featured { border-color: var(--accent); }
.card h3 { margin-bottom: 8px; font-size: 18px; }
.card p { color: var(--muted); font-size: 14px; }
.price { font-size: 28px; font-weight: 800; color: var(--pink); margin: 8px 0; }
.contact {
  max-width: 520px; margin: 56px auto; padding: 28px;
  background: var(--card); border: 1px solid var(--border); border-radius: 16px;
}
.contact h2 { margin-bottom: 16px; font-size: 22px; text-align: center; }
.contact form { display: grid; gap: 12px; }
.contact input {
  width: 100%; padding: 12px 14px; border-radius: 10px;
  background: #0d1018; border: 1px solid var(--border); color: var(--text); font-size: 14px;
}
.msg { margin-top: 12px; text-align: center; color: #86efac; font-size: 14px; }
footer { text-align: center; padding: 32px; color: var(--muted); font-size: 13px; border-top: 1px solid var(--border); margin-top: 40px; }
""",
            "assets/js/app.js": """document.addEventListener("DOMContentLoaded", () => {
  const btn = document.getElementById("btnStart");
  if (btn) {
    btn.addEventListener("click", () => {
      document.getElementById("contact").scrollIntoView({ behavior: "smooth" });
    });
  }
  const form = document.getElementById("contactForm");
  const msg = document.getElementById("formMsg");
  if (form && msg) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = document.getElementById("nameInput").value.trim();
      const email = document.getElementById("emailInput").value.trim();
      localStorage.setItem("vip_lead", JSON.stringify({ name, email, time: Date.now() }));
      msg.textContent = `Cam on ${name}! Da ghi nhan yeu cau cua ban (${email}).`;
      form.reset();
    });
  }
});
""",
            "README.md": "# Landing Page VIP\nMo nut **Chay web** de xem truc tiep.\n",
        },
    },
    "php-auth-portal": {
        "id": "php-auth-portal",
        "name": "PHP Portal (Client + Admin + JSON DB)",
        "category": "php",
        "desc": "Cau truc PHP chuan: client/login.php, register.php, admin/index.php, includes/config.php, auth.php, data/*.json.",
        "files": {
            "index.php": """<?php
require_once __DIR__ . '/includes/config.php';
header('Location: client/index.php');
exit;
""",
            "includes/config.php": """<?php
session_start();
define('APP_NAME', 'HuyDaiXu PHP Portal');
define('DATA_DIR', __DIR__ . '/../data');
if (!is_dir(DATA_DIR)) {
    mkdir(DATA_DIR, 0755, true);
}
""",
            "includes/database.php": """<?php
require_once __DIR__ . '/config.php';

function db_read($name, $default = []) {
    $file = DATA_DIR . '/' . basename($name);
    if (!is_file($file)) return $default;
    $raw = file_get_contents($file);
    $data = json_decode($raw, true);
    return is_array($data) ? $data : $default;
}

function db_write($name, $data) {
    $file = DATA_DIR . '/' . basename($name);
    return file_put_contents($file, json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE), LOCK_EX) !== false;
}
""",
            "includes/auth.php": """<?php
require_once __DIR__ . '/database.php';

function current_user() {
    return $_SESSION['user'] ?? null;
}

function require_login() {
    if (!current_user()) {
        header('Location: login.php');
        exit;
    }
}

function require_admin() {
    $u = current_user();
    if (!$u || ($u['role'] ?? '') !== 'admin') {
        header('Location: ../client/login.php');
        exit;
    }
}
""",
            "client/index.php": """<?php
require_once __DIR__ . '/../includes/auth.php';
$user = current_user();
$settings = db_read('settings.json', ['site_title' => APP_NAME]);
?>
<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title><?= htmlspecialchars($settings['site_title']) ?></title>
  <link rel="stylesheet" href="../assets/css/style.css">
</head>
<body>
  <main class="card">
    <h1><?= htmlspecialchars($settings['site_title']) ?></h1>
    <?php if ($user): ?>
      <p>Xin chao <b><?= htmlspecialchars($user['name']) ?></b> (<?= htmlspecialchars($user['role']) ?>)</p>
      <div class="actions">
        <?php if (($user['role'] ?? '') === 'admin'): ?>
          <a class="btn" href="../admin/index.php">Trang Admin</a>
        <?php endif; ?>
        <a class="btn ghost" href="logout.php">Dang xuat</a>
      </div>
    <?php else: ?>
      <p>He thong dang nhap / dang ky mau bang PHP + JSON Database.</p>
      <div class="actions">
        <a class="btn" href="login.php">Dang nhap</a>
        <a class="btn ghost" href="register.php">Dang ky</a>
      </div>
    <?php endif; ?>
  </main>
</body>
</html>
""",
            "client/login.php": """<?php
require_once __DIR__ . '/../includes/auth.php';
$error = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $email = strtolower(trim($_POST['email'] ?? ''));
    $pass = $_POST['password'] ?? '';
    $users = db_read('users.json', []);
    foreach ($users as $u) {
        if (strtolower($u['email']) === $email && password_verify($pass, $u['password_hash'])) {
            $_SESSION['user'] = ['name' => $u['name'], 'email' => $u['email'], 'role' => $u['role']];
            header('Location: index.php');
            exit;
        }
    }
    $error = 'Email hoac mat khau khong dung.';
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Dang nhap</title>
  <link rel="stylesheet" href="../assets/css/style.css">
</head>
<body>
  <main class="card">
    <h1>Dang nhap</h1>
    <?php if ($error): ?><p class="err"><?= htmlspecialchars($error) ?></p><?php endif; ?>
    <form method="post">
      <input type="email" name="email" placeholder="Email" required>
      <input type="password" name="password" placeholder="Mat khau" required>
      <button class="btn" type="submit">Dang nhap</button>
    </form>
    <p class="hint">Chua co tai khoan? <a href="register.php">Dang ky</a></p>
  </main>
</body>
</html>
""",
            "client/register.php": """<?php
require_once __DIR__ . '/../includes/auth.php';
$error = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $name = trim($_POST['name'] ?? '');
    $email = strtolower(trim($_POST['email'] ?? ''));
    $pass = $_POST['password'] ?? '';
    if (!$name || !filter_var($email, FILTER_VALIDATE_EMAIL) || strlen($pass) < 6) {
        $error = 'Vui long nhap ten, email hop le va mat khau tu 6 ky tu.';
    } else {
        $users = db_read('users.json', []);
        foreach ($users as $u) {
            if (strtolower($u['email']) === $email) {
                $error = 'Email nay da ton tai.';
                break;
            }
        }
        if (!$error) {
            $users[] = [
                'name' => $name,
                'email' => $email,
                'role' => empty($users) ? 'admin' : 'user',
                'password_hash' => password_hash($pass, PASSWORD_DEFAULT),
            ];
            db_write('users.json', $users);
            header('Location: login.php');
            exit;
        }
    }
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Dang ky</title>
  <link rel="stylesheet" href="../assets/css/style.css">
</head>
<body>
  <main class="card">
    <h1>Dang ky tai khoan</h1>
    <?php if ($error): ?><p class="err"><?= htmlspecialchars($error) ?></p><?php endif; ?>
    <form method="post">
      <input type="text" name="name" placeholder="Ho va ten" required>
      <input type="email" name="email" placeholder="Email" required>
      <input type="password" name="password" placeholder="Mat khau (it nhat 6 ky tu)" required>
      <button class="btn" type="submit">Tao tai khoan</button>
    </form>
    <p class="hint"><a href="login.php">Quay lai dang nhap</a></p>
  </main>
</body>
</html>
""",
            "client/logout.php": """<?php
require_once __DIR__ . '/../includes/config.php';
session_destroy();
header('Location: login.php');
exit;
""",
            "admin/index.php": """<?php
require_once __DIR__ . '/../includes/auth.php';
require_admin();
$users = db_read('users.json', []);
?>
<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <title>Admin Dashboard</title>
  <link rel="stylesheet" href="../assets/css/style.css">
</head>
<body>
  <main class="card wide">
    <h1>Admin Dashboard</h1>
    <p>Tong so nguoi dung: <b><?= count($users) ?></b></p>
    <div class="actions">
      <a class="btn" href="settings.php">Cai dat he thong</a>
      <a class="btn ghost" href="../client/index.php">Ve trang Client</a>
    </div>
  </main>
</body>
</html>
""",
            "admin/settings.php": """<?php
require_once __DIR__ . '/../includes/auth.php';
require_admin();
$settings = db_read('settings.json', ['site_title' => APP_NAME]);
$saved = false;
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $settings['site_title'] = trim($_POST['site_title'] ?? APP_NAME) ?: APP_NAME;
    db_write('settings.json', $settings);
    $saved = true;
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <title>Admin Settings</title>
  <link rel="stylesheet" href="../assets/css/style.css">
</head>
<body>
  <main class="card">
    <h1>Cai dat Website</h1>
    <?php if ($saved): ?><p class="ok">Da luu thanh cong!</p><?php endif; ?>
    <form method="post">
      <input type="text" name="site_title" value="<?= htmlspecialchars($settings['site_title']) ?>" required>
      <button class="btn" type="submit">Luu cai dat</button>
    </form>
    <p class="hint"><a href="index.php">Quay lai Admin</a></p>
  </main>
</body>
</html>
""",
            "data/users.json": "[]\n",
            "data/settings.json": '{\n  "site_title": "HuyDaiXu PHP Portal"\n}\n',
            "assets/css/style.css": """* { box-sizing: border-box; }
body {
  margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 20px;
  background: #0b0d14; color: #f3f4f6; font-family: system-ui, -apple-system, sans-serif;
}
.card {
  width: 100%; max-width: 420px; background: #141824; border: 1px solid #262c3f;
  border-radius: 16px; padding: 28px;
}
.card.wide { max-width: 680px; }
h1 { margin: 0 0 12px; font-size: 24px; color: #c4b5fd; }
form { display: grid; gap: 12px; margin-top: 14px; }
input {
  width: 100%; padding: 12px; border-radius: 10px; border: 1px solid #262c3f;
  background: #0b0d14; color: #fff; font-size: 14px;
}
.btn {
  display: inline-block; padding: 11px 18px; border-radius: 10px; border: 0;
  background: #8b5cf6; color: #fff; text-decoration: none; font-weight: 600; cursor: pointer;
}
.btn.ghost { background: transparent; border: 1px solid #374151; }
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
.err { color: #fca5a5; } .ok { color: #86efac; } .hint { color: #9ca3af; font-size: 13px; }
.hint a { color: #c4b5fd; }
""",
            "assets/js/app.js": "console.log('HuyDaiXu PHP Portal loaded');\n",
            "README.md": "# PHP Portal\nKhoi dong bang nut **PHP Server** trong IDE.\nTai khoan dang ky dau tien tu dong la `admin`.\n",
        },
    },
    "python-web-api": {
        "id": "python-web-api",
        "name": "Python Web & REST API (stdlib)",
        "category": "python",
        "desc": "Ung dung web + API JSON bang Python thuan (khong can cai thu vien ngoai).",
        "files": {
            "app.py": """#!/usr/bin/env python3
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

class App(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/api/hello':
            body = json.dumps({'ok': True, 'message': 'Xin chao tu Python API!'}, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(body)
            return
        with open('index.html', 'rb') as f:
            data = f.read()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(data)

if __name__ == '__main__':
    print('Server chay tai http://127.0.0.1:8080')
    HTTPServer(('127.0.0.1', 8080), App).serve_forever()
""",
            "index.html": """<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8"><title>Python Web App</title></head>
<body style="background:#0b0d14;color:#f3f4f6;font-family:system-ui;padding:40px;">
  <h1>Python Web &amp; API</h1>
  <button onclick="fetch('/api/hello').then(r=>r.json()).then(d=>out.textContent=JSON.stringify(d,null,2))">Goi /api/hello</button>
  <pre id="out"></pre>
</body>
</html>
""",
            "README.md": "# Python Web API\nChay bang `python3 app.py`.\n",
        },
    },
    "node-web-app": {
        "id": "node-web-app",
        "name": "Node.js Web App",
        "category": "node",
        "desc": "May chu HTTP Node.js thuan kem giao dien public/index.html va package.json.",
        "files": {
            "package.json": '{\n  "name": "node-web-app",\n  "version": "1.0.0",\n  "scripts": {\n    "start": "node server.js"\n  }\n}\n',
            "server.js": """const http = require("http");
const fs = require("fs");
const path = require("path");

const PORT = process.env.PORT || 3000;
const server = http.createServer((req, res) => {
  if (req.url === "/api/status") {
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
    return res.end(JSON.stringify({ ok: true, runtime: "Node.js", time: Date.now() }));
  }
  const file = path.join(__dirname, "public", "index.html");
  fs.readFile(file, (err, data) => {
    if (err) {
      res.writeHead(500);
      return res.end("Error loading index.html");
    }
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(data);
  });
});

server.listen(PORT, "127.0.0.1", () => {
  console.log("Node.js app running at http://127.0.0.1:" + PORT);
});
""",
            "public/index.html": """<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8"><title>Node.js Web App</title></head>
<body style="background:#0b0d14;color:#f3f4f6;font-family:system-ui;padding:40px;">
  <h1 style="color:#8b5cf6;">Node.js Web App</h1>
  <p>San sang phat trien voi HUYDAIXUVN CODERX VIP AI v4.0.</p>
</body>
</html>
""",
            "README.md": "# Node.js Web App\nChay bang `node server.js`.\n",
        },
    },
}


def list_templates():
    out = []
    for t in TEMPLATES.values():
        out.append({
            "id": t["id"],
            "name": t["name"],
            "category": t["category"],
            "desc": t["desc"],
            "file_count": len(t["files"]),
        })
    return out


def apply_template(template_id, project_name):
    tpl = TEMPLATES.get(template_id)
    if not tpl:
        raise ValueError("Khong tim thay template: %s" % template_id)
    proj = workspace.ensure_project(project_name)
    written = []
    for rel, content in tpl["files"].items():
        full_rel = proj + "/" + rel.lstrip("/")
        workspace.write_file(full_rel, content, binary=False)
        written.append(full_rel)
    meta = workspace.detect_category(proj)
    return {"project": proj, "template": template_id, "written": written, **meta}
