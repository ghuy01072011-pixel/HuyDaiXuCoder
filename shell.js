/* ================= FostaCode Studio - shell.js =================
   Terminal tuong tac that: mo 1 phien shell that o backend (core/ptyshell),
   go/dan lenh vao o duoi, output chay lien tuc nhu mo terminal that -
   doc lap voi app.js, chi dua vao cac id da them trong index.html.
*/
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);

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
    return (s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  /* ---- lam sach ANSI tho: bo cac chuoi dieu khien con tro/che do, giu
     mau co ban bang span, xu ly \r nhu overwrite dong hien tai ---- */
  const SGR_COLOR = {
    30: "#6b7280", 31: "#f85149", 32: "#64e6a0", 33: "#e3b341",
    34: "#58a6ff", 35: "#d2a8ff", 36: "#56d4dd", 37: "#c9d1d9",
    90: "#8b949e", 91: "#ff7b72", 92: "#7ee787", 93: "#f2cc60",
    94: "#79c0ff", 95: "#e2a8ff", 96: "#76e3ea", 97: "#f0f6fc",
  };

  function ansiToHtml(raw) {
    // bo cac chuoi dieu khien khong phai mau (che do man hinh, con tro, title...)
    let s = raw.replace(/\x1b\][^\x07]*\x07/g, "");              // OSC
    s = s.replace(/\x1b[PX^_][\s\S]*?\x1b\\/g, "");                // DCS/APC
    s = s.replace(/\x1b\[\?[0-9;]*[hl]/g, "");                     // DEC private modes (vd bracketed paste)
    s = s.replace(/\x1b\[[0-9;]*[ABCDEFGJKST]/g, "");              // di chuyen/xoa man hinh
    s = s.replace(/\x1b\[[0-9;]*[Hf]/g, "");
    s = s.replace(/\x07/g, "");
    s = s.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, "");

    let out = "";
    let openSpan = false;
    let i = 0;
    while (i < s.length) {
      const m = /\x1b\[([0-9;]*)m/.exec(s.slice(i, i + 24));
      if (m && s.slice(i, i + m[0].length) === m[0]) {
        const codes = (m[1] || "0").split(";").map((n) => parseInt(n, 10) || 0);
        if (openSpan) { out += "</span>"; openSpan = false; }
        let color = null, bold = false;
        codes.forEach((c) => {
          if (c === 0) { color = null; bold = false; }
          else if (c === 1) bold = true;
          else if (SGR_COLOR[c]) color = SGR_COLOR[c];
        });
        if (color || bold) {
          out += '<span style="' + (color ? "color:" + color + ";" : "") + (bold ? "font-weight:700;" : "") + '">';
          openSpan = true;
        }
        i += m[0].length;
        continue;
      }
      const ch = s[i];
      if (ch === "\r") { i++; continue; }  // bo qua CR tho, giu don gian
      out += esc(ch);
      i++;
    }
    if (openSpan) out += "</span>";
    return out;
  }

  const st = { id: null, cursor: 0, timer: null, alive: false };

  function setStatus(text, cls) {
    const el = $("#shellStatus");
    if (!el) return;
    el.textContent = text;
    el.className = "status-pill " + (cls || "");
  }

  function append(text) {
    if (!text) return;
    const out = $("#shellOutput");
    if (!out) return;
    const atBottom = out.scrollTop + out.clientHeight >= out.scrollHeight - 12;
    out.insertAdjacentHTML("beforeend", ansiToHtml(text));
    if (atBottom) out.scrollTop = out.scrollHeight;
  }

  function clearScreen() {
    const out = $("#shellOutput");
    if (out) out.innerHTML = "";
  }

  async function poll() {
    if (!st.id) return;
    try {
      const r = await api("/api/term/read?id=" + encodeURIComponent(st.id) + "&cursor=" + st.cursor);
      st.cursor = r.cursor;
      st.alive = r.alive;
      if (r.data) append(r.data);
      setStatus(r.alive ? "dang chay" : "da dong", r.alive ? "ok" : "err");
    } catch (e) {
      st.alive = false;
      setStatus("mat ket noi", "err");
      stopPolling();
    }
  }

  function startPolling() {
    stopPolling();
    st.timer = setInterval(poll, 180);
  }
  function stopPolling() {
    if (st.timer) clearInterval(st.timer);
    st.timer = null;
  }

  async function openNew(projectPathHint, initCmd) {
    clearScreen();
    setStatus("dang mo...", "");
    try {
      const r = await api("/api/term/open", { path: projectPathHint || "", init_cmd: initCmd || "" });
      st.id = r.id;
      st.cursor = 0;
      st.alive = true;
      setStatus("dang chay - " + r.cwd, "ok");
      startPolling();
    } catch (e) {
      setStatus("loi: " + e.message, "err");
    }
  }

  async function closeCurrent() {
    stopPolling();
    if (st.id) {
      try { await api("/api/term/close", { id: st.id }); } catch (e) { /* bo qua */ }
    }
    st.id = null;
    st.alive = false;
    setStatus("da dong", "");
  }

  async function sendRaw(text) {
    if (!st.id) {
      await openNew();
      await new Promise((r) => setTimeout(r, 250));
    }
    if (!st.id) return;
    try {
      await api("/api/term/write", { id: st.id, data: text });
    } catch (e) {
      setStatus("loi ghi: " + e.message, "err");
    }
  }

  function currentProject() {
    const el = $("#projectName");
    return (el && el.textContent.trim()) || "";
  }

  function wireInput() {
    const ta = $("#shellInput");
    if (!ta) return;

    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        const text = ta.value;
        ta.value = "";
        ta.style.height = "auto";
        sendRaw(text + "\n");
        return;
      }
      // Ctrl+C -> gui tin hieu ngat tien trinh dang chay trong shell
      if (e.ctrlKey && e.key.toLowerCase() === "c" && !window.getSelection().toString()) {
        if (document.activeElement === ta && ta.value === "") {
          e.preventDefault();
          sendRaw("\x03");
        }
      }
    });

    // dan nhieu dong -> gui thang xuong shell, giong dan vao 1 terminal that
    ta.addEventListener("paste", (e) => {
      const text = (e.clipboardData || window.clipboardData).getData("text");
      if (text && text.indexOf("\n") !== -1) {
        e.preventDefault();
        sendRaw(text.endsWith("\n") ? text : text + "\n");
      }
    });

    ta.addEventListener("input", () => {
      ta.style.height = "auto";
      ta.style.height = Math.min(ta.scrollHeight, 140) + "px";
    });
  }

  function wireTabs() {
    const tabOut = $("#termTabOut");
    const tabShell = $("#termTabShell");
    const actOut = $("#termActionsOut");
    const actShell = $("#termActionsShell");
    const bodyOut = $("#termBody");
    const shellWrap = $("#shellWrap");

    function show(panel) {
      const isShell = panel === "shell";
      if (tabOut) tabOut.classList.toggle("active", !isShell);
      if (tabShell) tabShell.classList.toggle("active", isShell);
      if (actOut) actOut.hidden = isShell;
      if (actShell) actShell.hidden = !isShell;
      if (bodyOut) bodyOut.hidden = isShell;
      if (shellWrap) shellWrap.hidden = !isShell;
      if (isShell && !st.id) openNew(currentProject());
    }

    if (tabOut) tabOut.onclick = () => show("out");
    if (tabShell) tabShell.onclick = () => show("shell");

    window.FostaShell = {
      show: show,
      attachSession: function (sid) {
        show("shell");
        stopPolling();
        clearScreen();
        st.id = sid;
        st.cursor = 0;
        st.alive = true;
        startPolling();
      },
    };
  }

  function wireButtons() {
    const btnNew = $("#btnShellNew");
    const btnClear = $("#btnShellClear");
    const btnClose = $("#btnShellClose");
    if (btnNew) btnNew.onclick = () => openNew(currentProject());
    if (btnClear) btnClear.onclick = clearScreen;
    if (btnClose) btnClose.onclick = closeCurrent;
  }

  document.addEventListener("DOMContentLoaded", () => {
    wireTabs();
    wireInput();
    wireButtons();
  });
})();
