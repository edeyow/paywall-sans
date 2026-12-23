#!/usr/bin/env python3
"""
HarfBuzz + fontTools verification suite for Paywall Sans.

Usage:
    uv run --with fonttools --with brotli --with uharfbuzz python test_font.py
"""

from __future__ import annotations

from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
TTF_PATH = ROOT / "dist" / "PaywallSans-Regular.ttf"
WOFF2_PATH = ROOT / "dist" / "PaywallSans-Regular.woff2"


def load_hb_font(path: Path) -> tuple[hb.Font, TTFont]:
    data = path.read_bytes()
    blob = hb.Blob(data)
    face = hb.Face(blob)
    hb_font = hb.Font(face)
    tt_font = TTFont(path)
    return hb_font, tt_font


def shape_names(
    hb_font: hb.Font, tt_font: TTFont, text: str, features: dict[str, bool] | None = None
) -> list[str]:
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf, features or {})
    glyph_order = tt_font.getGlyphOrder()
    return [glyph_order[info.codepoint] for info in buf.glyph_infos]


def classify_word_glyphs(glyphs: list[str]) -> list[str]:
    """Return compact per-glyph state tags for easy assertions."""
    tags = []
    for g in glyphs:
        if g == "paywall.badge":
            tags.append("BADGE")
        elif g.startswith("redact."):
            tags.append("REDACT_SPACE" if g == "redact.space" else "REDACT")
        elif g.startswith("space."):
            tags.append(g)
        elif "." in g:
            suffix = g.rsplit(".", 1)[1]
            if suffix in {"w0", "w1", "w2", "w3", "w4", "w5", "fade1", "fade2"}:
                tags.append(suffix)
            else:
                tags.append("BASE")
        else:
            tags.append("BASE")
    return tags


def test_default_paywall(hb_font: hb.Font, tt_font: TTFont) -> None:
    sentence = "The real secret to eternal youth is actually eating way more croissants"
    glyphs = shape_names(hb_font, tt_font, sentence, {"calt": True})
    tags = classify_word_glyphs(glyphs)

    # Word 1..6: w0..w5
    assert "w0" in tags and "w5" in tags, f"Expected w0..w5 in {tags}"
    # Word 7 ("is"): fade1
    assert tags.count("fade1") == len("is"), f"Expected 2 fade1 glyphs, got {tags}"
    # Word 8 ("actually"): fade2
    assert tags.count("fade2") == len("actually"), f"Expected 8 fade2 glyphs, got {tags}"
    # Word 9 ("eating"): 'e' -> BADGE, 'ating' -> REDACT
    assert tags.count("BADGE") == 1, f"Expected exactly 1 BADGE, got {tags}"
    badge_idx = tags.index("BADGE")
    # Everything after BADGE must be REDACT or REDACT_SPACE
    tail = tags[badge_idx + 1 :]
    assert len(tail) > 20, f"Expected long redacted tail, got {len(tail)}"
    assert all(t in {"REDACT", "REDACT_SPACE"} for t in tail), (
        f"Unredacted glyph found after badge: {list(zip(glyphs[badge_idx+1:], tail))}"
    )
    print("[PASS] Default 8-word paywall (6 crisp + 2 fade + badge + redacted tail)")


def test_short_text_controls(hb_font: hb.Font, tt_font: TTFont) -> None:
    for short in [
        "Hello",
        "Breaking News Today",
        "Five crisp words stay free",
        "Six words stay completely crisp here",
    ]:
        glyphs = shape_names(hb_font, tt_font, short, {"calt": True})
        tags = classify_word_glyphs(glyphs)
        assert "fade1" not in tags, f"Unexpected fade1 on '{short}': {glyphs}"
        assert "fade2" not in tags, f"Unexpected fade2 on '{short}': {glyphs}"
        assert "BADGE" not in tags, f"Unexpected BADGE on '{short}': {glyphs}"
        assert "REDACT" not in tags, f"Unexpected REDACT on '{short}': {glyphs}"

    # 7 words: fades word 7, no badge yet
    g7 = classify_word_glyphs(
        shape_names(hb_font, tt_font, "One two three four five six seven", {"calt": True})
    )
    assert "fade1" in g7 and "fade2" not in g7 and "BADGE" not in g7

    # 8 words: fades words 7 & 8, no badge yet
    g8 = classify_word_glyphs(
        shape_names(hb_font, tt_font, "One two three four five six seven eight", {"calt": True})
    )
    assert "fade1" in g8 and "fade2" in g8 and "BADGE" not in g8

    # 9 words: slams paywall on word 9
    g9 = classify_word_glyphs(
        shape_names(
            hb_font, tt_font, "One two three four five six seven eight nine", {"calt": True}
        )
    )
    assert g9.count("BADGE") == 1 and "REDACT" in g9
    print("[PASS] Short text boundary controls (1..9 words)")


