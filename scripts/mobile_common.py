"""Shared primitives for the responsive mobile editorial components.

The mobile adapters reuse the approved desktop palette, embedded fonts and
copy/data models. This module only supplies narrow-canvas geometry helpers; it
does not alter any desktop generator or asset.
"""

from __future__ import annotations

from functools import lru_cache

from fontTools.ttLib import TTFont

try:
    from .editorial import (
        FONT_DIR,
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        escape,
        font_face_css,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        FONT_DIR,
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        escape,
        font_face_css,
    )

MOBILE_WIDTH = 440
WIDTH = MOBILE_WIDTH

_FONT_FILES = {
    "geist": "geist-400.woff",
    "geist-mono": "geist-mono-400.woff",
    "instrument-serif": "instrument-serif-400.woff",
}


@lru_cache(maxsize=4)
def _font(filename: str) -> TTFont:
    path = FONT_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing font file: {path}")
    return TTFont(path)


def measure(text: str, size: float, track: float = 0.0, face: str = "geist") -> float:
    """Return a real glyph advance width in SVG user units."""
    font = _font(_FONT_FILES[face])
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    width = sum(glyphs[cmap[ord(char)]].width * scale + track for char in text)
    return width - (track if text else 0.0)


def wrap_words(text: str, size: float, max_width: float) -> list[str]:
    """Greedily wrap text on spaces without splitting a word."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if measure(candidate, size) > max_width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    lines.append(current)
    return lines


def accessible_svg(
    width: int,
    height: int,
    body: str,
    css: str,
    label: str,
    description: str,
) -> str:
    """Return a standalone SVG with embedded fonts and accessible metadata."""
    safe_label = escape(label)
    safe_description = escape(description)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="mobile-title mobile-desc">'
        f'<title id="mobile-title">{safe_label}</title>'
        f'<desc id="mobile-desc">{safe_description}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f"{body}</svg>"
    )
