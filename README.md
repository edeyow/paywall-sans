# Paywall Sans

**The font that charges by the word. Six are free, two fade out, and the ninth is a subscribe button. No JavaScript in the counter.**

![The front page of a newspaper called The Paywall Sans. The headline fades out and runs into a black button: Subscribe $9.99/mo.](docs/og-image.png)

**[Read the paper →](https://edeyow.github.io/paywall-sans/)**

The counter lives inside the font file. It only changes how the text is drawn, so select any story, press Ctrl+C or Cmd+C, and you have the whole thing for free.

## Use it

[`PaywallSans-Regular.woff2`](dist/PaywallSans-Regular.woff2) for the web (41 KB) · [`PaywallSans-Regular.ttf`](dist/PaywallSans-Regular.ttf) for everything else

```css
@font-face {
  font-family: "Paywall Sans";
  src: url("PaywallSans-Regular.woff2") format("woff2");
}

@font-palette-values --night {
  font-family: "Paywall Sans";
  base-palette: 1; /* 0 paper, 1 night, 2 salmon */
}

.scoop {
  font-family: "Paywall Sans", sans-serif;
  font-feature-settings: "calt" 1;
  font-palette: --night;                  /* leave out on white paper */
  white-space: nowrap;                    /* Chrome and Safari start counting again on every wrapped line */
  overflow: hidden;
}
```

| House style | `font-feature-settings` | Free words |
| --- | --- | --- |
| Standard | `"calt" 1` | 8, then the button |
| Strict | `"calt" 1, "ss01" 1` | 4, then the button |
| Fade only | `"calt" 1, "ss02" 1` | 8, no button |
| Subscriber | `"calt" 0`, with `white-space: normal` | All of them |

Every line starts again at word one. To set a whole column, keep each sentence on one line and cut that line into rows, as [`docs/app.js`](docs/app.js) does.

## How it works

The first rule marks the first letter of a line as word one. Every letter after it copies the number of the letter in front, and every space adds one. Words seven and eight are swapped for copies at 58% and 28% ink. The first letter of word nine becomes one very wide glyph, the button, and everything after it becomes gray bars.

21 OpenType lookups, three palettes, one joke.

## Build

You need [uv](https://docs.astral.sh/uv/). `build.py` downloads Geist if it isn't there.

```bash
uv run --with fonttools --with brotli --with uharfbuzz python build.py
uv run --with fonttools --with brotli --with uharfbuzz python test_font.py
```

## License

[SIL Open Font License 1.1](OFL.txt). Based on [Geist](https://github.com/vercel/geist-font) by Vercel and basement.studio. Please don't protect anything real with it.
