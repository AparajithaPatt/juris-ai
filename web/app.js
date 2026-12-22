(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const messagesEl = $("#messages");
  const input = $("#input");
  const sendBtn = $("#send");
  const micBtn = $("#mic");
  const langSel = $("#lang");
  const panel = $("#source-panel");

  const SPEECH_LANG = { en: "en-IN", hi: "hi-IN", ta: "ta-IN", te: "te-IN", kn: "kn-IN", ml: "ml-IN", bn: "bn-IN", mr: "mr-IN" };
  const KIND = { act: "Act text", qa: "Explanation", note: "Current rules" };
  const ICONS = {
    speak: '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
    stop: '<svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>',
    copy: '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>',
  };

  let history = [];
  let busy = false;
  let health = null;

  // ---------- helpers ----------
  const escapeHtml = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  /** Very small, safe Markdown: escape first, then bold, lists, paragraphs and [n] citations. */
  function renderMarkdown(text, msgId) {
    const inline = (s) => escapeHtml(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s.,;:!?)]|$)/g, "$1<em>$2</em>")
      .replace(/\[(\d{1,2})\]/g, (_, n) => `<button type="button" class="cite" data-msg="${msgId}" data-n="${n}" aria-label="Open source ${n}">${n}</button>`);
    const blocks = text.replace(/\r/g, "").split(/\n{2,}/);
    return blocks.map((block) => {
      const lines = block.split("\n").filter((l) => l.trim());
      if (lines.length && lines.every((l) => /^\s*[-*•]\s+/.test(l))) {
        return "<ul>" + lines.map((l) => `<li>${inline(l.replace(/^\s*[-*•]\s+/, ""))}</li>`).join("") + "</ul>";
      }
      if (lines.length && lines.every((l) => /^\s*\d+[.)]\s+/.test(l))) {
        return "<ol>" + lines.map((l) => `<li>${inline(l.replace(/^\s*\d+[.)]\s+/, ""))}</li>`).join("") + "</ol>";
      }
      // mixed block: a lead line followed by bullets
      const firstBullet = lines.findIndex((l) => /^\s*[-*•]\s+/.test(l));
      if (firstBullet > 0 && lines.slice(firstBullet).every((l) => /^\s*[-*•]\s+/.test(l))) {
        return `<p>${inline(lines.slice(0, firstBullet).join(" "))}</p><ul>` +
          lines.slice(firstBullet).map((l) => `<li>${inline(l.replace(/^\s*[-*•]\s+/, ""))}</li>`).join("") + "</ul>";
      }
      return `<p>${lines.map(inline).join("<br>")}</p>`;
    }).join("");
  }

  const plainText = (text) => text.replace(/\[(\d{1,2})\]/g, "").replace(/\*/g, "").replace(/^\s*[-*•]\s+/gm, "").trim();

  function scrollToEnd() { messagesEl.scrollTop = messagesEl.scrollHeight; }

  function addMessage(role, html) {
    const wrap = document.createElement("div");
    wrap.className = `msg ${role}`;
    const img = document.createElement("img");
    img.className = "avatar";
    img.alt = role === "bot" ? "JURIS" : "You";
    img.src = role === "bot" ? "img/juris.jpg" : "img/user.jpg";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    if (typeof html === "string") bubble.innerHTML = html; else bubble.append(html);
    wrap.append(img, bubble);
    messagesEl.append(wrap);
    scrollToEnd();
    return bubble;
  }

  // ---------- sources ----------
  const sourceStore = new Map(); // msgId -> sources array

  function openSource(msgId, n) {
    const src = (sourceStore.get(msgId) || []).find((s) => String(s.n) === String(n));
    if (!src) return;
    $("#source-kind").textContent = `[${src.n}] ${KIND[src.kind] || "Source"}${src.chapter ? " · Chapter " + src.chapter : ""}`;
    $("#source-title").textContent = src.title;
    $("#source-body").textContent = src.text;
    const link = $("#source-link");
    if (src.source && src.source.url) {
      link.hidden = false;
      link.href = src.source.url;
      link.textContent = `${src.source.label} ↗`;
    } else {
      link.hidden = true;
    }
    const note = src.kind === "qa" ? "\n\nThis plain-language explanation comes from the thesis Q&A dataset (cleaned in 2026)." :
      src.kind === "act" ? "\n\nText read from the official PDF by OCR; check the linked PDF for the authoritative wording." : "";
    if (note) $("#source-body").textContent += note;
    panel.classList.add("open");
    panel.setAttribute("aria-hidden", "false");
  }

  function closeSource() { panel.classList.remove("open"); panel.setAttribute("aria-hidden", "true"); }

  function sourcesBlock(msgId, sources) {
    let shown = sources.filter((s) => s.cited);
    if (!shown.length) shown = sources.slice(0, 3);
    if (!shown.length) return null;
    const box = document.createElement("div");
    box.className = "sources";
    box.innerHTML = `<div class="sources-label">Sources</div>`;
    const chips = document.createElement("div");
    chips.className = "chips";
    for (const s of shown) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip" + (s.cited ? "" : " uncited");
      b.dataset.msg = msgId;
      b.dataset.n = s.n;
      const label = s.kind === "act" && s.section ? `Section ${s.section}` : (KIND[s.kind] || "Source");
      b.innerHTML = `<b>[${s.n}]</b> <span class="t">${escapeHtml(label)} — ${escapeHtml(s.title.replace(/^Section \d+ — /, ""))}</span>`;
      chips.append(b);
    }
    box.append(chips);
    return box;
  }

  // ---------- speech ----------
  let speaking = null;
  function speak(text, btn) {
    if (!("speechSynthesis" in window)) return;
    if (speaking === btn) { speechSynthesis.cancel(); return; }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(plainText(text));
    u.lang = SPEECH_LANG[langSel.value] || "en-IN";
    u.rate = 1;
    const reset = () => { btn.innerHTML = `${ICONS.speak} Listen`; if (speaking === btn) speaking = null; };
    u.onend = reset; u.onerror = reset;
    speaking = btn;
    btn.innerHTML = `${ICONS.stop} Stop`;
    speechSynthesis.speak(u);
  }

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognizer = null;
  if (Recognition) {
    micBtn.hidden = false;
    micBtn.addEventListener("click", () => {
      if (recognizer) { recognizer.stop(); return; }
      recognizer = new Recognition();
      recognizer.lang = SPEECH_LANG[langSel.value] || "en-IN";
      recognizer.interimResults = true;
      const before = input.value ? input.value.trim() + " " : "";
      recognizer.onresult = (e) => {
        input.value = before + Array.from(e.results).map((r) => r[0].transcript).join("");
        autosize();
      };
      recognizer.onend = () => { micBtn.classList.remove("listening"); recognizer = null; input.focus(); };
      recognizer.onerror = () => { micBtn.classList.remove("listening"); recognizer = null; };
      micBtn.classList.add("listening");
      recognizer.start();
    });
  }

  // ---------- chat ----------
  function welcome() {
    messagesEl.innerHTML = "";
    const div = document.createElement("div");
    div.className = "welcome";
    div.innerHTML = `<h2>Hi, I'm JURIS — your legal assistant.</h2>
      <p>Tell me what went wrong with something you bought or a service you paid for, or ask about any part of India's <strong>Consumer Protection Act, 2019</strong>. I'll explain it simply and show you the exact sections I relied on.</p>`;
    const grid = document.createElement("div");
    grid.className = "suggest";
    for (const q of (health && health.suggestions) || []) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = q;
      b.addEventListener("click", () => ask(q));
      grid.append(b);
    }
    div.append(grid);
    addMessage("bot", div);
  }

  let msgCounter = 0;

  async function ask(text) {
    text = text.trim();
    if (!text || busy) return;
    busy = true;
    sendBtn.disabled = true;
    addMessage("user", escapeHtml(text));
    input.value = "";
    autosize();
    const pending = addMessage("bot", '<span class="typing" aria-label="JURIS is thinking"><i></i><i></i><i></i></span>');

    try {
      const res = await fetch("api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, history: history.slice(-6), language: langSel.value || "en" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail && typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");

      const msgId = `m${++msgCounter}`;
      sourceStore.set(msgId, data.sources || []);
      pending.innerHTML = "";
      if (data.notice) {
        const n = document.createElement("div");
        n.className = "notice";
        n.textContent = data.notice;
        pending.append(n);
      }
      const body = document.createElement("div");
      body.innerHTML = renderMarkdown(data.answer, msgId);
      pending.append(body);
      const src = sourcesBlock(msgId, data.sources || []);
      if (src) pending.append(src);

      const tools = document.createElement("div");
      tools.className = "tools";
      if ("speechSynthesis" in window) {
        const listen = document.createElement("button");
        listen.type = "button"; listen.className = "tool"; listen.innerHTML = `${ICONS.speak} Listen`;
        listen.addEventListener("click", () => speak(data.answer, listen));
        tools.append(listen);
      }
      const copy = document.createElement("button");
      copy.type = "button"; copy.className = "tool"; copy.innerHTML = `${ICONS.copy} Copy`;
      copy.addEventListener("click", async () => {
        try { await navigator.clipboard.writeText(plainText(data.answer)); copy.innerHTML = `${ICONS.copy} Copied`; } catch { /* ignore */ }
      });
      tools.append(copy);
      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = data.mode === "ai" ? "AI answer grounded in sources" : "Retrieved from sources";
      tools.append(meta);
      pending.append(tools);

      history.push({ role: "user", content: text }, { role: "assistant", content: data.answer });
    } catch (err) {
      pending.innerHTML = `<p>${escapeHtml(err.message || "I couldn't reach the server. Check your connection and try again.")}</p>`;
    } finally {
      busy = false;
      sendBtn.disabled = false;
      scrollToEnd();
      input.focus();
    }
  }

  // ---------- wiring ----------
  function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 180) + "px"; }
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(input.value); }
  });
  $("#composer").addEventListener("submit", (e) => { e.preventDefault(); ask(input.value); });

  messagesEl.addEventListener("click", (e) => {
    const t = e.target.closest(".cite, .chip");
    if (t) openSource(t.dataset.msg, t.dataset.n);
  });
  $("#source-close").addEventListener("click", closeSource);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeSource(); $("#side").classList.remove("open"); } });

  $("#how-btn").addEventListener("click", () => $("#how").showModal());
  $("#menu-btn").addEventListener("click", () => $("#side").classList.toggle("open"));
  $("#new-btn").addEventListener("click", () => { history = []; sourceStore.clear(); closeSource(); window.speechSynthesis?.cancel(); welcome(); });

  async function init() {
    const status = $("#status");
    try {
      const res = await fetch("api/health");
      health = await res.json();
      status.className = `status ${health.mode}`;
      $("#status-text").textContent = health.mode === "ai"
        ? `AI answers · ${health.act_sections} sections indexed`
        : `Search mode · ${health.act_sections} sections indexed`;
      status.title = health.mode === "ai"
        ? "Answers are written by a language model from the retrieved passages."
        : "No AI model is configured, so JURIS shows the closest passages directly.";
      const langs = health.languages || { en: "English" };
      langSel.innerHTML = Object.entries(langs).map(([k, v]) => `<option value="${k}">${escapeHtml(v)}</option>`).join("");
      $("#lang-field").hidden = Object.keys(langs).length < 2;
    } catch {
      status.className = "status down";
      $("#status-text").textContent = "Server unavailable";
    }
    welcome();
    input.focus();
  }

  init();
})();
