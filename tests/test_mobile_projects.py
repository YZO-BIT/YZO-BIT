"""Checks for the narrow-screen original-project cards.

The mobile variants are served to viewports of 767 px and below through
``<picture>`` sources. These tests pin their copy to the desktop cards,
effective phone typography, containment, overlap, contrast, the stacked
mini-cache diagram, determinism and the animation fallbacks.
"""

from __future__ import annotations

import os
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

import render_mobile_projects  # noqa: E402
import render_projects  # noqa: E402

pytestmark = pytest.mark.visual

SVG_NS = "{http://www.w3.org/2000/svg}"
SEP = " \u00b7 "
WIDTH = 440

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}

MINIMUM_EFFECTIVE = {"major": 20.0, "body": 12.0, "metadata": 11.0}

FILES = {
    "project-smartslot": "project-smartslot-mobile.svg",
    "project-device-fault-detection": "project-device-fault-detection-mobile.svg",
    "project-mini-cache": "project-mini-cache-mobile.svg",
}

DIAGRAM_LABELS = (
    "Lookup",
    "HIT",
    "MISS",
    "Return value",
    "Single-flight loader",
    "Store, then evict",
    "LRU",
    "LFU",
    "FIFO",
)


@pytest.fixture(scope="module")
def animated() -> dict[str, str]:
    return render_mobile_projects.outputs(static=False)


@pytest.fixture(scope="module")
def static() -> dict[str, str]:
    return render_mobile_projects.outputs(static=True)


def _text(element: ET.Element) -> str:
    return "".join(element.itertext())


def _ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    family = (element.get("font-family") or "Geist").split(",")[0]
    font = TTFont(ROOT / "fonts" / FONT_FILES[(family, element.get("font-style") or "normal")])
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    size = float(element.get("font-size", "0"))
    track = float(element.get("letter-spacing", "0"))
    scale = size / font["head"].unitsPerEm
    x = float(element.get("x", "0"))
    baseline = float(element.get("y", "0"))
    boxes = []
    pen_x = 0.0
    for char in _text(element):
        glyph = glyphs[cmap[ord(char)]]
        pen = BoundsPen(glyphs)
        glyph.draw(pen)
        if pen.bounds:
            x0, y0, x1, y1 = pen.bounds
            boxes.append(
                (x + pen_x + x0 * scale, baseline - y1 * scale, x + pen_x + x1 * scale, baseline - y0 * scale)
            )
        pen_x += glyph.width * scale + track
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def _luminance(colour: str) -> float:
    def channel(value: int) -> float:
        srgb = value / 255
        return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4

    r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast(foreground: str, background: str) -> float:
    first, second = _luminance(foreground), _luminance(background)
    return (max(first, second) + 0.05) / (min(first, second) + 0.05)


def _texts(svg: str) -> list[ET.Element]:
    return list(ET.fromstring(svg).iter(f"{SVG_NS}text"))


def _project(slug: str) -> dict[str, object]:
    return next(project for project in render_projects.PROJECTS if project["slug"] == slug)


# --- content ---------------------------------------------------------------


def test_one_mobile_card_per_approved_project(animated: dict[str, str]) -> None:
    assert list(animated) == list(FILES.values())
    assert [project["slug"] for project in render_projects.PROJECTS] == list(FILES)
    for filename in animated:
        assert (ROOT / "cards" / filename).is_file()


def _line_texts(svg: str, *, mono: bool, fill: str, spacing: str | None = None) -> list[str]:
    selected = []
    for element in _texts(svg):
        is_mono = "Geist Mono" in (element.get("font-family") or "")
        if is_mono != mono or element.get("fill") != fill:
            continue
        if spacing is not None and element.get("letter-spacing") != spacing:
            continue
        selected.append(_text(element))
    return selected


def test_mobile_copy_matches_the_desktop_cards(animated: dict[str, str]) -> None:
    for slug, filename in FILES.items():
        project = _project(slug)
        svg = animated[filename]
        texts = _texts(svg)
        assert _text(texts[0]) == project["category"]
        title = [_text(e) for e in texts if e.get("class") == "major"]
        assert " ".join(title) == project["title"]
        description = [
            _text(e)
            for e in texts
            if e.get("class") == "body" and e.get("fill") == "#6b6b6b"
        ]
        assert " ".join(description) == project["description"]
        stack = _line_texts(svg, mono=True, fill="#111111", spacing="0.1")
        assert SEP.join(stack) == project["stack"]
        classification = _line_texts(svg, mono=True, fill="#6b6b6b", spacing="0.6")
        assert SEP.join(classification) == project["classification"]

