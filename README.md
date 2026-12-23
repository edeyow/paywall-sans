# Paywall Sans

> **An OpenType color font with a built-in `GSUB` word-counter state machine that lets you read the first 8 words normally, fades out words 7–8, slams down a `[ 🔒 SUBSCRIBE $9.99/MO ]` paywall badge on word 9, and blurs the rest of the sentence into skeleton bars — with zero JavaScript.**

Select and copy-paste any paywalled text to reveal the entire un-paywalled sentence hiding underneath.

- **Live Demo & Playground:** https://edeyow.github.io/paywall-sans/
- **Size:** `40.9 KB` WOFF2 (`150.1 KB` TTF) · 2,440 glyphs · 21 `GSUB` lookups
- **License:** SIL Open Font License 1.1 (derived from [Geist](https://vercel.com/font) by Vercel)

---

## How It Works (Zero JavaScript)

Paywall Sans embeds a deterministic finite-state word counter directly inside its OpenType `GSUB` (`calt`, `ss01`, `ss02`) and `COLRv0` / `CPAL` v1 tables:

1. **Start-of-run detection (`seed_line`)** — Uses a negative backtrack exception (`ignore sub @ANY_PRECEDING @TRACKED'`) to tag **only** glyph index `0` of each paragraph/line as Word 1 (`*.w0`) or leading whitespace (`space.lead`).
2. **State propagation across words (`w0` → `w5`)** — Alternating `ChainContextSubst` lookups propagate the current word state across non-space glyphs (`180` tracked glyphs covering printable ASCII, smart quotes, dashes, currency symbols, and Latin-1 accented letters) and increment the counter on word-boundary spaces (`space.w1` → `space.fade1`). Consecutive spaces collapse cleanly without double-counting.
3. **Progressive fade (`fade1`, `fade2`)** — Words 7 and 8 transition to `*.fade1` (`58%` alpha) and `*.fade2` (`28%` alpha) via `COLRv0` layers referencing the original base glyph (zero outline bloat).
4. **Paywall slam (`paywall.badge`)** — The first character of Word 9 transforms into a 4-layer vector `COLRv0` pill badge (`badge.bg`, `badge.border`, `badge.lock`, `badge.text` set in Geist SemiBold).
5. **Infinite redaction (`redact.*`)** — Every subsequent character and space propagates into width-matched seamless frosted skeleton bars (`redact.narrow`, `redact.med`, `redact.wide`, `redact.space`) while keeping all underlying Unicode characters intact for copy-paste, search, and screen readers.

> **Browser note on line wrapping:** Each paragraph or hard newline (`\n`) starts its own counter at Word 1. Because Chrome (Blink) and Safari (WebKit) also reset contextual shaping after soft line wraps, keep paywalled lines on a single unwrapped line (`white-space: nowrap; overflow: hidden;`) — or slice a single unwrapped line into visual rows as demonstrated in [`docs/app.js`](./docs/app.js).

---

## OpenType Features & Color Palettes

### Feature Tags (`font-feature-settings`)

| Mode | CSS | Behavior |
| --- | --- | --- |
| **Standard Paywall** (default) | `"calt" 1` | Words 1–6 crisp · Words 7–8 fade · Word 9+ `[ 🔒 SUBSCRIBE $9.99/MO ]` + redacted bars |
| **Strict Paywall (4 words)** | `"calt" 1, "ss01" 1` | Words 1–2 crisp · Words 3–4 fade · Word 5+ badge + redacted bars |
| **Subtle Fade Only** | `"calt" 1, "ss02" 1` | Words 1–6 crisp · Words 7–8 fade · Word 9+ redacted bars (no pill badge) |
| **Strict Fade Only** | `"calt" 1, "ss01" 1, "ss02" 1` | Composes both hooks: 4-word fade directly into redacted bars |
| **Subscriber Mode (Unlocked)** | `"calt" 0` | Disables the state machine completely — 100% crisp Geist Regular |

### Built-in `CPAL` v1 Color Palettes (`@font-palette-values`)

| Palette Index | Name | Style |
| --- | --- | --- |
| `0` | **Paper Light** (default) | Newsprint broadsheet — ink black pill with prestige gold border & padlock |
| `1` | **Night Dark** | Dark edition — crisp ivory pill with gold accent border & padlock |
| `2` | **Editorial Salmon** | Financial Times homage — iconic `#990F3D` claret pill with salmon lettering |

---

## Quick Usage (CSS)

```css
@font-face {
  font-family: "Paywall Sans";
  src: url("./PaywallSans-Regular.woff2") format("woff2"),
       url("./PaywallSans-Regular.ttf") format("truetype");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

@font-palette-values --paper     { font-family: "Paywall Sans"; base-palette: 0; }
@font-palette-values --night     { font-family: "Paywall Sans"; base-palette: 1; }
@font-palette-values --editorial { font-family: "Paywall Sans"; base-palette: 2; }

.scoop {
  font-family: "Paywall Sans", sans-serif;
  font-palette: --paper;
  font-feature-settings: "calt" 1;
  /* Keep unwrapped so Chrome/Safari don't reset the counter on soft line wraps */
  white-space: nowrap;
  overflow: hidden;
}

/* Strict 4-word headline paywall */
.scoop-strict {
  font-feature-settings: "calt" 1, "ss01" 1;
}

/* Unlock everything ("Subscriber Mode") */
.subscriber .scoop {
  font-feature-settings: "calt" 0;
  white-space: normal;
}
```

---

## Build & Verify from Source

`build.py` is completely self-contained: it uses `../_base-fonts/Geist-Variable.ttf` if present, or automatically downloads Geist from Google Fonts GitHub.

```bash
# Build dist/PaywallSans-Regular.{ttf,woff2} and copy to docs/
uv run --with fonttools --with brotli --with uharfbuzz python build.py

# Run HarfBuzz shaping + table verification suite
uv run --with fonttools --with brotli --with uharfbuzz python test_font.py
```

---

## Repository Layout

- `build.py` — Self-contained Python font builder (`fontTools`, `GSUB` FEA state machine, `COLRv0` + `CPAL` v1)
- `test_font.py` — `uharfbuzz` + `fontTools` test suite verifying all feature combinations and edge cases
- `dist/` — Built `PaywallSans-Regular.ttf` and `PaywallSans-Regular.woff2`
- `docs/` — Interactive broadsheet landing page & live playground (GitHub Pages root)
- `OFL.txt` — SIL Open Font License 1.1

---

## License

Built on [Geist](https://vercel.com/font) (SIL Open Font License 1.1). See [`OFL.txt`](./OFL.txt).
