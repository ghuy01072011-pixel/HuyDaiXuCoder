/* ================= FostaCode Studio - php-panel.js =================
   Hoat canh bar (activity bar) + status bar + dieu khien PHP web server
   that (php -S). File nay doc lap voi app.js, chi dua vao cac id/class
   da co san (#sidebar, #chat, #projectName, #btnSettings, #btnExport...)
   nen khong dung cham gi den logic chinh cua app.js.
*/
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);

  const LANG_LABEL = {
    py: "Python", pyw: "Python", js: "JavaScript", mjs: "JavaScript", cjs: "JavaScript",
    jsx: "JavaScript", ts: "TypeScript", tsx: "TypeScript", php: "PHP", phtml: "PHP",
    html: "HTML", htm: "HTML", css: "CSS", scss: "SCSS", less: "LESS", json: "JSON",
    md: "Markdown", sh: "Shell Script", bash: "Shell Script", sql: "SQL", yml: "YAML",
    yaml: "YAML", xml: "XML", svg: "SVG", java: "Java", c: "C", h: "C", cpp: "C++",
    cs: "C#", go: "Go", rs: "Rust", txt: "Plain Text",
  };

  function currentProject() {
    const el = $("#projectName");
    return (el && el.textContent.trim()) || "demo";
  }

  function miniToast(msg, kind) {
    const box = $("#toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast " + (kind || "");
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity .25s";
      setTimeout(() => el.remove(), 260);
    }, kind === "bad" ? 5200 : 3200);
  }

  async function api(path, body, method) {
    const opt = { method: method || (body ? "POST" : "GET"), headers: {} };
    if (body) {
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(body);
    }
    const res = await fetch(path, opt);
    const text = await res.text();
    let data;
    try { data = JSON.parse(text); } catch (e) { data = { ok: false, error: text.slice(0, 300) }; }
    if (!data.ok && data.error) throw new Error(data.error);
    return data;
  }

  /* ---------------- Activity bar: collapse sidebar / chat ---------------- */
  function wireActivityBar() {
    const sidebar = $("#sidebar");
    const chat = $("#chat");
    const actExplorer = $("#actExplorer");
    const actChat = $("#actChat");

    if (actExplorer && sidebar) {
      actExplorer.onclick = () => {
        sidebar.classList.toggle("collapsed");
        actExplorer.classList.toggle("active", !sidebar.classList.contains("collapsed"));
      };
    }
    if (actChat && chat) {
      actChat.onclick = () => {
        chat.classList.toggle("collapsed");
        actChat.classList.toggle("active", !chat.classList.contains("collapsed"));
      };
    }
    const actSettings = $("#actSettings");
    if (actSettings) actSettings.onclick = () => { const b = $("#btnSettings"); if (b) b.click(); };
    const actExport = $("#actExport");
    if (actExport) actExport.onclick = () => { const b = $("#btnExport"); if (b) b.click(); };
  }

  /* ---------------- Status bar: active-file language ---------------- */
  function wireLangStatus() {
    const tabs = $("#tabs");
    const sbLang = $("#sbLang");
    if (!tabs || !sbLang) return;
    const update = () => {
      const active = tabs.querySelector(".tab.active span");
      if (!active) { sbLang.textContent = "Plain Text"; return; }
      const name = active.textContent || "";
      const ext = (name.includes(".") ? name.split(".").pop() : "").toLowerCase();
      sbLang.textContent = LANG_LABEL[ext] || (ext ? ext.toUpperCase() : "Plain Text");
    };
    new MutationObserver(update).observe(tabs, { childList: true, subtree: true, characterData: true });
    update();
  }

  /* ---------------- Status bar: project name mirror ---------------- */
  function wireProjectMirror() {
    const nameEl = $("#projectName");
    const sbProject = $("#sbProject");
    const phpProjName = $("#phpProjName");
    if (!nameEl) return;
    let last = "";
    const sync = () => {
      const cur = nameEl.textContent.trim();
      if (cur === last) return;
      last = cur;
      if (sbProject) sbProject.textContent = cur;
      if (phpProjName) phpProjName.textContent = cur;
      refreshPhpStatus();
    };
    new MutationObserver(sync).observe(nameEl, { childList: true, characterData: true, subtree: true });
    sync();
  }

  /* ---------------- Runtimes + version in status bar ---------------- */
  async function loadRuntimeInfo() {
    try {
      const r = await api("/api/state");
      const rt = r.runtimes || {};
      const parts = [];
      if (rt.python) parts.push("Py " + rt.python);
      if (rt.node) parts.push("Node " + rt.node);
      if (rt.php) parts.push("PHP " + rt.php);
      const sbRt = $("#sbRuntimes");
      if (sbRt) sbRt.textContent = parts.join("  ·  ");
      const sbVer = $("#sbVer");
      if (sbVer) sbVer.textContent = "FostaCode Studio v" + (r.version || "1.0.0");
      phpAvailable = !!r.php_available;
      if (!phpAvailable) {
        const warn = $("#phpUnavailable");
        if (warn) warn.hidden = false;
        const start = $("#btnPhpStart");
        if (start) start.disabled = true;
        const install = $("#btnPhpInstall");
        if (install) install.hidden = false;
      }
    } catch (e) { /* khong chan UI neu loi */ }
  }

  /* ---------------- tu cai dat PHP qua terminal that ---------------- */
  async function installPhp() {
    const btn = $("#btnPhpInstall");
    if (btn) btn.disabled = true;
    try {
      const r = await api("/api/php/install", {});
      if (r.already_installed) {
        miniToast("May da co PHP (" + (r.version || "") + ") - khong can cai lai", "ok");
        loadRuntimeInfo();
        if (btn) btn.hidden = true;
        return;
      }
      if (!r.ok) {
        miniToast(r.error || "Khong tu cai duoc PHP tren may nay", "bad");
        return;
      }
      miniToast("Dang cai PHP qua " + r.manager + " - xem tien trinh o tab SHELL", "ok");
      togglePhpPop(false);
      if (window.FostaShell && window.FostaShell.attachSession) {
        window.FostaShell.attachSession(r.session_id);
      }
      // cho tien trinh cai chay roi tu kiem tra lai
      let tries = 0;
      const check = setInterval(async () => {
        tries++;
        try {
          const d = await api("/api/php/detect");
          if (d.installed) {
            clearInterval(check);
            miniToast("Da cai xong PHP " + (d.version || ""), "ok");
            loadRuntimeInfo();
            refreshPhpStatus();
          }
        } catch (e) { /* bo qua, thu lai vong sau */ }
        if (tries > 60) clearInterval(check);   // ~5 phut
      }, 5000);
    } catch (e) {
      miniToast(e.message, "bad");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  /* ---------------- PHP web server panel ---------------- */
  let phpAvailable = true;
  let phpPollTimer = null;

  function renderPhpState(info) {
    const badge = $("#phpBadge");
    const runningRow = $("#phpRunningInfo");
    const docrootRow = $("#phpDocrootRow");
    const urlA = $("#phpUrl");
    const docrootSpan = $("#phpDocroot");
    const btnStart = $("#btnPhpStart");
    const btnStop = $("#btnPhpStop");
    const btnOpen = $("#btnPhpOpen");
    const logPre = $("#phpLog");
    const actDot = $("#phpActDot");
    const sbDot = $("#sbPhpDot");
    const sbText = $("#sbPhpText");

    const running = !!(info && info.running);

    if (badge) {
      badge.textContent = running ? ("dang chay - cong " + info.port) : "dang tat";
      badge.classList.toggle("on", running);
    }
    if (runningRow) runningRow.hidden = !running;
    if (docrootRow) docrootRow.hidden = !running;
    if (urlA && running) { urlA.href = info.url; urlA.textContent = info.url; }
    if (docrootSpan && running) docrootSpan.textContent = info.docroot || ".";
    if (btnStart) btnStart.hidden = running;
    if (btnStop) btnStop.hidden = !running;
    if (btnOpen) btnOpen.hidden = !running;
    if (actDot) actDot.hidden = !running;

    if (logPre) {
      if (running && info.log_tail && info.log_tail.length) {
        logPre.hidden = false;
        logPre.textContent = info.log_tail.join("\n");
        logPre.scrollTop = logPre.scrollHeight;
      } else {
        logPre.hidden = true;
      }
    }

    if (sbDot) sbDot.classList.toggle("on", running);
    if (sbText) sbText.textContent = running ? ("PHP server: :" + info.port) : "PHP server: tat";
  }

  async function refreshPhpStatus() {
    try {
      const info = await api("/api/php/status?path=" + encodeURIComponent(currentProject()));
      renderPhpState(info);
    } catch (e) {
      renderPhpState({ running: false });
    }
  }

  async function startPhp() {
    const btn = $("#btnPhpStart");
    if (btn) btn.disabled = true;
    try {
      const info = await api("/api/php/start", { path: currentProject() });
      renderPhpState(info);
      miniToast("Da khoi dong PHP server tai " + info.url, "ok");
    } catch (e) {
      miniToast(e.message, "bad");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function stopPhp() {
    try {
      await api("/api/php/stop", { path: currentProject() });
      renderPhpState({ running: false });
      miniToast("Da dung PHP server", "ok");
    } catch (e) {
      miniToast(e.message, "bad");
    }
  }

  function togglePhpPop(forceOpen) {
    const pop = $("#phpPop");
    const actPhp = $("#actPhp");
    if (!pop) return;
    const willOpen = typeof forceOpen === "boolean" ? forceOpen : pop.hidden;
    pop.hidden = !willOpen;
    if (actPhp) actPhp.classList.toggle("active", willOpen);
    if (willOpen) {
      refreshPhpStatus();
      if (!phpPollTimer) phpPollTimer = setInterval(refreshPhpStatus, 4000);
    } else if (phpPollTimer) {
      clearInterval(phpPollTimer);
      phpPollTimer = null;
    }
  }

  function wirePhpPanel() {
    const actPhp = $("#actPhp");
    const sbPhp = $("#sbPhp");
    const btnStart = $("#btnPhpStart");
    const btnStop = $("#btnPhpStop");
    const btnOpen = $("#btnPhpOpen");
    const btnInstall = $("#btnPhpInstall");
    const pop = $("#phpPop");

    if (actPhp) actPhp.onclick = () => togglePhpPop();
    if (sbPhp) sbPhp.onclick = () => togglePhpPop();
    if (btnStart) btnStart.onclick = startPhp;
    if (btnStop) btnStop.onclick = stopPhp;
    if (btnInstall) btnInstall.onclick = installPhp;
    if (btnOpen) btnOpen.onclick = async () => {
      const info = await api("/api/php/status?path=" + encodeURIComponent(currentProject()));
      if (info.running) window.open(info.url, "_blank", "noopener");
    };

    document.addEventListener("click", (e) => {
      if (!pop || pop.hidden) return;
      if (e.target.closest("#phpPop") || e.target.closest("#actPhp") || e.target.closest("#sbPhp")) return;
      togglePhpPop(false);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && pop && !pop.hidden) togglePhpPop(false);
    });

    // cap nhat trang thai nho o status bar moi 6s ke ca khi popover dang dong
    setInterval(refreshPhpStatus, 6000);
  }

  /* ---------------- init ---------------- */
  document.addEventListener("DOMContentLoaded", () => {
    wireActivityBar();
    wireLangStatus();
    wireProjectMirror();
    wirePhpPanel();
    loadRuntimeInfo();
    refreshPhpStatus();
  });
})();
