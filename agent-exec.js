/* ================= FostaCode Studio - agent-exec.js =================
   "Agent: tu chay lenh" - AI tu viet lenh shell/python, backend tu chay
   (qua /api/exec, /api/exec-python), ket qua duoc dua nguoc lai cho AI,
   lap lai toi da N vong cho den khi AI bao xong. Doc lap voi app.js.
*/
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);
  const MAX_ITER = 8;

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

  // Goi /api/chat va TU DONG hoi AI "viet tiep" neu may chu CAT NGANG cau tra
  // loi vi cham gioi han max_tokens (finish_reason === "length"), thay vi
  // tuong nham la AI khong con lenh nao nua va dung agent giua chung.
  const CHAT_MAX_CONTINUE = 10;

  // Quet fence an toan (dong bo voi app.js/agent-build.js) - xem giai thich
  // chi tiet trong agent-build.js: tranh hieu nham vi du code long ben trong
  // la dau ket thuc noi dung.
  function scanFences(text) {
    const src = (text || "").replace(/\r\n/g, "\n");
    const lines = src.split("\n");
    let open = null;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (open) {
        const close = /^(`{3,})[ \t]*$/.exec(line);
        if (close && close[1].length >= open.len) { open = null; }
        continue;
      }
      const start = /^(`{3,})(.*)$/.exec(line);
      if (start) open = { len: start[1].length };
    }
    return { openFence: open };
  }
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
          "viet, KHONG mo dau lai tu dau.)" },
      ]);
    }
    return acc;
  }

  function esc(s) {
    return (s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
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

  function addMsg(role, html) {
    const box = $("#messages");
    if (!box) return;
    const wrap = document.createElement("div");
    wrap.className = "msg " + role;
    wrap.innerHTML =
      '<div class="avatar ' + role + '">' + (role === "bot" ? "AI" : "B") + "</div>" +
      '<div class="bubble">' + html + "</div>";
    box.appendChild(wrap);
    box.scrollTop = box.scrollHeight;
  }

  function currentProject() {
    const el = $("#projectName");
    return (el && el.textContent.trim()) || "";
  }

  // tim khoi lenh dau tien AI muon agent tu chay: ```bash / ```sh / ```shell
  // hoac ```python / ```py - khong duoc co path= (path= la danh cho ghi file,
  // khac muc dich voi exec).
  function extractExecBlock(text) {
    const re = /```([a-zA-Z0-9_-]*)\s*\n([\s\S]*?)```/g;
    let m;
    while ((m = re.exec(text || ""))) {
      const lang = (m[1] || "").toLowerCase().trim();
      const body = m[2];
      if (/path\s*=/.test(m[1] || "")) continue;
      if (["bash", "sh", "shell", "zsh"].includes(lang)) return { kind: "shell", code: body.trim() };
      if (["python", "py", "python3"].includes(lang)) return { kind: "python", code: body.trim() };
    }
    return null;
  }

  function systemPrompt() {
    return (
      "Ban la AI agent duoc phep TU CHAY LENH trong FostaCode Studio de hoan thanh yeu cau. " +
      "Khi can chay lenh shell hay dua CHINH XAC MOT khoi code ```bash ... ``` chua lenh do. " +
      "Khi can chay mot doan Python hay dua CHINH XAC MOT khoi code ```python ... ``` chua code do. " +
      "Moi luot chi dua DUNG MOT khoi lenh duy nhat (khong dua nhieu khoi), vi he thong se tu chay " +
      "khoi dau tien va gui lai ket qua (stdout/stderr/exit code) cho ban o luot sau. " +
      "Lenh chay trong thu muc du an hien tai, co toan quyen nhu nguoi dung dang mo may (khong sandbox) " +
      "nen can than voi lenh xoa/ghi de. Khi da hoan thanh yeu cau (khong can chay gi them), TRA LOI " +
      "BANG VAN BAN THUONG bat dau bang 'XONG:' va tom tat ket qua, KHONG duoc dua khoi lenh nao nua."
    );
  }

  let running = false;
  let aborted = false;

  function setBtn() {
    const btn = $("#btnAgentExec");
    if (!btn) return;
    btn.classList.toggle("active", running);
    btn.innerHTML = running
      ? "&#9881; Dung agent lenh"
      : "&#9881; Agent: tu chay lenh";
  }

  async function run() {
    if (running) {
      aborted = true;
      return;
    }
    const input = $("#input");
    const task = (input && input.value.trim()) || "";
    if (!task) {
      miniToast("Go yeu cau vao o chat truoc, roi bam Agent: tu chay lenh", "warn");
      return;
    }
    if (input) input.value = "";

    running = true;
    aborted = false;
    setBtn();

    addMsg("user", "<p>" + esc(task) + "</p>");
    addMsg("bot", "<p>&#9881; <b>Agent tu chay lenh bat dau</b> - toi da " + MAX_ITER +
      " vong, se tu viet va tu chay lenh shell/python de hoan thanh yeu cau tren.</p>");

    let cfg = null;
    try {
      const st = await api("/api/state");
      cfg = st.settings;
    } catch (e) { /* van tiep tuc voi model mac dinh */ }

    const project = currentProject();
    const messages = [{ role: "user", content: task }];

    for (let i = 1; i <= MAX_ITER; i++) {
      if (aborted) {
        addMsg("bot", '<p class="dim">&#9208; Agent lenh da dung theo yeu cau.</p>');
        break;
      }

      let replyText;
      try {
        replyText = await chatComplete(messages, {
          model: cfg ? cfg.model : undefined,
          system_prompt: systemPrompt(),
        });
      } catch (e) {
        addMsg("bot", '<p class="bad">&#10008; Goi AI loi: ' + esc(e.message) + "</p>");
        break;
      }

      messages.push({ role: "assistant", content: replyText });
      const block = extractExecBlock(replyText);

      if (!block) {
        addMsg("bot", "<p>" + esc(replyText || "(AI khong tra ve noi dung)").replace(/\n/g, "<br>") + "</p>");
        break;
      }

      addMsg("bot",
        "<p>&#9881; <b>Vong " + i + "</b> - dang chay " + (block.kind === "python" ? "python" : "shell") + ":</p>" +
        "<pre><code>" + esc(block.code) + "</code></pre>");

      let res;
      try {
        if (block.kind === "python") {
          const r = await api("/api/exec-python", { code: block.code, cwd: project, timeout: 60 });
          res = r.result;
        } else {
          const r = await api("/api/exec", { cmd: block.code, cwd: project, timeout: 60 });
          res = r.result;
        }
      } catch (e) {
        addMsg("bot", '<p class="bad">&#10008; Chay lenh loi: ' + esc(e.message) + "</p>");
        messages.push({ role: "user", content: "Chay lenh bi loi he thong: " + e.message + ". Hay thu cach khac." });
        continue;
      }

      addMsg("bot",
        '<pre><code>' + esc((res.output || "(khong co output)").slice(0, 4000)) + "</code></pre>" +
        '<p class="' + (res.ok ? "ok" : "bad") + '">' + (res.ok ? "&#10004; exit 0" : "&#10008; exit " + res.code) + "</p>");

      if (i === MAX_ITER) {
        addMsg("bot", "<p>&#9208; Agent lenh dung vi da het " + MAX_ITER + " vong.</p>");
        break;
      }

      messages.push({
        role: "user",
        content: "Ket qua chay lenh tren (exit " + res.code + "):\n```\n" +
          (res.output || "(khong co output)").slice(0, 4000) +
          "\n```\nNeu da xong tra loi bat dau bang 'XONG:'. Neu chua, dua tiep DUNG MOT khoi lenh can chay tiep theo.",
      });
    }

    running = false;
    setBtn();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const btn = $("#btnAgentExec");
    if (btn) btn.onclick = run;
  });
})();
