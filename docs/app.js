(() => {
  "use strict";
  // The paywall lives in the font. This file runs the controls and, because
  // Chrome and WebKit (Safari's engine) restart the word count on every wrapped
  // line, splits each paywalled line into column-width rows without wrapping it.

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  const PRESETS = {
    scoop: "Officials confirm the asteroid heading for Earth will miss us by a comfortable margin, so yes, you still have to go to work on Monday and answer that email.",
    founder: "I built a ten million dollar business using one simple habit: waking up at five, drinking cold water, and having a father who owned a nine million dollar business.",
    recipe: "The only banana bread recipe you will ever need begins in the summer of 1987, when my grandmother met a man named Carlo, who was allergic to bananas.",
    love: "My darling, from the moment we met I knew you had a streaming password, and over the years I also grew very fond of your dog.",
    layoff: "Team, after much reflection I have made the difficult decision to keep my bonus, my other bonus and the boat. Everyone else should check whether their badge still works.",
  };
  const FREE = { standard: 8, strict: 4, fade: 8, unlocked: Infinity };

  /* ---------- Row setting ---------- */

  const textOf = (el) => (el.dataset.text ??= el.textContent.replace(/\s+/g, " ").trim());

  // Glyph advances in em. Row breaks are computed from these because WebKit
  // reports unshaped widths for text the font has rewritten.
  const BADGE = 7.627, BAR_SPACE = 0.25;
  const ctx = document.createElement("canvas").getContext("2d");
  const advances = new Map();
  function advance(ch) {
    if (!advances.has(ch)) {
      ctx.font = '1000px "Paywall Sans"';
      advances.set(ch, ctx.measureText(ch).width / 1000);
    }
    return advances.get(ch);
  }
  const barWidth = (w) => (w < 0.36 ? 0.26 : w < 0.66 ? 0.51 : 0.74);
  // Characters the font's counter follows. Anything else (emoji, CJK) restarts it.
  const TRACKED = /[\u0020-\u007e\u00a0-\u00a3\u00a5\u00a7\u00a9\u00ab\u00ae\u00b0\u00b7\u00bb\u00bf-\u00ff\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026\u20ac\u2122]/;

  // Left edge of every UTF-16 position in `text`, in em, as the font will draw it.
  function positions(text, { limit, badge }) {
    const pos = [0];
    let x = 0, word = 0, inWord = false, badgeAt = -1, hidden = 0;
    for (const ch of text) {
      let w = advance(ch);
      if (!TRACKED.test(ch)) { word = 0; inWord = false; }
      else if (ch === " " || ch === "\u00a0") { if (word > limit) w = BAR_SPACE; inWord = false; }
      else {
        const starts = !inWord;
        if (starts) { word++; inWord = true; }
        if (word > limit) {
          if (starts) hidden++;
          if (starts && word === limit + 1 && badge) { w = BADGE; badgeAt = pos.length - 1; }
          else w = barWidth(w);
        }
      }
      x += w;
      for (let k = 0; k < ch.length; k++) pos.push(x);
    }
    return { pos, badgeAt, hidden };
  }

  function breakRows(text, { pos, badgeAt }, width) {
    const units = [];
    for (const m of text.matchAll(/[^ ]+/g)) {
      const a = m.index, b = a + m[0].length;
      // A badge plus its tail can outgrow a phone column. Only then, break after the badge.
      if (a === badgeAt && b > a + 1 && pos[b] - pos[a] > width) units.push([a, a + 1], [a + 1, b]);
      else units.push([a, b]);
    }
    const rows = [];
    for (const [a, b] of units) {
      const row = rows[rows.length - 1];
      if (row && pos[b] - row.x <= width) row.w = pos[b] - row.x;
      else rows.push({ x: pos[a], w: pos[b] - pos[a] });
    }
    return rows;
  }

  function setRows(el) {
    const text = textOf(el);
    el.textContent = text;
    const style = getComputedStyle(el);
    if (!text || style.whiteSpace !== "nowrap") return;
    const features = style.fontFeatureSettings;
    const state = { limit: features.includes("ss01") ? 4 : 8, badge: !features.includes("ss02") };
    const set = positions(text, state);
    const rows = breakRows(text, set, el.clientWidth / parseFloat(style.fontSize));
    if (rows.length < 2) return;
    // WebKit skips painting past the unshaped width, so pad later rows until
    // that width covers everything the font draws.
    const plain = [...text].reduce((sum, ch) => sum + advance(ch), 0);
    const pad = "\u00a0".repeat(Math.max(0, Math.ceil((set.pos.at(-1) - plain) / BAR_SPACE)));
    // Every row holds the whole sentence, so each one is shaped with the full count.
    el.replaceChildren(...rows.map(({ x, w }, i) => {
      const win = document.createElement("span"), run = document.createElement("span");
      win.className = "win"; run.className = "run";
      win.style.width = `${w}em`;
      run.style.marginLeft = `${-x}em`;
      run.textContent = i ? text + pad : text;
      if (i) win.setAttribute("aria-hidden", "true");
      win.append(run);
      return win;
    }));
  }

  const setAll = () => $$(".pw").forEach(setRows);

  /* ---------- Copying ---------- */

  // Rows repeat the sentence in the DOM, so hand the clipboard one clean copy
  // of exactly the characters that were selected.
  const offsetIn = (container, offset, fallback) =>
    container.nodeType === Node.TEXT_NODE && container.parentElement.closest(".run") ? offset : fallback;

  function selectedText(sel) {
    const range = sel.getRangeAt(0);
    const hit = $$(".pw").filter((p) => $(".win", p) && range.intersectsNode(p));
    if (!hit.length) return null;
    const part = (p) => {
      const t = textOf(p);
      const a = p.contains(range.startContainer) ? offsetIn(range.startContainer, range.startOffset, 0) : 0;
      const b = p.contains(range.endContainer) ? offsetIn(range.endContainer, range.endOffset, t.length) : t.length;
      return a <= b ? t.slice(a, b) : t.slice(b, a);
    };
    if (hit.length === 1 && hit[0].contains(range.commonAncestorContainer)) return part(hit[0]);
    const holder = document.createElement("div");
    holder.style.cssText = "position:fixed;left:-9999px;top:0;width:900px";
    const copy = range.cloneContents();
    // Cloned radios would join the live groups and uncheck the real ones.
    $$("input, textarea, button, .toast", copy).forEach((n) => n.remove());
    holder.append(copy);
    $$(".pw", holder).filter((p) => $(".win", p)).forEach((p, i) => { p.textContent = hit[i] ? part(hit[i]) : ""; });
    document.body.append(holder);
    const text = holder.innerText;
    holder.remove();
    return text;
  }

  document.addEventListener("copy", (e) => {
    if (e.target.closest?.("textarea, input")) return;
    const sel = getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return;
    const text = selectedText(sel);
    if (text === null) return;
    e.clipboardData.setData("text/plain", text);
    e.preventDefault();
    toast("Copied, with the hidden words included. Paste it somewhere.");
  });

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* file:// or blocked */ }
    const t = document.createElement("textarea");
    t.value = text; t.style.cssText = "position:fixed;opacity:0";
    document.body.append(t); t.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { /* reported by caller */ }
    t.remove();
    return ok;
  }

  let toastTimer;
  function toast(msg) {
    const el = $("#toast");
    el.textContent = msg; el.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("on"), 3200);
  }

  /* ---------- Playground ---------- */

  const desk = $(".desk"), story = $("#story"), clip = $("#clip"), size = $("#size"), sub = $("#sub");
  const mode = () => $("input[name=mode]:checked").value;

  function printClip() {
    const m = mode(), px = +size.value;
    desk.dataset.mode = m;
    desk.style.setProperty("--size", `${px}px`);
    const lines = story.value.replace(/\s+$/, "").split("\n");
    clip.replaceChildren(...lines.map((line) => {
      const p = document.createElement("p");
      p.className = "pw"; p.textContent = line;
      return p;
    }));
    // The badge can't break, so the printed size stops where it fills the column.
    const inner = clip.firstElementChild.clientWidth;
    const fit = m === "standard" || m === "strict" ? Math.min(px, Math.floor(inner / BADGE)) : px;
    clip.style.setProperty("--fit", `${fit}px`);
    $("#size-out").textContent = fit < px ? `${px}px (prints at ${fit}px)` : `${px}px`;
    $$(".pw", clip).forEach(setRows);

    const total = (story.value.match(/\S+/g) || []).length;
    const hidden = lines.reduce((sum, l) => sum + positions(l, { limit: FREE[m] }).hidden, 0);
    $("#count").textContent = `${total} ${total === 1 ? "word" : "words"}, ${hidden ? `${hidden} behind the paywall` : "none hidden"}`;
  }

  function loadPreset(key) {
    story.value = PRESETS[key];
    story.scrollLeft = 0;
    markPreset(key);
    printClip();
  }
  const markPreset = (key) => $$("[data-preset]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.preset === key)));

  $$("[data-preset]").forEach((b) => b.addEventListener("click", () => loadPreset(b.dataset.preset)));
  story.addEventListener("input", () => { markPreset(null); printClip(); });
  size.addEventListener("input", printClip);
  $$("input[name=mode]").forEach((r) => r.addEventListener("change", printClip));

  $("#copy-full").addEventListener("click", async () => {
    if (!story.value.trim()) return toast("Nothing to copy yet. Type a story first.");
    toast(await copyText(story.value) ? "Copied the full text. You saved $9.99." : "Your browser blocked the copy. Select the text and press Ctrl+C.");
  });
  $("#copy-css").addEventListener("click", async () => {
    toast(await copyText($("#css").textContent) ? "Copied the CSS." : "Your browser blocked the copy. Select the code and press Ctrl+C.");
  });

  /* ---------- Edition and Subscriber Mode ---------- */

  function syncEdition(value) {
    $(`#ed-${value}`).checked = true;
    $(`input[name=palette][value=${value}]`).checked = true;
    $("meta[name=theme-color]").content = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  }
  $$("input[name=edition], input[name=palette]").forEach((r) => r.addEventListener("change", () => syncEdition(r.value)));

  let lastMode = "standard";
  function syncSubscriber() {
    if (sub.checked && mode() !== "unlocked") lastMode = mode();
    $(`input[name=mode][value=${sub.checked ? "unlocked" : lastMode}]`).checked = true;
    setAll();
    printClip();
  }
  sub.addEventListener("change", () => {
    syncSubscriber();
    toast(sub.checked ? "Subscriber Mode is on. You have been charged $0.00." : "Subscription cancelled. The paywall is back.");
  });

  /* ---------- Start ---------- */

  let lastWidth = 0;
  function onResize() {
    const w = document.documentElement.clientWidth;
    if (w === lastWidth) return;
    lastWidth = w;
    setAll();
    printClip();
  }
  document.fonts.load('20px "Paywall Sans"').then(() => document.fonts.ready).catch(() => {}).then(() => {
    // At this size the badge still fits beside eight short words in the desktop box.
    if (matchMedia("(max-width: 47rem)").matches && size.value === size.defaultValue) size.value = 24;
    syncEdition($("input[name=edition]:checked").value);
    if (!story.value) loadPreset("scoop");
    lastWidth = document.documentElement.clientWidth;
    syncSubscriber();
    let queued = 0;
    addEventListener("resize", () => { cancelAnimationFrame(queued); queued = requestAnimationFrame(onResize); });
  });
})();
