"""Focused checks for the editorial technical-skills section.

The skills copy is owner-confirmed, so these tests pin every entry across the
seven technical-domain categories, the core stack, the colour/contrast
contract, measured wrapping, grid spacing and the animation/static fallbacks.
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

import render_skills  # noqa: E402

pytestmark = pytest.mark.visual

SKILLS = ROOT / "cards" / "skills.svg"
SVG_NS = "{http://www.w3.org/2000/svg}"

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}

EXPECTED = (
    (
        "PROGRAMMING",
        "#304ffe",
        (
            "Python",
            "C",
            "C++",
            "Java",
            "JavaScript",
            "TypeScript",
            "HTML",
            "CSS",
            "SQL",
        ),
    ),
    (
        "AI & MACHINE LEARNING",
        "#f03830",
        (
            "Machine Learning",
            "Deep Learning",
            "NLP",
            "Computer Vision",
            "Reinforcement Learning",
            "Generative AI",
            "LLMs",
            "Prompt Engineering",
            "PyTorch",
            "Scikit-learn",
            "Pandas",
            "NumPy",
            "OpenCV",
            "TensorFlow",
            "XGBoost",
            "TF-IDF",
            "ARIMA/SARIMA",
        ),
    ),
    (
        "WEB DEVELOPMENT",
        "#ffc928",
        (
            "React",
            "React Native",
            "Next.js",
            "Node.js",
            "Express.js",
            "Flask",
            "Django",
            "FastAPI",
            "Spring Boot",
            "REST APIs",
        ),
    ),
    (
        "CORE AREAS",
        "#30a14e",
        (
            "Data Structures & Algorithms",
            "DBMS",
            "Software Development",
            "Data Analytics",
            "Testing",
            "JWT",
            "RBAC",
            "API Integration",
            "OOP",
            "Database design",
            "Low-latency system design",
            "Agile/Scrum",
        ),
    ),
    (
        "OPERATING SYSTEMS",
        "#6b6b6b",
        ("Windows", "Linux (Ubuntu)"),
    ),
    (
        "DATABASES",
        "#304ffe",
        (
            "MySQL",
            "PostgreSQL",
            "MongoDB",
            "Neo4j",
            "Oracle Database",
            "Firebase",
        ),
    ),
    (
        "TOOLS & PLATFORMS",
        "#f03830",
        (
            "Git",
            "GitHub",
            "VS Code",
            "Cisco Packet Tracer",
            "Google Workspace",
            "Microsoft Office",
            "Canva",
            "Cloudinary",
            "Vercel",
            "Docker",
            "Postman",
            "CMake",
        ),
    ),
)

# Skills requested for the expansion, by category, plus the previously approved
# skills that must survive without duplication.
REQUESTED = {
    "PROGRAMMING": (
        "Python", "C", "C++", "Java", "JavaScript", "TypeScript", "HTML", "CSS", "SQL",
    ),
    "AI & MACHINE LEARNING": (
        "Machine Learning", "Deep Learning", "NLP", "Computer Vision",
        "Reinforcement Learning", "Generative AI", "LLMs", "Prompt Engineering",
        "PyTorch", "Scikit-learn", "Pandas", "NumPy", "OpenCV",
    ),
    "WEB DEVELOPMENT": (
        "React", "React Native", "Next.js", "Node.js", "Express.js", "Flask",
        "Django", "FastAPI", "Spring Boot", "REST APIs",
    ),
    "CORE AREAS": (
        "Data Structures & Algorithms", "DBMS", "Software Development",
        "Data Analytics", "Testing", "JWT", "RBAC", "API Integration",
    ),
    "OPERATING SYSTEMS": ("Windows", "Linux (Ubuntu)"),
    "DATABASES": (
        "MySQL", "PostgreSQL", "MongoDB", "Neo4j", "Oracle Database", "Firebase",
    ),
    "TOOLS & PLATFORMS": (
        "Git", "GitHub", "VS Code", "Cisco Packet Tracer", "Google Workspace",
        "Microsoft Office", "Canva", "Cloudinary", "Vercel",
    ),
}
PRESERVED = {
    "AI & MACHINE LEARNING": ("TensorFlow", "XGBoost", "TF-IDF", "ARIMA/SARIMA"),
    "CORE AREAS": ("OOP", "Database design", "Low-latency system design", "Agile/Scrum"),
    "TOOLS & PLATFORMS": ("Docker", "Postman", "CMake"),
}
SKILL_COUNT = 68

CORE = "C/C++, Python, TypeScript, Java"


@pytest.fixture(scope="module")
def animated() -> str:
    return render_skills.build_skills_svg(static=False)


@pytest.fixture(scope="module")
def static() -> str:
    return render_skills.build_skills_svg(static=True)


@pytest.fixture(scope="module")
def categories(animated: str) -> list[ET.Element]:
    root = ET.fromstring(animated)
    return [
        group
        for group in root.iter(f"{SVG_NS}g")
        if group.get("class") == "category"
    ]


def _style(element: ET.Element) -> tuple[str, str, float, float]:
    family = (element.get("font-family") or "").split(",")[0]
    style = element.get("font-style") or "normal"
    return family, style, float(element.get("font-size", "0")), float(
        element.get("letter-spacing", "0")
    )


def _boxes(
    text: str,
    family: str,
    style: str,
    size: float,
    track: float,
    origin: float,
    baseline: float,
) -> list[tuple[float, float, float, float]]:
    font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    pen_x = 0.0
    boxes = []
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
    return boxes


def _advance(
    text: str, family: str, style: str, size: float, track: float
) -> float:
    font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    return sum(glyphs[cmap[ord(char)]].width * scale + track for char in text)


def runs(element: ET.Element) -> list[tuple[str, str, str, float, float, float]]:
    """Text runs with their resolved face and starting pen position."""
    family, style, size, track = _style(element)
    origin = float(element.get("x", "0"))
    baseline = float(element.get("y", "0"))
    spans = [child for child in element if child.tag == f"{SVG_NS}tspan"]
    if not spans:
        return [("".join(element.itertext()), family, style, size, track, origin)]
    resolved = []
    cursor = origin
    for span in spans:
        span_family = (span.get("font-family") or family).split(",")[0]
        span_style = span.get("font-style") or style
        span_size = float(span.get("font-size") or size)
        span_track = float(span.get("letter-spacing") or track)
        text = "".join(span.itertext())
        resolved.append(
            (text, span_family, span_style, span_size, span_track, cursor)
        )
        cursor += _advance(text, span_family, span_style, span_size, span_track)
    return resolved


def ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    """Tight glyph bounds for a text element, in SVG coordinates."""
    baseline = float(element.get("y", "0"))
    boxes = []
    for text, family, style, size, track, origin in runs(element):
        boxes.extend(
            _boxes(text, family, style, size, track, origin, baseline)
        )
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


def skill_lines(group: ET.Element) -> list[str]:
    return ["".join(text.itertext()) for text in group.iter(f"{SVG_NS}text")][1:]


# --- content --------------------------------------------------------------


def test_confirmed_skills_across_seven_categories(
    categories: list[ET.Element],
) -> None:
    assert len(categories) == len(EXPECTED) == 7
    assert (
        sum(len(category["skills"]) for category in render_skills.CATEGORIES)
        == SKILL_COUNT
    )
    rendered = [
        skill
        for group in categories
        for line in skill_lines(group)
        for skill in line.split(render_skills.SEPARATOR)
    ]
    assert len(rendered) == SKILL_COUNT
    assert len(set(rendered)) == SKILL_COUNT


def test_requested_and_preserved_skills_are_present_exactly_once() -> None:
    by_label = {category["label"]: category["skills"] for category in render_skills.CATEGORIES}
    assert set(by_label) == set(REQUESTED)
    everything = [skill for skills in by_label.values() for skill in skills]
    for label, skills in REQUESTED.items():
        for skill in skills:
            assert skill in by_label[label], (label, skill)
    for label, skills in PRESERVED.items():
        for skill in skills:
            assert skill in by_label[label], (label, skill)
    for skill in everything:
        assert everything.count(skill) == 1, skill
    requested = sum(len(skills) for skills in REQUESTED.values())
    preserved = sum(len(skills) for skills in PRESERVED.values())
    assert requested + preserved == SKILL_COUNT


def test_categories_are_technical_domains_not_proficiency_tiers() -> None:
    labels = " ".join(category["label"] for category in render_skills.CATEGORIES).lower()
    for tier in ("strong", "familiar", "production", "beginner", "intermediate", "expert", "concepts"):
        assert tier not in labels, tier


def test_category_assignments_and_order(categories: list[ET.Element]) -> None:
    for group, (label, accent, skills) in zip(categories, EXPECTED):
        texts = list(group.iter(f"{SVG_NS}text"))
        assert "".join(texts[0].itertext()) == label
        lines = skill_lines(group)
        assert tuple(
            skill
            for line in lines
            for skill in line.split(render_skills.SEPARATOR)
        ) == skills
        square = group.find(f"{SVG_NS}rect")
        assert square.get("fill") == accent


def test_no_missing_or_invented_skills(categories: list[ET.Element]) -> None:
    expected = [skill for _, _, skills in EXPECTED for skill in skills]
    rendered = [
        skill
        for group in categories
        for line in skill_lines(group)
        for skill in line.split(render_skills.SEPARATOR)
    ]
    assert rendered == expected


def test_exact_core_stack(animated: str) -> None:
    root = ET.fromstring(animated)
    texts = list(root.iter(f"{SVG_NS}text"))
    labels = [text for text in texts if "".join(text.itertext()) == "CORE STACK"]
    assert len(labels) == 1
    index = texts.index(labels[0])
    core = texts[index + 1]
    assert "".join(core.itertext()) == CORE
    assert core.get("font-family").startswith("'Instrument Serif'")
    assert 26 <= float(core.get("font-size")) <= 30


def test_no_percentages_years_or_rating_decorations(animated: str) -> None:
    text = " ".join(
        "".join(element.itertext()) for element in ET.fromstring(animated).iter(f"{SVG_NS}text")
    ).lower()
    for banned in ("%",):
        assert banned not in text
    for word in ("year", "years", "star", "stars", "rating", "progress", "expert", "advanced"):
        assert not re.search(rf"\b{word}\b", text), word
    for arrow in ("→", "←", "›", "»", "➜", "↗"):
        assert arrow not in animated
    assert "href" not in animated


# --- typography and wrapping ---------------------------------------------


def test_heading_uses_italic_emphasis(animated: str) -> None:
    root = ET.fromstring(animated)
    heading = [
        text
        for text in root.iter(f"{SVG_NS}text")
        if "What I work with." in "".join(text.itertext())
    ]
    assert len(heading) == 1
    spans = [child for child in heading[0] if child.tag == f"{SVG_NS}tspan"]
    assert [("".join(span.itertext()), span.get("font-style")) for span in spans] == [
        ("What I ", None),
        ("work with.", "italic"),
    ]


def test_typography_hierarchy(animated: str) -> None:
    root = ET.fromstring(animated)
    heading = [
        text
        for text in root.iter(f"{SVG_NS}text")
        if "What I work with." in "".join(text.itertext())
    ][0]
    assert heading.get("font-family").startswith("'Instrument Serif'")
    assert 42 <= float(heading.get("font-size")) <= 48
    eyebrow = [
        text
        for text in root.iter(f"{SVG_NS}text")
        if "TECHNICAL TOOLKIT" in "".join(text.itertext())
    ][0]
    assert eyebrow.get("font-family").startswith("'Geist Mono'")
    assert 9 <= float(eyebrow.get("font-size")) <= 11
    for group in [
        element
        for element in root.iter(f"{SVG_NS}g")
        if element.get("class") == "category"
    ]:
        label = list(group.iter(f"{SVG_NS}text"))[0]
        assert label.get("font-family").startswith("'Geist Mono'")
        assert float(label.get("font-size")) == 12
        for line in skill_lines(group):
            element = [
                text
                for text in group.iter(f"{SVG_NS}text")
                if "".join(text.itertext()) == line
            ][0]
            assert element.get("font-family").split(",")[0] == "Geist"
            assert 16 <= float(element.get("font-size")) <= 18


def test_font_coverage_for_every_rendered_string(animated: str) -> None:
    for element in ET.fromstring(animated).iter(f"{SVG_NS}text"):
        for text, family, style, _, _, _ in runs(element):
            font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
            cmap = font.getBestCmap()
            for char in text:
                assert ord(char) in cmap, (char, family, style)


def test_wrapping_uses_measured_advances(categories: list[ET.Element]) -> None:
    for group, category, (_, _, skills) in zip(categories, render_skills.CATEGORIES, EXPECTED):
        limit = render_skills.category_width(category)
        expected = render_skills.wrap_skills(skills, render_skills.SKILL_SIZE, limit)
        assert skill_lines(group) == expected
        assert len(expected) <= 6
        for index, line in enumerate(expected):
            assert render_skills.measure(line, render_skills.SKILL_SIZE) <= limit
            if index + 1 < len(expected):
                candidate = line + render_skills.SEPARATOR + expected[index + 1].split(
                    render_skills.SEPARATOR
                )[0]
                assert render_skills.measure(candidate, render_skills.SKILL_SIZE) > limit


def test_no_clipping_and_everything_inside_the_canvas(animated: str) -> None:
    root = ET.fromstring(animated)
    for element in root.iter(f"{SVG_NS}text"):
        left, top, right, bottom = ink_bounds(element)
        assert left >= 0 and right <= render_skills.WIDTH
        assert top >= 0 and bottom <= render_skills.HEIGHT


def test_skill_text_stays_inside_its_column(categories: list[ET.Element]) -> None:
    for group, category in zip(categories, render_skills.CATEGORIES):
        square = group.find(f"{SVG_NS}rect")
        column_x = float(square.get("x"))
        width = render_skills.category_width(category)
        for element in group.iter(f"{SVG_NS}text"):
            left, _, right, _ = ink_bounds(element)
            assert left >= column_x - 1
            assert right <= column_x + width + 1


def test_text_blocks_do_not_overlap(categories: list[ET.Element]) -> None:
    for group in categories:
        boxes = [
            ("".join(element.itertext()), ink_bounds(element))
            for element in group.iter(f"{SVG_NS}text")
        ]
        for (first, box), (second, other) in zip(boxes, boxes[1:]):
            assert box[3] <= other[1], f"{first} overlaps {second}"
    # The footer clears the last category row.
    root = ET.fromstring(render_skills.build_skills_svg(static=True))
    lower = max(
        ink_bounds(text)[3]
        for group in root.iter(f"{SVG_NS}g")
        if group.get("class") == "category"
        for text in group.iter(f"{SVG_NS}text")
    )
    footer_label = [
        element
        for element in root.iter(f"{SVG_NS}text")
        if "".join(element.itertext()) == "CORE STACK"
    ][0]
    assert lower < ink_bounds(footer_label)[1]


# --- colours and geometry -------------------------------------------------


def test_single_paper_surface_with_transparent_outer_corners(
    animated: str,
) -> None:
    root = ET.fromstring(animated)
    rects = list(root.iter(f"{SVG_NS}rect"))
    # One canvas plus one accent square per category.
    assert len(rects) == 1 + len(EXPECTED)
    canvas = rects[0]
    assert canvas.get("width") == "880"
    assert canvas.get("height") == str(render_skills.HEIGHT)
    assert canvas.get("fill") == "#f1f1ed"
    assert canvas.get("rx") == "14"
    for square in rects[1:]:
        assert square.get("width") == "8"
        assert square.get("height") == "8"


def test_category_grid_spacing(categories: list[ET.Element]) -> None:
    positions = []
    for group in categories:
        square = group.find(f"{SVG_NS}rect")
        label = list(group.iter(f"{SVG_NS}text"))[0]
        positions.append(
            (float(square.get("x")), float(label.get("y")))
        )
    expected_x = (40, 456) * 4
    assert [position[0] for position in positions] == list(expected_x)[: len(positions)]
    assert positions[1][0] - positions[0][0] == render_skills.COL_W + render_skills.COL_GAP
    row_gap = positions[2][1] - positions[0][1]
    assert positions[3][1] - positions[1][1] == row_gap
    assert row_gap > 0


def test_grid_has_no_empty_cell_and_last_row_spans_full_width() -> None:
    categories = render_skills.CATEGORIES
    assert [category.get("span") for category in categories] == [None] * 6 + [2]
    assert render_skills.FULL_W == render_skills.WIDTH - 2 * render_skills.PAD == 800
    assert render_skills.category_width(categories[-1]) == 800
    assert all(
        render_skills.category_width(category) == render_skills.COL_W
        for category in categories[:-1]
    )
    positions = render_skills.category_positions()
    assert positions[-1][0] == render_skills.PAD
    assert positions[-1][1] > positions[-3][1]
    # Three full two-column rows, then one full-width row.
    assert render_skills._rows() == [[0, 1], [2, 3], [4, 5], [6]]


def test_rules_and_squares_are_aligned(categories: list[ET.Element]) -> None:
    for group, category in zip(categories, render_skills.CATEGORIES):
        square = group.find(f"{SVG_NS}rect")
        label = list(group.iter(f"{SVG_NS}text"))[0]
        rule = group.find(f"{SVG_NS}line")
        label_y = float(label.get("y"))
        assert float(rule.get("y1")) == label_y + render_skills.RULE_DY
        assert float(rule.get("x1")) == float(square.get("x"))
        assert float(rule.get("x2")) == float(square.get("x")) + render_skills.category_width(
            category
        )
        assert float(square.get("y")) == label_y - render_skills.SQUARE / 2 - 0.5
        assert ink_bounds(label)[0] > float(square.get("x")) + render_skills.SQUARE
        assert ink_bounds(label)[0] < float(square.get("x")) + render_skills.LABEL_TEXT_DX + 4


def test_skill_line_spacing_is_consistent(categories: list[ET.Element]) -> None:
    for group in categories:
        lines = list(group.iter(f"{SVG_NS}text"))[1:]
        baselines = [float(line.get("y")) for line in lines]
        assert baselines[0] - float(
            list(group.iter(f"{SVG_NS}text"))[0].get("y")
        ) == render_skills.SKILL_FIRST_DY
        for earlier, later in zip(baselines, baselines[1:]):
            assert later - earlier == render_skills.SKILL_LH


def test_footer_rule_spans_the_content_width(animated: str) -> None:
    root = ET.fromstring(animated)
    lines = list(root.iter(f"{SVG_NS}line"))
    footer = [line for line in lines if float(line.get("y1")) == render_skills.FOOTER_RULE_Y]
    assert len(footer) == 1
    assert float(footer[0].get("x1")) == 40
    assert float(footer[0].get("x2")) == 840


def test_text_contrast_meets_wcag_aa(animated: str) -> None:
    for element in ET.fromstring(animated).iter(f"{SVG_NS}text"):
        fill = element.get("fill")
        ratio = contrast(fill, "#f1f1ed")
        assert ratio >= 4.5, (element.text, fill, ratio)
    assert contrast("#6b6b6b", "#f1f1ed") >= 4.5


# --- document contract ----------------------------------------------------


def test_svg_is_well_formed_and_accessible(animated: str) -> None:
    root = ET.fromstring(animated)
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("width") == "880"
    assert root.get("height") == str(render_skills.HEIGHT)
    assert root.get("viewBox") == f"0 0 880 {render_skills.HEIGHT}"
    assert root.get("role") == "img"
    labelled = root.get("aria-labelledby", "").split()
    assert labelled == ["skills-title", "skills-desc"]
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    assert set(labelled) <= ids
    title = root.find(f"{SVG_NS}title")
    desc = root.find(f"{SVG_NS}desc")
    assert title is not None and desc is not None
    assert "technical skills" in "".join(title.itertext()).lower()
    described = "".join(desc.itertext())
    for _, _, skills in EXPECTED:
        for skill in skills:
            assert skill in described
    assert CORE in described


def test_no_script_external_requests_or_heavy_decoration(animated: str) -> None:
    lowered = animated.lower()
    assert "<script" not in lowered
    assert "https://" not in lowered
    assert "http://" not in lowered.replace("http://www.w3.org/2000/svg", "")
    assert "@import" not in lowered
    assert "xlink:href" not in lowered
    assert "<image" not in lowered
    assert "lineargradient" not in lowered
    assert "radialgradient" not in lowered
    assert "drop-shadow" not in lowered
    assert "<filter" not in lowered
    assert "filter=" not in lowered


# --- animation ------------------------------------------------------------


def test_animation_is_one_shot_and_bounded(animated: str) -> None:
    assert "infinite" not in animated
    delays = [float(v) for v in re.findall(r"animation-delay:([\d.]+)s", animated)]
    assert delays == [
        pytest.approx(round(render_skills.REVEAL_START + render_skills.REVEAL_STEP * index, 2))
        for index in range(len(EXPECTED))
    ]
    duration = float(re.search(r"animation:rise ([\d.]+)s", animated).group(1))
    assert duration == render_skills.REVEAL_DURATION
    total = max(delays) + duration
    assert 0.8 <= total <= 1.5
    assert total == pytest.approx(1.36)


def test_reduced_motion_keeps_every_category_visible(animated: str) -> None:
    assert "@media (prefers-reduced-motion: reduce)" in animated
    assert (
        ".category{animation:none!important;opacity:1!important;transform:none!important}"
        in animated
    )


def test_static_build_has_no_animation(static: str) -> None:
    assert "@keyframes" not in static
    assert "animation" not in static
    assert "animation-delay" not in static
    root = ET.fromstring(static)
    groups = [
        group for group in root.iter(f"{SVG_NS}g") if group.get("class") == "category"
    ]
    assert len(groups) == len(EXPECTED)
    assert root.find(f"{SVG_NS}rect").get("fill") == "#f1f1ed"


def test_static_environment_output(tmp_path: Path) -> None:
    out = tmp_path / "skills-static.svg"
    env = dict(os.environ, STATIC="1")
    subprocess.run(
        [sys.executable, str(SCRIPTS / "render_skills.py"), "--out", str(out)],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    produced = out.read_text(encoding="utf-8")
    assert produced == render_skills.build_skills_svg(static=True)
    assert "animation" not in produced


def test_build_is_deterministic(animated: str) -> None:
    assert render_skills.build_skills_svg() == animated
    assert SKILLS.read_text(encoding="utf-8") == animated
