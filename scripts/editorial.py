"""Shared design tokens and SVG helpers for the editorial profile hero.

This module intentionally contains only primitives used by the hero: the
palette, the four embedded typefaces, XML escaping, and a small SVG wrapper.
No external requests or client-side JavaScript are used.
"""

from __future__ import annotations

import base64
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "fonts"

# Editorial palette
PAPER = "#f1f1ed"
INK = "#111111"
MUTED = "#6b6b6b"
ACCENT = "#304ffe"
RULE = "#dedbd2"

CARD_WIDTH = 880
CARD_HEIGHT = 440
RADIUS = 14

SERIF = "'Instrument Serif', Georgia, 'Times New Roman', serif"
GEIST = "Geist, 'Helvetica Neue', Arial, sans-serif"
MONO = "'Geist Mono', 'SFMono-Regular', Consolas, monospace"

FONT_FACES = (
    ("Instrument Serif", "normal", 400, "instrument-serif-400.woff"),
    ("Instrument Serif", "italic", 400, "instrument-serif-400-italic.woff"),
    ("Geist", "normal", 400, "geist-400.woff"),
    ("Geist Mono", "normal", 400, "geist-mono-400.woff"),
)


def _font_data(name: str) -> str:
    path = FONT_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"Missing font file: {path}")
    return base64.b64encode(path.read_bytes()).decode("ascii")


def font_face_css() -> str:
    """Return @font-face rules with the fonts embedded as data URIs."""
    rules = []
    for family, style, weight, filename in FONT_FACES:
        rules.append(
            "@font-face{"
            f"font-family:'{family}';font-style:{style};font-weight:{weight};"
            f"src:url(data:font/woff;base64,{_font_data(filename)}) format('woff');"
            "font-display:block}"
        )
    return "".join(rules)


def svg_document(width: int, height: int, body: str, css: str, label: str) -> str:
    safe_label = escape(label, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{safe_label}">'
        f"<title>{safe_label}</title>"
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f"{body}</svg>"
    )