def test_calt_off_unlocks(hb_font: hb.Font, tt_font: TTFont) -> None:
    sentence = "The entire confidential board memo is unlocked when subscriber mode disables calt completely"
    for feats in [
        {"calt": False},
        {"calt": False, "ss01": True},
        {"calt": False, "ss02": True},
        {"calt": False, "ss01": True, "ss02": True},
    ]:
        glyphs = shape_names(hb_font, tt_font, sentence, feats)
        tags = classify_word_glyphs(glyphs)
        assert all(t == "BASE" for t in tags), f"Expected all BASE with {feats}, got {tags}"
    print("[PASS] calt=0 unlocks text completely (even with ss01/ss02 active)")


def test_ss01_strict_mode(hb_font: hb.Font, tt_font: TTFont) -> None:
    sentence = "Founders hate this one weird trick for instant ramen"
    glyphs = shape_names(hb_font, tt_font, sentence, {"calt": True, "ss01": True})
    tags = classify_word_glyphs(glyphs)
    # Word 1 ("Founders"): w0, Word 2 ("hate"): w1, Word 3 ("this"): fade1,
    # Word 4 ("one"): fade2, Word 5 ("weird"): BADGE + redact...
    assert tags.count("w0") == len("Founders")
    assert tags.count("w1") == len("hate")
    assert "w2" not in tags, f"w2 should be bypassed in ss01: {tags}"
    assert tags.count("fade1") == len("this")
    assert tags.count("fade2") == len("one")
    assert tags.count("BADGE") == 1
    badge_idx = tags.index("BADGE")
    assert all(t in {"REDACT", "REDACT_SPACE"} for t in tags[badge_idx + 1 :])

    # 2 words stays crisp in ss01
    g2 = classify_word_glyphs(
        shape_names(hb_font, tt_font, "Two words", {"calt": True, "ss01": True})
    )
    assert "fade1" not in g2 and "BADGE" not in g2
    print("[PASS] ss01 Strict Paywall (4-word threshold)")


def test_ss02_fade_only_mode(hb_font: hb.Font, tt_font: TTFont) -> None:
    sentence = "The real secret to eternal youth is actually eating way more croissants"
    glyphs = shape_names(hb_font, tt_font, sentence, {"calt": True, "ss02": True})
    tags = classify_word_glyphs(glyphs)
    assert "fade1" in tags and "fade2" in tags
    assert "BADGE" not in tags, f"ss02 should suppress badge, got {tags}"
    assert tags.count("REDACT") >= 20, f"ss02 should still redact after word 8, got {tags}"

    # Composable ss01 + ss02
    g_both = classify_word_glyphs(
        shape_names(hb_font, tt_font, sentence, {"calt": True, "ss01": True, "ss02": True})
    )
    assert "w2" not in g_both and "fade1" in g_both and "BADGE" not in g_both and "REDACT" in g_both
    print("[PASS] ss02 Fade-Only mode (and composable ss01+ss02)")


