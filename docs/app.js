(() => {
  "use strict";
  // The paywall lives in the font. This file runs the controls and, because
  // Chrome and WebKit (Safari's engine) restart the word count on every wrapped
  // line, splits each paywalled line into column-width rows without wrapping it.

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const PRICE = 9.99;

  /* Row setting */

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

  // `room(i)` is the width of row i. `skip` leaves out letters a drop cap already shows.
  function breakRows(text, { pos, badgeAt }, room, skip) {
    const units = [];
    for (const m of text.matchAll(/[^ ]+/g)) {
      const a = Math.max(m.index, skip), b = m.index + m[0].length;
      // A badge plus its tail can outgrow a phone column. Only then, break after the badge.
      if (a === badgeAt && b > a + 1 && pos[b] - pos[a] > room(Infinity)) units.push([a, a + 1], [a + 1, b]);
      else units.push([a, b]);
    }
    const rows = [];
    for (const [a, b] of units) {
      const row = rows.at(-1);
      if (row && pos[b] - row.x <= room(rows.length - 1)) { row.w = pos[b] - row.x; row.b = b; }
      else rows.push({ x: pos[a], w: pos[b] - pos[a], a, b });
    }
    return rows;
  }

  const rowsOf = new WeakMap();
  const spaces = (s) => s.split(" ").length - 1;
  const MAX_STRETCH = 0.55;

  function measure(el) {
    const style = getComputedStyle(el), px = parseFloat(style.fontSize);
    const features = style.fontFeatureSettings;
    const [capWidth, capRows] = "cap" in el.dataset ? style.getPropertyValue("--cap").trim().split(/\s+/).map(Number) : [0, 0];
    return {
      width: el.clientWidth / px, single: style.whiteSpace === "nowrap", justify: style.textAlign === "justify", capWidth, capRows,
      state: { limit: features.includes("ss01") ? 4 : 8, badge: !features.includes("ss02") },
    };
  }

  function setRows(el, m = measure(el)) {
    const text = textOf(el);
    if (!text || !m.single) { el.textContent = text; return; }
    const room = (i) => m.width - (i < m.capRows ? m.capWidth : 0);
    const set = positions(text, m.state);
    const rows = breakRows(text, set, room, m.capRows ? 1 : 0);
    rowsOf.set(el, rows);
    if (rows.length < 2 && !m.capRows) { el.textContent = text; return; }
    // WebKit skips painting past the unshaped width, so pad later rows until
    // that width covers everything the font draws.
    const plain = [...text].reduce((sum, ch) => sum + advance(ch), 0);
    const pad = "\u00a0".repeat(Math.max(0, Math.ceil((set.pos.at(-1) - plain) / BAR_SPACE)));
    // Every row holds the whole sentence, so each one is shaped with the full count.
    const wins = rows.map(({ x, w, a, b }, i) => {
      const win = document.createElement("span"), run = document.createElement("span");
      const gaps = spaces(text.slice(a, b)), slack = (room(i) - w) / gaps;
      const stretch = m.justify && gaps && i < rows.length - 1 && slack < MAX_STRETCH ? slack : 0;
      // A row that ends on the badge stops inside its blank margin, or a sliver of the next bar shows.
      const trim = b === set.badgeAt + 1 ? 0.1 : 0;
      win.className = "win"; run.className = "run";
      win.style.width = `${w + gaps * stretch - trim}em`;
      run.style.marginLeft = `${-(x + spaces(text.slice(0, a)) * stretch)}em`;
      if (stretch) run.style.wordSpacing = `${stretch}em`;
      run.textContent = i ? text + pad : text;
      if (i) win.setAttribute("aria-hidden", "true");
      win.append(run);
      return win;
    });
    if (m.capRows) {
      const cap = document.createElement("span");
      cap.className = "dropcap"; cap.textContent = text[0]; cap.setAttribute("aria-hidden", "true");
      wins.unshift(cap);
    }
    el.replaceChildren(...wins);
  }

  // The edition under the tear breaks its lines at the same words as the sheet on top,
  // so the two stay in register while the edge moves.
  function matchUnder() {
    for (const p of $$(".tear-under [data-for]")) {
      const top = $(p.dataset.for), text = textOf(p), lines = [];
      for (const { a, b } of rowsOf.get(top) ?? [{ a: 0, b: text.length }]) {
        // On a phone the sheet on top can break a word right after the badge. Down here it stays whole.
        if (lines.at(-1)?.b === a) lines.at(-1).b = b;
        else lines.push({ a, b });
      }
      p.replaceChildren(...lines.map(({ a, b }) =>
        Object.assign(document.createElement("span"), { className: "line", textContent: text.slice(a, b) + " " })));
      if ($$(".line", p).some((l) => l.scrollWidth > p.clientWidth + 1)) p.textContent = text;
      p.style.minHeight = `${top.offsetHeight}px`; // a row less down here would pull up what follows
    }
  }

  // Read every column before writing any row, so the page is laid out once.
  function setAll(list = $$(".pw")) {
    const jobs = list.map((el) => [el, measure(el)]);
    for (const [el, m] of jobs) setRows(el, m);
    if (list.some((el) => el.closest(".tear"))) matchUnder();
  }

  /* Copying */

  const sub = $("#sub");
  const paywalled = (el) => !sub?.checked && positions(textOf(el), measure(el).state).hidden > 0;

  // Rows repeat the sentence in the DOM, so hand the clipboard one clean copy
  // of exactly the characters that were selected.
  function selectedPart(p, range) {
    const t = textOf(p), wins = $$(".win", p);
    const inside = range.cloneRange();
    if (!p.contains(range.startContainer)) inside.setStart(p, 0);
    if (!p.contains(range.endContainer)) inside.setEnd(p, p.childNodes.length);
    if (!inside.toString().trim()) return "";
    const at = (node, offset, isEnd) => {
      const outside = wins.length > 0 && !wins.some((w) => w.contains(node));
      if (outside || node.nodeType !== Node.TEXT_NODE) return isEnd ? t.length : 0;
      // A triple click ends at the very start of the next row, and a drop cap hides letter one.
      if (isEnd && offset === 0) return t.length;
      return !isEnd && offset <= 1 && "cap" in p.dataset ? 0 : offset;
    };
    const a = p.contains(range.startContainer) ? at(range.startContainer, range.startOffset, false) : 0;
    const b = p.contains(range.endContainer) ? at(range.endContainer, range.endOffset, true) : t.length;
    return a <= b ? t.slice(a, b) : t.slice(b, a);
  }

  function selectedText(range, hit, under) {
    if (!under.length && !hit.some((p) => $(".win", p))) return null;
    if (hit.length === 1 && hit[0].contains(range.commonAncestorContainer)) return selectedPart(hit[0], range);
    // Only the edition under the tear: the same words, set on separate lines.
    if (!hit.length) return range.toString().replace(/\s+/g, " ").trim();
    const holder = document.createElement("div");
    holder.style.cssText = "position:fixed;left:-9999px;top:0;width:900px";
    const copy = range.cloneContents();
    const parts = hit.map((p) => selectedPart(p, range));
    $$(".pw", copy).forEach((p, i) => { p.textContent = parts[i] ?? ""; });
    // Cloned radios would join the live groups and uncheck the real ones.
    $$("input, textarea, button, svg, .bar, .tear-under, .tear-tab, .tear-note, .states, .clipping", copy).forEach((n) => n.remove());
    holder.append(copy);
    document.body.append(holder);
    const text = holder.innerText;
    holder.remove();
    return text;
  }

  document.addEventListener("copy", (e) => {
    if (e.target.closest?.("textarea, input")) return;
    const sel = getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return;
    const range = sel.getRangeAt(0);
    const hit = $$(".pw").filter((p) => range.intersectsNode(p) && selectedPart(p, range));
    const under = $$(".tear-under > [data-for]").filter((p) => range.intersectsNode(p)).map((p) => $(p.dataset.for));
    const text = selectedText(range, hit, under);
    if (text !== null) {
      e.clipboardData.setData("text/plain", text);
      e.preventDefault();
    }
    const stolen = [...new Set([...hit, ...under])].filter(paywalled).map(textOf);
    if (stolen.length) heist(stolen);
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

  /* The torn clipping that slides in */

  const clipping = $("#toast");
  let clippingTimer;
  const el = (tag, className, text) => Object.assign(document.createElement(tag), { className, textContent: text });

  function dismiss() { clipping.classList.remove("on"); }
  function linger(ms) { clearTimeout(clippingTimer); clippingTimer = setTimeout(dismiss, ms); }

  function show({ stamp, line, quote, note, close: label = "Fold it away", ms = 4500 }) {
    if (!clipping) return;
    const paper = el("div", "clipping-paper", "");
    paper.append(el("p", "clipping-stamp", stamp), el("p", "clipping-line", line));
    if (quote) paper.append(el("blockquote", "clipping-quote", quote));
    if (note) paper.append(el("p", "clipping-note", note));
    const close = el("button", "clipping-close", label);
    close.type = "button"; close.addEventListener("click", dismiss);
    paper.append(close);
    clipping.classList.remove("on");
    clipping.replaceChildren(paper);
    void clipping.offsetWidth;
    clipping.classList.add("on");
    linger(ms);
  }
  if (clipping) {
    const hold = () => clearTimeout(clippingTimer), resume = () => clipping.classList.contains("on") && linger(3000);
    clipping.addEventListener("pointerenter", hold); clipping.addEventListener("pointerleave", resume);
    clipping.addEventListener("focusin", hold); clipping.addEventListener("focusout", resume);
    addEventListener("keydown", (e) => { if (e.key === "Escape") dismiss(); });
  }

  const haul = new Set();
  const dollars = (n) => `$${(n * PRICE).toFixed(2)}`;
  function heist(stories) {
    stories.forEach((s) => haul.add(s));
    const more = stories.length - 1;
    show({
      stamp: "Paywall defeated",
      line: `You just stole ${dollars(stories.length)} of award-winning journalism using Copy & Paste.`,
      quote: stories[0] + (more ? ` (And ${more} more ${more === 1 ? "story" : "stories"}.)` : ""),
      note: `Your haul so far: ${haul.size} ${haul.size === 1 ? "story" : "stories"} worth ${dollars(haul.size)}. Paid: $0.00.`,
      close: "Hide the evidence", ms: 9000,
    });
  }

  /* The tear curtain */

  const tear = $("#tear"), range = $("#tear-range"), tearNote = $("#tear-note");
  let pull = () => {}, settle = () => {};
  if (tear && range) {
    const NOTES = [
      [2, "You tore the whole thing off. That was $9.99 of journalism."],
      [45, "Nearly through. Act natural."],
      [80, "Careful. This is award-winning journalism."],
      [100, matchMedia("(pointer: coarse)").matches ? "Pull the torn edge to the left." : "Pull the torn edge to the left. Arrow keys work too."],
    ];
    let touched = false;
    pull = () => {
      const v = +range.value;
      const note = sub?.checked ? "Already torn off for you. That is what $0.00 a month buys." : NOTES.find(([max]) => v <= max)[1];
      tear.style.setProperty("--v", v / 100);
      tear.classList.toggle("torn", v <= 2);
      range.setAttribute("aria-valuetext", `${100 - v}% torn off`);
      if (tearNote && tearNote.textContent !== note) tearNote.textContent = note;
    };
    range.addEventListener("input", () => { touched = true; pull(); });
    range.addEventListener("pointerdown", () => tear.classList.add("held"));
    addEventListener("pointerup", () => tear.classList.remove("held"));
    addEventListener("pointercancel", () => tear.classList.remove("held"));
    // The sheet starts whole and gives a little once the page is ready, to show that it can.
    root.classList.add("ready-to-tear");
    // At rest the edge sits just past the longest line, so it never covers the headline.
    settle = () => {
      const banner = $(".tear-top .banner"), rows = rowsOf.get(banner) ?? [], px = parseFloat(getComputedStyle(banner).fontSize);
      const edge = (banner.offsetLeft + Math.max(...rows.map((r) => r.w), 0) * px) / tear.clientWidth;
      if (!touched && rows.length) range.value = Math.round(Math.min(95, Math.max(86, edge * 100 + 2)));
      pull();
    };
  }

  /* The composing room */

  const PRESETS = {
    scoop: { kicker: "Breaking News", by: "Our Asteroid Desk", copy: "Officials confirm the asteroid heading for Earth will miss us by a comfortable margin.\nYou do still have to go to work on Monday and answer that email." },
    founder: { kicker: "Founder Secrets", by: "A Self-Made Son", copy: "I built a ten-million-dollar business on one habit: inheriting a nine-million-dollar business.\nI also wake at five, drink cold water and thank my father, who does neither." },
    recipe: { kicker: "Food", by: "Somebody’s Granddaughter", copy: "The only banana bread recipe you will ever need begins in the summer of 1987.\nMy grandmother had just met a man named Carlo, who was allergic to bananas. The recipe is at the bottom." },
    love: { kicker: "Affairs of the Heart", by: "An Admirer, Logged Out", copy: "My darling, the moment we met I knew you had every streaming password.\nOver the years I have also grown fond of the dog." },
    layoff: { kicker: "Company News", by: "Your Chief Executive, From the Boat", copy: "Team, I have made the difficult decision to keep my bonus.\nIf your badge no longer opens the door, that was the meeting." },
  };
  const LIMIT = { standard: 8, strict: 4, fade: 8 };

  const story = $("#story"), proof = $("#proof"), size = $("#size"), head = $("#clip-head"), body = $("#clip-body");
  const desk = story && proof && size && head && body;
  const mode = () => $("input[name=mode]:checked")?.value ?? "standard";
  const words = (s) => (s.match(/\S+/g) || []).length;

  function printProof() {
    if (!desk) return;
    const m = mode(), px = +size.value;
    proof.dataset.mode = m;
    const lines = story.value.split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
    proof.classList.toggle("empty", !lines.length);
    const make = (tag, line) => Object.assign(document.createElement(tag), { className: "pw", textContent: line });
    head.replaceChildren(...lines.slice(0, 1).map((l) => make("h3", l)));
    body.replaceChildren(...lines.slice(1).map((l) => make("p", l)));
    // The badge can't break, so the headline stops growing where it fills the column.
    const most = Math.floor(head.clientWidth / BADGE);
    const fit = m === "fade" ? px : Math.min(px, most);
    proof.style.setProperty("--fit", `${fit}px`);
    proof.style.setProperty("--fit-body", `${Math.min(most, Math.max(16, Math.round(fit * 0.42)))}px`);
    $("#size-out").textContent = fit < px ? `${px} pt, set at ${fit} to fit` : `${px} pt`;
    setAll([...$$(".pw", head), ...$$(".pw", body)]);
    countWords(lines);
  }

  // The counter follows the line the caret is on, because every line starts again at one.
  function countWords(lines = story.value.split("\n").map((l) => l.trim()).filter(Boolean)) {
    const m = mode(), limit = LIMIT[m];
    const line = story.value.slice(0, story.selectionEnd).split("\n").length - 1;
    const here = words(story.value.split("\n")[line] ?? "");
    $$("#ticks li").forEach((li, i, all) => {
      const last = i === all.length - 1;
      li.classList.toggle("on", !last && i < here && i < limit);
      li.classList.toggle("off", !last && i >= limit);
      li.classList.toggle("fades", !last && i < limit && i >= limit - 2);
      if (last) { li.classList.toggle("shut", here > limit); li.classList.toggle("bars", m === "fade"); }
    });
    const total = words(story.value);
    const hidden = sub?.checked ? 0 : lines.reduce((sum, l) => sum + positions(l, { limit }).hidden, 0);
    $("#count").textContent = `${total} ${total === 1 ? "word" : "words"}, ${hidden ? `${hidden} behind the paywall` : "none hidden"}`;
  }

  function byline(key) {
    const p = PRESETS[key] ?? { kicker: "Your Story", by: "You, Unpaid Contributor" };
    $("#proof-kicker").textContent = p.kicker;
    $("#proof-byline").replaceChildren("By ", el("b", "", p.by));
    $$("[data-preset]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.preset === key)));
  }
  function loadPreset(key) {
    story.value = PRESETS[key].copy;
    const end = story.value.indexOf("\n");
    story.setSelectionRange(end, end);
    byline(key);
    printProof();
  }

  if (desk) {
    $$("[data-preset]").forEach((b) => b.addEventListener("click", () => loadPreset(b.dataset.preset)));
    story.addEventListener("input", () => { byline(null); printProof(); });
    for (const type of ["keyup", "pointerup", "focus"]) story.addEventListener(type, () => countWords());
    size.addEventListener("input", printProof);
    $$("input[name=mode]").forEach((r) => r.addEventListener("change", printProof));
    $("#copy-full").addEventListener("click", async () => {
      const text = story.value.trim();
      if (!text) return show({ stamp: "Nothing to steal", line: "Type a story first, then copy it." });
      if (!await copyText(text)) return show({ stamp: "Foiled", line: "Your browser blocked the copy. Select the text in the proof and press Ctrl+C." });
      heist([text.replace(/\s*\n\s*/g, " ")]);
    });
    $("#relock").addEventListener("click", () => { sub.checked = false; sub.dispatchEvent(new Event("change", { bubbles: true })); $("#story").focus(); });
  }

  $("#copy-css")?.addEventListener("click", async () => {
    show(await copyText($("#css").textContent)
      ? { stamp: "Copied", line: "The CSS is on your clipboard. This one really is free." }
      : { stamp: "Foiled", line: "Your browser blocked the copy. Select the code and press Ctrl+C." });
  });

  /* Paper stock and Subscriber Mode */

  const inkTheme = () => {
    const meta = $("meta[name=theme-color]");
    if (meta) meta.content = getComputedStyle(root).getPropertyValue("--stock").trim();
  };
  // The radio has already flipped by the time `change` fires, so put the old stock
  // back for the snapshot and let the new one roll in over it.
  let loaded = $("input[name=edition]:checked");
  $$("input[name=edition]").forEach((r) => r.addEventListener("change", () => {
    const old = loaded;
    loaded = r;
    if (!document.startViewTransition || calm.matches || !old) return inkTheme();
    old.checked = true;
    root.classList.add("restock");
    document.startViewTransition(() => { loaded.checked = true; inkTheme(); })
      .finished.finally(() => root.classList.remove("restock"));
  }));

  sub?.addEventListener("change", () => {
    pull();
    setAll();
    printProof();
    show(sub.checked
      ? { stamp: "Paid in full", line: "Subscriber Mode is on. You have been charged $0.00." }
      : { stamp: "Cancelled", line: "Your subscription is over. The paywall is back, and it remembers you." });
  });

  /* Datelines */

  const day = (offset) => {
    const d = new Date();
    d.setDate(d.getDate() + offset);
    return d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
  };
  if ($("#sunday")) $("#sunday").textContent = day(-new Date().getDay()).toUpperCase();
  if ($("#tomorrow")) $("#tomorrow").textContent = day(1);

  /* Start */

  function layOut() { setAll(); printProof(); settle(); }
  const pause = () => new Promise((done) => setTimeout(done));
  async function start() {
    // A reload can restore a different stock than the markup's default.
    loaded = $("input[name=edition]:checked");
    inkTheme();
    let queued = 0, last = root.clientWidth;
    addEventListener("resize", () => {
      cancelAnimationFrame(queued);
      queued = requestAnimationFrame(() => { if (root.clientWidth !== last) { last = root.clientWidth; layOut(); } });
    });
    // Shaping every row is slow on a phone, so what is on screen goes first and the rest in small batches.
    const all = $$(".pw"), seen = all.filter((p) => p.getBoundingClientRect().top < innerHeight);
    setAll(seen);
    settle();
    for (let rest = all.filter((p) => !seen.includes(p)); rest.length; rest = rest.slice(5)) {
      await pause();
      setAll(rest.slice(0, 5));
    }
    if (desk) {
      await pause();
      if (matchMedia("(max-width: 45rem)").matches && size.value === size.defaultValue) size.value = 34;
      if (story.value) { byline(null); printProof(); } else loadPreset("scoop");
    }
    // Heights are final now, so put a deep link back where it points.
    if (location.hash.length > 1) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }
  const hasFont = () => [...document.fonts].some((f) => f.family.includes("Paywall Sans") && f.status === "loaded");
  const loadFont = () => document.fonts.load('20px "Paywall Sans"').catch(() => {});
  async function fontArrives() {
    await loadFont();
    // WebKit can answer before it has read the stylesheet, so ask again once the page is in.
    if (!hasFont()) {
      if (document.readyState !== "complete") await new Promise((done) => addEventListener("load", done, { once: true }));
      await loadFont();
    }
    return hasFont();
  }
  // Without the font there is no paywall to slice, so let the stories wrap and be read.
  fontArrives().then((arrived) => { root.classList.toggle("no-font", !arrived); start(); });
  document.fonts.addEventListener?.("loadingdone", () => {
    if (root.classList.contains("no-font") && hasFont()) { root.classList.toggle("no-font", false); layOut(); }
  });
})();