def test_documents_are_accessible_and_describe_the_repository(animated: dict[str, str]) -> None:
    for slug, filename in FILES.items():
        project = _project(slug)
        root = ET.fromstring(animated[filename])
        assert root.get("role") == "img"
        assert root.get("width") == str(WIDTH)
        assert root.get("viewBox") == f"0 0 {WIDTH} {root.get('height')}"
        assert root.find(f"{SVG_NS}title") is not None
        described = _text(root.find(f"{SVG_NS}desc"))
        for fact in (
            project["title"],
            project["description"],
            str(project["stack"]).replace(SEP, ", "),
            str(project["classification"]).lower(),
            project["repo_slug"],
        ):
            assert fact in described


def test_mini_cache_description_explains_the_diagram(animated: dict[str, str]) -> None:
    described = _text(ET.fromstring(animated[FILES["project-mini-cache"]]).find(f"{SVG_NS}desc"))
    for term in ("single-flight", "LRU, LFU or FIFO", "hit", "miss", "TTL"):
        assert term in described


# --- typography ------------------------------------------------------------


@pytest.mark.parametrize("viewport", (375, 430))
def test_effective_typography_meets_the_mobile_targets(
    animated: dict[str, str], viewport: int
) -> None:
    scale = (viewport - 32) / WIDTH
    for filename, svg in animated.items():
        for element in _texts(svg):
            semantic = element.get("class")
            assert semantic in MINIMUM_EFFECTIVE, (filename, _text(element))
            effective = float(element.get("font-size")) * scale
            assert effective >= MINIMUM_EFFECTIVE[semantic] - 0.01, (
                filename,
                _text(element),
                effective,
            )


def test_no_svg_text_is_smaller_than_14_5_units(animated: dict[str, str]) -> None:
    for filename, svg in animated.items():
        for element in _texts(svg):
            assert float(element.get("font-size")) >= 14.5, (filename, _text(element))


def test_text_contrast_meets_wcag_aa(animated: dict[str, str]) -> None:
    for filename, svg in animated.items():
        for element in _texts(svg):
            background = "#ffffff" if _is_inside_node(svg, element) else "#f1f1ed"
            assert _contrast(element.get("fill"), background) >= 4.5, (filename, _text(element))


# --- geometry --------------------------------------------------------------


def _rects(svg: str) -> list[ET.Element]:
    return list(ET.fromstring(svg).iter(f"{SVG_NS}rect"))


def _node_rects(svg: str) -> list[tuple[float, float, float, float]]:
    return [
        (float(r.get("x")), float(r.get("y")), float(r.get("x")) + float(r.get("width")), float(r.get("y")) + float(r.get("height")))
        for r in _rects(svg)
        if r.get("fill") == "#ffffff"
    ]


def _is_inside_node(svg: str, element: ET.Element) -> bool:
    left, top, right, bottom = _ink_bounds(element)
    return any(x0 <= left and right <= x1 and y0 <= top and bottom <= y1 for x0, y0, x1, y1 in _node_rects(svg))


def test_text_stays_inside_the_canvas_with_padding(animated: dict[str, str]) -> None:
    for filename, svg in animated.items():
        root = ET.fromstring(svg)
        height = float(root.get("height"))
        for element in _texts(svg):
            left, top, right, bottom = _ink_bounds(element)
            assert left >= render_mobile_projects.PAD - 1.5, (filename, _text(element))
            assert right <= WIDTH - render_mobile_projects.PAD + 1.5, (filename, _text(element))
            assert top >= 0 and bottom <= height, (filename, _text(element))


def test_no_horizontal_overflow_in_any_shape(animated: dict[str, str]) -> None:
    for filename, svg in animated.items():
        root = ET.fromstring(svg)
        for rect in root.iter(f"{SVG_NS}rect"):
            assert float(rect.get("x", "0")) >= 0
            assert float(rect.get("x", "0")) + float(rect.get("width")) <= WIDTH, filename


