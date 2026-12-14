"""Focused checks for the two owner-approved original-project cards.

The project selection is fixed: SmartSlot and Device Fault Detection only. These
tests pin the exact copy, repository links, ownership language, two-column
geometry, measured wrapping, contrast, accessibility, animation timing and the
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
            "Academic timetable and room-scheduling platform with approval "
            "workflows and an interactive React weekly booking grid."
        ),
        "stack": "Java" + SEP + "Spring Boot" + SEP + "PostgreSQL" + SEP + "React",
        "classification": "TEAM PROJECT" + SEP + "BACKEND CONTRIBUTION",
        "repo": "https://github.com/YZO-BIT/SmartSlot",
        "repo_slug": "YZO-BIT/SmartSlot",
        "accent": "#304ffe",
    },
    {
        "file": "project-device-fault-detection.svg",
        "category": "APPLIED MACHINE LEARNING",
        "title": "Device Fault Detection",
        "description": (
            "XGBoost classifier using 47 numerical features, feature "
            "preprocessing and five-fold cross-validation to detect faulty "
            "devices."
        ),
        "stack": "Python" + SEP + "XGBoost" + SEP + "Scikit-learn",
        "classification": "MACHINE LEARNING PROJECT",
        "repo": "https://github.com/YZO-BIT/Ml-Alrieeena",
        "repo_slug": "YZO-BIT/Ml-Alrieeena",
        "accent": "#f03830",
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


# --- content --------------------------------------------------------------


def test_exactly_two_approved_projects() -> None:
    assert len(render_projects.PROJECTS) == 2
    assert [project["title"] for project in render_projects.PROJECTS] == [
        "SmartSlot",
        "Device Fault Detection",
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
        texts = texts_of(svg)
        lines = texts[2:-2]
        assert " ".join(lines) == expected["description"]
        assert lines == render_projects.description_lines(expected)
        assert 2 <= len(lines) <= 3


def test_repository_links_are_exact() -> None:
    assert [project["repo"] for project in render_projects.PROJECTS] == [
        "https://github.com/YZO-BIT/SmartSlot",
        "https://github.com/YZO-BIT/Ml-Alrieeena",
    ]
    assert [project["repo_slug"] for project in render_projects.PROJECTS] == [
        "YZO-BIT/SmartSlot",
        "YZO-BIT/Ml-Alrieeena",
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


def test_each_card_is_a_transparent_corner_surface(
    animated: dict[str, str],
) -> None:
    for project in APPROVED:
        root = ET.fromstring(animated[project["file"]])
        assert root.get("width") == "432"
        assert root.get("height") == "240"
        assert root.get("viewBox") == "0 0 432 240"
        rects = list(root.iter(f"{SVG_NS}rect"))
        surface = rects[0]
        assert surface.get("width") == "432"
        assert surface.get("height") == "240"
        assert surface.get("rx") == "14"
        assert surface.get("fill") == "#f1f1ed"
        # No full-bleed opaque canvas behind the rounded surface.
        assert not [
            rect
            for rect in rects[1:]
            if rect.get("width") == "432" and rect.get("height") == "240"
        ]


def test_accent_squares_and_padding(animated: dict[str, str]) -> None:
    for project in APPROVED:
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
        assert float(line.get("x2")) == 404


def test_equal_heights_and_aligned_metadata_baselines(
    animated: dict[str, str],
) -> None:
    baselines = []
    for project in APPROVED:
        elements = card_texts(animated[project["file"]])
        baselines.append([float(element.get("y")) for element in elements])
    assert baselines[0] == baselines[1]
    assert baselines[0][0] == 36
    assert baselines[0][1] == 78
    assert baselines[0][-2] == 194
    assert baselines[0][-1] == 214


def test_footer_rule_sits_between_description_and_stack(
    animated: dict[str, str],
) -> None:
    for project in APPROVED:
        root = ET.fromstring(animated[project["file"]])
        rule = next(root.iter(f"{SVG_NS}line"))
        assert float(rule.get("y1")) == 172
        assert float(rule.get("y2")) == 172
        texts = card_texts(animated[project["file"]])
        assert ink_bounds(texts[-3])[3] < 172  # last description line
        assert ink_bounds(texts[-2])[1] > 172  # stack line


def test_text_stays_inside_each_card(project_svgs: list[str]) -> None:
    for svg in project_svgs:
        for element in card_texts(svg):
            left, top, right, bottom = ink_bounds(element)
            assert left >= render_projects.CARD_PAD - 2
            assert right <= render_projects.CARD_W - render_projects.CARD_PAD + 1
            assert top >= 0
            assert bottom <= render_projects.CARD_H


def test_text_blocks_do_not_overlap(project_svgs: list[str]) -> None:
    for svg in project_svgs:
        boxes = [
            ("".join(element.itertext()), ink_bounds(element))
            for element in card_texts(svg)
        ]
        for (first, box), (second, other) in zip(boxes, boxes[1:]):
            assert box[3] <= other[1], f"{first} overlaps {second}"


def test_everything_stays_inside_the_canvas(project_svgs: list[str]) -> None:
    for svg in project_svgs:
        for element in card_texts(svg):
            left, top, right, bottom = ink_bounds(element)
            assert left >= 0 and right <= render_projects.CARD_W
            assert top >= 0 and bottom <= render_projects.CARD_H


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
    for svg in project_svgs:
        texts = card_texts(svg)
        category, title = texts[0], texts[1]
        assert category.get("font-family").startswith("'Geist Mono'")
        assert float(category.get("font-size")) == 11
        assert title.get("font-family").startswith("'Instrument Serif'")
        assert float(title.get("font-size")) == 34
        for description in texts[2:-2]:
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
    for svg in project_svgs:
        texts = card_texts(svg)
        title = "".join(texts[1].itertext())
        stack = "".join(texts[-2].itertext())
        assert render_projects.measure(
            title, 34, -0.6, "instrument-serif-400.woff"
        ) <= render_projects.CONTENT_W
        assert render_projects.measure(
            stack, 11.5, 0.1, "geist-mono-400.woff"
        ) <= render_projects.CONTENT_W


def test_wrapping_uses_measured_advances(project_svgs: list[str]) -> None:
    for svg, expected in zip(project_svgs, APPROVED):
        lines = render_projects.description_lines(expected)
        assert " ".join(lines) == expected["description"]
        assert len(lines) <= 3
        for index, line in enumerate(lines):
            assert (
                render_projects.measure(line, 14.5, 0.0)
                <= render_projects.CONTENT_W
            )
            if index + 1 < len(lines):
                candidate = line + " " + lines[index + 1].split()[0]
                assert (
                    render_projects.measure(candidate, 14.5, 0.0)
                    > render_projects.CONTENT_W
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


def test_only_the_two_approved_accents(animated: dict[str, str]) -> None:
    accents = []
    for project in APPROVED:
        root = ET.fromstring(animated[project["file"]])
        accents.append(list(root.iter(f"{SVG_NS}rect"))[1].get("fill"))
    assert accents == ["#304ffe", "#f03830"]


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
    anchors = re.findall(
        r'<a class="project" href="([^"]+)" aria-label="([^"]+)">\s*'
        r'<img src="([^"]+)" alt="([^"]+)">',
        html,
    )
    assert [anchor[0] for anchor in anchors] == [
        "https://github.com/YZO-BIT/SmartSlot",
        "https://github.com/YZO-BIT/Ml-Alrieeena",
    ]
    assert [anchor[2] for anchor in anchors] == [
        "../cards/project-smartslot.svg",
        "../cards/project-device-fault-detection.svg",
    ]
    assert [anchor[1] for anchor in anchors] == [
        "Open SmartSlot on GitHub",
        "Open Device Fault Detection on GitHub",
    ]
    for anchor in anchors:
        assert anchor[3]
    assert html.count('class="project"') == 2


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
    assert html.count('href="https://github.com/YZO-BIT/SmartSlot"') == 1
    assert html.count('href="https://github.com/YZO-BIT/Ml-Alrieeena"') == 1


@pytest.mark.parametrize(
    ("name", "size"),
    (
        ("projects-880.png", (880, 310)),
        ("projects-768.png", (768, 279)),
        ("projects-430.png", (430, 561)),
        ("projects-375.png", (375, 500)),
        ("projects-start.png", (880, 310)),
        ("projects-end.png", (880, 310)),
        ("projects-reduced-motion.png", (880, 310)),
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
    assert delays == [0.30, 0.58]
    assert "@keyframes rise{from{opacity:0;transform:translateY(6px)}" in project_svgs[0]
    assert "opacity:1;" in project_svgs[0]
    total = max(delays) + render_projects.REVEAL_DURATION
    assert 0.8 <= total <= 1.2
    assert total == pytest.approx(1.06)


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
