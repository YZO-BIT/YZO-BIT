"""Focused checks for the editorial achievement cards.

The four cards carry owner-confirmed claims only, so these tests pin the exact
copy, the colour/contrast contract, the grid geometry and the animation and
static fallbacks.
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

import render_achievements  # noqa: E402

ACHIEVEMENTS = ROOT / "cards" / "achievements.svg"
SVG_NS = "{http://www.w3.org/2000/svg}"

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}

CONFIRMED = (
    {
        "category": "COMPETITIVE PROGRAMMING",
        "stat": "Top 9%",
        "title": "TCS CodeVita S13",
        "description": "",
        "background": "#304ffe",
        "text": "#ffffff",
    },
    {
        "category": "NATIONAL HACKATHON",
        "stat": "16th / 200+",
        "title": "SAARTHI25 National Hackathon",
        "description": "AI Accessibility track; shortlisted Top 30 nationwide.",
        "background": "#f03830",
        "text": "#111111",
    },
    {
        "category": "72-HOUR HACKATHON",
        "stat": "14th / 100",
        "title": "Graphathon",
        "description": (
            "National Level Hackathon; team shortlisted Top 50 at the 48-hour checkpoint."
        ),
        "background": "#ffc928",
        "text": "#111111",
    },
    {
        "category": "MACHINE LEARNING",
        "stat": "7th place",
        "title": "State-Level Machine Learning Challenge",
        "description": "Graphic Era Hill University.",
        "background": "#d3e7d4",
        "text": "#111111",
    },
)


@pytest.fixture(scope="module")
def animated() -> str:
    return render_achievements.build_achievements_svg(static=False)


@pytest.fixture(scope="module")
def static() -> str:
    return render_achievements.build_achievements_svg(static=True)


@pytest.fixture(scope="module")
def cards(animated: str) -> list[ET.Element]:
    root = ET.fromstring(animated)
    return [
        group
        for group in root.iter(f"{SVG_NS}g")
        if group.get("class") == "card"
    ]


def texts_in(group: ET.Element) -> list[ET.Element]:
    return list(group.iter(f"{SVG_NS}text"))


def ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    """Tight glyph bounds for a text element, in SVG coordinates."""
    family = (element.get("font-family") or "").split(",")[0]
    style = element.get("font-style", "normal")
    font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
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


def relative_luminance(hex_colour: str) -> float:
    def channel(value: int) -> float:
        srgb = value / 255
        return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(foreground: str, background: str) -> float:
    first = relative_luminance(foreground)
    second = relative_luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


# --- content --------------------------------------------------------------


def test_exactly_four_achievement_cards(cards: list[ET.Element]) -> None:
    assert len(cards) == 4
    assert len(render_achievements.ACHIEVEMENTS) == 4


def test_card_order_and_confirmed_claims(cards: list[ET.Element]) -> None:
    for group, expected in zip(cards, CONFIRMED):
        elements = texts_in(group)
        assert "".join(elements[0].itertext()) == expected["category"]
        assert "".join(elements[1].itertext()).replace("\u00a0", " ") == expected["stat"]
        assert "".join(elements[2].itertext()) == expected["title"]
        description = " ".join(
            "".join(element.itertext()) for element in elements[3:]
        ).replace("\u00a0", " ")
        assert description == expected["description"]


def test_no_invented_rankings_or_qualifiers(animated: str) -> None:
    root = ET.fromstring(animated)
    assert "Global" not in animated
    assert "global" not in animated
    for arrow in ("→", "←", "›", "»", "➜", "↗"):
        assert arrow not in animated
    assert "href" not in animated
    assert "click" not in animated.lower()
    # Exactly the four confirmed category labels are present.
    labels = re.findall(r">([A-Z0-9][A-Z0-9 \-]+)</text>", animated)
    assert labels == [
        "COMPETITIVE PROGRAMMING",
        "NATIONAL HACKATHON",
        "72-HOUR HACKATHON",
        "MACHINE LEARNING",
    ]
    stats = []
    for group in root.iter(f"{SVG_NS}g"):
        if group.get("class") != "card":
            continue
        stat = texts_in(group)[1]
        spans = list(stat.iter(f"{SVG_NS}tspan"))
        assert len(spans) == 2
        stats.append(
            ("".join(spans[0].itertext()) + "".join(spans[1].itertext())).replace(
                "\u00a0", " "
            )
        )
    assert stats == [item["stat"] for item in CONFIRMED]


def test_qualifiers_are_preserved(cards: list[ET.Element]) -> None:
    second = " ".join(
        "".join(element.itertext()) for element in texts_in(cards[1])[3:]
    )
    assert "AI Accessibility track" in second
    assert "Top 30 nationwide" in second
    third = " ".join(
        "".join(element.itertext()) for element in texts_in(cards[2])[3:]
    )
    assert "National Level Hackathon" in third
    assert "Top 50" in third
    assert "48-hour checkpoint" in third


def test_section_heading_uses_italic_emphasis(animated: str) -> None:
    root = ET.fromstring(animated)
    heading = root.find(f"{SVG_NS}g[@class='heading']")
    assert heading is not None
    text = heading.find(f"{SVG_NS}text")
    assert text is not None
    assert "Selected" in "".join(text.itertext())
    assert "achievements." in "".join(text.itertext())
    italic = [span for span in text.iter(f"{SVG_NS}tspan") if span.get("font-style") == "italic"]
    assert len(italic) == 1
    assert "achievements." in "".join(italic[0].itertext())


def test_heading_sits_on_a_light_surface(animated: str) -> None:
    root = ET.fromstring(animated)
    heading = root.find(f"{SVG_NS}g[@class='heading']")
    surface = heading.find(f"{SVG_NS}rect")
    assert surface.get("fill") == "#f1f1ed"
    text = heading.find(f"{SVG_NS}text")
    left, top, right, bottom = ink_bounds(text)
    assert left >= 20 and right <= float(surface.get("width")) - 20
    assert top >= 8 and bottom <= float(surface.get("height")) - 8


# --- colours and contrast -------------------------------------------------


def test_card_colours_match_the_confirmed_palette(cards: list[ET.Element]) -> None:
    for group, expected in zip(cards, CONFIRMED):
        surface = group.find(f"{SVG_NS}rect")
        assert surface.get("fill") == expected["background"]
        assert surface.get("rx") == "14"
        for element in texts_in(group):
            assert element.get("fill") == expected["text"]


def test_text_contrast_meets_wcag_aa(cards: list[ET.Element]) -> None:
    for group, expected in zip(cards, CONFIRMED):
        ratio = contrast(expected["text"], expected["background"])
        assert ratio >= 4.5, (expected["title"], ratio)


# --- geometry -------------------------------------------------------------


def test_card_dimensions_and_grid_gaps(cards: list[ET.Element]) -> None:
    positions = []
    for group in cards:
        surface = group.find(f"{SVG_NS}rect")
        assert surface.get("width") == str(render_achievements.CARD_W)
        assert surface.get("height") == str(render_achievements.CARD_H)
        positions.append(
            (float(surface.get("x")), float(surface.get("y")))
        )
    assert positions == [
        (0, 70),
        (448, 70),
        (0, 310),
        (448, 310),
    ]
    # 16 px gutters between the cards, horizontally and vertically.
    assert positions[1][0] - (positions[0][0] + render_achievements.CARD_W) == 16
    assert positions[2][1] - (positions[0][1] + render_achievements.CARD_H) == 16


def test_gutters_and_background_stay_transparent(animated: str) -> None:
    root = ET.fromstring(animated)
    rects = list(root.iter(f"{SVG_NS}rect"))
    # Only the four cards and the heading surface are painted.
    assert len(rects) == 5
    for rect in rects:
        assert rect.get("fill") != "#f1f1ed" or rect.get("width") == "272"
    # Nothing paints the 16 px gutters.
    for rect in rects:
        x = float(rect.get("x"))
        y = float(rect.get("y"))
        width = float(rect.get("width"))
        height = float(rect.get("height"))
        if width == 272:
            continue
        assert not (432 <= x < 448), "horizontal gutter painted"
        assert not (294 <= y < 310), "vertical gutter painted"
    # The canvas itself has no background rectangle.
    assert not [
        rect
        for rect in rects
        if rect.get("width") == str(render_achievements.WIDTH)
    ]


def test_text_stays_inside_its_card(cards: list[ET.Element]) -> None:
    for group in cards:
        surface = group.find(f"{SVG_NS}rect")
        x = float(surface.get("x"))
        y = float(surface.get("y"))
        for element in texts_in(group):
            left, top, right, bottom = ink_bounds(element)
            assert left >= x + render_achievements.CARD_PAD - 4, element.text
            assert right <= x + render_achievements.CARD_W - render_achievements.CARD_PAD + 4
            assert top >= y
            assert bottom <= y + render_achievements.CARD_H


def test_text_blocks_do_not_overlap(cards: list[ET.Element]) -> None:
    for group in cards:
        boxes = [
            ("".join(element.itertext()), ink_bounds(element))
            for element in texts_in(group)
        ]
        for (first, box), (second, other) in zip(boxes, boxes[1:]):
            assert box[3] <= other[1], f"{first} overlaps {second}"


def test_everything_stays_inside_the_canvas(animated: str) -> None:
    root = ET.fromstring(animated)
    for element in root.iter(f"{SVG_NS}text"):
        left, top, right, bottom = ink_bounds(element)
        assert left >= 0 and right <= render_achievements.WIDTH
        assert top >= 0 and bottom <= render_achievements.HEIGHT


def test_typography_hierarchy(cards: list[ET.Element]) -> None:
    for group in cards:
        elements = texts_in(group)
        category, stat, title = elements[0], elements[1], elements[2]
        assert category.get("font-family").startswith("'Geist Mono'")
        assert float(category.get("font-size")) == 12
        assert stat.get("font-family").startswith("'Instrument Serif'")
        assert 48 <= float(stat.get("font-size")) <= 60
        assert stat.find(f"{SVG_NS}tspan[@font-style='italic']") is not None
        assert title.get("font-family").split(",")[0] == "Geist"
        assert 17 <= float(title.get("font-size")) <= 19
        for description in elements[3:]:
            assert description.get("font-family").split(",")[0] == "Geist"
            assert 15 <= float(description.get("font-size")) <= 16


def test_font_coverage_for_every_rendered_string(animated: str) -> None:
    root = ET.fromstring(animated)
    for element in root.iter(f"{SVG_NS}text"):
        family = (element.get("font-family") or "").split(",")[0]
        style = element.get("font-style", "normal")
        font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
        cmap = font.getBestCmap()
        for char in "".join(element.itertext()):
            assert ord(char) in cmap, (char, element.text)
    # The italic runs use their own face.
    for span in root.iter(f"{SVG_NS}tspan[@font-style='italic']"):
        font = TTFont(ROOT / "fonts" / FONT_FILES[("'Instrument Serif'", "italic")])
        cmap = font.getBestCmap()
        for char in "".join(span.itertext()):
            assert ord(char) in cmap


# --- document contract ----------------------------------------------------


def test_svg_is_well_formed_and_accessible(animated: str) -> None:
    root = ET.fromstring(animated)
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("width") == "880"
    assert root.get("height") == str(render_achievements.HEIGHT)
    assert root.get("viewBox") == f"0 0 880 {render_achievements.HEIGHT}"
    assert root.get("role") == "img"
    labelled = root.get("aria-labelledby", "").split()
    assert labelled == ["achievements-title", "achievements-desc"]
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    assert set(labelled) <= ids
    assert root.find(f"{SVG_NS}title") is not None
    assert root.find(f"{SVG_NS}desc") is not None


def test_no_script_or_external_requests(animated: str) -> None:
    lowered = animated.lower()
    assert "<script" not in lowered
    assert "https://" not in lowered
    assert "http://" not in lowered.replace("http://www.w3.org/2000/svg", "")
    assert "@import" not in lowered
    assert "xlink:href" not in lowered


# --- animation ------------------------------------------------------------


def test_animation_is_one_shot_and_bounded(animated: str) -> None:
    assert "@keyframes rise{from{opacity:0;transform:translateY(8px)}" in animated
    assert "opacity:1;" in animated
    assert "infinite" not in animated
    delays = [float(v) for v in re.findall(r"animation-delay:([\d.]+)s", animated)]
    assert delays == [0.08, 0.26, 0.44, 0.62]
    total = max(delays) + render_achievements.REVEAL_DURATION
    assert 0.8 <= total <= 1.5


def test_reduced_motion_keeps_every_card_visible(animated: str) -> None:
    assert "@media (prefers-reduced-motion: reduce)" in animated
    assert ".card{animation:none!important;opacity:1!important;transform:none!important}" in animated


def test_static_build_has_no_animation(static: str) -> None:
    assert "@keyframes" not in static
    assert "animation" not in static
    assert "animation-delay" not in static
    root = ET.fromstring(static)
    assert len([g for g in root.iter(f"{SVG_NS}g") if g.get("class") == "card"]) == 4


def test_static_environment_output(tmp_path: Path) -> None:
    out = tmp_path / "achievements-static.svg"
    env = dict(os.environ, STATIC="1")
    subprocess.run(
        [sys.executable, str(SCRIPTS / "render_achievements.py"), "--out", str(out)],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    produced = out.read_text(encoding="utf-8")
    assert produced == render_achievements.build_achievements_svg(static=True)
    assert "animation" not in produced


def test_build_is_deterministic(animated: str) -> None:
    assert render_achievements.build_achievements_svg() == animated
    assert ACHIEVEMENTS.read_text(encoding="utf-8") == animated