def test_text_boxes_never_overlap(animated: dict[str, str]) -> None:
    for filename, svg in animated.items():
        boxes = [(_text(e), _ink_bounds(e)) for e in _texts(svg)]
        for index, (first, a) in enumerate(boxes):
            for second, b in boxes[index + 1 :]:
                separated = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
                assert separated, (filename, first, second)


def test_surface_is_one_rounded_paper_card(animated: dict[str, str]) -> None:
    for filename, svg in animated.items():
        root = ET.fromstring(svg)
        surface = next(root.iter(f"{SVG_NS}rect"))
        assert surface.get("fill") == "#f1f1ed"
        assert surface.get("rx") == "14"
        assert surface.get("width") == str(WIDTH)
        assert surface.get("height") == root.get("height")


def test_diagram_nodes_contain_their_text_and_do_not_collide(animated: dict[str, str]) -> None:
    svg = animated[FILES["project-mini-cache"]]
    nodes = _node_rects(svg)
    assert len(nodes) == 9  # lookup, hit, miss, return, loader, store, three policy chips

    def contains(outer: tuple[float, float, float, float], inner: tuple[float, float, float, float]) -> bool:
        return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]

    for index, a in enumerate(nodes):
        for b in nodes[index + 1 :]:
            separated = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
            assert separated or contains(a, b) or contains(b, a), (a, b)
    for element in _texts(svg):
        if _text(element) not in DIAGRAM_LABELS:
            continue
        left, top, right, bottom = _ink_bounds(element)
        owners = [n for n in nodes if contains(n, (left, top, right, bottom))]
        assert owners, _text(element)
        owner = min(owners, key=lambda n: (n[2] - n[0]) * (n[3] - n[1]))
        assert left >= owner[0] + 6 and right <= owner[2] - 6, _text(element)
        assert top >= owner[1] + 4 and bottom <= owner[3] - 4, _text(element)

def test_diagram_shows_all_flow_stages_and_exact_policies(animated: dict[str, str]) -> None:
    texts = [_text(e) for e in _texts(animated[FILES["project-mini-cache"]])]
    for label in DIAGRAM_LABELS:
        assert label in texts, label
    assert "TTL-expired entries purged first" in texts
    assert texts.index("LRU") < texts.index("LFU") < texts.index("FIFO")
    assert "over capacity or memory limit" in texts


def test_diagram_makes_no_performance_claims(animated: dict[str, str]) -> None:
    text = " ".join(_text(e) for e in _texts(animated[FILES["project-mini-cache"]]))
    for banned in ("ops/s", "latency", "throughput", "faster", "%"):
        assert banned not in text.lower()


# --- document hygiene ------------------------------------------------------


def test_no_links_scripts_or_external_requests(animated: dict[str, str]) -> None:
    for svg in animated.values():
        lowered = svg.lower()
        assert "<script" not in lowered
        assert "<a " not in lowered
        assert "href=" not in lowered
        assert "https://" not in lowered
        assert "@import" not in lowered
        assert "<image" not in lowered
        assert "lineargradient" not in lowered
        assert "<filter" not in lowered


def test_animation_is_one_shot_and_reduced_motion_safe(animated: dict[str, str]) -> None:
    for svg in animated.values():
        assert "@keyframes" in svg
        assert "infinite" not in svg
        assert "@media (prefers-reduced-motion: reduce)" in svg
        assert ".card{animation:none!important;opacity:1!important;transform:none!important}" in svg


def test_static_build_has_no_animation(static: dict[str, str]) -> None:
    for svg in static.values():
        assert "animation" not in svg.lower()
        assert "@keyframes" not in svg
        ET.fromstring(svg)


def test_build_is_deterministic_and_matches_disk(animated: dict[str, str]) -> None:
    assert render_mobile_projects.outputs(static=False) == animated
    for filename, svg in animated.items():
        assert (ROOT / "cards" / filename).read_text(encoding="utf-8") == svg


def test_static_cli_matches_the_builder(tmp_path: Path, static: dict[str, str]) -> None:
    subprocess.run(
        [sys.executable, str(SCRIPTS / "render_mobile_projects.py"), "--out-dir", str(tmp_path)],
        check=True,
        env=dict(os.environ, STATIC="1"),
        capture_output=True,
        text=True,
    )
    for filename, svg in static.items():
        assert (tmp_path / filename).read_text(encoding="utf-8") == svg
