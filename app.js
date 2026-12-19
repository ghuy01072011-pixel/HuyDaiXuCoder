/* ================= FostaCode Studio - app.js ================= */
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  // Cat chuoi theo so ky tu nhung KHONG dut giua 1 cap surrogate UTF-16 (emoji
  // 4-byte nhu 📢 🔊 chiem 2 code unit trong JS). Chuoi .slice(0,n) thuong lam
  // dut mot nua cap, de lai 1 surrogate "mo coi" - khi gui len server va roi
  // forward sang API ngoai, Python se bao loi "'utf-8' codec can't encode
  // character ... surrogates not allowed" va hong ca request.
  function safeSlice(str, maxLen) {
    if (typeof str !== "string" || str.length <= maxLen) return str;
    let end = maxLen;
    const code = str.charCodeAt(end - 1);
    if (code >= 0xd800 && code <= 0xdbff) end -= 1; // lui lai 1 neu dang dut giua cap
    return str.slice(0, end);
  }

  const state = {
    settings: null,
    models: [],
    project: localStorage.getItem("fosta.project") || "demo",
    tree: [],
    tabs: [],
    active: null,
    dirty: {},
    attached: [],
    attachedImages: [],
    chat: [],
    streaming: false,
    userStoppedChat: false,
    abortCtl: null,
    lastRun: null,
    openDirs: new Set(),
    // Mac dinh BAT san (truoc day phai tu bam BAT) - neu nguoi dung da tung tu tat
    // (luu "0") thi van ton trong lua chon do, chi nguoi chua tung dong vao moi mac
    // dinh la BAT.
    autoApply: localStorage.getItem("fosta.autoApply") !== "0",
    autoReadProject: localStorage.getItem("fosta.autoReadProject") !== "0",
    projectContext: null,
    agentRunning: false,
  };
  let agentAbort = false;

  /* ---------------- luu lich su chat (fix: reload trang bi mat het chat) ----------------
     Truoc day state.chat chi nam trong bo nho JS, F5/reload la mat trang, va neu dang
     luc AI tra loi dang (streaming) thi noi dung dang nhan duoc cung bay mat luon, khong
     co cach nao lay lai. Gio moi tin nhan (va ca phan dang go dang stream) duoc luu vao
     localStorage, nen reload/dong tab roi mo lai van con nguyen cuoc tro chuyen. */
  const CHAT_KEY = "fosta.chat.v1";
  const CHAT_DRAFT_KEY = "fosta.chat.draft.v1";
  const CHAT_MAX_MSGS = 300;
  const CHAT_MAX_LEN = 60000;
  let chatSaveTimer = null;

  /* ---------------- lich su cuoc tro chuyen (nhieu cuoc chat rieng biet) ----------------
     CHAT_KEY ("fosta.chat.v1") luon la cuoc tro chuyen DANG MO hien tai. Khi bam "+" (cuoc
     tro chuyen moi) hoac mo lai 1 muc trong Lich su, cuoc dang mo (neu co noi dung) se duoc
     chup lai thanh 1 "session" rieng, luu vao danh sach CHAT_SESSIONS_KEY (chi luu metadata
     nhe: tieu de, du an, thoi gian, so tin nhan) + 1 key rieng CHAT_SESSION_PREFIX+id chua
     toan bo noi dung - de mo Lich su khong phai doc het noi dung moi session cung mot luc. */
  const CHAT_SESSIONS_KEY = "fosta.chat.sessions.v1";
  const CHAT_SESSION_PREFIX = "fosta.chat.session.";
  const CHAT_SESSIONS_MAX = 100;

  function loadSessionsIndex() {
    try {
      const arr = JSON.parse(localStorage.getItem(CHAT_SESSIONS_KEY) || "[]");
      return Array.isArray(arr) ? arr : [];
    } catch (e) {
      return [];
    }
  }

  function saveSessionsIndex(list) {
    try { localStorage.setItem(CHAT_SESSIONS_KEY, JSON.stringify(list)); } catch (e) {}
  }

  function chatSessionTitle(chat) {
    const first = (chat || []).find((m) => m.role === "user");
    const raw = (first && (first.display || first.content) || "").replace(/\s+/g, " ").trim();
    if (!raw) return "Cuoc tro chuyen trong";
    return raw.length > 56 ? raw.slice(0, 56) + "…" : raw;
  }

  // Chup cuoc tro chuyen DANG MO (neu co noi dung) thanh 1 muc Lich su, roi xoa cuoc dang
  // mo di (de goi truoc khi bat dau/mo 1 cuoc khac). Khong lam gi neu chat dang trong.
  function archiveCurrentChatIfAny() {
    if (!state.chat || !state.chat.length) return;
    try {
      const toSave = state.chat.slice(-CHAT_MAX_MSGS).map((m) => ({
        role: m.role,
        content: typeof m.content === "string" ? safeSlice(m.content, CHAT_MAX_LEN) : "",
        display: typeof m.display === "string" ? safeSlice(m.display, CHAT_MAX_LEN) : undefined,
      }));
      const id = "s" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
      localStorage.setItem(CHAT_SESSION_PREFIX + id, JSON.stringify(toSave));
      const list = loadSessionsIndex();
      list.unshift({ id, title: chatSessionTitle(toSave), project: state.project, updatedAt: Date.now(), count: toSave.length });
      // gioi han so session luu lai, xoa bot noi dung cua nhung session cu bi loai ra
      while (list.length > CHAT_SESSIONS_MAX) {
        const old = list.pop();
        try { localStorage.removeItem(CHAT_SESSION_PREFIX + old.id); } catch (e) {}
      }
      saveSessionsIndex(list);
    } catch (e) {
      // het dung luong hoac loi khac - khong lam gian doan thao tac cua nguoi dung
    }
  }

  function timeAgoVi(ts) {
    const s = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (s < 60) return "vua xong";
    const m = Math.floor(s / 60);
    if (m < 60) return m + " phut truoc";
    const h = Math.floor(m / 60);
    if (h < 24) return h + " gio truoc";
    const d = Math.floor(h / 24);
    if (d < 30) return d + " ngay truoc";
    return new Date(ts).toLocaleDateString("vi-VN");
  }

  function renderChatHistoryList() {
    const box = $("#chatHistList");
    if (!box) return;
    const list = loadSessionsIndex();
    if (!list.length) {
      box.innerHTML = '<div class="proj-empty">Chua co cuoc tro chuyen nao duoc luu. Bam "+" o khung chat de bat dau 1 cuoc moi - cuoc hien tai se tu dong luu vao day.</div>';
      return;
    }
    box.innerHTML = "";
    list.forEach((it) => {
      const row = document.createElement("div");
      row.className = "chat-hist-item";
      row.innerHTML =
        '<div class="chat-hist-main"><div class="chat-hist-title">' + esc(it.title || "Cuoc tro chuyen") + '</div>' +
        '<div class="chat-hist-meta">' + esc(it.project || "") + ' · ' + it.count + ' tin nhan · ' + timeAgoVi(it.updatedAt) + '</div></div>' +
        '<button class="chat-hist-del" title="Xoa cuoc tro chuyen nay" data-del-session="' + esc(it.id) + '">✕</button>';
      row.onclick = () => loadChatSession(it.id);
      row.querySelector("[data-del-session]").onclick = (e) => {
        e.stopPropagation();
        if (!confirm("Xoa han cuoc tro chuyen \"" + (it.title || "") + "\"? Khong hoan tac duoc.")) return;
        const cur = loadSessionsIndex().filter((x) => x.id !== it.id);
        saveSessionsIndex(cur);
        try { localStorage.removeItem(CHAT_SESSION_PREFIX + it.id); } catch (err) {}
        renderChatHistoryList();
      };
      box.appendChild(row);
    });
  }

  // Mo lai 1 cuoc tro chuyen da luu: cuoc dang mo (neu co) duoc chup lai vao Lich su
  // truoc, sau do noi dung da luu duoc nap vao man hinh chat hien tai.
  function loadChatSession(id) {
    let arr = null;
    try { arr = JSON.parse(localStorage.getItem(CHAT_SESSION_PREFIX + id) || "null"); } catch (e) {}
    if (!Array.isArray(arr)) { toast("Khong doc duoc cuoc tro chuyen nay", "bad"); return; }
    archiveCurrentChatIfAny();
    clearStreamDraft();
    state.chat = [];
    $("#messages").innerHTML = "";
    arr.forEach((m) => {
      if (!m || (m.role !== "user" && m.role !== "assistant")) return;
      state.chat.push({ role: m.role, content: m.content || "" });
      addMsg(m.role === "user" ? "user" : "bot", renderMarkdown(m.display !== undefined ? m.display : (m.content || "")));
    });
    saveChatToStorage();
    $("#chatHistoryModal").hidden = true;
    toast("Da mo lai cuoc tro chuyen da luu", "ok");
  }

  function saveChatToStorage() {
    try {
      const toSave = state.chat.slice(-CHAT_MAX_MSGS).map((m) => ({
        role: m.role,
        content: typeof m.content === "string" ? safeSlice(m.content, CHAT_MAX_LEN) : "",
        display: typeof m.display === "string" ? safeSlice(m.display, CHAT_MAX_LEN) : undefined,
      }));
      localStorage.setItem(CHAT_KEY, JSON.stringify(toSave));
    } catch (e) {
      // het dung luong hoac loi khac - bo qua, khong duoc lam gian doan chat vi loi luu tru
    }
  }

  function loadChatFromStorage() {
    try {
      const raw = localStorage.getItem(CHAT_KEY);
      if (!raw) return;
      const arr = JSON.parse(raw);
      if (!Array.isArray(arr) || !arr.length) return;
      $("#messages").innerHTML = "";
      arr.forEach((m) => {
        if (!m || (m.role !== "user" && m.role !== "assistant")) return;
        state.chat.push({ role: m.role, content: m.content || "" });
        const html = renderMarkdown(m.display !== undefined ? m.display : (m.content || ""));
        addMsg(m.role === "user" ? "user" : "bot", html);
      });
    } catch (e) {
      // lich su chat bi hong - bo qua, giu lai man hinh chao mac dinh
    }
  }

  // Trong luc AI dang stream cau tra loi, luu tam phan da nhan duoc (debounce nhe) de
  // neu trang bi reload/dong giua chung thi mo lai van thay duoc phan do, khong mat trang.
  // Debounce kieu "trailing": moi lan goi chi cap nhat gia tri moi nhat, timer chi dung
  // de gioi han tan suat ghi localStorage, khong lam mat du lieu moi nhat khi no chay.
  let chatSaveLatest = null;
  function saveStreamDraft(text) {
    chatSaveLatest = text;
    if (chatSaveTimer) return;
    chatSaveTimer = setTimeout(() => {
      chatSaveTimer = null;
      const t = chatSaveLatest;
      try {
        if (t) localStorage.setItem(CHAT_DRAFT_KEY, JSON.stringify({ text: t, ts: Date.now() }));
        else localStorage.removeItem(CHAT_DRAFT_KEY);
      } catch (e) {}
    }, 700);
  }

  function clearStreamDraft() {
    try { localStorage.removeItem(CHAT_DRAFT_KEY); } catch (e) {}
  }

  // Neu lan truoc trang bi dong/reload dung luc AI dang viet do, phan da nhan duoc van
  // con luu lai (saveStreamDraft) - hien no ra thay vi de mat trang va danh dau ro la
  // cau tra loi bi ngat giua chung.
  function restoreChatDraftIfAny() {
    try {
      const raw = localStorage.getItem(CHAT_DRAFT_KEY);
      if (!raw) return;
      localStorage.removeItem(CHAT_DRAFT_KEY);
      const d = JSON.parse(raw);
      if (!d || !d.text) return;
      const html = renderMarkdown(d.text) +
        '<p class="hint" style="margin-top:6px">⚠️ Cau tra loi nay bi ngat giua chung (do tai lai trang hoac mat ket noi mang). ' +
        'Day la phan AI da viet duoc truoc khi ngat - ban co the hoi lai de AI viet tiep.</p>';
      const bub = addMsg("bot", html);
      bindBubble(bub);
      state.chat.push({ role: "assistant", content: d.text });
      saveChatToStorage();
    } catch (e) {}
  }

  let editor = null;

  /* ---------------- helpers ---------------- */
  function toast(msg, kind) {
    const box = $("#toasts");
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

  function esc(s) {
    return (s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function fmtSize(n) {
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
    return (n / 1048576).toFixed(1) + " MB";
  }

  const VENDOR_LABEL = { openai: "GPT", anthropic: "CL", google: "G", meta: "M", other: "AI" };
  const VENDOR_COLOR = { openai: "#5ee0a0", anthropic: "#e8a06a", google: "#7fb0ff", meta: "#7cc6ff", other: "#9aa7b8" };

  /* ---------------- settings / models ---------------- */
  function applySettings(s) {
    state.settings = s;
    state.models = s.models || [];
    $("#ver").textContent = "v" + (state.version || "1.0.0");
    const cur = state.models.find((m) => m.id === s.model) || state.models[0];
    if (cur) {
      $("#modelName").textContent = cur.label || cur.id;
      $("#modelTag").textContent = cur.tag || "";
      $("#modelDot").style.background = VENDOR_COLOR[cur.vendor] || VENDOR_COLOR.other;
      $("#modelDot").style.color = VENDOR_COLOR[cur.vendor] || VENDOR_COLOR.other;
    } else {
      $("#modelName").textContent = s.model || "chua chon model";
    }
    renderModelMenu();
    renderModelsEdit();
  }

  function renderModelMenu() {
    const menu = $("#modelMenu");
    const cur = state.settings && state.settings.model;
    menu.innerHTML = "";
    (state.models || []).forEach((m) => {
      const row = document.createElement("div");
      row.className = "model-item" + (m.id === cur ? " active" : "");
      const v = m.vendor || "other";
      row.innerHTML =
        '<div class="mi-logo ' + v + '">' + (VENDOR_LABEL[v] || "AI") + '</div>' +
        '<div class="mi-body"><div class="mi-name">' + esc(m.label || m.id) +
        (m.tag ? ' <span class="tag">' + esc(m.tag) + '</span>' : "") + '</div>' +
        '<div class="mi-note">' + esc(m.note || m.id) + '</div></div>' +
        '<div class="mi-check">' + (m.id === cur ? "✓" : "") + '</div>';
      row.onclick = async () => {
        menu.classList.remove("open");
        try {
          const r = await api("/api/settings", { model: m.id });
          applySettings(r.settings);
          toast("Da chon model " + (m.label || m.id), "ok");
        } catch (e) { toast(e.message, "bad"); }
      };
      menu.appendChild(row);
    });
    if (!state.models.length) menu.innerHTML = '<div class="mi-note" style="padding:12px">Chua co model. Mo Cai dat de them.</div>';
  }

  function renderModelsEdit() {
    const box = $("#modelsEdit");
    if (!box) return;
    box.innerHTML = "";
    (state.models || []).forEach((m, i) => {
      const row = document.createElement("div");
      row.className = "model-row";
      row.innerHTML =
        '<input value="' + esc(m.id) + '" data-k="id" placeholder="id">' +
        '<input value="' + esc(m.tag || "") + '" data-k="tag" placeholder="x1">' +
        '<input value="' + esc(m.note || "") + '" data-k="note" placeholder="mo ta">' +
        '<button class="mini" title="Xoa">✕</button>';
      row.querySelector("button").onclick = () => {
        state.models.splice(i, 1);
        renderModelsEdit();
      };
      row.querySelectorAll("input").forEach((inp) => {
        inp.oninput = () => {
          const k = inp.dataset.k;
          state.models[i][k] = inp.value;
          if (k === "id") {
            state.models[i].label = inp.value;
            state.models[i].vendor = guessVendor(inp.value);
          }
        };
      });
      box.appendChild(row);
    });
    if (!state.models.length) box.innerHTML = '<p class="hint">Chua co model nao.</p>';
  }

  function guessVendor(id) {
    const m = (id || "").toLowerCase();
    if (m.includes("claude") || m.includes("anthropic")) return "anthropic";
    if (m.includes("gemini") || m.includes("google")) return "google";
    if (m.includes("llama") || m.includes("meta")) return "meta";
    if (m.includes("gpt") || m.includes("codex") || m.includes("o1") || m.includes("o3")) return "openai";
    return "other";
  }

  /* ---------------- tree ---------------- */
  async function refreshTree() {
    try {
      const r = await api("/api/tree?path=" + encodeURIComponent(state.project));
      state.tree = r.items || [];
      renderTree();
    } catch (e) {
      toast("Khong doc duoc cay thu muc: " + e.message, "bad");
    }
  }

  function renderTree() {
    const box = $("#tree");
    box.innerHTML = "";
    const rootRow = document.createElement("div");
    rootRow.className = "tree-row open";
    rootRow.dataset.path = state.project;
    rootRow.dataset.type = "dir";
    rootRow.innerHTML = '<span class="caret">▶</span>' + iconHtml(state.project, true, true) + '<span class="nm">' + esc(state.project) + '</span>';
    box.appendChild(rootRow);
    const wrap = document.createElement("div");
    wrap.className = "tree-children";
    state.tree.forEach((n) => wrap.appendChild(nodeEl(n, 0)));
    box.appendChild(wrap);
  }

  function nodeEl(node, depth) {
    const frag = document.createDocumentFragment();
    const row = document.createElement("div");
    row.className = "tree-row";
    row.dataset.path = node.path;
    row.dataset.type = node.type === "dir" ? "dir" : "file";
    const isDir = node.type === "dir";
    const open = state.openDirs.has(node.path);
    if (isDir && open) row.classList.add("open");
    if (node.path === state.active) row.classList.add("sel");

    row.innerHTML =
      '<span class="caret">' + (isDir ? "▶" : "") + '</span>' +
      iconHtml(node.name, isDir, open) +
      '<span class="nm">' + esc(node.name) + '</span>' +
      (state.dirty[node.path] ? '<span class="dot"></span>' : "");

    row.onclick = () => {
      if (isDir) {
        if (state.openDirs.has(node.path)) state.openDirs.delete(node.path);
        else state.openDirs.add(node.path);
        renderTree();
      } else {
        openFile(node.path);
      }
    };
    row.oncontextmenu = (e) => {
      e.preventDefault();
      showCtx(e.clientX, e.clientY, node);
    };
    frag.appendChild(row);

    if (isDir && open && node.children) {
      const kids = document.createElement("div");
      kids.className = "tree-children";
      node.children.forEach((c) => kids.appendChild(nodeEl(c, depth + 1)));
      frag.appendChild(kids);
    }
    return frag;
  }

  // icon ve bang CSS thuan (khong dung emoji) - tra ve {cls,label} theo phan mo rong
  function fileIconInfo(name) {
    const ext = (name.split(".").pop() || "").toLowerCase();
    const map = {
      py: ["ico-py", "PY"], pyw: ["ico-py", "PY"],
      js: ["ico-js", "JS"], mjs: ["ico-js", "JS"], cjs: ["ico-js", "JS"], jsx: ["ico-js", "JSX"],
      ts: ["ico-ts", "TS"], tsx: ["ico-ts", "TSX"],
      php: ["ico-php", "PHP"], phtml: ["ico-php", "PHP"],
      html: ["ico-html", "HT"], htm: ["ico-html", "HT"], vue: ["ico-html", "VUE"], svelte: ["ico-html", "SV"],
      css: ["ico-css", "CSS"], scss: ["ico-css", "CSS"], less: ["ico-css", "CSS"],
      json: ["ico-json", "{}"], md: ["ico-md", "MD"], txt: ["ico-md", "TXT"],
      sql: ["ico-sql", "DB"], sh: ["ico-sh", "SH"], bash: ["ico-sh", "SH"], zsh: ["ico-sh", "SH"],
      png: ["ico-img", "IMG"], jpg: ["ico-img", "IMG"], jpeg: ["ico-img", "IMG"], gif: ["ico-img", "IMG"],
      svg: ["ico-img", "SVG"], webp: ["ico-img", "IMG"],
      zip: ["ico-zip", "ZIP"], yml: ["ico-yml", "YML"], yaml: ["ico-yml", "YML"], xml: ["ico-xml", "XML"],
    };
    const hit = map[ext];
    return hit ? { cls: hit[0], label: hit[1] } : { cls: "ico-generic", label: "" };
  }

  function iconHtml(name, isDir, open) {
    if (isDir) return '<span class="ico-wrap"><span class="ico-folder' + (open ? " open" : "") + '"></span></span>';
    const info = fileIconInfo(name);
    return '<span class="ico-wrap"><span class="ico-file ' + info.cls + '" data-label="' + info.label + '"></span></span>';
  }

  /* ---------------- editor / tabs ---------------- */
  function initEditor() {
    editor = CodeMirror($("#editor"), {
      value: "",
      mode: "python",
      theme: "default",
      lineNumbers: true,
      indentUnit: 4,
      tabSize: 4,
      indentWithTabs: false,
      lineWrapping: false,
      autoCloseBrackets: true,
      matchBrackets: true,
      styleActiveLine: true,
      viewportMargin: 40,
      extraKeys: {
        "Ctrl-S": () => saveFile(),
        "Cmd-S": () => saveFile(),
        "Ctrl-Enter": () => runFile(),
        "Cmd-Enter": () => runFile(),
        Tab: (cm) => {
          if (cm.somethingSelected()) cm.indentSelection("add");
          else cm.replaceSelection("    ", "end");
        },
      },
    });
    editor.on("change", () => {
      if (!state.active) return;
      state.dirty[state.active] = true;
      renderTabs();
      const t = state.tabs.find((x) => x.path === state.active);
      if (t) t.content = editor.getValue();
      updateSaveIndicator();
      clearTimeout(autoSaveTimer);
      autoSaveTimer = setTimeout(() => {
        if (state.active && state.dirty[state.active]) saveFile(true);
      }, 1500);
    });
  }

  function renderTabs() {
    const box = $("#tabs");
    box.innerHTML = "";
    state.tabs.forEach((t) => {
      const el = document.createElement("div");
      el.className = "tab" + (t.path === state.active ? " active" : "");
      el.innerHTML =
        '<span>' + esc(t.path.split("/").pop()) + '</span>' +
        (state.dirty[t.path] ? '<span class="dirty"></span>' : "") +
        '<span class="x">✕</span>';
      el.onclick = (e) => {
        if (e.target.classList.contains("x")) return closeTab(t.path);
        showTab(t.path);
      };
      el.oncontextmenu = (e) => {
        e.preventDefault();
        showCtx(e.clientX, e.clientY, { path: t.path, name: t.path.split("/").pop(), type: "file" });
      };
      el.title = t.path;
      box.appendChild(el);
    });
    updateSaveIndicator();
  }

  async function openFile(path) {
    const existing = state.tabs.find((t) => t.path === path);
    if (existing) return showTab(path);
    try {
      const r = await api("/api/file?path=" + encodeURIComponent(path));
      if (r.binary) {
        toast("File nhi phan, khong mo trong editor", "warn");
        return;
      }
      state.tabs.push({ path: r.path, content: r.content, lang: r.lang || "null" });
      state.dirty[path] = false;
      showTab(path);
    } catch (e) {
      toast(e.message, "bad");
    }
  }

  function showTab(path) {
    const t = state.tabs.find((x) => x.path === path);
    if (!t) return;
    state.active = path;
    $("#emptyState").hidden = true;
    editor.setOption("mode", t.lang || "null");
    editor.setValue(t.content || "");
    editor.clearHistory();
    state.dirty[path] = false;
    renderTabs();
    renderTree();
    $$(".tree-row").forEach((r) => r.classList.toggle("sel", r.dataset.path === path));
    setTimeout(() => editor.refresh(), 30);
    updateCtxPills();
  }

  function closeTab(path) {
    const idx = state.tabs.findIndex((t) => t.path === path);
    if (idx < 0) return;
    const wasActive = state.active === path;
    state.tabs.splice(idx, 1);
    delete state.dirty[path];
    if (wasActive) {
      if (state.tabs.length) showTab(state.tabs[Math.max(0, idx - 1)].path);
      else {
        state.active = null;
        editor.setValue("");
        $("#emptyState").hidden = false;
        renderTabs();
        renderTree();
        updateCtxPills();
      }
    } else {
      renderTabs();
    }
  }

  let autoSaveTimer = null;
  function updateSaveIndicator() {
    const stEl = $("#saveState");
    const btnAll = $("#btnSaveAll");
    const dirtyPaths = Object.keys(state.dirty).filter((p) => state.dirty[p]);
    if (btnAll) {
      btnAll.hidden = dirtyPaths.length < 2;
      if (dirtyPaths.length >= 2) btnAll.textContent = "💾 Luu het (" + dirtyPaths.length + ")";
    }
    if (!stEl) return;
    if (!state.active) {
      stEl.textContent = "";
      stEl.className = "save-state";
    } else if (state.dirty[state.active]) {
      stEl.textContent = "● Chua luu";
      stEl.className = "save-state dirty";
    } else {
      stEl.textContent = "✓ Da luu";
      stEl.className = "save-state saved";
    }
  }

  async function saveFile(silent) {
    if (!state.active) {
      if (!silent) toast("Chua mo file nao", "warn");
      return;
    }
    try {
      const content = editor.getValue();
      await api("/api/file", { path: state.active, content: content });
      const curTab = state.tabs.find((x) => x.path === state.active);
      if (curTab) curTab.content = content;
      state.dirty[state.active] = false;
      renderTabs();
      renderTree();
      updateSaveIndicator();
      if (!silent) toast("Da luu " + state.active.split("/").pop(), "ok");
    } catch (e) {
      if (!silent) toast("Luu loi: " + e.message, "bad");
    }
  }

  async function saveAllFiles() {
    const dirtyTabs = state.tabs.filter((t) => state.dirty[t.path]);
    if (!dirtyTabs.length) return toast("Tat ca file deu da duoc luu", "ok");
    try {
      const files = dirtyTabs.map((t) => ({
        path: t.path,
        content: t.path === state.active ? editor.getValue() : t.content,
      }));
      await api("/api/files-batch", { files: files });
      dirtyTabs.forEach((t) => {
        if (t.path === state.active) t.content = editor.getValue();
        state.dirty[t.path] = false;
      });
      renderTabs();
      renderTree();
      updateSaveIndicator();
      toast("Da luu " + dirtyTabs.length + " file!", "ok");
    } catch (e) {
      toast("Luu tat ca loi: " + e.message, "bad");
    }
  }

  /* ---------------- run ---------------- */
  async function runFile() {
    if (!state.active) return toast("Mo 1 file truoc da", "warn");
    if (state.dirty[state.active]) await saveFile();
    setTerm('<span class="cmd">$ dang chay ' + esc(state.active) + '</span>\n');
    $("#termStatus").textContent = "dang chay...";
    $("#termStatus").className = "status-pill";
    $("#btnRun").disabled = true;
    try {
      const r = await api("/api/run", { path: state.active, timeout: 25 });
      const res = r.result;
      state.lastRun = res;
      const cls = res.ok ? "ok" : "bad";
      setTerm(
        '<span class="cmd">$ ' + esc(res.cmd) + '</span>\n' +
        (res.output ? esc(res.output) : '<span class="dim">(khong co output)</span>') +
        '\n<span class="' + cls + '">' + (res.ok ? "✔ xong (exit 0)" : "✘ loi (exit " + res.code + ")") + '</span>'
      );
      $("#termStatus").textContent = res.ok ? "thanh cong" : "co loi";
      $("#termStatus").className = "status-pill " + (res.ok ? "ok" : "err");
      showFixButton(!res.ok);
      if (!res.ok) toast("Code chay loi roi - bam 'Sua loi nay' de AI sua", "warn");
    } catch (e) {
      setTerm('<span class="bad">' + esc(e.message) + '</span>');
      $("#termStatus").textContent = "loi";
      $("#termStatus").className = "status-pill err";
    } finally {
      $("#btnRun").disabled = false;
    }
  }

  function setTerm(html) {
    $("#termBody").innerHTML = html;
    $("#termBody").scrollTop = 0;
  }

  /* ---------------- chay web (preview that, khong qua terminal) ---------------- */
  function findHtmlInTree(nodes, preferIndex) {
    let anyHtml = null;
    for (const n of (nodes || [])) {
      if (n.type === "file" && /\.(html?)$/i.test(n.name)) {
        if (preferIndex && n.name.toLowerCase() === "index.html") return n.path;
        if (!anyHtml) anyHtml = n.path;
      }
    }
    for (const n of (nodes || [])) {
      if (n.type === "dir") {
        const found = findHtmlInTree(n.children, preferIndex);
        if (found && preferIndex && found.toLowerCase().endsWith("/index.html")) return found;
        if (found && !anyHtml) anyHtml = found;
      }
    }
    return anyHtml;
  }

  function findPhpInTree(nodes, preferIndex) {
    let anyPhp = null;
    for (const n of (nodes || [])) {
      if (n.type === "file" && /\.(php|phtml)$/i.test(n.name)) {
        if (preferIndex && n.name.toLowerCase() === "index.php") return n.path;
        if (!anyPhp) anyPhp = n.path;
      }
    }
    for (const n of (nodes || [])) {
      if (n.type === "dir") {
        const found = findPhpInTree(n.children, preferIndex);
        if (found && preferIndex && found.toLowerCase().endsWith("/index.php")) return found;
        if (found && !anyPhp) anyPhp = found;
      }
    }
    return anyPhp;
  }

  async function runWeb() {
    let target = null;
    // v4.1 FIX: Uu tien MO DUNG FILE dang chon (ke ca login.php, register.php, client/index.php...) thay vi ep ve index.html!
    if (state.active && /\.(html?|php|phtml)$/i.test(state.active)) target = state.active;
    if (!target) target = findHtmlInTree(state.tree, true) || findPhpInTree(state.tree, true);
    if (!target) { toast("Du an nay chua co file .html hoac .php nao de preview", "warn"); return; }
    if (state.dirty[target]) {
      const t = state.tabs.find((x) => x.path === target);
      if (t) { try { await api("/api/file", { path: target, content: t.content }); state.dirty[target] = false; } catch (e) { toast("Khong luu duoc file truoc preview: " + e.message, "bad"); return; } }
    }
    const url = "/preview/" + target.split("/").map(encodeURIComponent).join("/") + "?v=" + Date.now();
    const frame = document.getElementById("previewFrame");
    const modal = document.getElementById("previewModal");
    const urlBar = document.getElementById("previewUrlInput");
    if (urlBar) urlBar.value = target;
    if (frame && modal) {
      frame.src = url;
      modal.hidden = false;
      frame.dataset.currentTarget = target;
    } else {
      window.open(url, "_blank", "noopener");
    }
    toast("Dang preview: " + target, "ok");
  }

  /* ---------------- danh muc (category) ---------------- */
  const CAT_LABEL = { web: "WEB", python: "PYTHON", php: "PHP", node: "NODE/JS", sql: "SQL", other: "KHAC" };

  function renderCatPill(meta) {
    const pill = $("#projectCat");
    if (!meta || !meta.primary) { pill.hidden = true; return; }
    pill.hidden = false;
    pill.className = "cat-pill cat-" + meta.primary;
    pill.textContent = CAT_LABEL[meta.primary] || meta.primary.toUpperCase();
    pill.title = (meta.tags || []).map((t) => CAT_LABEL[t] || t).join(" + ") + " · " + (meta.file_count || 0) + " file";
  }

  async function refreshProjectCategory() {
    try {
      const r = await api("/api/project", { name: state.project });
      renderCatPill(r);
    } catch (e) { /* khong chan luong chinh neu loi */ }
  }

  /* ---------------- modal danh muc du an ---------------- */
  async function openProjectsModal() {
    $("#newProjName").value = "";
    $("#projectsModal").hidden = false;
    await renderProjectGroups();
    setTimeout(() => $("#newProjName").focus(), 40);
  }

  async function renderProjectGroups() {
    const box = $("#projGroups");
    box.innerHTML = '<p class="proj-empty">Dang tai danh muc...</p>';
    let items = [];
    try {
      const r = await api("/api/projects");
      items = r.items || [];
    } catch (e) {
      box.innerHTML = '<p class="proj-empty">Khong tai duoc danh sach du an.</p>';
      return;
    }
    if (!items.length) {
      box.innerHTML = '<p class="proj-empty">Chua co du an nao. Tao moi hoac nhap ZIP ben tren.</p>';
      return;
    }
    const order = ["web", "python", "php", "node", "sql", "other"];
    const groups = {};
    items.forEach((p) => { (groups[p.primary] = groups[p.primary] || []).push(p); });

    box.innerHTML = "";
    order.filter((k) => groups[k] && groups[k].length).forEach((key) => {
      const sec = document.createElement("div");
      sec.innerHTML =
        '<div class="proj-group-head"><span class="dot cat-' + key + '"></span>' +
        esc(CAT_LABEL[key] || key.toUpperCase()) + ' &middot; ' + groups[key].length + ' du an</div>';
      const grid = document.createElement("div");
      grid.className = "proj-grid";
      groups[key].forEach((p) => {
        const card = document.createElement("div");
        card.className = "proj-card" + (p.name === state.project ? " active" : "");
        card.innerHTML =
          '<div class="proj-card-top">' + iconHtml(p.name, true, false) +
          '<span class="proj-card-name">' + esc(p.name) + '</span></div>' +
          '<div class="proj-card-meta">' + p.file_count + ' file' + (p.has_index_html ? " · co index.html" : "") + '</div>' +
          '<button class="proj-card-del" title="Xoa du an nay" data-del-project="' + esc(p.name) + '">✕</button>';
        card.onclick = () => { $("#projectsModal").hidden = true; switchProject(p.name); };
        card.querySelector("[data-del-project]").onclick = (e) => {
          e.stopPropagation();
          deleteProject(p.name, items.length);
        };
        grid.appendChild(card);
      });
      sec.appendChild(grid);
      box.appendChild(sec);
    });
  }

  // Xoa han 1 du an (xoa ca thu muc tren dia, khong hoan tac duoc) - khac voi xoa
  // 1 file/thu muc *ben trong* du an (deleteNode).
  async function deleteProject(name, totalCount) {
    if (totalCount <= 1) {
      toast("Khong the xoa du an duy nhat con lai", "warn");
      return;
    }
    if (!confirm("Xoa han du an \"" + name + "\"? Toan bo file trong du an nay se bi xoa vinh vien, khong hoan tac duoc.")) return;
    try {
      await api("/api/project-delete", { name: name });
      toast("Da xoa du an \"" + name + "\"", "ok");
      if (name === state.project) {
        const r = await api("/api/projects");
        const items = r.items || [];
        const next = items.find((p) => p.name !== name);
        if (next) await switchProject(next.name);
      }
      await renderProjectGroups();
    } catch (e) {
      toast("Xoa du an loi: " + e.message, "bad");
    }
  }

  // intoCurrent=true -> che do "sua source": giai nen DE THANG vao du an dang mo
  // (ghi de file trung duong dan, giu nguyen file khac) thay vi tao du an moi.
  async function importZipFile(file, intoCurrent) {
    if (!file) return;
    toast("Dang giai nen va phan tich " + file.name + "...", "");
    try {
      let url = "/api/import-zip?";
      if (intoCurrent) {
        url += "into=" + encodeURIComponent(state.project);
      } else {
        const nameHint = file.name.replace(/\.zip$/i, "");
        url += "name=" + encodeURIComponent(nameHint);
      }
      const res = await fetch(url, { method: "POST", body: file });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || "Giai nen that bai");
      if (data.mode === "edit") {
        toast("Da giai nen de vao du an \"" + data.project + "\" (" + data.extracted +
          " file - che do sua source)", "ok");
        await afterFilesWritten(data.files || []);
      } else {
        toast("Da tao du an \"" + data.project + "\" (" + data.extracted + " file - danh muc " +
          (CAT_LABEL[data.primary] || data.primary) + ")", "ok");
        $("#projectsModal").hidden = true;
        await switchProject(data.project);
        await renderProjectGroups();
      }
    } catch (e) {
      toast("Nhap ZIP loi: " + e.message, "bad");
    }
  }

  /* ---------------- chon che do khi nhap ZIP: tao du an moi / sua source du an dang mo ---------------- */
  let pendingZipFile = null;
  function openZipModeModal(file) {
    if (!file) return;
    pendingZipFile = file;
    $("#zipModeFileName").textContent = file.name;
    $("#zipModeCurrentName").textContent = state.project;
    $("#zipModeModal").hidden = false;
  }

  let fixBtn = null;
  function showFixButton(show) {
    if (!fixBtn) {
      fixBtn = document.createElement("button");
      fixBtn.className = "mini";
      fixBtn.textContent = "Sua loi nay";
      fixBtn.onclick = fixWithAI;
      $(".term-actions").insertBefore(fixBtn, $("#btnClearTerm"));
    }
    fixBtn.style.display = show ? "" : "none";
  }

  function fixWithAI() {
    if (!state.active || !state.lastRun) return;
    const code = editor.getValue();
    const msg =
      "File `" + state.active + "` chay bi loi. Day la code:\n```\n" + code + "\n```\n\n" +
      "Output loi:\n```\n" + (state.lastRun.output || "(khong co)") + "\n```\n\n" +
      "Hay tim nguyen nhan va tra ve code da sua hoan chinh (giu nguyen cau truc), giai thich ngan gon.";
    $("#input").value = msg;
    autoGrow();
    send();
  }

  /* ---------------- chat ---------------- */
  function normalizeProjectPath(rawPath) {
    if (!rawPath) return null;
    let s = String(rawPath).trim().replace(/^["'`]+|["'`]+$/g, "").replace(/\\/g, "/");
    s = s.replace(/^\.\/+/, "").replace(/^\/+/, "");
    if (!s || s.includes("..")) return null;
    const proj = (state.project || "").trim();
    if (proj && s !== proj && !s.startsWith(proj + "/")) {
      return proj + "/" + s;
    }
    return s;
  }

  function looksLikeFilePath(tok) {
    if (!tok) return false;
    const s = tok.trim().replace(/^["'`]+|["'`]+$/g, "");
    if (!s || s.length > 180 || /[<>|*?]/.test(s)) return false;
    if (/^[a-z]+:$/i.test(s)) return false;
    return /\/[\w.-]+\.[a-zA-Z0-9]{1,10}$/.test(s) || /^[\w.-]+\.[a-zA-Z0-9]{1,10}$/.test(s);
  }

  function parseFenceInfo(info) {
    info = (info || "").trim();
    const pm = info.match(/(?:path|file|filename)\s*=\s*["']?([^"'\s]+)["']?/i);
    if (pm) {
      const lang = (info.split(/\s+/)[0] || "").replace(/^(?:path|file|filename)=.*/i, "");
      return { lang: lang, path: normalizeProjectPath(pm[1]) };
    }
    // Hỗ trợ ```html:index.html hoặc ```js:src/app.js
    const colon = info.match(/^([a-zA-Z0-9+#_-]+):([^\s"'`]+)$/);
    if (colon && looksLikeFilePath(colon[2])) {
      return { lang: colon[1], path: normalizeProjectPath(colon[2]) };
    }
    // Hỗ trợ ```html index.html hoặc ```css css/style.css
    const parts = info.split(/\s+/).filter(Boolean);
    if (parts.length >= 2 && looksLikeFilePath(parts[1])) {
      return { lang: parts[0], path: normalizeProjectPath(parts[1]) };
    }
    if (parts.length === 1 && looksLikeFilePath(parts[0])) {
      return { lang: "", path: normalizeProjectPath(parts[0]) };
    }
    return { lang: parts[0] || "", path: null };
  }

  function inferPathFromPrecedingText(text, fenceStart) {
    const before = (text || "").slice(Math.max(0, fenceStart - 220), fenceStart);
    const lines = before.split("\n").map((l) => l.trim()).filter(Boolean);
    if (!lines.length) return null;
    const last = lines[lines.length - 1];
    // Các dạng phổ biến: **index.html**, ### css/style.css, File: js/app.js, `app.js`:
    const m = last.match(/^(?:#{1,4}\s+|\*\*|`|[-*]\s+|(?:file|duong\s*dan|path)\s*:\s*)?[`*]*((?:[\w.-]+\/)*[\w.-]+\.[a-zA-Z0-9]{1,10})[`*]*:?$/i);
    if (m && looksLikeFilePath(m[1])) {
      return normalizeProjectPath(m[1]);
    }
    return null;
  }

  // Quet code fence AN TOAN: 1 dong chi gom backtick (3+) + khoang trang CHI
  // duoc coi la DONG fence khi so backtick >= fence dang MO. Nho vay 1 file
  // (vd README.md) co the tu chua vi du code dung ``` ben trong ma khong bi
  // hieu nham la ket thuc file som - mien la file do duoc AI boc ngoai bang
  // fence DAI HON (vd ```` 4 dau). Truoc day dung regex khong tham (greedy
  // toi thieu) nen gap vi du code long la cat dut noi dung ngay tai do -> file
  // bi coi la chua xong -> AI/agent duoc yeu cau viet lai/viet tiep VO HAN,
  // day la nguyen nhan chinh khien du an "viet mai khong xong".
  function scanFences(text) {
    const src = (text || "").replace(/\r\n/g, "\n");
    const lines = src.split("\n");
    const lineStart = [];
    let off = 0;
    for (let i = 0; i < lines.length; i++) { lineStart.push(off); off += lines[i].length + 1; }
    const blocks = [];
    let open = null;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (open) {
        const close = /^(`{3,})[ \t]*$/.exec(line);
        if (close && close[1].length >= open.len) {
          blocks.push({
            info: open.info,
            code: lines.slice(open.bodyStart, i).join("\n"),
            matchStart: lineStart[open.openLine],
            matchEnd: lineStart[i] + line.length,
          });
          open = null;
        }
        continue;
      }
      const start = /^(`{3,})(.*)$/.exec(line);
      if (start) open = { len: start[1].length, info: start[2], bodyStart: i + 1, openLine: i };
    }
    return { text: src, blocks: blocks, openFence: open };
  }

  function renderMarkdown(text) {
    const parts = [];
    const scan = scanFences(text);
    const rest = scan.text;
    let last = 0;
    for (const b of scan.blocks) {
      if (b.matchStart > last) parts.push({ t: "text", v: rest.slice(last, b.matchStart) });
      const info = parseFenceInfo(b.info);
      const finalPath = info.path || inferPathFromPrecedingText(rest, b.matchStart);
      parts.push({ t: "code", lang: info.lang, path: finalPath, v: b.code });
      last = b.matchEnd;
    }
    if (last < rest.length) parts.push({ t: "text", v: rest.slice(last) });

    return parts.map((p) => (p.t === "code" ? renderCodeBlock(p) : renderTextBlock(p.v))).join("");
  }

  // Khoi code dai hon nguong nay se duoc THU GON mac dinh (chi hien 1 dong
  // tieu de + nut "Xem ma"), giong kieu Claude Code hien thi gon cac thay doi
  // file thay vi phoi nguyen khoi code dai ra chat - vua do mat, vua do lag.
  const CODE_COLLAPSE_LINES = 35;

  function renderCodeBlock(p) {
    const id = "cb" + Math.random().toString(36).slice(2, 8);
    const label = p.path ? p.path : (p.lang || "code");
    const codeText = p.v.replace(/\n$/, "");
    const lineCount = codeText ? codeText.split("\n").length : 0;
    const collapsible = lineCount > CODE_COLLAPSE_LINES;
    const actions = p.path
      ? ('<button data-copy="' + id + '">Copy</button>' +
         '<button data-writepath="' + id + '" data-path="' + esc(p.path) + '">&#128190; Ghi vao file</button>')
      : ('<button data-copy="' + id + '">Copy</button>' +
         '<button data-apply="' + id + '">Ap dung</button>');
    const toggleLabelShow = "&#128065; Xem full code (" + lineCount + " dong)";
    const toggleLabelHide = "&#128065; Thu gon";
    const toggleBtn = collapsible
      ? ('<button data-toggle-code="' + id + '" data-show="' + toggleLabelShow + '" data-hide="' + toggleLabelHide + '">' +
         toggleLabelShow + "</button>")
      : "";
    const hiddenAttr = collapsible ? " hidden" : "";
    const note = collapsible ? ' <i class="dim">(da thu gon)</i>' : "";
    return '<div class="pre-head"><span>' + esc(label) + note + '</span><span class="pre-actions">' +
      toggleBtn + actions + '</span></div>' +
      '<pre' + hiddenAttr + ' data-codewrap="' + id + '"><code id="' + id + '">' + esc(codeText) + '</code></pre>';
  }

  function renderTextBlock(t) {
    let s = esc(t);
    s = s.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
    s = s.replace(/(^|\n)### (.+)/g, "$1<div class='h'>$2</div>");
    s = s.replace(/(^|\n)## (.+)/g, "$1<div class='h'>$2</div>");
    const lines = s.split("\n");
    let html = "", inList = false;
    lines.forEach((ln) => {
      const li = ln.match(/^\s*[-*]\s+(.*)$/);
      const oli = ln.match(/^\s*\d+[.)]\s+(.*)$/);
      if (li || oli) {
        if (!inList) { html += "<ul>"; inList = true; }
        html += "<li>" + (li ? li[1] : oli[1]) + "</li>";
      } else {
        if (inList) { html += "</ul>"; inList = false; }
        if (ln.trim()) html += "<p>" + ln + "</p>";
      }
    });
    if (inList) html += "</ul>";
    return html;
  }

  function addMsg(role, html, raw) {
    const wrap = document.createElement("div");
    wrap.className = "msg " + role;
    const av = document.createElement("div");
    av.className = "avatar " + (role === "user" ? "user" : "bot");
    av.textContent = role === "user" ? "YOU" : "AI";
    const bub = document.createElement("div");
    bub.className = "bubble";
    bub.innerHTML = html;
    if (role === "user") bub.querySelectorAll(".pre-actions").forEach((x) => x.remove());
    if (raw !== undefined) bub.dataset.raw = raw;
    wrap.appendChild(av);
    wrap.appendChild(bub);
    $("#messages").appendChild(wrap);
    $("#messages").scrollTop = $("#messages").scrollHeight;
    bindBubble(bub);
    return bub;
  }

  function bindBubble(bub) {
    bub.querySelectorAll("[data-copy]").forEach((b) => {
      b.onclick = () => {
        const code = document.getElementById(b.dataset.copy);
        if (!code) return;
        navigator.clipboard.writeText(code.textContent).then(() => toast("Da copy code", "ok"));
      };
    });
    bub.querySelectorAll("[data-apply]").forEach((b) => {
      b.onclick = () => {
        const code = document.getElementById(b.dataset.apply);
        if (!code) return;
        applyCodeToEditor(code.textContent);
      };
    });
    bub.querySelectorAll("[data-writepath]").forEach((b) => {
      b.onclick = () => {
        const code = document.getElementById(b.dataset.writepath);
        if (!code) return;
        writeCodeToPath(b.dataset.path, code.textContent);
      };
    });
    bub.querySelectorAll("[data-toggle-code]").forEach((b) => {
      b.onclick = () => {
        const wrap = bub.querySelector('[data-codewrap="' + b.dataset.toggleCode + '"]');
        if (!wrap) return;
        wrap.hidden = !wrap.hidden;
        b.innerHTML = wrap.hidden ? b.dataset.show : b.dataset.hide;
      };
    });
    const writeBtns = bub.querySelectorAll("[data-writepath]");
    let bar = bub.querySelector(".apply-all-bar");
    if (writeBtns.length) {
      if (!bar) {
        bar = document.createElement("div");
        bar.className = "apply-all-bar";
        bub.insertBefore(bar, bub.firstChild);
      }
      bar.innerHTML = '<button class="mini accent">&#11015; Ghi tat ca (' + writeBtns.length + ' file) vao du an</button>';
      bar.querySelector("button").onclick = () => applyAllPathBlocks(bub);
    } else if (bar) {
      bar.remove();
    }
  }

  async function writeCodeToPath(path, content) {
    path = normalizeProjectPath(path);
    if (!path) return;
    try {
      await api("/api/file", { path: path, content: content });
      await afterFilesWritten([path]);
      toast("Da ghi vao " + path, "ok");
    } catch (e) {
      toast("Ghi file loi: " + e.message, "bad");
    }
  }

  async function applyAllPathBlocks(bub) {
    const files = [];
    bub.querySelectorAll("[data-writepath]").forEach((b) => {
      const code = document.getElementById(b.dataset.writepath);
      if (code) files.push({ path: b.dataset.path, content: code.textContent });
    });
    if (!files.length) return;
    try {
      const r = await api("/api/files-batch", { files: files });
      if (r.errors && r.errors.length) {
        toast("Co " + r.errors.length + " file ghi loi: " + r.errors.map((e) => e.path).join(", "), "bad");
      }
      await afterFilesWritten(files.map((f) => f.path));
      toast("Da ghi " + (r.written || []).length + " file vao du an", "ok");
    } catch (e) {
      toast("Ghi hang loat loi: " + e.message, "bad");
    }
  }

  /* dong bo lai tab/editor dang mo sau khi 1 hoac nhieu file bi ghi de tu ben ngoai editor */
  async function afterFilesWritten(paths) {
    for (const p of paths || []) {
      const parts = String(p).split("/");
      for (let i = 1; i < parts.length; i++) {
        state.openDirs.add(parts.slice(0, i).join("/"));
      }
    }
    await refreshTree();
    for (const p of paths) {
      const t = state.tabs.find((x) => x.path === p);
      if (!t) continue;
      try {
        const r = await api("/api/file?path=" + encodeURIComponent(p));
        if (r.binary) continue;
        t.content = r.content;
        t.lang = r.lang || t.lang;
        state.dirty[p] = false;
        if (state.active === p) {
          editor.setValue(r.content || "");
          editor.clearHistory();
        }
      } catch (e) { /* bo qua, tab se tu cap nhat lan sau mo lai */ }
    }
    if (!state.active && paths && paths.length) {
      const pick = paths.find((x) => /(^|\/)index\.html?$/i.test(x)) || paths[0];
      try { await openFile(pick); } catch (e) {}
    }
    renderTabs();
  }

  function applyCodeToEditor(code, auto) {
    if (!state.active) {
      if (!auto) toast("Chua mo file nao de ap dung code", "warn");
      return;
    }
    if (!auto && !confirm("Ghi de toan bo noi dung file " + state.active + " bang code nay?")) return;
    editor.setValue(code);
    state.dirty[state.active] = true;
    renderTabs();
    saveFile();
  }

  /* ---------------- tu dong ap dung code moi nhat ---------------- */
  function extractLastCodeBlock(text) {
    const blocks = scanFences(text).blocks;
    let last = null;
    for (const b of blocks) {
      const code = b.code.replace(/\n$/, "");
      if (code.trim()) last = code;
    }
    return last;
  }

  function setAutoApply(on) {
    state.autoApply = !!on;
    localStorage.setItem("fosta.autoApply", state.autoApply ? "1" : "0");
    $("#btnAutoApply").classList.toggle("on", state.autoApply);
  }

  function setAutoReadProject(on) {
    state.autoReadProject = !!on;
    localStorage.setItem("fosta.autoReadProject", state.autoReadProject ? "1" : "0");
    const btn = $("#btnAutoRead");
    if (btn) btn.classList.toggle("on", state.autoReadProject);
  }

  /* "Tu ap dung" (ngam, giong Claude Code): khi AI tra ve cac khoi code co
     ```lang path="duong/dan" , tu dong ghi thang vao dung file do (khong can
     bam "Ghi vao file" tung cai) - neu AI khong ghi path nao, fallback ve
     cach cu: ghi khoi code cuoi cung vao file dang mo.

     Luon tra ve 1 dong "da xong" (markdown ngan) de hien ngay trong bong chat -
     truoc day chi bao bang toast (thoang qua vai giay la mat), nhieu nguoi
     tuong nhu may con "dang viet" vi bong chat khong co dau hieu hoan tat ro
     rang. Gio du co BAT "Tu ap dung" hay khong, luc viet xong luon co 1 dong
     ✅ "Hoan tat" (kem ten file da tu ghi, neu co) ngay duoi cau tra loi. */
  // QUAN TRONG - fix loi "bao Hoan tat nhung thuc ra chua ghi gi": truoc day
  // ham nay LUON tra ve dong "✅ Hoan tat." moi khi AI tra loi xong tron ven,
  // BAT KE AI co thuc su dua ra khoi code nao hay khong (vi du AI chi mo ta
  // bang loi van "minh da sua 2 file nhu sau..." roi KHONG dua code kem theo).
  // Nguoi dung thay "✅ Hoan tat" tuong nham la code da duoc ghi that, mo file
  // ra thi van la noi dung cu. Gio CHI bao "Hoan tat" khi THUC SU co ghi duoc
  // file/code nao do; neu khong tim thay khoi code nao ca thi noi THANG la
  // chua ghi gi va goi y nguoi dung yeu cau AI dua code cu the.
  async function maybeAutoApply(acc) {
    const blocks = extractPathBlocks(acc);
    const lastCode = blocks.length ? null : extractLastCodeBlock(acc);

    if (!state.autoApply) {
      if (blocks.length || lastCode) {
        return "ℹ️ **Co code trong cau tra loi** - bam \"Ghi vao file\" / \"Ap dung\" / " +
          "\"Ghi tat ca\" o khoi code ben tren de ghi vao du an (Tu ap dung dang TAT nen chua tu ghi).";
      }
      return "⚠️ **Chua co code nao ca** - cau tra loi tren chi la giai thich/mo ta, AI chua dua ra " +
        "khoi code cu the nao de ghi. Hay nhan lai, vi du: \"dua code day du cho cac file do\".";
    }

    if (blocks.length) {
      try {
        const wr = await api("/api/files-batch", { files: blocks.map((b) => ({ path: b.path, content: b.code })) });
        await afterFilesWritten(blocks.map((b) => b.path));
        const shortNames = blocks.map((b) => b.path.split("/").pop()).join(", ");
        const codeNames = blocks.map((b) => "`" + b.path + "`").join(", ");
        if (wr.errors && wr.errors.length) {
          toast("Da tu ghi " + blocks.length + " file (loi " + wr.errors.length + "): " + shortNames, "warn");
          return "⚠️ **Hoan tat mot phan** - da tu ghi " + (blocks.length - wr.errors.length) + "/" + blocks.length +
            " file (co " + wr.errors.length + " loi): " + codeNames + ".";
        }
        toast("🤖 Da tu dong ghi " + blocks.length + " file: " + shortNames, "ok");
        return "✅ **Hoan tat** - da tu dong ghi vao " + codeNames + ".";
      } catch (e) {
        toast("Tu ghi file loi: " + e.message, "bad");
        return "⚠️ **Chua ghi duoc** - AI co dua code nhung tu ghi file bi loi: " + e.message;
      }
    }

    if (!lastCode) {
      return "⚠️ **Chua co code nao ca** - cau tra loi tren chi la giai thich/mo ta, AI chua dua ra " +
        "khoi code cu the nao de ghi. Hay nhan lai, vi du: \"dua code day du cho cac file do\".";
    }
    if (!state.active) {
      toast("Tu ap dung dang BAT nhung chua mo file nao - mo 1 file roi hoi lai", "warn");
      return "⚠️ **Chua ghi duoc** - co 1 khoi code nhung khong ro ghi vao file nao " +
        "(khong co path= va cung chua mo file nao trong editor). Mo file muon sua roi hoi lai, " +
        "hoac bam nut \"Ap dung\" ngay tren khoi code.";
    }
    applyCodeToEditor(lastCode, true);
    toast("Da tu dong ghi code moi nhat vao " + state.active.split("/").pop(), "ok");
    return "✅ **Hoan tat** - da tu dong ghi vao `" + state.active + "`.";
  }

  function buildMessages(userText, contentOverride) {
    const msgs = [];
    state.chat.slice(-12).forEach((m) => msgs.push({ role: m.role, content: m.content }));
    msgs.push({ role: "user", content: contentOverride !== undefined ? contentOverride : userText });
    return msgs;
  }

  function isMessagesNearBottom() {
    const m = $("#messages");
    if (!m) return true;
    return (m.scrollHeight - m.scrollTop - m.clientHeight) < 120;
  }

  function updateJumpBottomBtn() {
    const btn = $("#btnJumpBottom");
    if (!btn) return;
    btn.hidden = isMessagesNearBottom();
  }

  let stickToBottom = true;

  async function send() {
    if (state.streaming) return;
    const input = $("#input");
    let text = input.value.trim();
    if (!text && !state.attachedImages.length) return;
    if (!text) text = "Xem cac anh demo dinh kem va lam theo.";

    const attachedNames = state.attached.map((f) => f.path.split("/").pop());
    const userText = text;

    // TU DONG DOC TAT CA FILE TRONG DU AN (neu dang bat "Tu doc file")
    let autoReadCount = 0;
    if (state.autoReadProject && !state.projectContext && state.project) {
      try {
        const pc = await api("/api/project-context?path=" + encodeURIComponent(state.project) + "&budget=400000");
        if (pc && pc.text) {
          state.projectContext = pc;
          autoReadCount = (pc.included || []).length;
        }
      } catch (e) { /* du an moi hoac loi nhe -> bo qua de van chat binh thuong */ }
    }

    const hadProjectCtx = !!state.projectContext;
    let prefix = "";
    if (state.projectContext && state.projectContext.text) {
      const pc = state.projectContext;
      prefix += "=== NGU CANH DU AN (" + pc.project + ", " + pc.included.length + "/" + pc.total_files +
        " file) ===\n" + pc.text + "\n=== HET NGU CANH DU AN ===\n\n";
      state.projectContext = null;
      renderAttachBar();
    }
    if (state.attached.length) {
      const blocks = state.attached.map((f) => "File `" + f.path + "`:\n```\n" + f.content + "\n```").join("\n\n");
      prefix += blocks + "\n\n";
      state.attached = [];
      renderAttachBar();
    }
    const fullRuleNote = "\n\n[Yeu cau he thong: Doc ky toan bo cac file du an o tren (neu co). Khi sua hoac tao bat ky file nao, BAT BUOC xuat FULL CODE DAY DU 100% khong duoc rut gon (...), moi file 1 khoi code rieng co `path=\"duong/dan/file.ext\"` tuong doi trong du an `" + state.project + "` de IDE tu dong tao/cap nhat.]";
    text = prefix + text + fullRuleNote;

    // anh demo: chi gui kem o luot nay (khong luu lai trong lich su de tranh
    // gui lap lai anh nang ky o nhung cau hoi sau)
    const imagesToSend = state.attachedImages.slice();
    state.attachedImages = [];
    renderAttachBar();
    const finalContent = imagesToSend.length
      ? [{ type: "text", text: text }].concat(imagesToSend.map((im) => ({ type: "image_url", image_url: { url: im.dataUrl } })))
      : text;

    const fileNote = (attachedNames.length ? "\n\n📎 " + attachedNames.join(", ") : "") +
      (hadProjectCtx ? (autoReadCount ? "\n\n🤖 (auto doc " + autoReadCount + " file trong `" + state.project + "`)" : "\n\n🗂 (da gui ca du an lam ngu canh)") : "");
    const shown = userText.length > 3000 ? safeSlice(userText, 3000) + "\n\n...(da rut gon)" : userText;
    const imagesHtml = imagesToSend.length
      ? '<div class="msg-images">' + imagesToSend.map((im) => '<img src="' + im.dataUrl + '" alt="">').join("") + "</div>"
      : "";
    input.value = "";
    autoGrow();
    addMsg("user", imagesHtml + renderMarkdown(shown + fileNote));
    state.chat.push({ role: "user", content: safeSlice(text, 30000), display: shown + fileNote + (imagesToSend.length ? "\n\n🖼 (" + imagesToSend.length + " anh dinh kem)" : "") });
    saveChatToStorage();

    const bub = addMsg("bot", '<span class="typing"><i></i><i></i><i></i></span>');
    state.streaming = true;
    state.userStoppedChat = false;
    $("#btnSend").hidden = true;
    $("#btnStopChat").hidden = false;

    // Fix: truoc day neu server/mang bi "dung" giua chung (vi du mat ket noi am tham,
    // bi proxy/firewall cat ma khong bao loi - ca client lan server deu khong biet) thi
    // reader.read() cho vo thoi han, UI dung mai o dong "AI dang viet... (N ky tu)" va
    // khong the lam gi them (Gui/Dung deu vo dung vi state.streaming ket dinh true mai).
    // Gio co "watchdog": neu qua STALL_MS khong nhan them byte nao thi coi nhu mat ket
    // noi va TU DONG THU LAI (toi da MAX_AUTO_RETRY lan, co cho giua moi lan), yeu cau
    // AI viet tiep chinh xac tu cho da dung thay vi viet lai tu dau - khong con phai bam
    // "Dung" roi tu tay hoi lai nua. Chi khi nguoi dung tu bam nut Dung, hoac het luot
    // thu ma van loi, moi thuc su dung han.
    const STALL_MS = 50000;
    const MAX_AUTO_RETRY = 3;
    // Rieng cho truong hop AI bi CAT NGANG vi het max_tokens (finish_reason
    // === "length") khi dang viet 1 file/cau tra loi dai - khac voi mat mang,
    // day la lan "viet tiep" hop le (vd file rat dai, nhieu file) nen cho
    // nhieu luot hon rieng truoc khi dau hang.
    const MAX_CONTINUE_LENGTH = 16;
    const baseMessages = buildMessages(text, finalContent);

    let acc = ""; // gom du lieu qua ca cac lan tu dong thu lai, khong bao gio bi mat
    const streamStartedAt = Date.now();
    let attempt = 0;
    let continueAttempt = 0;
    let finishedOk = false; // chi true khi AI viet xong tron ven, khong phai bi dung/loi giua chung

    while (true) {
      let stallAborted = false;
      let lastFinishReason = null;
      let lastChunkAt = Date.now();
      state.abortCtl = new AbortController();
      const watchdogId = setInterval(() => {
        if (state.abortCtl && Date.now() - lastChunkAt > STALL_MS) {
          stallAborted = true;
          state.abortCtl.abort();
        }
      }, 4000);

      try {
        const useStream = !state.settings || state.settings.stream !== false;
        // Tu lan thu 2 tro di: giu nguyen tin nhan goc, nhung noi them phan AI da viet
        // duoc (acc) + yeu cau viet tiep, de khong phai bat dau lai tu dau va khong lap
        // lai noi dung da co.
        const messagesForApi = (attempt === 0 && continueAttempt === 0) ? baseMessages : baseMessages.concat([
          { role: "assistant", content: acc },
          { role: "user", content: "(Cau tra loi truoc bi ngat giua chung - co the do mat ket noi mang hoac do " +
            "qua dai (het gioi han do dai cho 1 luot tra loi). Hay viet TIEP CHINH XAC tu cho da dung o tren - " +
            "KHONG lap lai phan da viet, KHONG mo dau lai tu dau, KHONG tom tat lai.)" },
        ]);
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            messages: messagesForApi,
            model: state.settings ? state.settings.model : undefined,
            stream: useStream,
          }),
          signal: state.abortCtl.signal,
        });

        if (!res.ok) {
          const err = new Error("May chu loi " + res.status);
          err.retryable = res.status >= 500 || res.status === 429;
          throw err;
        }

        const ctype = res.headers.get("content-type") || "";
        if (ctype.includes("application/json")) {
          const data = await res.json();
          if (!data.ok) throw new Error(data.error || "Loi goi API");
          acc += data.text || "";
          lastFinishReason = data.finish_reason || null;
          bub.innerHTML = renderMarkdown(acc || "(khong co noi dung)");
          bindBubble(bub);
        } else {
          // Trong luc AI dang viet (dac biet khi viet nguyen file code dai), KHONG
          // render lai toan bo markdown + code block moi ky tu moi nhan duoc nua -
          // truoc day moi delta deu goi lai renderMarkdown(acc tron ven) + ve lai
          // het DOM cua bubble, cang ve sau acc cang dai thi cang nang (O(n^2)),
          // day la nguyen nhan chinh gay lag. Gio chi hien 1 dong trang thai nhe
          // ("dang ngam viet code...") trong luc stream, giong kieu Claude Code -
          // khong phoi het khung code ra ngay, chi xong moi render 1 lan + thu gon
          // cac khoi code dai (xem renderMarkdown/renderCodeBlock).
          const reader = res.body.getReader();
          const dec = new TextDecoder();
          let buf = "";
          let rafId = null;
          stickToBottom = isMessagesNearBottom();
          bub.innerHTML = '<span class="typing"><i></i><i></i><i></i></span> ' +
            '<span class="dim stream-status">⚡ AI dang viet full code...</span>';
          const statusEl = bub.querySelector(".stream-status");
          const scheduleLightRender = () => {
            if (rafId) return;
            rafId = requestAnimationFrame(() => {
              rafId = null;
              const elapsed = Math.max(0.2, (Date.now() - streamStartedAt) / 1000);
              const cps = Math.round(acc.length / elapsed);
              if (statusEl) {
                statusEl.textContent = "⚡ AI dang viet full code... (" + acc.length.toLocaleString() + " ky tu · ~" + cps + " ky tu/s)";
              }
              if (stickToBottom && isMessagesNearBottom()) {
                const m = $("#messages");
                if (m) m.scrollTop = m.scrollHeight;
              } else {
                updateJumpBottomBtn();
              }
            });
          };
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += dec.decode(value, { stream: true });
            const chunks = buf.split("\n\n");
            buf = chunks.pop();
            for (const ch of chunks) {
              const line = ch.trim();
              if (!line.startsWith("data:")) continue;
              let obj;
              try { obj = JSON.parse(line.slice(5).trim()); } catch (e) { continue; }
              if (obj.error) throw new Error(obj.error);
              if (obj.delta) {
                // Quan trong: chi tinh la "con song" khi THUC SU nhan duoc noi dung moi
                // (obj.delta), khong phai bat ky byte/chunk nao tu mang (vi du cac goi
                // tin rong/keep-alive do proxy chen vao) - neu khong watchdog se bi
                // "danh lua" tuong con dang viet trong khi so ky tu dung yen mot cho mai.
                lastChunkAt = Date.now();
                acc += obj.delta;
                scheduleLightRender();
                saveStreamDraft(acc);
              }
              // finish_reason === "length" -> API da CAT NGANG cau tra loi vi cham
              // gioi han max_tokens (truoc day bi bo qua hoan toan, khien app
              // tuong nham la AI da viet xong tron ven roi bao "Hoan tat" trong
              // khi file/code dang viet do dang - day chinh la nguyen nhan du an
              // "mai khong hoan thien").
              if (obj.finish_reason) lastFinishReason = obj.finish_reason;
            }
          }
          if (rafId) { cancelAnimationFrame(rafId); rafId = null; }
          const mBox = $("#messages");
          const prevScrollTop = mBox ? mBox.scrollTop : 0;
          const wasNearBottom = stickToBottom && isMessagesNearBottom();
          bub.innerHTML = acc ? renderMarkdown(acc) : '<span class="dim">(khong co noi dung tra ve)</span>';
          bindBubble(bub);
          if (mBox) {
            if (wasNearBottom) mBox.scrollTop = mBox.scrollHeight;
            else mBox.scrollTop = prevScrollTop;
          }
          updateJumpBottomBtn();
        }

        clearInterval(watchdogId);

        // Phong ngua cho truong hop API khong tra ve finish_reason: neu con 1
        // khoi code ``` dang mo do (so dau ``` la le) thi coi nhu van dang bi
        // cat giua chung, du server khong noi ro ly do.
        if (!lastFinishReason && hasUnterminatedFence(acc)) lastFinishReason = "length";

        if (lastFinishReason === "length" && continueAttempt < MAX_CONTINUE_LENGTH) {
          // Bi cat ngang vi qua dai (het gioi han 1 luot tra loi) - KHONG phai
          // AI da xong, nen KHONG duoc coi la finishedOk. Tu dong hoi AI viet
          // tiep dung tu cho dang do dang, giong co che "mat mang" o tren.
          continueAttempt++;
          toast("⚠ Cau tra loi qua dai (het gioi han 1 luot) - dang tu dong yeu cau viet tiep (" +
            continueAttempt + "/" + MAX_CONTINUE_LENGTH + ")...", "warn");
          bub.innerHTML = (acc ? renderMarkdown(acc) : "") +
            '<p class="hint" style="margin-top:6px"><span class="typing"><i></i><i></i><i></i></span> ' +
            "Cau tra loi dai hon 1 luot cho phep, dang tu dong viet tiep (" + continueAttempt + "/" +
            MAX_CONTINUE_LENGTH + ")...</p>";
          await new Promise((r) => setTimeout(r, 80));
          continue; // quay lai dau vong while(true), hoi AI viet tiep
        }

        if (lastFinishReason === "length") {
          // Da thu viet tiep toi da so lan ma van chua xong het - dung lai va
          // noi ro cho nguoi dung, KHONG tu nhan la "Hoan tat" de tranh ghi
          // nham file dang viet do vao du an.
          bub.innerHTML = renderMarkdown(acc +
            "\n\n_(⚠ cau tra loi qua dai, da tu dong yeu cau viet tiep " + continueAttempt +
            " lan nhung van chua xong het. Noi dung tren co the dang do dang - ban go 'viet tiep' de AI " +
            "viet not phan con thieu.)_");
          bindBubble(bub);
          finishedOk = false;
          break;
        }

        finishedOk = true;
        break; // thanh cong - thoat vong lap tu dong thu lai
      } catch (e) {
        clearInterval(watchdogId);

        if (state.userStoppedChat) {
          // nguoi dung tu bam nut Dung - tuyet doi khong tu dong thu lai
          bub.innerHTML = renderMarkdown(acc + "\n\n_(da dung)_");
          bindBubble(bub);
          break;
        }
        if (e.name === "AbortError" && !stallAborted) {
          // AbortError nhung khong phai do watchdog va khong phai nguoi bam Dung (hiem
          // gap) - dung lai cho an toan, khong doan mo tu dong thu lai lam gi
          bub.innerHTML = renderMarkdown(acc + "\n\n_(da dung)_");
          bindBubble(bub);
          break;
        }

        const isStall = e.name === "AbortError" && stallAborted;
        const isNetworkFail = e instanceof TypeError; // vi du "Failed to fetch" khi mat mang hoan toan
        const canRetry = (isStall || isNetworkFail || e.retryable) && attempt < MAX_AUTO_RETRY;

        if (canRetry) {
          attempt++;
          const waitMs = Math.min(2000 * attempt, 8000);
          toast("⚠ Mat ket noi mang - dang tu dong thu lai (lan " + attempt + "/" + MAX_AUTO_RETRY + ")...", "warn");
          bub.innerHTML = (acc ? renderMarkdown(acc) : "") +
            '<p class="hint" style="margin-top:6px"><span class="typing"><i></i><i></i><i></i></span> ' +
            "Mat ket noi mang, dang tu dong thu lai (" + attempt + "/" + MAX_AUTO_RETRY + ")...</p>";
          await new Promise((r) => setTimeout(r, waitMs));
          continue; // quay lai dau vong while(true), thu lai
        }

        // het luot tu dong thu lai, hoac loi khong the/khong nen tu phuc hoi
        if (isStall || isNetworkFail) {
          bub.innerHTML = renderMarkdown(acc +
            "\n\n_(⚠ mat ket noi mang, da tu dong thu lai " + attempt + " lan nhung van khong duoc. " +
            "Phan AI da viet duoc van duoc giu nguyen o tren - ban co the hoi tiep de AI viet tiep tu do.)_");
          bindBubble(bub);
        } else {
          bub.innerHTML = (acc ? renderMarkdown(acc) : "") +
            '<p class="bad" style="margin-top:6px">⚠ ' + esc(e.message) + "</p>" +
            '<p class="hint" style="margin-top:6px">Kiem tra lai Base URL / API key trong Cai dat.</p>';
        }
        break;
      }
    }

    if (acc) {
      let display;
      if (finishedOk) {
        // Chi tu dong ghi file / hien dong "Hoan tat" khi AI viet xong tron ven -
        // khong lam viec nay khi bi dung giua chung (user bam Dung / het luot
        // thu lai vi mat mang), vi luc do noi dung co the chua day du.
        const doneNote = await maybeAutoApply(acc);
        if (doneNote) {
          bub.insertAdjacentHTML("beforeend", '<div class="apply-done">' + renderMarkdown(doneNote) + "</div>");
          display = acc + "\n\n" + doneNote;
        }
      }
      state.chat.push({ role: "assistant", content: acc, display: display });
      saveChatToStorage();
    }
    clearStreamDraft();
    state.streaming = false;
    $("#btnSend").hidden = false;
    $("#btnStopChat").hidden = true;
    state.abortCtl = null;
  }

  function autoGrow() {
    const el = $("#input");
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 170) + "px";
  }

  function updateTokenHint() {
    const n = $("#input").value.length;
    $("#tokenHint").textContent = n ? Math.round(n / 3.6) + " tokens" : "";
  }

  /* ---------------- attach ---------------- */
  function attachCurrent() {
    if (!state.active) return toast("Mo 1 file truoc da", "warn");
    if (state.attached.some((f) => f.path === state.active)) return toast("File nay da dinh kem roi", "warn");
    state.attached.push({ path: state.active, content: safeSlice(editor.getValue(), 20000) });
    renderAttachBar();
    updateCtxPills();
    toast("Da dinh kem " + state.active.split("/").pop(), "ok");
  }

  /* doc toan bo du an lam ngu canh cho AI - "AI doc ca du an".
     Du an 500+ file se duoc nen thanh ZIP that su roi doc lai tu ZIP do
     (khong bi gioi han/ngat boi so node khi duyet cay thu muc nua). Du an
     nho hon doc truc tiep cho nhanh. */
  function countTreeFiles(items) {
    let n = 0;
    for (const it of items || []) {
      if (it.type === "dir") n += countTreeFiles(it.children || []);
      else n += 1;
    }
    return n;
  }

  async function attachWholeProject() {
    toast("Dang doc toan bo du an (du an lon co the mat vai giay)...", "");
    try {
      let counted = 0;
      try {
        const t = await api("/api/tree?path=" + encodeURIComponent(state.project));
        counted = countTreeFiles(t.items || []);
      } catch (e) { /* bo qua, khong dem duoc thi cu doc truc tiep */ }

      let r;
      if (counted > 500) {
        r = await api("/api/project-context-zip?path=" + encodeURIComponent(state.project));
        r.zipped = true;
      } else {
        r = await api("/api/project-context?path=" + encodeURIComponent(state.project) + "&budget=400000");
        r.zipped = false;
      }
      state.projectContext = r;
      renderAttachBar();
      updateCtxPills();
      const skippedNote = r.truncated ? " (vai file qua lon bi cat bot noi dung, nhung khong bo sot file nao)" : "";
      const zipNote = r.zipped ? (" - da nen " + r.zip_name + " (" + fmtSize(r.zip_size) + "), tai ve o tab Xuat ban") : "";
      toast("Da nap " + r.included.length + "/" + r.total_files + " file, " + fmtSize(r.chars) + skippedNote + zipNote, "ok");
    } catch (e) {
      toast("Khong doc duoc du an: " + e.message, "bad");
    }
  }

  function renderAttachBar() {
    const bar = $("#attachBar");
    bar.innerHTML = "";
    const hasProj = !!state.projectContext;
    if (!state.attached.length && !hasProj) { bar.hidden = true; return; }
    bar.hidden = false;
    if (hasProj) {
      const pc = state.projectContext;
      const el = document.createElement("div");
      el.className = "attach-item attach-project";
      el.title = pc.included.join(", ");
      el.innerHTML = "&#128193; Ca du an (" + pc.included.length + "/" + pc.total_files + " file, " +
        fmtSize(pc.chars) + ") <button>✕</button>";
      el.querySelector("button").onclick = () => {
        state.projectContext = null;
        renderAttachBar();
        updateCtxPills();
      };
      bar.appendChild(el);
    }
    state.attached.forEach((f, i) => {
      const el = document.createElement("div");
      el.className = "attach-item";
      el.innerHTML = "📄 " + esc(f.path.split("/").pop()) + " <button>✕</button>";
      el.querySelector("button").onclick = () => {
        state.attached.splice(i, 1);
        renderAttachBar();
        updateCtxPills();
      };
      bar.appendChild(el);
    });
    state.attachedImages.forEach((img, i) => {
      const el = document.createElement("div");
      el.className = "attach-item attach-image";
      el.innerHTML = "<img src=\"" + img.dataUrl + "\" alt=\"\"> " + esc(img.name) + " <button>✕</button>";
      el.querySelector("button").onclick = () => {
        state.attachedImages.splice(i, 1);
        renderAttachBar();
      };
      bar.appendChild(el);
    });
  }

  /* ---------------- dinh kem anh demo (cho AI xem de lam theo) ---------------- */
  function pickDemoImages() {
    $("#imgInput").click();
  }

  function downscaleImage(file, maxSide, quality) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("Khong doc duoc anh"));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error("Anh khong hop le"));
        img.onload = () => {
          let { width, height } = img;
          if (width > maxSide || height > maxSide) {
            const scale = maxSide / Math.max(width, height);
            width = Math.round(width * scale);
            height = Math.round(height * scale);
          }
          const canvas = document.createElement("canvas");
          canvas.width = width;
          canvas.height = height;
          const ctx2d = canvas.getContext("2d");
          ctx2d.drawImage(img, 0, 0, width, height);
          const isPng = /png/i.test(file.type) && !/jpe?g/i.test(file.type);
          const mime = isPng ? "image/png" : "image/jpeg";
          resolve(canvas.toDataURL(mime, quality));
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  async function handleDemoImages(files) {
    const list = Array.from(files || []);
    if (!list.length) return;
    if (state.attachedImages.length + list.length > 6) {
      toast("Toi da 6 anh demo moi lan gui", "warn");
    }
    for (const f of list.slice(0, 6 - state.attachedImages.length)) {
      if (!/^image\//.test(f.type)) { toast(f.name + " khong phai anh", "warn"); continue; }
      try {
        const dataUrl = await downscaleImage(f, 1600, 0.85);
        state.attachedImages.push({ name: f.name, dataUrl });
      } catch (e) {
        toast("Loi doc anh " + f.name + ": " + e.message, "bad");
      }
    }
    renderAttachBar();
    toast("Da dinh kem " + state.attachedImages.length + " anh demo", "ok");
  }

  /* ---------------- keo-tha file / anh ---------------- */
  function hasFilesPayload(dt) {
    return !!(dt && dt.types && Array.from(dt.types).includes("Files"));
  }

  async function uploadFilesToProject(files, destDir) {
    const list = Array.from(files || []);
    if (!list.length) return;
    if (list.length === 1 && /\.zip$/i.test(list[0].name)) {
      openZipModeModal(list[0]);
      return;
    }
    const dir = (destDir || state.project).replace(/\/+$/, "");
    let ok = 0, fail = 0;
    for (const f of list) {
      try {
        const res = await fetch(
          "/api/upload?path=" + encodeURIComponent(dir) + "&name=" + encodeURIComponent(f.name),
          { method: "POST", body: f }
        );
        const data = await res.json().catch(() => ({ ok: res.ok }));
        if (data && data.ok === false) throw new Error(data.error || "loi upload");
        ok++;
      } catch (err) {
        fail++;
        toast("Upload " + f.name + " loi: " + err.message, "bad");
      }
    }
    await refreshTree();
    if (ok) toast("Da tai len " + ok + " file" + (fail ? " (" + fail + " loi)" : "") +
      (dir !== state.project ? " vao " + dir : ""), fail ? "warn" : "ok");
  }

  function dropTargetDir(e) {
    const row = e.target.closest && e.target.closest(".tree-row");
    if (row && row.dataset.path && row.dataset.type === "dir") return row.dataset.path;
    return state.project;
  }

  async function handleChatDrop(files) {
    const list = Array.from(files || []);
    if (!list.length) return;
    const images = list.filter((f) => /^image\//.test(f.type));
    const others = list.filter((f) => !/^image\//.test(f.type));
    if (images.length) await handleDemoImages(images);
    let attached = 0;
    for (const f of others.slice(0, 5)) {
      if (state.attached.some((x) => x.path === f.name)) continue;
      if (f.size > 15 * 1024 * 1024) { toast(f.name + " qua lon de dinh kem vao chat (toi da 15MB)", "warn"); continue; }
      try {
        const text = await f.text();
        state.attached.push({ path: f.name, content: safeSlice(text, 200000) });
        attached++;
      } catch (err) { toast("Khong doc duoc " + f.name + " (co the la file nhi phan)", "warn"); }
    }
    if (attached) renderAttachBar();
    if (others.length > 5) toast("Chi dinh kem toi da 5 file/lan, bo qua " + (others.length - 5) + " file con lai", "warn");
    if (attached) toast("Da dinh kem " + attached + " file vao chat", "ok");
  }

  function initDragDrop() {
    const zone = $("#treeDropZone");
    if (zone) {
      let overCount = 0;
      zone.addEventListener("dragenter", (e) => {
        if (!hasFilesPayload(e.dataTransfer)) return;
        e.preventDefault();
        overCount++;
        zone.classList.add("drag-over");
      });
      zone.addEventListener("dragover", (e) => {
        if (!hasFilesPayload(e.dataTransfer)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      });
      zone.addEventListener("dragleave", () => {
        overCount = Math.max(0, overCount - 1);
        if (!overCount) zone.classList.remove("drag-over");
      });
      zone.addEventListener("drop", async (e) => {
        if (!hasFilesPayload(e.dataTransfer)) return;
        e.preventDefault();
        overCount = 0;
        zone.classList.remove("drag-over");
        const files = e.dataTransfer && e.dataTransfer.files;
        if (!files || !files.length) return;
        await uploadFilesToProject(files, dropTargetDir(e));
      });
    }

    const composer = $(".composer");
    if (composer) {
      let overCount2 = 0;
      composer.addEventListener("dragenter", (e) => {
        if (!hasFilesPayload(e.dataTransfer)) return;
        e.preventDefault();
        overCount2++;
        composer.classList.add("drag-over");
      });
      composer.addEventListener("dragover", (e) => {
        if (!hasFilesPayload(e.dataTransfer)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      });
      composer.addEventListener("dragleave", () => {
        overCount2 = Math.max(0, overCount2 - 1);
        if (!overCount2) composer.classList.remove("drag-over");
      });
      composer.addEventListener("drop", async (e) => {
        if (!hasFilesPayload(e.dataTransfer)) return;
        e.preventDefault();
        overCount2 = 0;
        composer.classList.remove("drag-over");
        await handleChatDrop(e.dataTransfer && e.dataTransfer.files);
      });
    }

    // chan trinh duyet tu mo/tai file khi nguoi dung lo tha ra ngoai vung cho phep
    ["dragover", "drop"].forEach((evt) => {
      window.addEventListener(evt, (e) => {
        if (hasFilesPayload(e.dataTransfer) && !e.defaultPrevented) e.preventDefault();
      }, false);
    });
  }

  /* ---------------- agent: tu doc du an, sua file, chay thu, lap lai ---------------- */
  const AGENT_MAX_ITER = 5;

  // Goi /api/chat (khong stream) va TU DONG hoi AI "viet tiep" neu cau tra loi
  // bi server CAT NGANG vi cham gioi han max_tokens (finish_reason === "length").
  // Truoc day khi bi cat ngang giua luc dang viet 1 khoi code dai, khoi code do
  // mat dau ``` dong -> extractPathBlocks khong nhan ra la code nua -> agent
  // tuong AI "khong tra ve code nao" va tu dung lai, trong khi thuc ra AI chi
  // moi bi cat giua chung chu chua het y. Day la nguyen nhan chinh gay ra loi
  // "du an mai khong hoan thien du bam Agent nhieu lan".
  const CHAT_MAX_CONTINUE = 16;
  // Phong ngua cho truong hop API khong tra ve finish_reason (mot so server
  // OpenAI-compatible bo truong nay): neu so dau ``` la LE thi tuc la con 1
  // khoi code dang mo do (bi cat giua chung), coi nhu van chua xong.
  function hasUnterminatedFence(s) {
    return !!scanFences(s).openFence;
  }
  async function chatComplete(baseMsgs, extra) {
    let msgs = baseMsgs.slice();
    let acc = "";
    for (let n = 0; n <= CHAT_MAX_CONTINUE; n++) {
      const r = await api("/api/chat", Object.assign({ messages: msgs, stream: false }, extra || {}));
      if (!r.ok) throw new Error(r.error || "Loi goi AI");
      acc += r.text || "";
      const truncated = r.finish_reason === "length" || (!r.finish_reason && hasUnterminatedFence(acc));
      if (!truncated || n === CHAT_MAX_CONTINUE) return acc;
      msgs = msgs.concat([
        { role: "assistant", content: r.text || "" },
        { role: "user", content: "(Cau tra loi truoc bi may chu CAT NGANG vi qua dai - het gioi han 1 luot " +
          "tra loi, KHONG phai ban da xong. Hay viet TIEP CHINH XAC tu cho da dung, KHONG lap lai phan da " +
          "viet, KHONG tom tat lai.)" },
      ]);
    }
    return acc;
  }

  function extractPathBlocks(text) {
    const out = [];
    const scan = scanFences(text);
    for (const b of scan.blocks) {
      const info = parseFenceInfo(b.info);
      const p = info.path || inferPathFromPrecedingText(scan.text, b.matchStart);
      if (!p) continue;
      out.push({ path: p, code: b.code.replace(/\n$/, "") });
    }
    return out;
  }

  async function pickAgentTarget() {
    if (state.active && /\.(py|js|mjs|cjs|php|sh)$/i.test(state.active)) {
      // neu file dang mo trong roi giong 1 file test/entry, uu tien dung luon no
      if (/test/i.test(state.active)) return state.active;
    }
    try {
      const r = await api("/api/find-tests?path=" + encodeURIComponent(state.project));
      if (r.items && r.items.length) return r.items[0].path;
    } catch (e) { /* bo qua, fallback ben duoi */ }
    return state.active || null;
  }

  function agentSetStatus(text, cls) {
    const el = $("#agentStatus");
    el.hidden = false;
    el.textContent = text;
    el.className = "status-pill " + (cls || "");
  }

  async function runAgent() {
    if (state.agentRunning) return;
    const target = await pickAgentTarget();
    if (!target) return toast("Chua co file nao de chay - mo 1 file hoac them file test vao du an", "warn");
    if (state.dirty[target]) await saveFile();

    state.agentRunning = true;
    agentAbort = false;
    $("#btnAgent").disabled = true;
    $("#btnAgentStop").hidden = false;
    agentSetStatus("vong 1/" + AGENT_MAX_ITER);

    addMsg("bot",
      "<p>&#129302; <b>Agent bat dau</b> - muc tieu: chay <code>" + esc(target) + "</code> cho het loi " +
      "(toi da " + AGENT_MAX_ITER + " vong). Agent se tu doc ca du an, hoi AI sua, ghi file, roi chay lai.</p>");

    let success = false;
    for (let i = 1; i <= AGENT_MAX_ITER; i++) {
      if (agentAbort) {
        addMsg("bot", '<p class="dim">⏹ Agent da dung theo yeu cau.</p>');
        break;
      }
      agentSetStatus("vong " + i + "/" + AGENT_MAX_ITER);

      let res;
      try {
        const r = await api("/api/run", { path: target, timeout: 25 });
        res = r.result;
      } catch (e) {
        addMsg("bot", '<p class="bad">✘ Khong chay duoc <code>' + esc(target) + "</code>: " + esc(e.message) + "</p>");
        break;
      }
      state.lastRun = res;
      if (state.active === target) {
        setTerm('<span class="cmd">$ ' + esc(res.cmd) + '</span>\n' +
          (res.output ? esc(res.output) : '<span class="dim">(khong co output)</span>') + '\n' +
          '<span class="' + (res.ok ? "ok" : "bad") + '">' + (res.ok ? "✔ xong (exit 0)" : "✘ loi (exit " + res.code + ")") + '</span>');
        $("#termStatus").textContent = res.ok ? "thanh cong" : "co loi";
        $("#termStatus").className = "status-pill " + (res.ok ? "ok" : "err");
      }

      if (res.ok) {
        addMsg("bot", "<p>✔ <b>Vong " + i + ":</b> chay thanh cong (exit 0). Agent dung lai o day.</p>" +
          (res.output ? '<pre><code>' + esc(res.output.slice(0, 1500)) + '</code></pre>' : ""));
        agentSetStatus("xong - thanh cong", "ok");
        success = true;
        break;
      }

      addMsg("bot", "<p>✘ <b>Vong " + i + ":</b> chay loi (exit " + res.code + "). Dang doc du an va hoi AI sua...</p>" +
        '<pre><code>' + esc((res.output || "(khong co output)").slice(0, 1500)) + '</code></pre>');

      if (agentAbort) { addMsg("bot", '<p class="dim">⏹ Agent da dung theo yeu cau.</p>'); break; }

      let ctxBlock = "";
      try {
        const pc = await api("/api/project-context?path=" + encodeURIComponent(state.project) + "&budget=50000");
        ctxBlock = "=== NGU CANH DU AN (" + pc.project + ", " + pc.included.length + "/" + pc.total_files +
          " file) ===\n" + pc.text + "\n=== HET NGU CANH DU AN ===\n\n";
      } catch (e) { /* van tiep tuc, chi la khong co ngu canh toan du an */ }

      const prompt = ctxBlock +
        "Khi chay file `" + target + "` (vong sua loi " + i + "/" + AGENT_MAX_ITER + ") bi loi, day la toan bo output:\n```\n" +
        (res.output || "(khong co output)").slice(0, 4000) + "\n```\n\n" +
        "Hay tim nguyen nhan trong toan bo ngu canh du an o tren va sua. Tra ve day du noi dung cac file " +
        "can sua (khong duoc cat bot, khong chi ghi phan thay doi), moi file la 1 khoi code rieng dung dinh " +
        "dang ```<ngon_ngu> path=\"duong/dan/file\" .";

      let replyText;
      try {
        replyText = await chatComplete([{ role: "user", content: prompt }],
          { model: state.settings ? state.settings.model : undefined });
      } catch (e) {
        addMsg("bot", '<p class="bad">✘ Goi AI loi: ' + esc(e.message) + "</p>");
        break;
      }

      addMsg("bot", renderMarkdown(replyText || "(AI khong tra ve noi dung)"));

      const blocks = extractPathBlocks(replyText);
      if (!blocks.length) {
        addMsg("bot", '<p class="bad">AI khong tra ve khoi code co <code>path=</code> nen agent khong tu ghi ' +
          'duoc vao file. Dung lai - ban co the tu bam nut "Ghi vao file" o tren neu thay code phu hop.</p>');
        break;
      }

      try {
        const wr = await api("/api/files-batch", { files: blocks.map((b) => ({ path: b.path, content: b.code })) });
        if (wr.errors && wr.errors.length) {
          addMsg("bot", '<p class="bad">Ghi file loi: ' + esc(wr.errors.map((e) => e.path + ": " + e.error).join("; ")) + "</p>");
          break;
        }
        await afterFilesWritten(blocks.map((b) => b.path));
        addMsg("bot", "<p>&#128190; Da ghi " + blocks.length + " file (" +
          esc(blocks.map((b) => b.path).join(", ")) + "). Chay lai...</p>");
      } catch (e) {
        addMsg("bot", '<p class="bad">Ghi file loi: ' + esc(e.message) + "</p>");
        break;
      }

      if (i === AGENT_MAX_ITER) {
        addMsg("bot", "<p>⏹ Agent dung vi da het " + AGENT_MAX_ITER + " vong ma van con loi. " +
          "Ban co the bam lai Agent de chay them vong moi, hoac tu sua tiep.</p>");
        agentSetStatus("dung - het vong", "err");
      }
    }

    if (success) { /* status da duoc dat o tren */ }
    else if (!agentAbort && $("#agentStatus").textContent.indexOf("het vong") < 0) {
      agentSetStatus("dung", "err");
    }

    state.agentRunning = false;
    $("#btnAgent").disabled = false;
    $("#btnAgentStop").hidden = true;
    setTimeout(() => { if (!state.agentRunning) $("#agentStatus").hidden = true; }, 6000);
  }

  function stopAgent() {
    if (!state.agentRunning) return;
    agentAbort = true;
    toast("Dang dung agent sau buoc hien tai...", "");
  }

  function updateCtxPills() {
    const box = $("#chatCtx");
    box.innerHTML = "";
    if (state.active) {
      const p = document.createElement("div");
      p.className = "ctx-pill";
      p.innerHTML = "📄 <b>" + esc(state.active.split("/").pop()) + "</b>";
      box.appendChild(p);
    }
  }

  /* ---------------- context menu ---------------- */
  function showCtx(x, y, node) {
    const menu = $("#ctxMenu");
    menu.innerHTML = "";
    const add = (label, fn, danger) => {
      const b = document.createElement("button");
      b.textContent = label;
      if (danger) b.className = "danger";
      b.onclick = () => { hideCtx(); fn(); };
      menu.appendChild(b);
    };
    const isDir = node.type === "dir";
    const parent = node.path.includes("/") ? node.path.slice(0, node.path.lastIndexOf("/")) : state.project;

    if (!isDir) add("📂 Mo", () => openFile(node.path));
    if (isDir) {
      add("📄 File moi trong day", () => newFile(node.path));
      add("📁 Thu muc con", () => newFolder(node.path));
    }
    add("✏ Đoi ten", () => renameNode(node));
    add("⬇ Tai ve", () => downloadNode(node));
    if (isDir) add("📦 Nen ZIP thu muc nay", () => exportZip(node.path));
    menu.appendChild(document.createElement("hr"));
    add("🗑 Xoa", () => deleteNode(node), true);

    menu.hidden = false;
    const rect = menu.getBoundingClientRect();
    menu.style.left = Math.min(x, window.innerWidth - rect.width - 8) + "px";
    menu.style.top = Math.min(y, window.innerHeight - rect.height - 8) + "px";
  }

  function hideCtx() { $("#ctxMenu").hidden = true; }

  async function newFile(dir) {
    const name = await promptAsk("Tao file moi", "Ten file (vd: main.py)", "");
    if (!name) return;
    const path = (dir || state.project) + "/" + name;
    try {
      await api("/api/file", { path, content: "" });
      await refreshTree();
      openFile(path);
    } catch (e) { toast(e.message, "bad"); }
  }

  async function newFolder(dir) {
    const name = await promptAsk("Tao thu muc", "Ten thu muc", "");
    if (!name) return;
    try {
      await api("/api/mkdir", { path: (dir || state.project) + "/" + name });
      await refreshTree();
      toast("Da tao thu muc", "ok");
    } catch (e) { toast(e.message, "bad"); }
  }

  async function renameNode(node) {
    const nn = await promptAsk("Doi ten", "Ten moi", node.name);
    if (!nn || nn === node.name) return;
    const parent = node.path.includes("/") ? node.path.slice(0, node.path.lastIndexOf("/")) : "";
    try {
      await api("/api/rename", { path: node.path, newPath: parent ? parent + "/" + nn : nn });
      await refreshTree();
      closeTab(node.path);
      toast("Da doi ten", "ok");
    } catch (e) { toast(e.message, "bad"); }
  }

  async function deleteNode(node) {
    if (!confirm("Xoa \"" + node.path + "\"? Khong hoan tac duoc.")) return;
    try {
      await api("/api/delete", { path: node.path });
      closeTab(node.path);
      await refreshTree();
      toast("Da xoa", "ok");
    } catch (e) { toast(e.message, "bad"); }
  }

  function downloadNode(node) {
    if (node.type === "dir") return exportZip(node.path);
    const url = "/api/file?path=" + encodeURIComponent(node.path);
    fetch(url).then((r) => r.json()).then((d) => {
      const blob = new Blob([d.content], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = node.name;
      a.click();
    }).catch((e) => toast(e.message, "bad"));
  }

  async function exportZip(path) {
    const target = path || state.project;
    toast("Dang nen ZIP...", "");
    try {
      const r = await api("/api/zip", { path: target });
      const a = document.createElement("a");
      a.href = r.url;
      a.download = r.name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      toast("Da xuat " + r.name + " (" + fmtSize(r.size) + ")", "ok");
    } catch (e) { toast(e.message, "bad"); }
  }

  /* ---------------- prompt modal ---------------- */
  let promptResolve = null;
  function promptAsk(title, label, value) {
    $("#promptTitle").textContent = title;
    $("#promptLabel").textContent = label;
    const inp = $("#promptInput");
    inp.value = value || "";
    $("#promptModal").hidden = false;
    setTimeout(() => inp.focus(), 40);
    return new Promise((res) => { promptResolve = res; });
  }
  function closePrompt(v) {
    $("#promptModal").hidden = true;
    if (promptResolve) { promptResolve(v); promptResolve = null; }
  }

  /* ---------------- settings modal ---------------- */
  function openSettings() {
    const s = state.settings || {};
    $("#setBaseUrl").value = s.base_url || "";
    $("#setApiKey").value = "";
    $("#setApiKey").placeholder = s.api_key_set ? s.api_key_masked + " (de trong neu khong doi)" : "sk-...";
    $("#keyState").textContent = s.api_key_set ? "Da luu key: " + s.api_key_masked : "Chua co API key";
    $("#setTemp").value = s.temperature;
    $("#setMax").value = s.max_tokens;
    $("#setSys").value = s.system_prompt || "";
    $("#setStream").checked = s.stream !== false;
    state.models = (s.models || []).slice();
    renderModelsEdit();
    $("#connResult").textContent = "";
    $("#settingsModal").hidden = false;
  }

  async function saveSettings() {
    const patch = {
      base_url: $("#setBaseUrl").value.trim(),
      temperature: parseFloat($("#setTemp").value) || 0.3,
      max_tokens: parseInt($("#setMax").value, 10) || 8192,
      system_prompt: $("#setSys").value,
      stream: $("#setStream").checked,
      models: state.models,
    };
    const key = $("#setApiKey").value.trim();
    if (key) patch.api_key = key;
    try {
      const r = await api("/api/settings", patch);
      applySettings(r.settings);
      $("#settingsModal").hidden = true;
      toast("Da luu cai dat", "ok");
    } catch (e) { toast(e.message, "bad"); }
  }

  async function testConnection() {
    const out = $("#connResult");
    out.textContent = "Dang test...";
    const key = $("#setApiKey").value.trim();
    if (key) await api("/api/settings", { api_key: key, base_url: $("#setBaseUrl").value.trim() });
    try {
      const r = await api("/api/test-connection", {});
      if (r.ok) {
        out.textContent = "✔ Ket noi OK - " + r.count + " model (" + r.ms + "ms)";
        out.style.color = "var(--green)";
      } else {
        out.textContent = "✘ " + r.error;
        out.style.color = "var(--red)";
      }
    } catch (e) {
      out.textContent = "✘ " + e.message;
      out.style.color = "var(--red)";
    }
  }

  async function fetchModels() {
    const out = $("#connResult");
    out.textContent = "Dang lay danh sach model...";
    try {
      const r = await api("/api/models", {});
      if (!r.ok) throw new Error(r.error || "Khong lay duoc");
      applySettings((await api("/api/state")).settings);
      out.textContent = "✔ Da cap nhat " + r.models.length + " model";
      out.style.color = "var(--green)";
    } catch (e) {
      out.textContent = "✘ " + e.message;
      out.style.color = "var(--red)";
    }
  }

  /* ---------------- splitter ---------------- */
  function initSplitter(handle, target, side) {
    handle.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const el = $("#" + target);
      const startX = e.clientX, startY = e.clientY;
      const rect = el.getBoundingClientRect();
      const isH = handle.classList.contains("drag-h");
      document.body.style.cursor = isH ? "row-resize" : "col-resize";
      const move = (ev) => {
        if (isH) {
          const h = Math.max(70, Math.min(rect.height + (startY - ev.clientY), window.innerHeight - 220));
          el.style.height = h + "px";
          el.style.flexBasis = h + "px";
        } else {
          if (side === "left") {
            const w = Math.max(160, Math.min(rect.width + (ev.clientX - startX), 520));
            el.style.width = w + "px";
            el.style.flexBasis = w + "px";
          } else {
            const w = Math.max(300, Math.min(rect.width + (startX - ev.clientX), 700));
            el.style.width = w + "px";
            el.style.flexBasis = w + "px";
          }
        }
        if (editor) editor.refresh();
      };
      const up = () => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        document.body.style.cursor = "";
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    });
  }

  /* ---------------- boot ---------------- */
  async function boot() {
    loadChatFromStorage();
    restoreChatDraftIfAny();
    initEditor();
    initSplitter($('.drag-v[data-target="sidebar"]'), "sidebar", "left");
    initSplitter($('.drag-v[data-target="chat"]'), "chat", "right");
    initSplitter($('.drag-h[data-target="terminal"]'), "terminal", "bottom");
    initDragDrop();

    try {
      const st = await api("/api/state");
      state.version = st.version;
      applySettings(st.settings);
      const projects = st.projects || [];
      if (projects.length && !projects.includes(state.project)) state.project = projects[0];
      $("#projectName").textContent = state.project;
      const rb = $("#runBadges");
      rb.innerHTML =
        '<span class="rb">Py <b>' + esc(st.runtimes.python) + '</b></span>' +
        (st.runtimes.node ? '<span class="rb">Node <b>' + esc(st.runtimes.node.replace("v", "")) + '</b></span>' : "") +
        (st.runtimes.php ? '<span class="rb">PHP <b>' + esc(st.runtimes.php) + '</b></span>' : "");
      await refreshTree();
      updateCtxPills();
      refreshProjectCategory();
    } catch (e) {
      toast("Khong ket noi duoc may chu: " + e.message, "bad");
    }

    // ---------- events ----------
    $("#btnSaveSettings").onclick = saveSettings;
    $("#btnSettings").onclick = openSettings;
    $("#btnTestConn").onclick = testConnection;
    $("#btnFetchModels").onclick = fetchModels;
    $("#btnAddModel").onclick = () => {
      state.models.push({ id: "", label: "", tag: "", note: "", vendor: "other" });
      renderModelsEdit();
    };
    $("#btnExport").onclick = () => exportZip(state.project);
    $("#btnRefresh").onclick = refreshTree;
    $("#btnNewFile").onclick = () => newFile(state.project);
    $("#btnNewFolder").onclick = () => newFolder(state.project);
    $("#btnUpload").onclick = () => $("#fileInput").click();
    $("#btnRun").onclick = runFile;
    $("#btnClearTerm").onclick = () => setTerm('<span class="dim">Da xoa.</span>');
    $("#btnStopRun").onclick = () => toast("Khong dung duoc tien trinh dang chay (cho no xong)", "warn");
    $("#btnSend").onclick = send;
    $("#btnStopChat").onclick = () => {
      state.userStoppedChat = true; // bam Dung thi KHONG tu dong thu lai (khac voi mat mang)
      if (state.abortCtl) state.abortCtl.abort();
    };
    setAutoApply(state.autoApply);
    $("#btnAutoApply").onclick = () => {
      setAutoApply(!state.autoApply);
      toast(state.autoApply ? "Tu ap dung: BAT - AI se tu dong tao/ghi full code vao file va thu muc" : "Tu ap dung: TAT", state.autoApply ? "ok" : "");
    };
    setAutoReadProject(state.autoReadProject);
    const btnAutoRead = $("#btnAutoRead");
    if (btnAutoRead) {
      btnAutoRead.onclick = () => {
        setAutoReadProject(!state.autoReadProject);
        toast(state.autoReadProject ? "Tu doc file: BAT - AI se tu dong doc toan bo file trong du an" : "Tu doc file: TAT", state.autoReadProject ? "ok" : "");
      };
    }
    $("#btnAttach").onclick = attachCurrent;
    $("#btnAttach2").onclick = attachCurrent;
    $("#btnAttachProject").onclick = attachWholeProject;
    $("#btnAttachImage").onclick = pickDemoImages;
    $("#imgInput").onchange = (e) => {
      handleDemoImages(e.target.files);
      e.target.value = "";
    };
    // Gui file BAT KY ngoai may (khong thuoc du an hien tai) de AI doc/phan tich -
    // tai dung dung logic voi keo-tha vao khung chat (handleChatDrop): anh thi
    // dinh kem nhu anh demo, file van ban thi doc noi dung dinh kem vao tin nhan.
    $("#btnAttachExternal").onclick = () => $("#externalFileInput").click();
    $("#externalFileInput").onchange = async (e) => {
      await handleChatDrop(e.target.files);
      e.target.value = "";
    };
    $("#btnAgent").onclick = runAgent;
    $("#btnAgentStop").onclick = stopAgent;
    $("#btnNewChat").onclick = () => {
      archiveCurrentChatIfAny(); // luu cuoc hien tai vao Lich su truoc khi xoa trang
      state.chat = [];
      clearStreamDraft();
      try { localStorage.removeItem(CHAT_KEY); } catch (e) {}
      $("#messages").innerHTML = "";
      addMsg("bot", "<p>Cuoc tro chuyen moi. Hoi gi di 👇</p>");
    };
    $("#btnChatHistory").onclick = () => {
      renderChatHistoryList();
      $("#chatHistoryModal").hidden = false;
    };
    $("#modelBtn").onclick = (e) => {
      e.stopPropagation();
      $("#modelMenu").classList.toggle("open");
    };
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".model-wrap")) $("#modelMenu").classList.remove("open");
      if (!e.target.closest(".ctx-menu")) hideCtx();
    });
    $("#btnToggleSide").onclick = () => $("#sidebar").classList.toggle("open");
    $("#btnToggleChat").onclick = () => $("#chat").classList.toggle("open");
    $("#btnOpenFolder").onclick = (e) => {
      e.preventDefault();
      openProjectsModal();
    };
    $("#projectChip").onclick = openProjectsModal;
    $("#btnRunWeb").onclick = runWeb;
    const previewClose = document.getElementById("btnPreviewClose");
    if (previewClose) previewClose.onclick = () => { const m = document.getElementById("previewModal"); const f = document.getElementById("previewFrame"); if (m) m.hidden = true; if (f) f.src = "about:blank"; };
    const previewReload = document.getElementById("btnPreviewReload");
    if (previewReload) previewReload.onclick = () => { const f = document.getElementById("previewFrame"); if (f && f.contentWindow) f.contentWindow.location.reload(); };
    const previewExternal = document.getElementById("btnPreviewExternal");
    if (previewExternal) previewExternal.onclick = () => { const f = document.getElementById("previewFrame"); if (f && f.src) window.open(f.src, "_blank", "noopener"); };
    $("#btnImportZip").onclick = () => $("#zipInput").click();
    const btnZipBar = $("#btnImportZipBar");
    if (btnZipBar) btnZipBar.onclick = () => $("#zipInput").click();
    const btnSaveFile = $("#btnSaveFile");
    if (btnSaveFile) btnSaveFile.onclick = () => saveFile(false);
    const btnSaveAll = $("#btnSaveAll");
    if (btnSaveAll) btnSaveAll.onclick = saveAllFiles;
    const msgEl = $("#messages");
    if (msgEl) {
      msgEl.addEventListener("scroll", () => {
        stickToBottom = isMessagesNearBottom();
        updateJumpBottomBtn();
      }, { passive: true });
    }
    const btnJump = $("#btnJumpBottom");
    if (btnJump) {
      btnJump.onclick = () => {
        const m = $("#messages");
        if (m) m.scrollTop = m.scrollHeight;
        stickToBottom = true;
        btnJump.hidden = true;
      };
    }
    $("#zipInput").onchange = (e) => {
      const f = (e.target.files || [])[0];
      e.target.value = "";
      openZipModeModal(f);
    };
    $("#btnProjImportZip").onclick = () => $("#zipInput").click();
    $("#btnZipModeNew").onclick = () => {
      $("#zipModeModal").hidden = true;
      importZipFile(pendingZipFile, false);
      pendingZipFile = null;
    };
    $("#btnZipModeEdit").onclick = () => {
      $("#zipModeModal").hidden = true;
      importZipFile(pendingZipFile, true);
      pendingZipFile = null;
    };
    $("#btnProjGo").onclick = () => {
      const n = $("#newProjName").value.trim();
      if (!n) return toast("Go ten du an truoc da", "warn");
      $("#projectsModal").hidden = true;
      switchProject(n);
    };
    $("#newProjName").onkeydown = (e) => { if (e.key === "Enter") $("#btnProjGo").click(); };

    $$("[data-close]").forEach((b) => (b.onclick = () => {
      const mask = b.closest(".modal-mask");
      if (mask) mask.hidden = true;
      closePrompt(null);
    }));
    $("#promptOk").onclick = () => closePrompt($("#promptInput").value.trim());
    $("#promptInput").onkeydown = (e) => { if (e.key === "Enter") closePrompt($("#promptInput").value.trim()); };

    $("#fileInput").onchange = async (e) => {
      const files = Array.from(e.target.files || []);
      for (const f of files) {
        try {
          await fetch("/api/upload?path=" + encodeURIComponent(state.project) + "&name=" + encodeURIComponent(f.name), {
            method: "POST", body: f,
          });
        } catch (err) { toast("Upload loi: " + err.message, "bad"); }
      }
      e.target.value = "";
      await refreshTree();
      toast("Da upload " + files.length + " file", "ok");
    };

    $$(".chip").forEach((c) => {
      c.onclick = async () => {
        const q = c.dataset.q;
        if (c.dataset.attachProject) {
          await attachWholeProject();
        } else if (state.active) {
          attachCurrent();
        } else {
          return toast("Mo 1 file truoc da", "warn");
        }
        $("#input").value = q;
        send();
      };
    });

    $("#input").addEventListener("input", () => { autoGrow(); updateTokenHint(); });
    $("#input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
    });
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); saveFile(); }
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); runFile(); }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        $("#input").focus();
      }
      if (e.key === "Escape") {
        $("#modelMenu").classList.remove("open");
        hideCtx();
      }
    });

    window.addEventListener("beforeunload", (e) => {
      if (Object.values(state.dirty).some(Boolean)) { e.preventDefault(); e.returnValue = ""; }
    });
  }

  async function switchProject(name) {
    const clean = String(name).replace(/[\\/]/g, "").trim();
    if (!clean) return;
    try {
      const r = await api("/api/project", { name: clean });
      state.project = clean;
      localStorage.setItem("fosta.project", clean);
      $("#projectName").textContent = clean;
      renderCatPill(r);
      state.openDirs.clear();
      state.tabs.forEach((t) => closeTab(t.path));
      await refreshTree();
      toast("Da chuyen sang " + clean, "ok");
    } catch (e) { toast(e.message, "bad"); }
  }

  // ---------- cau noi cho cac module ngoai (agent-build.js...) dung chung state/API ----------
  window.FostaApp = {
    getProject: () => state.project,
    switchProject: switchProject,
    refreshTree: refreshTree,
    afterFilesWritten: afterFilesWritten,
    openFile: openFile,
    toast: toast,
    addMsg: addMsg,
    renderMarkdown: renderMarkdown,
    esc: esc,
    downscaleImage: downscaleImage,
    safeSlice: safeSlice,
  };

  // CoderX client auto-ping: khi tab dang mo, tu ping /ping moi 60 giay
  setInterval(() => {
    fetch("/ping", { cache: "no-store" }).catch(() => {});
  }, 60000);

  document.addEventListener("DOMContentLoaded", boot);
})();
