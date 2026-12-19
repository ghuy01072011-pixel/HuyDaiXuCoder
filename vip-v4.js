/* =====================================================================
   HUYDAIXUVN CODERX VIP AI v4.0 — Frontend VIP Module
   Connects Search, Folder Upload, File History/Diff, Problems (Lint),
   Background Agent Tasks, Templates, Project Rename/Duplicate,
   Preview Device Switcher (Desktop/Tablet/Mobile + Fullscreen + Live Reload)
   ===================================================================== */
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  function App() { return window.FostaApp || {}; }
  function toast(msg, kind) { if (App().toast) App().toast(msg, kind); else console.log("[VIP]", msg); }
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function getProject() {
    const el = $("#projectName");
    return (el && el.textContent.trim()) || (App().state && App().state.project) || "demo";
  }
  function getActiveFile() {
    if (App().state && App().state.active) return App().state.active;
    const t = $(".tab.active");
    return t ? (t.dataset.path || "") : "";
  }
  function refreshTree() {
    const b = $("#btnRefresh");
    if (b) b.click();
  }
  async function api(url, body, method) {
    const opts = { method: method || (body ? "POST" : "GET"), headers: {} };
    if (body) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({ ok: false, error: "Phản hồi không hợp lệ" }));
    if (!data.ok && data.error) throw new Error(data.error);
    return data;
  }

  /* ================= 1. EXPLORER SEARCH (Filename & Content) ================= */
  let searchModeContent = false;
  let searchTimer = null;

  function initSearch() {
    const input = $("#vipSearchInput");
    const modeBtn = $("#vipSearchMode");
    const clearBtn = $("#vipSearchClear");
    const box = $("#vipSearchResults");
    if (!input || !box) return;

    async function runSearch() {
      const q = input.value.trim();
      if (!q) {
        box.innerHTML = "";
        box.hidden = true;
        return;
      }
      box.hidden = false;
      box.innerHTML = '<div class="vip-search-item"><small>Đang tìm...</small></div>';
      try {
        const res = await api(
          "/api/search?project=" + encodeURIComponent(getProject()) +
          "&q=" + encodeURIComponent(q) +
          "&content=" + (searchModeContent ? "1" : "0")
        );
        const items = res.items || [];
        if (!items.length) {
          box.innerHTML = '<div class="vip-search-item"><small>Không tìm thấy kết quả phù hợp.</small></div>';
          return;
        }
        box.innerHTML = items.map((it) => (
          '<button type="button" class="vip-search-item" data-path="' + esc(it.path) + '" data-line="' + (it.line || 0) + '">' +
          '<b>' + esc(it.name) + (it.line ? ' :' + it.line : '') + '</b>' +
          '<small>' + esc(it.snippet || it.path) + '</small></button>'
        )).join("");
      } catch (e) {
        box.innerHTML = '<div class="vip-search-item"><small>Lỗi tìm kiếm: ' + esc(e.message) + '</small></div>';
      }
    }

    input.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(runSearch, 250);
    });
    if (modeBtn) {
      modeBtn.addEventListener("click", () => {
        searchModeContent = !searchModeContent;
        modeBtn.classList.toggle("accent", searchModeContent);
        modeBtn.title = searchModeContent ? "Đang tìm NỘI DUNG code" : "Đang tìm TÊN file";
        modeBtn.textContent = searchModeContent ? "Code" : "Tên";
        if (input.value.trim()) runSearch();
      });
    }
    if (clearBtn) {
      clearBtn.addEventListener("click", () => {
        input.value = "";
        box.innerHTML = "";
        box.hidden = true;
      });
    }
    box.addEventListener("click", (e) => {
      const btn = e.target.closest(".vip-search-item");
      if (!btn || !btn.dataset.path) return;
      if (App().openFile) App().openFile(btn.dataset.path);
    });
  }

  /* ================= 2. FOLDER UPLOAD (webkitdirectory) ================= */
  function initFolderUpload() {
    const btn = $("#btnUploadFolder");
    const inp = $("#folderInput");
    if (!btn || !inp) return;
    btn.addEventListener("click", () => inp.click());
    inp.addEventListener("change", async () => {
      const files = Array.from(inp.files || []);
      inp.value = "";
      if (!files.length) return;
      const proj = getProject();
      let okCount = 0;
      toast("Đang tải lên " + files.length + " file từ thư mục...");
      for (const file of files) {
        const rel = file.webkitRelativePath || file.name;
        const url = "/api/upload?path=" + encodeURIComponent(proj) + "&rel_path=" + encodeURIComponent(rel);
        try {
          const r = await fetch(url, { method: "POST", body: file });
          if (r.ok) okCount++;
        } catch (e) { /* skip failed item */ }
      }
      refreshTree();
      toast("Đã tải lên " + okCount + "/" + files.length + " file vào dự án " + proj, "ok");
    });
  }

  /* ================= 3. BOTTOM PANEL TABS (PROBLEMS & TASKS) ================= */
  let taskPollTimer = null;

  function initBottomTabs() {
    const tabProblems = $("#termTabProblems");
    const tabTasks = $("#termTabTasks");
    const tabOut = $("#termTabOut");
    const tabShell = $("#termTabShell");
    const problemsWrap = $("#problemsWrap");
    const tasksWrap = $("#tasksWrap");
    const termBody = $("#termBody");
    const shellWrap = $("#shellWrap");
    const actOut = $("#termActionsOut");
    const actShell = $("#termActionsShell");
    const actProblems = $("#termActionsProblems");
    const actTasks = $("#termActionsTasks");

    function showPanel(name) {
      [tabOut, tabShell, tabProblems, tabTasks].forEach((b) => b && b.classList.remove("active"));
      if (termBody) termBody.hidden = name !== "out";
      if (shellWrap) shellWrap.hidden = name !== "shell";
      if (problemsWrap) problemsWrap.hidden = name !== "problems";
      if (tasksWrap) tasksWrap.hidden = name !== "tasks";
      if (actOut) actOut.hidden = name !== "out";
      if (actShell) actShell.hidden = name !== "shell";
      if (actProblems) actProblems.hidden = name !== "problems";
      if (actTasks) actTasks.hidden = name !== "tasks";

      if (name === "out" && tabOut) tabOut.classList.add("active");
      if (name === "shell" && tabShell) tabShell.classList.add("active");
      if (name === "problems" && tabProblems) {
        tabProblems.classList.add("active");
        loadProblems();
      }
      if (name === "tasks" && tabTasks) {
        tabTasks.classList.add("active");
        loadTasks();
      }
    }

    if (tabOut) tabOut.addEventListener("click", () => showPanel("out"));
    if (tabShell) tabShell.addEventListener("click", () => showPanel("shell"));
    if (tabProblems) tabProblems.addEventListener("click", () => showPanel("problems"));
    if (tabTasks) tabTasks.addEventListener("click", () => showPanel("tasks"));

    const btnRefreshProblems = $("#btnRefreshProblems");
    if (btnRefreshProblems) btnRefreshProblems.addEventListener("click", loadProblems);
    const btnRefreshTasks = $("#btnRefreshTasks");
    if (btnRefreshTasks) btnRefreshTasks.addEventListener("click", loadTasks);
  }

  async function loadProblems() {
    const list = $("#problemsList");
    const badge = $("#problemsBadge");
    if (!list) return;
    list.innerHTML = '<span class="dim">Đang kiểm tra cú pháp dự án...</span>';
    try {
      const res = await api("/api/problems?path=" + encodeURIComponent(getProject()));
      const probs = res.problems || [];
      if (badge) badge.textContent = String(probs.length);
      if (!probs.length) {
        list.innerHTML = '<div style="color:#86efac">✓ Không phát hiện lỗi cú pháp nào (đã kiểm tra ' + (res.checked || 0) + ' file Python/JSON/JS/PHP).</div>';
        return;
      }
      list.innerHTML = probs.map((p) => (
        '<div class="vip-problem-item">' +
          '<div style="min-width:0;flex:1">' +
            '<div class="p-title" data-open="' + esc(p.file) + '">' + esc(p.file) + (p.line ? ' : dòng ' + p.line : '') + '</div>' +
            '<div class="p-msg">' + esc(p.message) + '</div>' +
          '</div>' +
          '<button type="button" class="mini accent" data-fix-file="' + esc(p.file) + '" data-fix-msg="' + esc(p.message) + '">AI sửa</button>' +
        '</div>'
      )).join("");
      list.onclick = (e) => {
        const openEl = e.target.closest("[data-open]");
        if (openEl && App().openFile) { App().openFile(openEl.dataset.open); return; }
        const fixBtn = e.target.closest("[data-fix-file]");
        if (fixBtn) {
          const input = $("#input");
          if (input) {
            input.value = "Hãy đọc và sửa lỗi cú pháp trong file `" + fixBtn.dataset.fixFile + "`: " + fixBtn.dataset.fixMsg + ". Xuất FULL CODE đầy đủ.";
            input.focus();
            toast("Đã chèn yêu cầu sửa lỗi vào khung chat AI");
          }
        }
      };
    } catch (e) {
      list.innerHTML = '<div style="color:#fca5a5">Lỗi kiểm tra: ' + esc(e.message) + '</div>';
    }
  }

  async function loadTasks() {
    const list = $("#tasksList");
    if (!list) return;
    try {
      const res = await api("/api/agent/jobs?project=" + encodeURIComponent(getProject()));
      const items = res.items || [];
      if (!items.length) {
        list.innerHTML = '<span class="dim">Chưa có tác vụ AI nền nào cho dự án này. Bấm ✨ ở Explorer để tạo dự án tự động.</span>';
        return;
      }
      const hasRunning = items.some((j) => j.status === "running" || j.status === "queued");
      list.innerHTML = items.map((j) => {
        const pct = Math.max(0, Math.min(100, Number(j.progress || 0)));
        const logs = (j.log || []).slice(-6).map((l) => "• " + l.text).join("\n");
        return (
          '<div class="vip-task-card">' +
            '<div class="vip-task-head">' +
              '<b>Job #' + esc(j.id) + ' · ' + esc(j.project) + '</b>' +
              '<span class="vip-task-badge ' + esc(j.status) + '">' + esc(j.status) + ' ' + pct + '%</span>' +
            '</div>' +
            '<div style="color:#cbd5e1;font-size:12px">' + esc(j.phase || "") + ' (Vòng ' + (j.round || 0) + '/' + (j.max_rounds || 20) + ')</div>' +
            '<div class="vip-progress-track"><div class="vip-progress-fill" style="width:' + pct + '%"></div></div>' +
            (logs ? '<div class="vip-task-log">' + esc(logs) + '</div>' : '') +
            '<div class="vip-task-actions">' +
              ((j.status === "running" || j.status === "queued")
                ? '<button type="button" class="mini danger" data-task-act="stop" data-id="' + esc(j.id) + '">Dừng</button>'
                : '<button type="button" class="mini accent" data-task-act="continue" data-id="' + esc(j.id) + '">Tiếp tục</button>' +
                  '<button type="button" class="mini" data-task-act="retry" data-id="' + esc(j.id) + '">Chạy lại</button>') +
              '<span style="color:#94a3b8;font-size:11px;align-self:center">' + (j.written_files ? j.written_files.length : 0) + ' file đã ghi</span>' +
            '</div>' +
          '</div>'
        );
      }).join("");

      list.onclick = async (e) => {
        const b = e.target.closest("[data-task-act]");
        if (!b) return;
        const act = b.dataset.taskAct;
        const id = b.dataset.id;
        try {
          if (act === "stop") await api("/api/agent/stop", { id });
          if (act === "retry") await api("/api/agent/retry", { id });
          if (act === "continue") await api("/api/agent/continue", { id });
          toast("Đã gửi lệnh " + act + " cho Job #" + id, "ok");
          loadTasks();
        } catch (err) { toast(err.message, "err"); }
      };

      clearTimeout(taskPollTimer);
      if (hasRunning && !$("#tasksWrap").hidden) {
        taskPollTimer = setTimeout(loadTasks, 3000);
      }
    } catch (e) {
      list.innerHTML = '<div style="color:#fca5a5">Lỗi tải danh sách tác vụ: ' + esc(e.message) + '</div>';
    }
  }

  /* ================= 4. FILE VERSION HISTORY & DIFF ================= */
  function initHistoryModal() {
    const btn = $("#btnFileHistory");
    const modal = $("#historyModal");
    if (!btn || !modal) return;

    btn.addEventListener("click", async () => {
      const path = getActiveFile();
      if (!path) { toast("Hãy mở một file trước để xem lịch sử phiên bản"); return; }
      $("#histFileName").textContent = path;
      $("#histList").innerHTML = '<span class="dim">Đang tải lịch sử...</span>';
      $("#histDiffBox").textContent = "Chọn một phiên bản để xem nội dung trước khi sửa.";
      modal.hidden = false;

      try {
        const res = await api("/api/history?path=" + encodeURIComponent(path));
        const items = res.items || [];
        if (!items.length) {
          $("#histList").innerHTML = '<span class="dim">Chưa có bản sao lưu trước đó cho file này. Hệ thống sẽ tự lưu mỗi khi bạn hoặc AI ghi đè file.</span>';
          return;
        }
        $("#histList").innerHTML = items.map((v) => {
          const dt = new Date((v.created_at || 0) * 1000).toLocaleString("vi-VN");
          return (
            '<div class="vip-hist-row">' +
              '<span><b>#' + v.id + '</b> · ' + esc(dt) + ' · ' + v.size + ' B (' + esc(v.note) + ')</span>' +
              '<button type="button" class="mini accent" data-restore="' + v.id + '">Khôi phục</button>' +
            '</div>'
          );
        }).join("");
        $("#histList").onclick = async (e) => {
          const rb = e.target.closest("[data-restore]");
          if (!rb) return;
          if (!confirm("Khôi phục file về phiên bản #" + rb.dataset.restore + "? Bản hiện tại cũng sẽ được tự động sao lưu.")) return;
          try {
            await api("/api/history/restore", { id: Number(rb.dataset.restore) });
            toast("Đã khôi phục phiên bản #" + rb.dataset.restore, "ok");
            modal.hidden = true;
            if (App().openFile) App().openFile(path);
          } catch (err) { toast(err.message, "err"); }
        };
      } catch (e) {
        $("#histList").innerHTML = '<span style="color:#fca5a5">' + esc(e.message) + '</span>';
      }
    });
  }

  /* ================= 5. DOWNLOAD ACTIVE FILE & TEMPLATES ================= */
  function initTemplatesModal() {
    const actBtn = $("#actTemplates");
    const modal = $("#templatesModal");
    if (!actBtn || !modal) return;

    actBtn.addEventListener("click", async () => {
      modal.hidden = false;
      const grid = $("#tplGrid");
      grid.innerHTML = '<span class="dim">Đang tải danh sách mẫu...</span>';
      try {
        const res = await api("/api/templates");
        const items = res.items || [];
        grid.innerHTML = items.map((t) => (
          '<div class="vip-tpl-card">' +
            '<b>' + esc(t.name) + '</b>' +
            '<p>' + esc(t.desc) + '</p>' +
            '<div class="vip-tpl-meta"><span>' + esc(t.category.toUpperCase()) + ' · ' + t.file_count + ' file</span>' +
            '<button type="button" class="mini accent" data-apply-tpl="' + esc(t.id) + '">Áp dụng</button></div>' +
          '</div>'
        )).join("");
        grid.onclick = async (e) => {
          const ab = e.target.closest("[data-apply-tpl]");
          if (!ab) return;
          const proj = prompt("Nhập tên dự án muốn tạo/áp dụng mẫu:", getProject() || "my-vip-app");
          if (!proj) return;
          try {
            await api("/api/template-apply", { template: ab.dataset.applyTpl, project: proj.trim() });
            modal.hidden = true;
            toast("Đã tạo mẫu thành công vào dự án " + proj.trim(), "ok");
            refreshTree();
          } catch (err) { toast(err.message, "err"); }
        };
      } catch (e) {
        grid.innerHTML = '<span style="color:#fca5a5">' + esc(e.message) + '</span>';
      }
    });

    const dlBtn = $("#btnDownloadFile");
    if (dlBtn) {
      dlBtn.addEventListener("click", () => {
        const path = getActiveFile();
        if (!path) { toast("Chưa mở file nào để tải xuống"); return; }
        window.open("/download-file?path=" + encodeURIComponent(path), "_blank");
      });
    }
  }

  /* ================= 6. PREVIEW DEVICE SWITCHER & FULLSCREEN ================= */
  function initPreviewTools() {
    const stage = $("#previewStage");
    const win = $(".preview-window");
    const btns = $$("[data-preview-dev]");
    const fullBtn = $("#btnPreviewFull");
    if (!stage || !win) return;

    btns.forEach((b) => {
      b.addEventListener("click", () => {
        const mode = b.dataset.previewDev;
        btns.forEach((x) => x.classList.toggle("active", x === b));
        stage.classList.remove("desktop", "tablet", "mobile");
        stage.classList.add(mode);
      });
    });

    if (fullBtn) {
      fullBtn.addEventListener("click", () => {
        win.classList.toggle("fullscreen");
        fullBtn.textContent = win.classList.contains("fullscreen") ? "⤡ Thu nhỏ" : "⤢ Toàn màn hình";
      });
    }

    // Live reload preview on Save (Ctrl+S or btnSaveFile)
    const saveBtn = $("#btnSaveFile");
    if (saveBtn) {
      saveBtn.addEventListener("click", () => {
        const autoReload = $("#chkLiveReload");
        const pm = $("#previewModal");
        const pf = $("#previewFrame");
        if (autoReload && autoReload.checked && pm && !pm.hidden && pf && pf.src && pf.src !== "about:blank") {
          setTimeout(() => { pf.src = pf.src; }, 450);
        }
      });
    }
  }

  /* ================= 7. SETTINGS TIMEOUT BINDING ================= */
  function initTimeoutSetting() {
    const setBtn = $("#btnSettings");
    const actSet = $("#actSettings");
    const saveBtn = $("#btnSaveSettings");
    const inp = $("#setTimeout");
    if (!inp) return;

    async function loadTimeout() {
      try {
        const res = await api("/api/state");
        if (res.settings && res.settings.timeout) inp.value = res.settings.timeout;
      } catch (e) { /* ignore */ }
    }
    if (setBtn) setBtn.addEventListener("click", loadTimeout);
    if (actSet) actSet.addEventListener("click", loadTimeout);
    if (saveBtn) {
      saveBtn.addEventListener("click", () => {
        const t = Number(inp.value || 240);
        if (t >= 15 && t <= 600) {
          fetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ timeout: t }),
          }).catch(() => {});
        }
      });
    }
  }

  function boot() {
    initSearch();
    initFolderUpload();
    initBottomTabs();
    initHistoryModal();
    initTemplatesModal();
    initPreviewTools();
    initTimeoutSetting();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();

/* ================= v4.1: REAL BROWSER PREVIEW BAR + SURGICAL PATCH ENGINE ================= */
(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s);
  function App() { return window.FostaApp || {}; }
  function toast(msg, kind) { if (App().toast) App().toast(msg, kind); }
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function currentProject() {
    const el = $("#projectName");
    return (el && el.textContent.trim()) || (App().state && App().state.project) || "demo";
  }

  /* ---- 1. Real Preview Browser Address Bar (Back / Forward / Home / Go) ---- */
  function initBrowserBar() {
    const frame = $("#previewFrame");
    const urlInput = $("#previewUrlInput");
    const btnBack = $("#btnPrevBack");
    const btnFwd = $("#btnPrevFwd");
    const btnHome = $("#btnPrevHome");
    const btnGo = $("#btnPrevGo");
    if (!frame || !urlInput) return;

    function navigateTo(raw) {
      let val = (raw || "").trim().replace(/^\/+/, "");
      if (!val) return;
      if (!val.startsWith("preview/") && !val.startsWith("http://") && !val.startsWith("https://")) {
        const proj = currentProject();
        if (!val.startsWith(proj + "/") && val !== proj && !val.includes("/")) {
          val = proj + "/" + val;
        }
        urlInput.value = val;
        frame.src = "/preview/" + val.split("/").map(encodeURIComponent).join("/") + "?v=" + Date.now();
      } else if (val.startsWith("preview/")) {
        const rel = val.slice("preview/".length);
        urlInput.value = rel;
        frame.src = "/" + val;
      } else {
        frame.src = val;
      }
    }

    if (btnGo) btnGo.addEventListener("click", () => navigateTo(urlInput.value));
    urlInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); navigateTo(urlInput.value); }
    });
    if (btnBack) btnBack.addEventListener("click", () => {
      try { frame.contentWindow.history.back(); } catch (e) { toast("Không thể quay lại"); }
    });
    if (btnFwd) btnFwd.addEventListener("click", () => {
      try { frame.contentWindow.history.forward(); } catch (e) { toast("Không thể tiến tới"); }
    });
    if (btnHome) btnHome.addEventListener("click", () => {
      const proj = currentProject();
      navigateTo(proj + "/");
    });

    // Đồng bộ URL bar mỗi khi user bấm link (<a href="login.php">, submit form...) bên trong Preview!
    frame.addEventListener("load", () => {
      try {
        const loc = frame.contentWindow.location.pathname || "";
        if (loc.startsWith("/preview/")) {
          urlInput.value = decodeURIComponent(loc.slice("/preview/".length));
        } else if (loc.startsWith("/php-proxy/")) {
          urlInput.value = decodeURIComponent(loc.slice("/php-proxy/".length));
        }
      } catch (e) { /* cross-origin safe */ }
    });
  }

  /* ---- 2. Replit-style Surgical Patch Cards (SEARCH / REPLACE) ---- */
  const PATCH_RE = /<<<<<<<\s*SEARCH\r?\n([\s\S]*?)\r?\n=======\r?\n([\s\S]*?)\r?\n>>>>>>>\s*REPLACE/g;

  function renderDiffHtml(searchText, replaceText) {
    const rem = (searchText || "").split("\n").map((l) => '<span class="d-rem">- ' + esc(l) + "</span>").join("");
    const add = (replaceText || "").split("\n").map((l) => '<span class="d-add">+ ' + esc(l) + "</span>").join("");
    return rem + add;
  }

  function resolvePatchPath(rawPath) {
    let p = (rawPath || "").trim().replace(/\\/g, "/").replace(/^\/+/, "");
    const proj = currentProject();
    if (proj && !p.startsWith(proj + "/")) p = proj + "/" + p;
    return p;
  }

  async function applyPatchRequest(card, path, searchText, replaceText) {
    const statusEl = card.querySelector(".vip-patch-status");
    const applyBtn = card.querySelector("[data-patch-apply]");
    const undoBtn = card.querySelector("[data-patch-undo]");
    if (applyBtn) applyBtn.disabled = true;
    if (statusEl) statusEl.textContent = "Đang áp dụng patch vào " + path + "...";
    try {
      const res = await fetch("/api/apply-patch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, search: searchText, replace: replaceText }),
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || "Không áp dụng được patch");
      if (statusEl) {
        statusEl.style.color = "#86efac";
        statusEl.textContent = "✓ Đã sửa đúng dòng " + data.start_line + "–" + data.end_line +
          " (+" + data.added_lines + " / -" + data.removed_lines + " dòng).";
      }
      if (undoBtn && data.backup_id) {
        undoBtn.hidden = false;
        undoBtn.dataset.backupId = String(data.backup_id);
      }
      toast("Đã sửa chính xác file " + path + " (dòng " + data.start_line + ")", "ok");
      if (App().openFile) App().openFile(path);
    } catch (e) {
      if (applyBtn) applyBtn.disabled = false;
      if (statusEl) {
        statusEl.style.color = "#fca5a5";
        statusEl.textContent = "✕ Lỗi: " + e.message;
      }
      toast("Lỗi patch: " + e.message, "bad");
    }
  }

  function enhanceCodeBlockForPatch(codeBlock) {
    if (!codeBlock || codeBlock.dataset.vipPatchChecked) return;
    const raw = codeBlock.textContent || "";
    if (!raw.includes("<<<<<<< SEARCH") || !raw.includes(">>>>>>> REPLACE")) return;
    codeBlock.dataset.vipPatchChecked = "1";

    // Tìm path=... từ header hoặc attribute của code block cha
    const wrap = codeBlock.closest(".code-block, pre") || codeBlock;
    const head = wrap.querySelector(".cb-head, .code-head, .cb-path");
    let rawPath = "";
    if (wrap.dataset && wrap.dataset.path) rawPath = wrap.dataset.path;
    if (!rawPath && head) {
      const m = (head.textContent || "").match(/([A-Za-z0-9_.\-/]+\.[A-Za-z0-9]+)/);
      if (m) rawPath = m[1];
    }
    const path = resolvePatchPath(rawPath);

    let m;
    PATCH_RE.lastIndex = 0;
    const patches = [];
    while ((m = PATCH_RE.exec(raw)) !== null) {
      patches.push({ search: m[1], replace: m[2] });
    }
    if (!patches.length) return;

    const frag = document.createDocumentFragment();
    patches.forEach((p, idx) => {
      const card = document.createElement("div");
      card.className = "vip-patch-card";
      card.innerHTML =
        '<div class="vip-patch-head">' +
          '<span>🔧 <b>Sửa nhanh (Patch ' + (idx + 1) + '):</b> <code>' + esc(path || "(chưa rõ file)") + '</code></span>' +
          '<div style="display:flex;gap:6px">' +
            '<button type="button" class="mini accent" data-patch-apply>⚡ Áp dụng</button>' +
            '<button type="button" class="mini danger" data-patch-undo hidden>↺ Hoàn tác</button>' +
            '<button type="button" class="mini" data-patch-open>Mở file</button>' +
          '</div>' +
        '</div>' +
        '<div class="vip-patch-diff">' + renderDiffHtml(p.search, p.replace) + '</div>' +
        '<div class="vip-patch-status">Sẵn sàng sửa đúng đoạn thay đổi (không ghi đè phần còn lại của file).</div>';

      const applyBtn = card.querySelector("[data-patch-apply]");
      const undoBtn = card.querySelector("[data-patch-undo]");
      const openBtn = card.querySelector("[data-patch-open]");

      applyBtn.addEventListener("click", () => {
        if (!path) { toast("Không xác định được đường dẫn file để sửa", "warn"); return; }
        applyPatchRequest(card, path, p.search, p.replace);
      });
      undoBtn.addEventListener("click", async () => {
        const bid = Number(undoBtn.dataset.backupId || 0);
        if (!bid) return;
        try {
          await fetch("/api/history/restore", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: bid }),
          });
          toast("Đã hoàn tác file " + path, "ok");
          if (App().openFile) App().openFile(path);
        } catch (err) { toast("Lỗi hoàn tác: " + err.message, "bad"); }
      });
      openBtn.addEventListener("click", () => {
        if (path && App().openFile) App().openFile(path);
      });

      frag.appendChild(card);
    });

    wrap.style.display = "none";
    wrap.parentNode.insertBefore(frag, wrap.nextSibling);
  }

  function initPatchObserver() {
    const msgs = $("#messages");
    if (!msgs) return;
    const scan = () => {
      msgs.querySelectorAll("pre code").forEach(enhanceCodeBlockForPatch);
    };
    scan();
    const obs = new MutationObserver(() => {
      clearTimeout(window.__vipPatchScanT);
      window.__vipPatchScanT = setTimeout(scan, 180);
    });
    obs.observe(msgs, { childList: true, subtree: true });
  }

  function bootV41() {
    initBrowserBar();
    initPatchObserver();
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootV41);
  } else {
    bootV41();
  }
})();
