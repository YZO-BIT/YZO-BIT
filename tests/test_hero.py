"""Focused checks for the editorial profile hero.

These tests cover the contract the hero has with the repository: a fixed
880x440 canvas, four embedded OFL typefaces, a deterministic ASCII portrait
layer, and a one-shot reveal that degrades to a static card.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import portrait_to_ascii  # noqa: E402
import render_hero  # noqa: E402

pytestmark = pytest.mark.visual

HERO = ROOT / "cards" / "hero.svg"
ASCII = ROOT / "data" / "portrait-ascii.txt"
SVG_NS = "{http://www.w3.org/2000/svg}"


@pytest.fixture(scope="module")
def rows() -> list[str]:
    return render_hero.load_rows(ASCII)


@pytest.fixture(scope="module")
def animated(rows: list[str]) -> str:
    return render_hero.build_hero(rows, static=False)


@pytest.fixture(scope="module")
def static(rows: list[str]) -> str:
    return render_hero.build_hero(rows, static=True)


def test_ascii_grid_shape(rows: list[str]) -> None:
    assert len(rows) == 85
    assert {len(row) for row in rows} == {160}
    allowed = set(" .`:-=+*cs#%@")
    assert set("".join(rows)) <= allowed
    assert any(ch != " " for row in rows for ch in row)


def test_ascii_matches_prepared_portrait(rows: list[str]) -> None:
    from PIL import Image

    with Image.open(ROOT / "assets" / "portrait-prepped.png") as portrait:
        generated = portrait_to_ascii.image_to_rows(portrait)
    assert generated == rows


def test_svg_is_well_formed(animated: str) -> None:
    root = ET.fromstring(animated)
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("width") == "880"
    assert root.get("height") == "440"
    assert root.get("viewBox") == "0 0 880 440"


def test_card_geometry(animated: str) -> None:
    root = ET.fromstring(animated)
    card = root.find(f"{SVG_NS}rect")
    assert card is not None
    assert card.get("width") == "880"
    assert card.get("height") == "440"
    assert card.get("rx") == "14"


def test_four_embedded_faces(animated: str) -> None:
    faces = re.findall(r"@font-face\{", animated)
    assert len(faces) == 4
    assert animated.count("src:url(data:font/woff;base64,") == 4
    for family in ("Instrument Serif", "Geist", "Geist Mono"):
        assert f"font-family:'{family}'" in animated
    assert "font-style:italic" in animated


def test_no_external_references(animated: str) -> None:
    lowered = animated.lower()
    assert "http://" not in lowered.replace(
        "http://www.w3.org/2000/svg", ""
    )
    assert "https://" not in lowered
    assert "@import" not in lowered
    assert "xlink:href" not in lowered
    assert "<script" not in lowered
    assert "onload" not in lowered
    assert ".woff2" not in lowered


def test_portrait_layer_matches_source(animated: str, rows: list[str]) -> None:
    root = ET.fromstring(animated)
    texts = [el for el in root.iter(f"{SVG_NS}text") if el.get("textLength")]
    assert len(texts) == len(rows)
    for element, row in zip(texts, rows):
        assert element.get("textLength") == "352"
        assert element.get("lengthAdjust") == "spacing"
        assert element.get("{http://www.w3.org/XML/1998/namespace}space") == "preserve"
        assert element.text == row.replace(" ", "\u00a0")
        assert element.get("x") == str(render_hero.PORTRAIT_X)
        y = float(element.get("y", "0"))
        assert 44 <= y <= 396


def test_portrait_spacing_survives_sanitizers(animated: str) -> None:
    """Leading spaces become no-break spaces so collapsing whitespace cannot
    shift the portrait, and rows still use the full fixed width."""
    assert "\u00a0" in animated
    assert ">\u00a0" in animated or ">\u00a0\u00a0" in animated
    assert "  " not in re.findall(r"<text[^>]*textLength[^>]*>(.*?)</text>", animated)[0]


def test_reveal_is_one_shot_and_staggered(animated: str) -> None:
    assert "@keyframes print{from{opacity:0}to{opacity:1}}" in animated
    assert "animation:print 0.36s ease-out backwards" in animated
    assert "opacity:1;" in animated
    delays = [float(v) for v in re.findall(r"animation-delay:([\d.]+)s", animated)]
    assert len(delays) == 85
    assert delays == sorted(delays)
    assert delays[0] >= 0.1
    assert delays[-1] + render_hero.REVEAL_DURATION <= 3.0
    assert "infinite" not in animated
    assert "@media (prefers-reduced-motion: reduce)" in animated
    assert "animation:none!important" in animated
    # 85 rows spread over 2.30 s: a ~27 ms step, not a 120 ms one.
    step = (delays[-1] - delays[0]) / (len(delays) - 1)
    assert 0.02 <= step <= 0.04
    assert 2.4 <= delays[-1] + render_hero.REVEAL_DURATION <= 3.0


def test_static_build_has_no_animation(static: str) -> None:
    assert "@keyframes" not in static
    assert "animation-delay" not in static
    assert "prefers-reduced-motion" not in static
    ET.fromstring(static)


def test_open_composition_has_no_rules(animated: str) -> None:
    root = ET.fromstring(animated)
    assert not list(root.iter(f"{SVG_NS}line"))


def test_portrait_has_ink_weight(animated: str) -> None:
    root = ET.fromstring(animated)
    groups = [
        el for el in root.iter(f"{SVG_NS}g")
        if (el.get("font-family") or "").startswith("'Geist Mono'")
    ]
    assert len(groups) == 1
    assert groups[0].get("stroke-width") == "0.24"
    assert groups[0].get("opacity") is None


def test_reduced_motion_freezes_a_visible_final_state(animated: str) -> None:
    """A reduced-motion viewer must show the finished portrait, not a blank."""
    assert ".reveal{opacity:1;animation:print" in animated
    assert ".reveal{animation:none!important;opacity:1!important}" in animated
    assert "alternate" not in animated
    assert "steps(" not in animated


FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}


def font_for(element: ET.Element) -> TTFont:
    family = (element.get("font-family") or "").split(",")[0]
    style = element.get("font-style", "normal")
    return TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])


def ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    """Tight glyph-outline bounds in SVG coordinates (y grows downwards).

    Unlike Chrome's getBBox(), which reports the font ascent/descent line box,
    this measures the actual drawn shapes of the embedded subset font.
    """
    font = font_for(element)
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = float(element.get("font-size", "0")) / font["head"].unitsPerEm
    track = float(element.get("letter-spacing", "0"))
    origin = float(element.get("x", "0"))
    baseline = float(element.get("y", "0"))

    pen_x = 0.0
    boxes = []
    for char in "".join(element.itertext()):
        glyph = glyphs[cmap[ord(char)]]
        pen = BoundsPen(glyphs)
        glyph.draw(pen)
        if pen.bounds:
            x0, y0, x1, y1 = pen.bounds
            boxes.append(
                (
                    origin + pen_x + x0 * scale,
                    baseline - y1 * scale,
                    origin + pen_x + x1 * scale,
                    baseline - y0 * scale,
                )
            )
        pen_x += glyph.width * scale + track
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def text_blocks(svg: str) -> list[tuple[str, ET.Element, tuple[float, ...]]]:
    root = ET.fromstring(svg)
    blocks = []
    for element in root.iter(f"{SVG_NS}text"):
        if element.get("textLength"):
            continue
        blocks.append(("".join(element.itertext()), element, ink_bounds(element)))
    return sorted(blocks, key=lambda block: block[2][1])


def test_text_column_and_portrait_stay_inside_the_canvas(animated: str) -> None:
    """Nothing in the left column may reach into the portrait gutter."""
    assert render_hero.PORTRAIT_X + render_hero.PORTRAIT_SIZE <= 880 - 18

    blocks = text_blocks(animated)
    assert len(blocks) == 5
    assert not any(content.startswith("TECHNICAL HEAD") for content, _, _ in blocks)
    for content, _element, (left, top, right, bottom) in blocks:
        assert left >= 40, content
        assert right <= 470, content  # portrait starts at x=510
        assert 30 <= top < bottom <= 416, content
    for (_t0, _e0, b0), (_t1, _e1, b1) in zip(blocks, blocks[1:]):
        assert b0[3] <= b1[1], "text blocks overlap vertically"


def test_name_hierarchy_uses_real_display_bounds(animated: str) -> None:
    blocks = {content: (element, box) for content, element, box in text_blocks(animated)}
    assert render_hero.DISPLAY_NAME == "Yash Gudiyal"

    first, first_box = blocks["Yash"]
    second, second_box = blocks["Gudiyal"]
    for element in (first, second):
        assert element.get("font-family").startswith("'Instrument Serif'")
        assert 100 <= float(element.get("font-size", "0")) <= 116
    assert first.get("font-style") is None
    assert second.get("font-style") == "italic"

    # The two lines need air between the drawn shapes, not just between boxes.
    gap = second_box[1] - first_box[3]
    assert 12 <= gap <= 40
    # Optical left alignment of the ink, and no approach to the portrait.
    assert abs(first_box[0] - second_box[0]) <= 8
    assert 40 <= first_box[0] <= 56
    assert second_box[2] <= 470
    assert first_box[1] > 60  # clear of the role line


def test_focus_sits_in_geist_regular(animated: str) -> None:
    blocks = {content: element for content, element, _box in text_blocks(animated)}
    focus = blocks["Systems, Algorithms & Applied ML"]
    assert focus.get("font-family").split(",")[0] == "Geist"
    assert focus.get("font-style") is None
    assert float(focus.get("font-size", "0")) >= 20


def test_full_name_and_copy_have_glyph_coverage(animated: str) -> None:
    for content, element, _box in text_blocks(animated):
        cmap = font_for(element).getBestCmap()
        missing = {char for char in content if ord(char) not in cmap}
        assert not missing, (content, missing)


def test_portrait_assets_are_byte_pinned() -> None:
    """Phase 2.2 must not alter the approved portrait or its ASCII grid."""
    import hashlib

    expected = {
        "assets/portrait-prepped.png": (
            "d51efa186d9d1c3aeed42c7df4db8d943fbb69b3f165fa4eaaf5c6698259e308"
        ),
        "data/portrait-ascii.txt": (
            "60eeaeb0d6e766a57c03d441c8802507aca1d870242db801aa4f00b6681e9422"
        ),
    }
    for relative, digest in expected.items():
        data = (ROOT / relative).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, relative


def test_text_alignment_is_anchored(animated: str) -> None:
    root = ET.fromstring(animated)
    xs: dict[str, list[float]] = {}
    for element in root.iter(f"{SVG_NS}text"):
        if element.get("textLength"):
            continue
        content = "".join(element.itertext())
        if content in {"Yash", "Gudiyal"}:
            xs.setdefault("name", []).append(float(element.get("x", "0")))
        elif content.startswith("Systems, Algorithms"):
            xs.setdefault("focus", []).append(float(element.get("x", "0")))
        elif content.startswith("C/C++"):
            xs.setdefault("stack", []).append(float(element.get("x", "0")))
        elif content.startswith("TCS CODEVITA S13"):
            xs.setdefault("rank", []).append(float(element.get("x", "0")))
    assert xs["name"] == [48.0, 42.0]
    assert "role" not in xs
    assert xs["focus"] == [48.0]
    assert xs["stack"] == [48.0]
    assert xs["rank"] == [48.0]


def test_portrait_rows_do_not_clip_at_the_bottom(animated: str) -> None:
    root = ET.fromstring(animated)
    rows = [el for el in root.iter(f"{SVG_NS}text") if el.get("textLength")]
    last = max(float(el.get("y", "0")) for el in rows)
    assert last < 440 - 12
    assert last > 380


def test_ascii_background_is_clean(rows: list[str]) -> None:
    """No ink may reach the outer margins: the paper stays blank."""
    width = len(rows[0])
    for column in list(range(0, 9)) + list(range(width - 9, width)):
        assert all(row[column] == " " for row in rows)


def test_source_portrait_hash_is_pinned() -> None:
    """The approved PNG is byte-pinned; a different source must fail loudly."""
    import hashlib

    from PIL import Image

    source = ROOT / "assets" / "portrait-source.png"
    with Image.open(source) as image:
        digest = hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()
    assert digest == "c09951015ad25b22d229675bfa53ef20b28485f4b0582602d6e13b82788323c5"
    # The owner's uploaded original WebP decodes to a different hash, so the
    # local PNG is a re-encoded/resampled export, not a byte-identical copy.
    assert digest != (
        "db592bc5ba9b39c73b772f95cab0eb4b507311f53ccdc0e056f4af975801ece7"
    )


def test_no_orphaned_accent_marker_remains(animated: str) -> None:
    """The blue square once introduced the removed role line; only the surface remains."""
    rects = list(ET.fromstring(animated).iter(f"{SVG_NS}rect"))
    assert len(rects) == 1
    assert rects[0].get("width") == "880" and rects[0].get("height") == "440"
    assert "#304ffe" in animated  # the rank detail keeps its accent colour
    assert 'rx="1"' not in animated


def test_confirmed_copy_present(animated: str) -> None:
    assert ">Yash<" in animated
    assert ">Gudiyal<" in animated
    for text in (
        "Systems, Algorithms &amp; Applied ML",
        "C/C++ \u00b7 Python \u00b7 TypeScript \u00b7 Java",
        "TCS CODEVITA S13",
        "TOP 9%",
    ):
        assert text in animated
    assert "TECHNICAL HEAD" not in animated
    assert "IEEE STUDENT BRANCH GEHU" not in animated


def test_build_is_deterministic(rows: list[str], animated: str) -> None:
    assert render_hero.build_hero(rows) == animated
    assert HERO.read_text(encoding="utf-8") == animated


def test_static_environment_output(rows: list[str], tmp_path: Path) -> None:
    out = tmp_path / "hero-static.svg"
    env = dict(os.environ, STATIC="1")
    subprocess.run(
        [sys.executable, str(SCRIPTS / "render_hero.py"), "--out", str(out)],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    produced = out.read_text(encoding="utf-8")
    assert produced == render_hero.build_hero(rows, static=True)
    assert "animation" not in produced