def test_edge_cases(hb_font: hb.Font, tt_font: TTFont) -> None:
    # 1. Leading & multiple consecutive spaces should not double-count words
    spaced = "   One   two   three   four   five   six   seven   eight   nine   ten"
    tags = classify_word_glyphs(shape_names(hb_font, tt_font, spaced, {"calt": True}))
    assert tags.count("fade1") == len("seven"), f"Leading/multi spaces broke count: {tags}"
    assert tags.count("fade2") == len("eight"), f"Leading/multi spaces broke count: {tags}"
    assert tags.count("BADGE") == 1

    # 2. Ligature-prone words (fi/fl), smart quotes, em-dash, numbers, currency, accents
    editorial = "Café’s “first” $9.99/mo — finally naïve résumé finds fifty fluffy croissants"
    tags_ed = classify_word_glyphs(shape_names(hb_font, tt_font, editorial, {"calt": True}))
    assert tags_ed.count("BADGE") == 1, f"Editorial chars broke state machine: {tags_ed}"
    badge_idx = tags_ed.index("BADGE")
    assert all(t in {"REDACT", "REDACT_SPACE"} for t in tags_ed[badge_idx + 1 :])

    # 3. Multi-line paragraphs (each line shaped as an independent run)
    lines = [
        "Short headline stays unlocked",
        "This longer paragraph has plenty of words so it definitely gets paywalled mid-sentence",
    ]
    t0 = classify_word_glyphs(shape_names(hb_font, tt_font, lines[0], {"calt": True}))
    t1 = classify_word_glyphs(shape_names(hb_font, tt_font, lines[1], {"calt": True}))
    assert "BADGE" not in t0 and t1.count("BADGE") == 1

    # 4. Very long paragraph (50 words) stays redacted all the way to the end
    long_text = " ".join(f"word{i}" for i in range(1, 51))
    t_long = classify_word_glyphs(shape_names(hb_font, tt_font, long_text, {"calt": True}))
    assert t_long.count("BADGE") == 1
    b_idx = t_long.index("BADGE")
    assert all(t in {"REDACT", "REDACT_SPACE"} for t in t_long[b_idx + 1 :])
    print("[PASS] Edge cases (spaces, smart quotes, fi/fl, accents, multi-line, 50-word run)")


def test_tables_and_binaries() -> None:
    assert TTF_PATH.exists(), f"Missing {TTF_PATH}"
    assert WOFF2_PATH.exists(), f"Missing {WOFF2_PATH}"

    ttf = TTFont(TTF_PATH)
    woff2 = TTFont(WOFF2_PATH)
    assert len(ttf.getGlyphOrder()) == len(woff2.getGlyphOrder())

    # Verify COLR + CPAL
    assert "COLR" in ttf and "CPAL" in ttf
    assert ttf["COLR"].version == 0
    assert len(ttf["CPAL"].palettes) == 3
    for pal in ttf["CPAL"].palettes:
        assert len(pal) == 8

    # Verify paywall.badge COLR layers & metrics
    layers = ttf["COLR"].ColorLayers["paywall.badge"]
    assert [l.name for l in layers] == ["badge.bg", "badge.border", "badge.lock", "badge.text"]
    badge_adv, _ = ttf["hmtx"]["paywall.badge"]
    assert 5000 < badge_adv < 8500, f"Unexpected badge advance width: {badge_adv}"

    # Verify clean name table
    family = ttf["name"].getDebugName(1)
    assert family == "Paywall Sans", f"Unexpected family name: {family}"
    print(
        f"[PASS] Binaries & OpenType tables verified "
        f"(TTF {TTF_PATH.stat().st_size:,} B, WOFF2 {WOFF2_PATH.stat().st_size:,} B, "
        f"badge width {badge_adv}u, 3 CPAL palettes)"
    )


def main() -> None:
    test_tables_and_binaries()
    hb_font, tt_font = load_hb_font(TTF_PATH)
    test_default_paywall(hb_font, tt_font)
    test_short_text_controls(hb_font, tt_font)
    test_calt_off_unlocks(hb_font, tt_font)
    test_ss01_strict_mode(hb_font, tt_font)
    test_ss02_fade_only_mode(hb_font, tt_font)
    test_edge_cases(hb_font, tt_font)
    print("\nALL PAYWALL SANS TESTS PASSED!")


if __name__ == "__main__":
    main()
