"""Focused checks for the three owner-approved original-project cards.

The project selection is fixed: SmartSlot and Device Fault Detection in the
top two-column row, with mini-cache as a full-width card beneath them. These
tests pin the exact copy, repository links, ownership language, geometry,
measured wrapping, contrast, accessibility, animation timing and the
byte-identical static/regeneration contract.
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
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import render_projects  # noqa: E402

pytestmark = pytest.mark.visual

SVG_NS = "{http://www.w3.org/2000/svg}"
SEP = " \u00b7 "

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}

APPROVED = (
    {
        "file": "project-smartslot.svg",
        "category": "FULL-STACK SYSTEMS",
        "title": "SmartSlot",
        "description": (
            "Academic timetable and room scheduling with conflict detection, "
            "booking limits, capacity checks and HOD approval workflows. "
            "Contributed to the backend."
        ),
        "stack": "Java" + SEP + "Spring Boot" + SEP + "PostgreSQL" + SEP + "React",
        "classification": "FULL-STACK SYSTEMS" + SEP + "TEAM PROJECT",
        "repo": "https://github.com/YZO-BIT/SmartSlot",
        "repo_slug": "YZO-BIT/SmartSlot",
        "accent": "#304ffe",
    },
    {
        "file": "project-device-fault-detection.svg",
        "category": "APPLIED MACHINE LEARNING",
        "title": "Device Fault Detection",
        "description": (
            "Binary classification using 47 numerical features, feature "
            "engineering, power transformation, robust scaling, "
            "variance-based selection and XGBoost."
        ),
        "stack": "Python" + SEP + "XGBoost" + SEP + "Scikit-learn",
        "classification": "APPLIED MACHINE LEARNING",
        "repo": "https://github.com/YZO-BIT/Ml-Alrieeena",
        "repo_slug": "YZO-BIT/Ml-Alrieeena",
        "accent": "#f03830",
    },
    {
        "file": "project-mini-cache.svg",
        "category": "SYSTEMS PROGRAMMING",
        "title": "mini-cache",
        "description": (
            "A thread-safe, in-memory C++17 cache library with per-entry TTL, "
            "capacity and approximate memory limits, configurable eviction "
            "policies, and single-flight loading. Includes build, test and "
            "benchmark instructions."
        ),
        "stack": "C++17" + SEP + "CMake" + SEP + "Concurrency" + SEP + "Caching",
        "classification": "SYSTEMS PROGRAMMING",
        "repo": "https://github.com/YZO-BIT/mini-cache",
        "repo_slug": "YZO-BIT/mini-cache",
        "accent": "#30a14e",
        "layout": "full",
    },
)


@pytest.fixture(scope="module")
def animated() -> dict[str, str]:
    return render_projects.outputs(static=False)


@pytest.fixture(scope="module")
def static() -> dict[str, str]:
    return render_projects.outputs(static=True)


@pytest.fixture(scope="module")
def project_svgs(animated: dict[str, str]) -> list[str]:
    return [animated[project["file"]] for project in APPROVED]


def _style(element: ET.Element) -> tuple[str, float, float]:
    family = (element.get("font-family") or "").split(",")[0]
    size = float(element.get("font-size", "0"))
    track = float(element.get("letter-spacing", "0"))
    return family, size, track


def _advance(text: str, family: str, style: str, size: float, track: float) -> float:
    font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    return sum(glyphs[cmap[ord(char)]].width * scale + track for char in text)


def runs(element: ET.Element) -> list[tuple[str, str, str, float, float, float]]:
    family, size, track = _style(element)
    base_style = element.get("font-style") or "normal"
    origin = float(element.get("x", "0"))
    baseline = float(element.get("y", "0"))
    spans = [child for child in element if child.tag == f"{SVG_NS}tspan"]
    if not spans:
        return [("".join(element.itertext()), family, base_style, size, track, origin)]
    resolved = []
    cursor = origin
    for span in spans:
        span_family = (span.get("font-family") or family).split(",")[0]
        span_style = span.get("font-style") or base_style
        span_size = float(span.get("font-size") or size)
        span_track = float(span.get("letter-spacing") or track)
        text = "".join(span.itertext())
        resolved.append((text, span_family, span_style, span_size, span_track, cursor))
        cursor += _advance(text, span_family, span_style, span_size, span_track)
    return resolved


def ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    baseline = float(element.get("y", "0"))
    boxes: list[tuple[float, float, float, float]] = []
    for text, family, style, size, track, origin in runs(element):
        font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
        cmap = font.getBestCmap()
        glyphs = font.getGlyphSet()
        scale = size / font["head"].unitsPerEm
        pen_x = 0.0
        for char in text:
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


def card_texts(svg: str) -> list[ET.Element]:
    return list(ET.fromstring(svg).iter(f"{SVG_NS}text"))


def texts_of(svg: str) -> list[str]:
    return ["".join(element.itertext()) for element in card_texts(svg)]


def description_elements(svg: str, project: dict[str, object]) -> list[ET.Element]:
    """Description lines only; full cards also contain a side architecture visual."""
    y0 = (
        render_projects.FULL_DESC_Y
        if project.get("layout") == "full"
        else render_projects.DESC_Y
    )
    return [
        element
        for element in card_texts(svg)
        if element.get("font-size") == str(render_projects.DESC_SIZE)
        and float(element.get("y", "0")) >= y0
    ]


def card_dimensions(project: dict[str, object]) -> tuple[int, int]:
    if project.get("layout") == "full":
        return render_projects.FULL_W, render_projects.FULL_H
    return render_projects.CARD_W, render_projects.CARD_H


# --- content --------------------------------------------------------------


def test_exactly_three_approved_projects() -> None:
    assert len(render_projects.PROJECTS) == 3
    assert [project["title"] for project in render_projects.PROJECTS] == [
        "SmartSlot",
        "Device Fault Detection",
        "mini-cache",
    ]
    assert [project["file"] for project in render_projects.PROJECTS] == [
        project["file"] for project in APPROVED
    ]


def test_exact_category_title_stack_and_classification(project_svgs: list[str]) -> None:
    for svg, expected in zip(project_svgs, APPROVED):
        texts = texts_of(svg)
        assert texts[0] == expected["category"]
        assert texts[1] == expected["title"]
        assert texts[-2] == expected["stack"]
        assert texts[-1] == expected["classification"]


def test_exact_description_in_measured_lines(project_svgs: list[str]) -> None:
    for svg, expected in zip(project_svgs, APPROVED):
        lines = ["".join(element.itertext()) for element in description_elements(svg, expected)]
        assert " ".join(lines) == expected["description"]
        assert lines == render_projects.description_lines(expected)
        assert 2 <= len(lines) <= 3


def test_repository_links_are_exact() -> None:
    assert [project["repo"] for project in render_projects.PROJECTS] == [
        "https://github.com/YZO-BIT/SmartSlot",
        "https://github.com/YZO-BIT/Ml-Alrieeena",
        "https://github.com/YZO-BIT/mini-cache",
    ]
    assert [project["repo_slug"] for project in render_projects.PROJECTS] == [
        "YZO-BIT/SmartSlot",
        "YZO-BIT/Ml-Alrieeena",
        "YZO-BIT/mini-cache",
    ]


def test_no_excluded_projects_or_invented_claims(project_svgs: list[str]) -> None:
    combined = " ".join(" ".join(texts_of(svg)) for svg in project_svgs).lower()
    excluded = (
        "movie ticket",
        "system storage",
        "codeforces",
        "protein",
        "knack",
        "memsim",
        "saarthi",
        "technieeeks",
        "interview prep",
        "log-sentinel",
        "omniroute",
        "agentscope",
        "automaintainer",
        "trinetra",
        "neural nexus",
        "night-owl",
        "quickmeds",
        "ieee.web",
    )
    for name in excluded:
        assert name not in combined, name

    for banned in (
        "%",
        "f1",
        "0.984",
        "accuracy",
        "precision",
        "recall",
        "star",
        "fork",
        "deployed",
        "production",
        "sole",
        "solely",
        "entirely",
        "award",
        "winner",
        "ranked",
        "downloads",
        "users",
    ):
        assert banned not in combined, banned


def test_no_star_icons_or_rating_decorations(animated: dict[str, str]) -> None:
    for svg in animated.values():
        for decoration in ("\u2605", "\u2606", "\u2b50", "\u2191", "\u2197"):
            assert decoration not in svg


# --- geometry -------------------------------------------------------------


def test_two_column_geometry_adds_up() -> None:
    assert render_projects.WIDTH == 880
    assert render_projects.CARD_W == 432
    assert render_projects.CARD_GAP == 16
    assert render_projects.CARD_H == 240
    assert 2 * render_projects.CARD_W + render_projects.CARD_GAP == render_projects.WIDTH
    assert render_projects.FULL_W == render_projects.WIDTH
    assert render_projects.FULL_H > render_projects.CARD_H


def test_each_card_is_a_transparent_corner_surface(
    animated: dict[str, str],
) -> None:
    for project in APPROVED:
        width, height = card_dimensions(project)
        root = ET.fromstring(animated[project["file"]])
        assert root.get("width") == str(width)
        assert root.get("height") == str(height)
        assert root.get("viewBox") == f"0 0 {width} {height}"
        rects = list(root.iter(f"{SVG_NS}rect"))
        surface = rects[0]
        assert surface.get("width") == str(width)
        assert surface.get("height") == str(height)
        assert surface.get("rx") == "14"
        assert surface.get("fill") == "#f1f1ed"
        # No full-bleed opaque canvas behind the rounded surface.
        assert not [
            rect
            for rect in rects[1:]
            if rect.get("width") == str(width) and rect.get("height") == str(height)
        ]


def test_accent_squares_and_padding(animated: dict[str, str]) -> None:
    for project in APPROVED:
        width, _ = card_dimensions(project)
        root = ET.fromstring(animated[project["file"]])
        rects = list(root.iter(f"{SVG_NS}rect"))
        square = rects[1]
        assert float(square.get("x")) == 28
        assert float(square.get("y")) == 28
        assert square.get("width") == "8"
        assert square.get("height") == "8"
        assert square.get("fill") == project["accent"]
        line = next(root.iter(f"{SVG_NS}line"))
        assert float(line.get("x1")) == 28
        assert float(line.get("x2")) == width - 28


def test_equal_heights_and_aligned_metadata_baselines(
    animated: dict[str, str],
) -> None:
    baselines = []
    for project in APPROVED[:2]:
        elements = card_texts(animated[project["file"]])
        baselines.append([float(element.get("y")) for element in elements])
    assert baselines[0] == baselines[1]
    assert baselines[0][0] == 36
    assert baselines[0][1] == 78
    assert baselines[0][-2] == 194
    assert baselines[0][-1] == 214


def test_full_width_card_metadata_baselines(animated: dict[str, str]) -> None:
    baselines = [
        float(element.get("y"))
        for element in card_texts(animated["project-mini-cache.svg"])
    ]
    assert baselines[0] == 36
    assert baselines[1] == 78
    assert render_projects.FULL_STACK_Y in baselines
    assert render_projects.FULL_CLASS_Y in baselines
    assert baselines[-2] == render_projects.FULL_STACK_Y
    assert baselines[-1] == render_projects.FULL_CLASS_Y


def test_footer_rule_sits_between_description_and_stack(
    animated: dict[str, str],
) -> None:
    for project in APPROVED:
        svg = animated[project["file"]]
        rule_y = (
            render_projects.FULL_RULE_Y
            if project.get("layout") == "full"
            else render_projects.RULE_Y
        )
        root = ET.fromstring(svg)
        rule = next(root.iter(f"{SVG_NS}line"))
        assert float(rule.get("y1")) == rule_y
        assert float(rule.get("y2")) == rule_y
        last_description = description_elements(svg, project)[-1]
        stack = card_texts(svg)[-2]
        assert ink_bounds(last_description)[3] < rule_y
        assert ink_bounds(stack)[1] > rule_y


def test_text_stays_inside_each_card(project_svgs: list[str]) -> None:
    for svg, project in zip(project_svgs, APPROVED):
        width, height = card_dimensions(project)
        for element in card_texts(svg):
            left, top, right, bottom = ink_bounds(element)
            assert left >= render_projects.CARD_PAD - 2
            assert right <= width - render_projects.CARD_PAD + 1
            assert top >= 0
            assert bottom <= height


def test_text_blocks_do_not_overlap(project_svgs: list[str]) -> None:
    for svg in project_svgs[:2]:
        boxes = [
            ("".join(element.itertext()), ink_bounds(element))
            for element in card_texts(svg)
        ]
        for (first, box), (second, other) in zip(boxes, boxes[1:]):
            assert box[3] <= other[1], f"{first} overlaps {second}"


def test_everything_stays_inside_the_canvas(project_svgs: list[str]) -> None:
    for svg, project in zip(project_svgs, APPROVED):
        width, height = card_dimensions(project)
        for element in card_texts(svg):
            left, top, right, bottom = ink_bounds(element)
            assert left >= 0 and right <= width
            assert top >= 0 and bottom <= height


def _diagram_texts(svg: str) -> list[ET.Element]:
    """Text elements between the description and the stack line."""
    texts = card_texts(svg)
    first = 2 + len(description_elements(svg, APPROVED[2]))
    return texts[first:-2]


def test_full_width_copy_does_not_collide_with_diagram(
    animated: dict[str, str],
) -> None:
    svg = animated["project-mini-cache.svg"]
    copy = card_texts(svg)[: 2 + len(description_elements(svg, APPROVED[2]))]
    boxes = [ink_bounds(element) for element in copy]
    for box, other in zip(boxes, boxes[1:]):
        assert box[3] <= other[1]
    panel_x, panel_y, panel_w, panel_h = render_projects.cache_diagram()["panel"]
    assert boxes[-1][3] < panel_y - 12
    assert panel_x == render_projects.CARD_PAD
    assert panel_w == render_projects.FULL_CONTENT_W
    assert panel_y + panel_h < render_projects.FULL_RULE_Y - 12


# --- mini-cache architecture diagram --------------------------------------

DIAGRAM_LABELS = {
    "Request",
    "Lookup",
    "HIT",
    "MISS",
    "Return value",
    "Single-flight loader",
    "Store",
    "Evict",
    "LRU",
    "LFU",
    "FIFO",
}


def _nodes() -> list[dict[str, object]]:
    return render_projects.cache_diagram()["nodes"]  # type: ignore[return-value]


def test_diagram_shows_lookup_hit_miss_single_flight_and_policies(
    animated: dict[str, str],
) -> None:
    titles = {str(node["title"]) for node in _nodes()}
    assert titles == DIAGRAM_LABELS
    rendered = set(texts_of(animated["project-mini-cache.svg"]))
    assert DIAGRAM_LABELS <= rendered
    assert "TTL-expired entries" in rendered
    assert "one load per key;" in rendered and "waiters share result" in rendered
    # Eviction policies are exactly the three implemented by the repository.
    policies = [
        str(node["title"])
        for node in _nodes()
        if str(node["title"]) in {"LRU", "LFU", "FIFO"}
    ]
    assert policies == ["LRU", "LFU", "FIFO"]
    assert "TTL" not in policies


def test_diagram_nodes_sit_inside_the_panel_and_never_overlap() -> None:
    diagram = render_projects.cache_diagram()
    px, py, pw, ph = diagram["panel"]
    nodes = _nodes()
    for node in nodes:
        assert node["x"] >= px + 12 and node["x"] + node["w"] <= px + pw - 12, node["title"]
        assert node["y"] >= py + 8 and node["y"] + node["h"] <= py + ph - 8, node["title"]
    containers = [node for node in nodes if node["title"] not in {"LRU", "LFU", "FIFO"}]
    for index, first in enumerate(containers):
        for second in containers[index + 1 :]:
            separated = (
                first["x"] + first["w"] <= second["x"]
                or second["x"] + second["w"] <= first["x"]
                or first["y"] + first["h"] <= second["y"]
                or second["y"] + second["h"] <= first["y"]
            )
            assert separated, (first["title"], second["title"])
    # Lanes keep a visible gap so the hit and miss paths never touch.
    by_title = {str(node["title"]): node for node in nodes}
    gap = by_title["Single-flight loader"]["y"] - (
        by_title["Return value"]["y"] + by_title["Return value"]["h"]
    )
    assert gap >= 20


def test_policy_chips_sit_inside_the_evict_box() -> None:
    by_title = {str(node["title"]): node for node in _nodes()}
    evict = by_title["Evict"]
    for label in ("LRU", "LFU", "FIFO"):
        chip = by_title[label]
        assert chip["x"] >= evict["x"] + 4 and chip["x"] + chip["w"] <= evict["x"] + evict["w"] - 4
        assert chip["y"] >= evict["y"] + 4 and chip["y"] + chip["h"] <= evict["y"] + evict["h"] - 4


def test_diagram_text_stays_inside_its_node(animated: dict[str, str]) -> None:
    svg = animated["project-mini-cache.svg"]
    nodes = _nodes()
    for element in _diagram_texts(svg):
        left, top, right, bottom = ink_bounds(element)
        owners = [
            node
            for node in nodes
            if node["x"] <= left and right <= node["x"] + node["w"]
            and node["y"] <= top and bottom <= node["y"] + node["h"]
        ]
        assert owners, "".join(element.itertext())
        owner = min(owners, key=lambda node: node["w"] * node["h"])  # type: ignore[operator]
        assert left >= owner["x"] + 6, "".join(element.itertext())
        assert right <= owner["x"] + owner["w"] - 6, "".join(element.itertext())
        assert top >= owner["y"] + 3 and bottom <= owner["y"] + owner["h"] - 3, "".join(
            element.itertext()
        )


def test_diagram_typography_is_legible_on_desktop(animated: dict[str, str]) -> None:
    for element in _diagram_texts(animated["project-mini-cache.svg"]):
        assert float(element.get("font-size")) >= 10.5
        fill = element.get("fill")
        assert contrast(fill, "#ffffff") >= 4.5, fill


def test_diagram_arrows_stay_inside_the_panel() -> None:
    px, py, pw, ph = render_projects.cache_diagram()["panel"]
    for points in render_projects.cache_diagram()["arrows"]:
        for x, y in points:
            assert px < x < px + pw and py < y < py + ph


def test_diagram_makes_no_performance_or_quantity_claims(animated: dict[str, str]) -> None:
    text = " ".join(texts_of(animated["project-mini-cache.svg"]))
    assert not re.search(r"\d", text.replace("C++17", ""))
    for banned in ("ops", "latency", "throughput", "faster", "benchmark results", "ms"):
        assert not re.search(rf"\b{banned}\b", text.lower()), banned


# --- heading --------------------------------------------------------------


def test_heading_chip_copy_and_emphasis(animated: dict[str, str]) -> None:
    root = ET.fromstring(animated["projects-heading.svg"])
    assert root.get("width") == "272"
    assert root.get("height") == "54"
    assert root.get("viewBox") == "0 0 272 54"
    surface = next(root.iter(f"{SVG_NS}rect"))
    assert surface.get("width") == "272"
    assert surface.get("height") == "54"
    assert surface.get("rx") == "14"
    assert surface.get("fill") == "#f1f1ed"
    heading = next(root.iter(f"{SVG_NS}text"))
    spans = [child for child in heading if child.tag == f"{SVG_NS}tspan"]
    assert [
        ("".join(span.itertext()), span.get("font-style")) for span in spans
    ] == [("What I'm ", None), ("coding.", "italic")]
    assert heading.get("font-family").startswith("'Instrument Serif'")
    assert float(heading.get("font-size")) == 28


def test_heading_fits_its_chip(animated: dict[str, str]) -> None:
    root = ET.fromstring(animated["projects-heading.svg"])
    heading = next(root.iter(f"{SVG_NS}text"))
    assert ink_bounds(heading)[2] <= render_projects.HEADING_W - render_projects.HEADING_PAD
    assert ink_bounds(heading)[1] >= 0
    assert ink_bounds(heading)[3] <= render_projects.HEADING_H


# --- typography and wrapping ---------------------------------------------


def test_typography_hierarchy(project_svgs: list[str]) -> None:
    for svg, project in zip(project_svgs, APPROVED):
        texts = card_texts(svg)
        category, title = texts[0], texts[1]
        assert category.get("font-family").startswith("'Geist Mono'")
        assert float(category.get("font-size")) == 11
        assert title.get("font-family").startswith("'Instrument Serif'")
        assert float(title.get("font-size")) == 34
        for description in description_elements(svg, project):
            assert description.get("font-family").split(",")[0] == "Geist"
            assert float(description.get("font-size")) == 14.5
            assert description.get("fill") == "#6b6b6b"
        assert texts[-2].get("font-family").startswith("'Geist Mono'")
        assert float(texts[-2].get("font-size")) == 11.5
        assert texts[-2].get("fill") == "#111111"
        assert texts[-1].get("font-family").startswith("'Geist Mono'")
        assert float(texts[-1].get("font-size")) == 10
        assert texts[-1].get("fill") == "#6b6b6b"


def test_titles_and_stacks_fit_the_content_width(project_svgs: list[str]) -> None:
    for svg, project in zip(project_svgs, APPROVED):
        texts = card_texts(svg)
        title = "".join(texts[1].itertext())
        stack = "".join(texts[-2].itertext())
        stack_limit = (
            render_projects.FULL_CONTENT_W
            if project.get("layout") == "full"
            else render_projects.CONTENT_W
        )
        assert render_projects.measure(
            title, 34, -0.6, "instrument-serif-400.woff"
        ) <= render_projects.description_width(project)
        assert render_projects.measure(
            stack, 11.5, 0.1, "geist-mono-400.woff"
        ) <= stack_limit


def test_wrapping_uses_measured_advances(project_svgs: list[str]) -> None:
    for svg, expected in zip(project_svgs, APPROVED):
        lines = render_projects.description_lines(expected)
        assert " ".join(lines) == expected["description"]
        assert len(lines) <= 3
        for index, line in enumerate(lines):
            assert (
                render_projects.measure(line, 14.5, 0.0)
                <= render_projects.description_width(expected)
            )
            if index + 1 < len(lines):
                candidate = line + " " + lines[index + 1].split()[0]
                assert (
                    render_projects.measure(candidate, 14.5, 0.0)
                    > render_projects.description_width(expected)
                )


def test_font_coverage_for_every_rendered_string(animated: dict[str, str]) -> None:
    for svg in animated.values():
        for element in ET.fromstring(svg).iter(f"{SVG_NS}text"):
            for text, family, style, _, _, _ in runs(element):
                font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
                cmap = font.getBestCmap()
                for char in text:
                    assert ord(char) in cmap, (char, family, style)


# --- colour and contrast --------------------------------------------------


def test_text_contrast_meets_wcag_aa() -> None:
    assert contrast("#111111", "#f1f1ed") >= 7.0
    assert contrast("#6b6b6b", "#f1f1ed") >= 4.5


def test_only_the_three_approved_accents(animated: dict[str, str]) -> None:
    accents = []
    for project in APPROVED:
        root = ET.fromstring(animated[project["file"]])
        accents.append(list(root.iter(f"{SVG_NS}rect"))[1].get("fill"))
    assert accents == ["#304ffe", "#f03830", "#30a14e"]


# --- document contract ----------------------------------------------------


def test_svgs_are_well_formed_and_accessible(animated: dict[str, str]) -> None:
    for project in APPROVED:
        root = ET.fromstring(animated[project["file"]])
        assert root.tag == f"{SVG_NS}svg"
        assert root.get("role") == "img"
        labelled = root.get("aria-labelledby", "").split()
        assert len(labelled) == 2
        ids = {element.get("id") for element in root.iter() if element.get("id")}
        assert set(labelled) <= ids
        title = root.find(f"{SVG_NS}title")
        desc = root.find(f"{SVG_NS}desc")
        assert title is not None and desc is not None
        assert title.get("id") == labelled[0]
        assert desc.get("id") == labelled[1]
        described = "".join(desc.itertext())
        for fact in (
            project["title"],
            project["description"],
            project["stack"].replace(SEP, ", "),
            project["classification"].lower(),
            project["repo_slug"],
        ):
            assert fact in described


def test_heading_is_accessible(animated: dict[str, str]) -> None:
    root = ET.fromstring(animated["projects-heading.svg"])
    assert root.get("role") == "img"
    labelled = root.get("aria-labelledby", "").split()
    assert labelled == ["projects-heading-title", "projects-heading-desc"]
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    assert set(labelled) <= ids
    assert root.find(f"{SVG_NS}title") is not None
    assert root.find(f"{SVG_NS}desc") is not None


def test_no_links_scripts_or_external_requests(animated: dict[str, str]) -> None:
    for svg in animated.values():
        lowered = svg.lower()
        assert "<script" not in lowered
        assert "<a " not in lowered
        assert "href=" not in lowered
        assert "https://" not in lowered
        assert "http://" not in lowered.replace("http://www.w3.org/2000/svg", "")
        assert "@import" not in lowered
        assert "xlink:href" not in lowered
        assert "<image" not in lowered


def test_no_shadows_gradients_or_filters(animated: dict[str, str]) -> None:
    for svg in animated.values():
        lowered = svg.lower()
        assert "lineargradient" not in lowered
        assert "radialgradient" not in lowered
        assert "drop-shadow" not in lowered
        assert "<filter" not in lowered
        assert "filter=" not in lowered
        assert "box-shadow" not in lowered


# --- preview --------------------------------------------------------------


def test_preview_wraps_each_card_in_its_repository_link() -> None:
    html = (ROOT / "previews" / "projects-animated.html").read_text(encoding="utf-8")
    anchors = []
    for href, label, body in re.findall(
        r'<a class="project[^"]*" href="([^"]+)" aria-label="([^"]+)">(.*?)</a>',
        html,
        re.S,
    ):
        image = re.search(r'<img src="([^"]+)" alt="([^"]+)"', body)
        assert image is not None
        anchors.append((href, label, image.group(1), image.group(2)))
    assert [anchor[0] for anchor in anchors] == [
        "https://github.com/YZO-BIT/SmartSlot",
        "https://github.com/YZO-BIT/Ml-Alrieeena",
        "https://github.com/YZO-BIT/mini-cache",
    ]
    assert [anchor[2] for anchor in anchors] == [
        "../cards/project-smartslot.svg",
        "../cards/project-device-fault-detection.svg",
        "../cards/project-mini-cache.svg",
    ]
    assert [anchor[1] for anchor in anchors] == [
        "Open SmartSlot on GitHub",
        "Open Device Fault Detection on GitHub",
        "Open mini-cache on GitHub",
    ]
    assert html.count('media="(max-width: 767px)"') == 3
    assert html.count('class="project') >= 3


def test_preview_uses_dark_background_and_16px_gaps() -> None:
    html = (ROOT / "previews" / "projects-animated.html").read_text(encoding="utf-8")
    assert "background: #0d1117" in html
    assert html.count("gap: 16px") >= 2
    assert "@media (max-width: 600px)" in html
    assert "flex-direction: column" in html


def test_profile_stack_includes_projects_beneath_skills() -> None:
    html = (ROOT / "previews" / "profile-stack.html").read_text(encoding="utf-8")
    skills = html.index("../cards/skills.svg")
    heading = html.index("../cards/projects-heading.svg")
    smartslot = html.index("../cards/project-smartslot.svg")
    device = html.index("../cards/project-device-fault-detection.svg")
    assert skills < heading < smartslot < device
    cache = html.index("../cards/project-mini-cache.svg")
    assert device < cache
    assert html.count('href="https://github.com/YZO-BIT/SmartSlot"') == 1
    assert html.count('href="https://github.com/YZO-BIT/Ml-Alrieeena"') == 1
    assert html.count('href="https://github.com/YZO-BIT/mini-cache"') == 1


@pytest.mark.parametrize(
    ("name", "size"),
    (
        ("projects-880.png", (880, 736)),
        ("projects-768.png", (768, 653)),
        ("projects-430.png", (430, 1287)),
        ("projects-375.png", (375, 1128)),
        ("projects-start.png", (880, 736)),
        ("projects-end.png", (880, 736)),
        ("projects-reduced-motion.png", (880, 736)),
    ),
)
def test_preview_pngs_exist_at_the_expected_size(
    name: str, size: tuple[int, int]
) -> None:
    path = ROOT / "previews" / name
    assert path.is_file(), name
    with Image.open(path) as image:
        assert image.size == size, (name, image.size)


def test_animated_preview_file_exists() -> None:
    assert (ROOT / "previews" / "projects-animated.html").is_file()


# --- animation ------------------------------------------------------------


def test_animation_is_one_shot_and_bounded(project_svgs: list[str]) -> None:
    delays = []
    for svg in project_svgs:
        assert "infinite" not in svg
        found = [float(v) for v in re.findall(r"animation-delay:([\d.]+)s", svg)]
        assert len(found) == 1
        delays.append(found[0])
    assert delays == [0.30, 0.50, 0.70]
    assert "@keyframes rise{from{opacity:0;transform:translateY(6px)}" in project_svgs[0]
    assert "opacity:1;" in project_svgs[0]
    total = max(delays) + render_projects.REVEAL_DURATION
    assert 0.8 <= total <= 1.2
    assert total == pytest.approx(1.18)


def test_reduced_motion_keeps_each_card_visible(project_svgs: list[str]) -> None:
    for svg in project_svgs:
        assert "@media (prefers-reduced-motion: reduce)" in svg
        assert (
            ".card{animation:none!important;opacity:1!important;transform:none!important}"
            in svg
        )


def test_static_build_has_no_animation(static: dict[str, str]) -> None:
    for filename, svg in static.items():
        assert "@keyframes" not in svg
        assert "animation" not in svg
        assert "animation-delay" not in svg
        ET.fromstring(svg)
    assert 'class="card"' in static["project-smartslot.svg"]


def test_static_environment_output(tmp_path: Path) -> None:
    env = dict(os.environ, STATIC="1")
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "render_projects.py"),
            "--out-dir",
            str(tmp_path),
        ],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    for filename, svg in render_projects.outputs(static=True).items():
        assert (tmp_path / filename).read_text(encoding="utf-8") == svg
        assert "animation" not in svg


def test_static_flag_matches_environment_output(tmp_path: Path) -> None:
    out = tmp_path / "static-flag"
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "render_projects.py"),
            "--out-dir",
            str(out),
            "--static",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    for filename, svg in render_projects.outputs(static=True).items():
        assert (out / filename).read_text(encoding="utf-8") == svg


def test_build_is_deterministic_and_matches_disk(animated: dict[str, str]) -> None:
    assert render_projects.outputs(static=False) == animated
    for filename, svg in animated.items():
        assert (ROOT / "cards" / filename).read_text(encoding="utf-8") == svg


def test_heading_output_is_stable(animated: dict[str, str]) -> None:
    assert (
        render_projects.build_heading_svg()
        == render_projects.build_heading_svg()
        == animated["projects-heading.svg"]
    )
