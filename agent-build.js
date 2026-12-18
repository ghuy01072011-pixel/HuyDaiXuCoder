/* ================= FostaCode Studio - agent-build.js =================
   "AI tu tao du an" - nguoi dung nhap 1 doan mo ta (prompt), AI tu thiet ke
   va tu viet HOAN CHINH code cho toan bo du an (co the nhieu file/thu muc),
   lap lai nhieu luot (moi luot vai file) cho den khi xong, giong cach
   agent-exec.js / Agent "tu sua & test" trong app.js da lam, nhung o day
   la "tu XAY MOI ca 1 du an" thay vi sua loi 1 file co san.
   Doc lap voi app.js, chi dua vao window.FostaApp (app.js expose san) de
   dung chung state du an / cay thu muc / editor.
*/
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);
  const MAX_ITER = 30;
  const MAX_FILES_SAFETY = 300;

  function App() {
    return window.FostaApp || {};
  }

  function esc(s) {
    if (App().esc) return App().esc(s);
    return (s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function toast(msg, kind) {
    if (App().toast) return App().toast(msg, kind);
    const box = $("#toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast " + (kind || "");
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  function addPlain(role, html) {
    if (App().addMsg) return App().addMsg(role, html);
    const box = $("#messages");
    if (!box) return;
    const wrap = document.createElement("div");
    wrap.className = "msg " + role;
    wrap.innerHTML = '<div class="avatar ' + role + '">' + (role === "bot" ? "AI" : "YOU") + "</div>" +
      '<div class="bubble">' + html + "</div>";
    box.appendChild(wrap);
    box.scrollTop = box.scrollHeight;
  }

  function addAiReply(text) {
    const html = App().renderMarkdown ? App().renderMarkdown(text) : "<p>" + esc(text).replace(/\n/g, "<br>") + "</p>";
    addPlain("bot", html);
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

  // Goi /api/chat va TU DONG hoi AI "viet tiep" neu may chu CAT NGANG cau tra
  // loi vi cham gioi han max_tokens (finish_reason === "length"). Neu khong co
  // buoc nay, 1 file dai bi cat giua chung se mat dau ``` dong -> he thong
  // tuong AI "khong con code nao nua" va bao du an DA XONG trong khi thuc ra
  // chi moi bi cat ngang - day la nguyen nhan chinh khien du an "mai khong
  // hoan thien" du AI van con dang viet dang do.
  const CHAT_MAX_CONTINUE = 10;

  // Quet code fence AN TOAN (dong bo voi app.js): 1 dong chi gom backtick
  // (3+) + khoang trang CHI duoc coi la DONG fence khi so backtick >= fence
  // dang MO. Nho vay 1 file (vd README.md) co the tu chua vi du code dung
  // ``` ben trong ma khong bi hieu nham la ket thuc file som - mien la file
  // do duoc AI boc ngoai bang fence DAI HON (vd 4 dau backtick). Truoc day
  // dung regex khong tham nen gap vi du code long trong README la cat dut
  // noi dung ngay tai do -> file bi coi la chua xong -> AI duoc yeu cau viet
  // lai/viet tiep file do o MOI vong, KHONG BAO GIO ra duoc "XONG:" - day
  // chinh la nguyen nhan "AI viet mai khong xong du an".
  function scanFences(text) {
    const src = (text || "").replace(/\r\n/g, "\n");
    const lines = src.split("\n");
    const blocks = [];
    let open = null;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (open) {
        const close = /^(`{3,})[ \t]*$/.exec(line);
        if (close && close[1].length >= open.len) {
          blocks.push({ info: open.info, code: lines.slice(open.bodyStart, i).join("\n") });
          open = null;
        }
        continue;
      }
      const start = /^(`{3,})(.*)$/.exec(line);
      if (start) open = { len: start[1].length, info: start[2], bodyStart: i + 1 };
    }
    return { blocks: blocks, openFence: open };
  }

  function hasUnterminatedFence(s) {
    return !!scanFences(s).openFence;
  }
  // Goi 1 luot /api/chat bang STREAM (thay vi stream:false nhu truoc) va bao
  // tien do qua onDelta(soKyTuDaNhanDuocCuaLuotNay) moi khi co delta moi.
  // Truoc day dung stream:false nen trong luc AI dang viet 1 file dai (hoac ca
  // du an nhieu file), trinh duyet KHONG NHAN DUOC GI ca cho den khi server
  // tra ve TRON VEN - UI dung yen tai dong "dang hoi AI..." co the vai chuc
  // giay khong nhuc nhich, trong khi do nguoi dung tuong app bi "dung/treo".
  // Gio stream tung chu giong het kieu chat thuong (app.js) nen status luon
  // nhay so ky tu, cho thay AI van dang viet that, khong con cam giac dung may.
  async function chatOnce(msgs, extra, onDelta) {
    const body = Object.assign({ messages: msgs, stream: true }, extra || {});
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error("May chu loi " + res.status);
    const ctype = res.headers.get("content-type") || "";
    if (ctype.includes("application/json")) {
      // server tra JSON thang (vi du khi extra.stream=false, hoac cfg mac dinh khong stream)
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || "Loi goi AI");
      if (data.text && onDelta) onDelta(data.text.length);
      return { text: data.text || "", finish_reason: data.finish_reason || null };
    }
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = "", acc = "", finish_reason = null;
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
        if (obj.delta) { acc += obj.delta; if (onDelta) onDelta(acc.length); }
        if (obj.finish_reason) finish_reason = obj.finish_reason;
      }
    }
    return { text: acc, finish_reason: finish_reason };
  }

  async function chatComplete(baseMsgs, extra, onProgress) {
    let msgs = baseMsgs.slice();
    let acc = "";
    for (let n = 0; n <= CHAT_MAX_CONTINUE; n++) {
      let r;
      try {
        r = await chatOnce(msgs, extra, (lenThisRound) => {
          if (onProgress) onProgress(acc.length + lenThisRound);
        });
      } catch (e) {
        throw new Error(e.message || "Loi goi AI");
      }
      acc += r.text || "";
      const truncated = r.finish_reason === "length" || (!r.finish_reason && hasUnterminatedFence(acc));
      if (!truncated || n === CHAT_MAX_CONTINUE) return acc;
      if (onProgress) onProgress(acc.length);
      msgs = msgs.concat([
        { role: "assistant", content: r.text || "" },
        { role: "user", content: "(Cau tra loi truoc bi may chu CAT NGANG vi qua dai - het gioi han 1 luot " +
          "tra loi, KHONG phai ban da xong. Hay viet TIEP CHINH XAC tu cho da dung, KHONG lap lai phan da " +
          "viet, KHONG tom tat lai, KHONG mo dau lai tu dau.)" },
      ]);
    }
    return acc;
  }

  function currentProject() {
    const a = App();
    if (typeof a.getProject === "function") return a.getProject();
    const el = $("#projectName");
    return (el && el.textContent.trim()) || "demo";
  }

  // ---------- parse cac khoi ```ngon_ngu path="..."``` AI tra ve (cung quy uoc voi app.js) ----------
  function parseFenceInfo(info) {
    info = (info || "").trim();
    const pm = info.match(/path\s*=\s*["']?([^"'\s]+)["']?/);
    const lang = (info.split(/\s+/)[0] || "").replace(/^path=.*/, "");
    return { lang: lang, path: pm ? pm[1] : null };
  }

  function extractFileBlocks(text) {
    const out = [];
    const blocks = scanFences(text).blocks;
    for (const b of blocks) {
      const info = parseFenceInfo(b.info);
      if (!info.path) continue;
      out.push({ path: info.path, code: b.code.replace(/\n$/, "") });
    }
    return out;
  }

  // ---------- doi ten du an thanh slug an toan (bo dau tieng Viet) ----------
  const VI_MAP = {
    "à": "a", "á": "a", "ạ": "a", "ả": "a", "ã": "a", "â": "a", "ầ": "a", "ấ": "a", "ậ": "a", "ẩ": "a", "ẫ": "a",
    "ă": "a", "ằ": "a", "ắ": "a", "ặ": "a", "ẳ": "a", "ẵ": "a",
    "è": "e", "é": "e", "ẹ": "e", "ẻ": "e", "ẽ": "e", "ê": "e", "ề": "e", "ế": "e", "ệ": "e", "ể": "e", "ễ": "e",
    "ì": "i", "í": "i", "ị": "i", "ỉ": "i", "ĩ": "i",
    "ò": "o", "ó": "o", "ọ": "o", "ỏ": "o", "õ": "o", "ô": "o", "ồ": "o", "ố": "o", "ộ": "o", "ổ": "o", "ỗ": "o",
    "ơ": "o", "ờ": "o", "ớ": "o", "ợ": "o", "ở": "o", "ỡ": "o",
    "ù": "u", "ú": "u", "ụ": "u", "ủ": "u", "ũ": "u", "ư": "u", "ừ": "u", "ứ": "u", "ự": "u", "ử": "u", "ữ": "u",
    "ỳ": "y", "ý": "y", "ỵ": "y", "ỷ": "y", "ỹ": "y", "đ": "d",
  };

  function slugify(s) {
    s = (s || "").toLowerCase().split("").map((c) => VI_MAP[c] || c).join("");
    s = s.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
    return s || "ai-project";
  }

  async function pickProjectName(wanted, promptText) {
    let base = (wanted || "").trim() ? slugify(wanted) : slugify(promptText.split(/\s+/).slice(0, 4).join(" "));
    let existing = [];
    try {
      const r = await api("/api/projects");
      existing = (r.items || []).map((p) => p.name);
    } catch (e) { /* khong sao, cu dung ten goc */ }
    if (!existing.includes(base)) return base;
    let i = 2;
    while (existing.includes(base + "-" + i) && i < 50) i++;
    return base + "-" + i;
  }

  // ---------- system prompt huong dan AI tu thiet ke + tu viet ----------
  function systemPrompt(project) {
    return (
      "Ban la AI agent 'tu tao du an' trong FostaCode Studio. Nguoi dung mo ta y tuong, nhiem vu cua ban la " +
      "TU THIET KE va TU VIET HOAN CHINH toan bo code cho 1 du an chay duoc ngay, ghi vao thu muc du an ten " +
      '"' + project + '" (du an co the gom nhieu file/thu muc con neu can thiet, khong gioi han so file). ' +
      "Neu nguoi dung khong noi ro ngon ngu/cong nghe, hay tu chon lua chon don gian, pho bien, de chay nhat " +
      "phu hop voi yeu cau (uu tien HTML/CSS/JS thuan cho web nho, Python cho script/CLI, PHP neu nguoi dung " +
      "noi PHP...).\n\n" +
      "QUY TAC BAT BUOC O MOI LUOT TRA LOI:\n" +
      "1) Dua ra 1 hoac nhieu khoi code, MOI khoi la NOI DUNG DAY DU cua 1 file, dung CHINH XAC dinh dang:\n" +
      '```<ngon_ngu> path="' + project + '/duong/dan/trong/du/an.ext"\n' +
      "<toan bo noi dung file>\n" +
      "```\n" +
      '   Duong dan trong path= BAT BUOC phai bat dau bang "' + project + '/" (ten thu muc du an o tren).\n' +
      "2) Noi dung moi file phai DAY DU va HOAN CHINH, chay/mo duoc ngay - TUYET DOI khong viet tat, khong " +
      "ghi '// phan con lai giu nguyen', khong dung '...' de luoc bot, khong de dang do.\n" +
      "2b) QUAN TRONG: neu NOI DUNG BEN TRONG 1 file (vi du README.md) co chua vi du code duoc boc bang 3 " +
      "dau backtick (```), BAT BUOC phai boc TOAN BO file do bang 4 dau backtick (````) thay vi 3, de he " +
      "thong khong hieu nham vi du code ben trong la dau ket thuc file. Vi du:\n" +
      '````markdown path="' + project + '/README.md"\n' +
      "# Huong dan\n```bash\nnpm install\n```\n" +
      "````\n" +
      "(chi dung 4 dau backtick khi can long nhu vay, cac file khac van dung 3 dau nhu binh thuong).\n" +
      "3) Neu du an can nhieu file, CHIA NHO ra lam nhieu luot (moi luot vai file vua phai) thay vi don het " +
      "trong 1 luot - he thong se tu ghi cac file ban dua ra roi tu hoi ban tiep tuc cho cac file con lai.\n" +
      "4) Luon tao them 1 file README.md ngan o thu muc goc cua du an, huong dan cach chay/mo du an.\n" +
      "5) CHI KHI da hoan tat TOAN BO du an (khong con file nao can viet/sua them), tra loi bang VAN BAN " +
      "THUONG (khong co khoi code nao ca) bat dau bang 'XONG:' roi tom tat ngan gon du an da tao va cach " +
      "chay/mo thu.\n" +
      "Khong hoi lai nguoi dung, khong can xin xac nhan gi them - cu chu dong tu thiet ke va tu viet code."
    );
  }

  // ---------- dinh kem anh mau / file ngoai cho luc AI TU TAO du an ----------
  // Doc lap voi state dinh kem cua khung chat (app.js) - day la dinh kem
  // RIENG cho modal "AI tu tao du an", chi dung cho 1 lan tao (vong dau tien).
  const MAX_BUILD_IMAGES = 6;
  const MAX_BUILD_FILES = 5;
  const MAX_BUILD_FILE_SIZE = 15 * 1024 * 1024;

  let buildAttachedImages = []; // {name, dataUrl}
  let buildAttachedFiles = []; // {name, content}

  function hasFilesPayload(dt) {
    return !!(dt && dt.types && Array.from(dt.types).includes("Files"));
  }

  function renderBuildAttachBar() {
    const bar = $("#aiProjAttachBar");
    if (!bar) return;
    bar.innerHTML = "";
    if (!buildAttachedFiles.length && !buildAttachedImages.length) { bar.hidden = true; return; }
    bar.hidden = false;
    buildAttachedFiles.forEach((f, i) => {
      const el = document.createElement("div");
      el.className = "attach-item";
      el.innerHTML = "&#128196; " + esc(f.name) + " <button type=\"button\">&#10005;</button>";
      el.querySelector("button").onclick = () => { buildAttachedFiles.splice(i, 1); renderBuildAttachBar(); };
      bar.appendChild(el);
    });
    buildAttachedImages.forEach((im, i) => {
      const el = document.createElement("div");
      el.className = "attach-item attach-image";
      el.innerHTML = "<img src=\"" + im.dataUrl + "\" alt=\"\"> " + esc(im.name) + " <button type=\"button\">&#10005;</button>";
      el.querySelector("button").onclick = () => { buildAttachedImages.splice(i, 1); renderBuildAttachBar(); };
      bar.appendChild(el);
    });
  }

  async function addBuildImages(fileList) {
    const list = Array.from(fileList || []).filter((f) => /^image\//.test(f.type));
    if (!list.length) return;
    if (buildAttachedImages.length + list.length > MAX_BUILD_IMAGES) {
      toast("Toi da " + MAX_BUILD_IMAGES + " anh mau", "warn");
    }
    for (const f of list.slice(0, MAX_BUILD_IMAGES - buildAttachedImages.length)) {
      try {
        const dataUrl = App().downscaleImage
          ? await App().downscaleImage(f, 1600, 0.85)
          : await new Promise((res, rej) => {
              const r = new FileReader();
              r.onload = () => res(r.result);
              r.onerror = () => rej(new Error("Khong doc duoc anh"));
              r.readAsDataURL(f);
            });
        buildAttachedImages.push({ name: f.name, dataUrl });
      } catch (e) {
        toast("Loi doc anh " + f.name + ": " + e.message, "bad");
      }
    }
    renderBuildAttachBar();
  }

  async function addBuildFiles(fileList) {
    const all = Array.from(fileList || []);
    const files = all.filter((f) => !/^image\//.test(f.type));
    const images = all.filter((f) => /^image\//.test(f.type));
    if (images.length) await addBuildImages(images);
    if (!files.length) return;
    if (files.length > MAX_BUILD_FILES) toast("Chi dinh kem toi da " + MAX_BUILD_FILES + " file/lan", "warn");
    for (const f of files.slice(0, MAX_BUILD_FILES - buildAttachedFiles.length)) {
      if (buildAttachedFiles.some((x) => x.name === f.name)) continue;
      if (f.size > MAX_BUILD_FILE_SIZE) { toast(f.name + " qua lon (toi da 15MB)", "warn"); continue; }
      try {
        const text = await f.text();
        const safe = App().safeSlice ? App().safeSlice(text, 200000) : text.slice(0, 200000);
        buildAttachedFiles.push({ name: f.name, content: safe });
      } catch (e) {
        toast("Khong doc duoc " + f.name + " (co the la file nhi phan)", "warn");
      }
    }
    renderBuildAttachBar();
  }

  function initBuildDragDrop() {
    const zone = $("#aiProjDropZone");
    if (!zone) return;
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
      await addBuildFiles(e.dataTransfer && e.dataTransfer.files);
    });
  }

  // ---------- UI: modal ----------
  function openModal() {
    $("#aiProjCurrentName").textContent = currentProject();
    $("#aiProjName").value = "";
    $("#aiProjPrompt").value = "";
    $("#aiProjIntoCurrent").checked = false;
    buildAttachedImages = [];
    buildAttachedFiles = [];
    renderBuildAttachBar();
    $("#aiProjectModal").hidden = false;
    setTimeout(() => $("#aiProjPrompt").focus(), 30);
  }

  let running = false;
  let aborted = false;

  function setStatus(text, cls) {
    const bar = $("#aiBuildBar");
    const pill = $("#aiProjectStatus");
    if (bar) bar.hidden = false;
    if (pill) {
      pill.textContent = text;
      pill.className = "status-pill " + (cls || "");
    }
  }

  function hideStatusLater() {
    setTimeout(() => {
      if (!running) {
        const bar = $("#aiBuildBar");
        if (bar) bar.hidden = true;
      }
    }, 7000);
  }

  async function startBuild() {
    if (running) {
      toast("AI dang tao du an roi, cho xong hoac bam Dung", "warn");
      return;
    }
    const promptText = ($("#aiProjPrompt").value || "").trim();
    if (!promptText) {
      toast("Hay mo ta du an ban muon tao truoc da", "warn");
      return;
    }
    const intoCurrent = !!$("#aiProjIntoCurrent").checked;
    const wantedName = ($("#aiProjName").value || "").trim();

    // chot lai danh sach anh mau / file ngoai da dinh kem truoc khi dong modal -
    // chi dung cho DUNG 1 lan (vong dau tien) cua luot tao du an nay.
    const imagesToSend = buildAttachedImages.slice();
    const filesToSend = buildAttachedFiles.slice();
    buildAttachedImages = [];
    buildAttachedFiles = [];
    renderBuildAttachBar();

    $("#aiProjectModal").hidden = true;

    let project;
    try {
      if (intoCurrent) {
        project = currentProject();
      } else {
        project = await pickProjectName(wantedName, promptText);
        await api("/api/project", { name: project });
      }
    } catch (e) {
      toast("Khong tao duoc du an: " + e.message, "bad");
      return;
    }

    if (!intoCurrent && App().switchProject) {
      try { await App().switchProject(project); } catch (e) { /* bo qua, van tiep tuc build */ }
    }

    running = true;
    aborted = false;
    setStatus("vong 1/" + MAX_ITER + " - dang thiet ke...", "");

    // ghep noi dung cac file ngoai da dinh kem truoc prompt, de AI doc truoc
    // khi tu thiet ke (vd file spec, du lieu mau, tai lieu...)
    let promptWithFiles = promptText;
    if (filesToSend.length) {
      const blocks = filesToSend.map((f) => "File `" + f.name + "`:\n```\n" + f.content + "\n```").join("\n\n");
      promptWithFiles = blocks + "\n\n" + promptWithFiles;
    }
    // neu co anh mau giao dien, dong goi thanh noi dung da phuong tien (text + anh)
    // giong cach khung chat chinh (app.js) da gui anh demo cho AI
    const firstContent = imagesToSend.length
      ? [{ type: "text", text: promptWithFiles }].concat(
          imagesToSend.map((im) => ({ type: "image_url", image_url: { url: im.dataUrl } })))
      : promptWithFiles;

    const attachNote = (filesToSend.length ? "\n\n&#128194; Dinh kem " + filesToSend.length + " file: " +
      esc(filesToSend.map((f) => f.name).join(", ")) : "") +
      (imagesToSend.length ? "\n\n&#128247; Dinh kem " + imagesToSend.length + " anh mau" : "");
    const imagesHtml = imagesToSend.length
      ? '<div class="msg-images">' + imagesToSend.map((im) => '<img src="' + im.dataUrl + '" alt="">').join("") + "</div>"
      : "";
    addPlain("user", imagesHtml + "<p>" + esc(promptText).replace(/\n/g, "<br>") + attachNote + "</p>");
    addPlain("bot",
      "<p>&#10024; <b>AI tu tao du an bat dau</b> - du an: <code>" + esc(project) + "</code>. " +
      "Toi da " + MAX_ITER + " vong, AI se tu thiet ke va tu viet hoan chinh tung file.</p>");

    let settings = null;
    try {
      const st = await api("/api/state");
      settings = st.settings;
    } catch (e) { /* van tiep tuc voi model mac dinh cua server */ }
    const useStream = !settings || settings.stream !== false;

    const messages = [{ role: "user", content: firstContent }];
    const createdFiles = [];
    let finished = false;

    for (let i = 1; i <= MAX_ITER; i++) {
      if (aborted) {
        addPlain("bot", '<p class="dim">&#9208; Da dung tao du an theo yeu cau.</p>');
        setStatus("da dung", "err");
        break;
      }
      setStatus("vong " + i + "/" + MAX_ITER + " - dang hoi AI...", "");

      let replyText;
      try {
        replyText = await chatComplete(messages, {
          model: settings ? settings.model : undefined,
          system_prompt: systemPrompt(project),
          stream: useStream,
        }, (len) => {
          // cap nhat SONG trong luc AI dang viet - truoc day dung stream:false nen
          // dong trang thai dung yen "dang hoi AI..." hang chuc giay lien, nhin
          // giong app bi treo; gio nhay so ky tu moi lan nhan duoc delta.
          setStatus("vong " + i + "/" + MAX_ITER + " - AI dang viet... (" + len + " ky tu)", "");
        });
      } catch (e) {
        addPlain("bot", '<p class="bad">&#10008; Goi AI loi: ' + esc(e.message) + "</p>");
        setStatus("loi goi AI", "err");
        break;
      }

      messages.push({ role: "assistant", content: replyText });
      const blocks = extractFileBlocks(replyText);

      if (!blocks.length) {
        // khong con khoi code nao -> coi nhu AI da bao xong (hoac tra loi tu do)
        addAiReply(replyText || "(AI khong tra ve noi dung)");
        finished = true;
        break;
      }

      addPlain("bot",
        "<p>&#128230; <b>Vong " + i + "</b> - dang ghi " + blocks.length + " file: " +
        esc(blocks.map((b) => b.path).join(", ")) + "</p>");

      try {
        const wr = await api("/api/files-batch", { files: blocks.map((b) => ({ path: b.path, content: b.code })) });
        if (wr.errors && wr.errors.length) {
          addPlain("bot", '<p class="bad">Ghi file loi: ' +
            esc(wr.errors.map((e) => e.path + ": " + e.error).join("; ")) + "</p>");
        }
        const okPaths = blocks.map((b) => b.path).filter((p) => !(wr.errors || []).some((e) => e.path === p));
        if (App().afterFilesWritten) await App().afterFilesWritten(okPaths);
        else if (App().refreshTree) await App().refreshTree();
        okPaths.forEach((p) => { if (!createdFiles.includes(p)) createdFiles.push(p); });
      } catch (e) {
        addPlain("bot", '<p class="bad">Ghi file loi: ' + esc(e.message) + "</p>");
        setStatus("loi ghi file", "err");
        break;
      }

      // QUAN TRONG: file da duoc GHI ra dia roi, AI khong can nhin lai toan bo
      // noi dung raw cua no trong lich su hoi thoai cac vong sau nua. Neu giu
      // nguyen ca khoi code day du trong "messages", ngu canh gui len API se
      // PHINH TO dan qua tung vong (vong sau gui lai ca noi dung vong truoc +
      // vong truoc nua...), som vuot qua gioi han token cua model, khien cau
      // tra loi cang luc cang bi CAT NGAN - va vi the AI se KHONG BAO GIO viet
      // xong duoc, cu bi yeu cau "viet tiep"/"viet lai" vo han. Thay the bang
      // 1 dong tom tat ngan de giu ngu canh gon, on dinh qua moi vong.
      messages[messages.length - 1] = {
        role: "assistant",
        content: "(Da viet " + blocks.length + " file: " + blocks.map((b) => b.path).join(", ") + ")",
      };

      setStatus("vong " + i + "/" + MAX_ITER + " - da co " + createdFiles.length + " file", "");

      if (createdFiles.length >= MAX_FILES_SAFETY) {
        addPlain("bot", "<p>&#9208; Da tao " + createdFiles.length + " file, dung lai de an toan. " +
          "Ban co the bam lai AI tao du an (chon \"Tao ngay trong du an hien tai\") de lam tiep.</p>");
        setStatus("dung - qua nhieu file", "err");
        break;
      }

      if (i === MAX_ITER) {
        addPlain("bot", "<p>&#9208; Dung vi da het " + MAX_ITER + " vong. Da tao " + createdFiles.length +
          " file. Neu du an chua xong, ban co the bam lai AI tao du an, chon \"Tao ngay trong du an hien tai\" " +
          "de AI lam tiep cac file con thieu.</p>");
        setStatus("dung - het vong", "err");
        break;
      }

      messages.push({
        role: "user",
        content: "He thong da ghi xong " + blocks.length + " file ban vua dua ra. Danh sach TOAN BO file " +
          "da co trong du an tinh den luc nay (" + createdFiles.length + " file): " + createdFiles.join(", ") +
          ".\nNeu du an DA HOAN CHINH, tra loi VAN BAN THUONG bat dau bang 'XONG:' (khong dua khoi code nao " +
          "nua). Neu CHUA xong, hay dua tiep cac khoi code cho nhung file con thieu (dung lap lai file da co).",
      });
    }

    if (finished) setStatus("xong", "ok");
    running = false;
    hideStatusLater();

    // tu mo 1 file "cua ngo" cho nguoi dung xem ngay ket qua
    if (createdFiles.length && App().openFile) {
      const prefer = ["index.html", "readme.md", "main.py", "app.py", "main.js", "index.js", "index.php"];
      let pick = null;
      for (const want of prefer) {
        pick = createdFiles.find((p) => p.toLowerCase().endsWith("/" + want) || p.toLowerCase() === want);
        if (pick) break;
      }
      if (!pick) pick = createdFiles[0];
      try { await App().openFile(pick); } catch (e) { /* bo qua */ }
    }

    toast(finished ? "AI da tao xong du an (" + createdFiles.length + " file)" : "AI tao du an da dung", finished ? "ok" : "warn");
  }

  function stopBuild() {
    if (!running) return;
    aborted = true;
    toast("Dang dung sau khi AI tra loi xong vong hien tai...", "");
  }

  document.addEventListener("DOMContentLoaded", () => {
    const btn = $("#btnAiProject");
    if (btn) btn.onclick = openModal;
    const go = $("#btnAiProjectGo");
    if (go) go.onclick = startBuild;
    const stop = $("#btnAiProjectStop");
    if (stop) stop.onclick = stopBuild;

    initBuildDragDrop();
    const btnImg = $("#btnAiProjAttachImage");
    if (btnImg) btnImg.onclick = () => $("#aiProjImgInput").click();
    const btnFile = $("#btnAiProjAttachFile");
    if (btnFile) btnFile.onclick = () => $("#aiProjFileInput").click();
    const imgInput = $("#aiProjImgInput");
    if (imgInput) imgInput.onchange = (e) => { addBuildImages(e.target.files); e.target.value = ""; };
    const fileInput = $("#aiProjFileInput");
    if (fileInput) fileInput.onchange = (e) => { addBuildFiles(e.target.files); e.target.value = ""; };

    const nameInput = $("#aiProjName");
    const promptInput = $("#aiProjPrompt");
    if (promptInput) {
      promptInput.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); startBuild(); }
      });
    }
    if (nameInput) {
      nameInput.addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });
    }
  });
})();
