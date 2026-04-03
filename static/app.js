/* DocuMind — sohbet arayüzü */
(function () {
  const TASKS = [
    { id: "executive_summary", label: "Yönetici özeti" },
    { id: "key_contributions", label: "Ana katkılar" },
    { id: "methodology_snapshot", label: "Yöntem özeti" },
    { id: "research_problem", label: "Araştırma problemi" },
    { id: "main_findings", label: "Ana bulgular" },
    { id: "future_work", label: "Gelecek çalışmalar" },
    { id: "paper_abstract", label: "Bildiri özeti" },
    { id: "three_slide_presentation_brief", label: "3 slaytlık sunum" },
    { id: "thesis_opportunity_map", label: "Tez fırsat haritası" },
  ];

  /** Sunucu yanıtı gelene kadar (PDF öncesi) yedek; yüklemede belgeye özel liste gelir */
  const DEFAULT_SUGGESTED_PROMPTS = [
    "Bu çalışmanın ana katkısı nedir?",
    "Yöntem ve veri nasıl tanımlanmış?",
    "Ana bulgular ve sonuçlar nelerdir?",
    "Araştırma problemi veya hedefler nelerdir?",
    "Sonuç ve tartışmada neler vurgulanıyor?",
    "Sınırlılıklar veya gelecek çalışma önerileri nelerdir?",
  ];

  let sessionId = null;

  const chat = document.getElementById("chat");
  const threadInner = chat.querySelector(".thread__inner") || chat;
  const form = document.getElementById("form");
  const input = document.getElementById("input");
  const sendBtn = document.getElementById("send");
  const fileInput = document.getElementById("file");
  const dropzone = document.getElementById("dropzone");
  const fileinfo = document.getElementById("fileinfo");
  const status = document.getElementById("status");
  const chipsWrap = document.getElementById("insightChips");
  const suggestWrap = document.getElementById("suggestWrap");
  const suggestBulb = document.getElementById("suggestBulb");
  const suggestPop = document.getElementById("suggestPop");
  const suggestedChips = document.getElementById("suggestedChips");

  if (typeof marked !== "undefined") {
    marked.setOptions({
      breaks: true,
      gfm: true,
    });
  }

  /** LLM metnini güvenli gösterim için normalize et (fazla boşluk / kırık satırlar) */
  function normalizeLlmText(s) {
    let t = String(s ?? "")
      .replace(/\u0000/g, "")
      .replace(/\r\n/g, "\n")
      .replace(/\r/g, "\n");
    t = t.replace(/\n{5,}/g, "\n\n\n");
    t = t.replace(/[ \t]+\n/g, "\n");
    return t.trim();
  }

  /** Markdown / HTML bozulursa düz metin + kaçış */
  function plainToSafeHtml(text) {
    const t = normalizeLlmText(text);
    return `<p class="plain-fallback">${escapeHtml(t).replace(/\n/g, "<br/>")}</p>`;
  }

  /**
   * LLM çıktısını ekranda güvenilir göster: marked hata verirse veya HTML bozuksa
   * düz metin; aksi halde DOMPurify ile temiz HTML.
   */
  function safeMarkdownToHtml(text) {
    const raw = normalizeLlmText(text);
    if (!raw.trim()) {
      return '<p class="muted empty-reply">(Boş yanıt)</p>';
    }

    let html = "";
    try {
      if (typeof marked !== "undefined") {
        const opts = { async: false, breaks: true, gfm: true };
        let out = "";
        if (typeof marked.parseSync === "function") {
          out = marked.parseSync(raw, opts);
        } else if (typeof marked.parse === "function") {
          out = marked.parse(raw, opts);
          if (out && typeof out.then === "function") {
            return plainToSafeHtml(raw);
          }
        }
        if (typeof out === "string") {
          html = out;
        }
      }
    } catch (e) {
      html = "";
    }

    if (!html || !String(html).trim()) {
      return plainToSafeHtml(raw);
    }

    try {
      if (typeof DOMPurify !== "undefined" && typeof DOMPurify.sanitize === "function") {
        html = DOMPurify.sanitize(html);
      }
    } catch (e) {
      return plainToSafeHtml(raw);
    }

    if (!html || !String(html).trim()) {
      return plainToSafeHtml(raw);
    }

    const probe = document.createElement("div");
    probe.innerHTML = html;
    const visible = (probe.textContent || "").trim();
    if (!visible && raw.trim().length > 0) {
      return plainToSafeHtml(raw);
    }

    return html;
  }

  function renderMarkdown(text) {
    return safeMarkdownToHtml(text);
  }

  function setStatus(text, mode) {
    status.textContent = text;
    status.className = "status";
    if (mode === "ready") {
      status.classList.add("status--ready");
    } else if (mode === "busy") {
      status.classList.add("status--busy");
    } else {
      status.classList.add("status--idle");
    }
  }

  function scrollThreadToEnd() {
    chat.scrollTop = chat.scrollHeight;
  }

  function escapeHtml(s) {
    const d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  function formatApiError(data) {
    if (!data || data.detail === undefined) return "Bilinmeyen hata";
    const d = data.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join(" ");
    return JSON.stringify(d);
  }

  function removeWelcome() {
    document.querySelector("[data-welcome]")?.remove();
  }

  function appendUser(text) {
    removeWelcome();
    const wrap = document.createElement("div");
    wrap.className = "msg msg--user";
    wrap.innerHTML = `
      <div class="msg__avatar" aria-hidden="true">Siz</div>
      <div class="msg__content">
        <div class="msg__bubble msg__bubble--user">
          <div class="md-content"><p>${escapeHtml(text)}</p></div>
        </div>
      </div>`;
    threadInner.appendChild(wrap);
    scrollThreadToEnd();
  }

  function appendAssistant(htmlInner, isMarkdown) {
    removeWelcome();
    const wrap = document.createElement("div");
    wrap.className = "msg msg--bot";
    let inner;
    if (isMarkdown) {
      inner =
        htmlInner.includes('class="md-content"') || htmlInner.includes("class='md-content'")
          ? htmlInner
          : `<div class="md-content">${htmlInner}</div>`;
    } else {
      inner = `<div class="md-content"><p>${escapeHtml(htmlInner).replace(/\n/g, "<br/>")}</p></div>`;
    }
    wrap.innerHTML = `
      <div class="msg__avatar" aria-hidden="true">DM</div>
      <div class="msg__content">
        <div class="msg__bubble msg__bubble--bot">${inner}</div>
      </div>`;
    threadInner.appendChild(wrap);
    scrollThreadToEnd();
    return wrap;
  }

  function appendTyping() {
    const wrap = document.createElement("div");
    wrap.className = "msg msg--bot";
    wrap.id = "typing-indicator";
    wrap.innerHTML = `
      <div class="msg__avatar" aria-hidden="true">DM</div>
      <div class="msg__content">
        <div class="msg__bubble msg__bubble--bot">
          <span class="typing" aria-label="Yanıt yazılıyor"><span></span><span></span><span></span></span>
        </div>
      </div>`;
    threadInner.appendChild(wrap);
    scrollThreadToEnd();
  }

  function removeTyping() {
    document.getElementById("typing-indicator")?.remove();
  }

  function clearSuggestPopPosition() {
    if (!suggestPop) return;
    suggestPop.style.left = "";
    suggestPop.style.bottom = "";
    suggestPop.style.width = "";
    suggestPop.style.top = "";
  }

  /** Basit popover: viewport’a sabit, ampülün üstünde — chat-panel overflow bozulmasın */
  function positionSuggestPop() {
    if (!suggestBulb || !suggestPop || suggestPop.hidden) return;
    const r = suggestBulb.getBoundingClientRect();
    const gap = 10;
    const pad = 12;
    const w = Math.min(380, window.innerWidth - pad * 2);
    const cx = r.left + r.width / 2;
    let left = cx - w / 2;
    left = Math.max(pad, Math.min(left, window.innerWidth - pad - w));
    suggestPop.style.left = `${left}px`;
    suggestPop.style.width = `${w}px`;
    suggestPop.style.bottom = `${window.innerHeight - r.top + gap}px`;
    suggestPop.style.top = "auto";
  }

  function closeSuggestPop() {
    if (!suggestBulb || !suggestPop) return;
    suggestBulb.setAttribute("aria-expanded", "false");
    suggestPop.hidden = true;
    clearSuggestPopPosition();
  }

  function toggleSuggestPop() {
    if (!suggestBulb || !suggestPop) return;
    const open = suggestBulb.getAttribute("aria-expanded") === "true";
    const next = !open;
    suggestBulb.setAttribute("aria-expanded", String(next));
    suggestPop.hidden = !next;
    if (next) {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => positionSuggestPop());
      });
    } else {
      clearSuggestPopPosition();
    }
  }

  function setSuggestionsVisible(on) {
    suggestWrap.hidden = !on;
    suggestedChips.querySelectorAll(".suggest-chip").forEach((b) => {
      b.disabled = !on;
    });
    closeSuggestPop();
  }

  function initSuggestBulb() {
    if (!suggestBulb || !suggestPop || !suggestWrap) return;

    suggestBulb.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleSuggestPop();
    });

    document.addEventListener("click", (e) => {
      if (suggestBulb.getAttribute("aria-expanded") !== "true") return;
      if (suggestWrap.contains(e.target)) return;
      closeSuggestPop();
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && suggestBulb.getAttribute("aria-expanded") === "true") {
        closeSuggestPop();
      }
    });

    window.addEventListener("resize", () => {
      if (suggestBulb.getAttribute("aria-expanded") === "true") positionSuggestPop();
    });

    chat.addEventListener(
      "scroll",
      () => {
        if (suggestBulb.getAttribute("aria-expanded") === "true") positionSuggestPop();
      },
      { passive: true }
    );
  }

  function buildSuggestedChips(prompts) {
    const list =
      Array.isArray(prompts) && prompts.length > 0 ? prompts : DEFAULT_SUGGESTED_PROMPTS;
    suggestedChips.innerHTML = "";
    let i = 0;
    list.forEach((text) => {
      const t = String(text || "").trim();
      if (!t) return;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "suggest-chip";
      b.style.setProperty("--i", String(i));
      i += 1;
      b.textContent = t;
      b.disabled = true;
      b.addEventListener("click", () => {
        if (!sessionId) return;
        closeSuggestPop();
        input.value = t;
        input.dispatchEvent(new Event("input"));
        sendChat(t);
      });
      suggestedChips.appendChild(b);
    });

    if (suggestPop && !suggestPop.hidden) {
      requestAnimationFrame(() => positionSuggestPop());
    }
  }

  function enableChat(on) {
    input.disabled = !on;
    sendBtn.disabled = !on;
    chipsWrap.querySelectorAll(".insight-btn").forEach((b) => {
      b.disabled = !on;
    });
    setSuggestionsVisible(on);
  }

  function buildInsightChips(orderIds) {
    chipsWrap.innerHTML = "";
    const byId = Object.fromEntries(TASKS.map((x) => [x.id, x]));
    let order =
      Array.isArray(orderIds) && orderIds.length > 0
        ? orderIds.filter((id) => byId[id])
        : TASKS.map((t) => t.id);
    TASKS.forEach((t) => {
      if (!order.includes(t.id)) order.push(t.id);
    });
    order.forEach((id) => {
      const t = byId[id];
      if (!t) return;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "insight-btn";
      b.textContent = t.label;
      b.disabled = true;
      b.addEventListener("click", () => runInsight(t.id, t.label));
      chipsWrap.appendChild(b);
    });
  }

  async function uploadFile(file) {
    if (!file || file.type !== "application/pdf") {
      appendAssistant("Lütfen bir PDF dosyası seçin.", false);
      return;
    }
    setStatus("İşleniyor…", "busy");
    enableChat(false);
    appendUser(`PDF: ${file.name}`);
    appendTyping();

    const fd = new FormData();
    fd.append("file", file);

    try {
      const res = await fetch("/api/session", { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      removeTyping();
      if (!res.ok) {
        const msg = formatApiError(data) || res.statusText || "Yükleme başarısız";
        appendAssistant(`<div class="md-content"><p class="err">${escapeHtml(String(msg))}</p></div>`, true);
        setStatus("Hata", "idle");
        return;
      }
      sessionId = data.session_id;
      fileinfo.hidden = false;
      const fn = escapeHtml(String(data.filename ?? ""));
      const n = escapeHtml(String(data.chunk_count ?? ""));
      fileinfo.innerHTML = `<span class="fileinfo__name">${fn}</span><span class="fileinfo__sep"> · </span><span class="fileinfo__meta">${n} parça</span>`;
      if (Array.isArray(data.suggested_questions) && data.suggested_questions.length) {
        buildSuggestedChips(data.suggested_questions);
      }
      if (Array.isArray(data.insight_order) && data.insight_order.length) {
        buildInsightChips(data.insight_order);
      }
      setStatus("Belge hazır", "ready");
      appendAssistant(
        `<div class="md-content">
          <p>${escapeHtml(data.message || "Hazır.")}</p>
          <p class="muted small" style="margin-top:0.5rem">Parça sayısı: <strong>${data.chunk_count}</strong></p>
        </div>`,
        true
      );
      enableChat(true);
      input.focus();
    } catch (e) {
      removeTyping();
      appendAssistant(`<div class="md-content"><p class="err">Ağ hatası: ${escapeHtml(String(e.message))}</p></div>`, true);
      setStatus("Bağlantı hatası", "idle");
    }
  }

  async function sendChat(message) {
    if (!sessionId || !message.trim()) return;
    appendUser(message.trim());
    input.value = "";
    input.style.height = "auto";
    setStatus("Yanıt bekleniyor…", "busy");
    appendTyping();

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: message.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      removeTyping();
      if (!res.ok) {
        appendAssistant(`<div class="md-content"><p class="err">${escapeHtml(formatApiError(data))}</p></div>`, true);
        setStatus("Belge hazır", "ready");
        return;
      }
      let html = renderMarkdown(data.answer || "");
      if (data.sections && data.sections.length) {
        html += `<div class="sections"><strong>Kaynak alıntılar:</strong> ${escapeHtml(data.sections.join(" · "))}</div>`;
      }
      appendAssistant(html, true);
      setStatus("Belge hazır", "ready");
    } catch (e) {
      removeTyping();
      appendAssistant(`<div class="md-content"><p class="err">${escapeHtml(String(e.message))}</p></div>`, true);
      setStatus("Belge hazır", "ready");
    }
  }

  async function runInsight(taskId, label) {
    if (!sessionId) return;
    appendUser(`Öngörü: ${label}`);
    setStatus("Üretiliyor…", "busy");
    appendTyping();

    try {
      const res = await fetch("/api/insight", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, task: taskId }),
      });
      const data = await res.json().catch(() => ({}));
      removeTyping();
      if (!res.ok) {
        appendAssistant(`<div class="md-content"><p class="err">${escapeHtml(formatApiError(data))}</p></div>`, true);
        setStatus("Belge hazır", "ready");
        return;
      }
      const content = data.content || "";
      appendAssistant(renderMarkdown(content), true);
      setStatus("Belge hazır", "ready");
    } catch (e) {
      removeTyping();
      appendAssistant(`<div class="md-content"><p class="err">${escapeHtml(String(e.message))}</p></div>`, true);
      setStatus("Belge hazır", "ready");
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const v = input.value.trim();
    if (v) sendChat(v);
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 132) + "px";
  });

  // Not: <label> içindeki file input zaten tıklanınca diyaloğu açar;
  // ekstra fileInput.click() ikinci kez pencere açılmasına yol açar.

  fileInput.addEventListener("change", () => {
    const f = fileInput.files?.[0];
    if (f) uploadFile(f);
    fileInput.value = "";
  });

  ["dragenter", "dragover"].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("drag");
    });
  });
  ["dragleave", "drop"].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("drag");
    });
  });
  dropzone.addEventListener("drop", (e) => {
    const f = e.dataTransfer?.files?.[0];
    if (f) uploadFile(f);
  });

  initSuggestBulb();
  buildInsightChips(null);
  buildSuggestedChips(null);

  /** run_web ile DOCUMIND_LIVE_RELOAD=1 iken dosya degisince sayfa yenilenir */
  function initLiveReload() {
    fetch("/api/dev")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!d || !d.live_reload) return;
        let reloadTimer;
        const scheduleReload = () => {
          clearTimeout(reloadTimer);
          reloadTimer = setTimeout(() => {
            location.reload();
          }, 450);
        };
        const es = new EventSource("/api/dev/live-reload");
        es.onmessage = (ev) => {
          try {
            const j = JSON.parse(ev.data);
            if (j && j.reload) scheduleReload();
          } catch (_) {
            scheduleReload();
          }
        };
      })
      .catch(() => {});
  }
  initLiveReload();
})();
