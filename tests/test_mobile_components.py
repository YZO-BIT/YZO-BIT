"""Contract checks for the five responsive mobile editorial components.

The mobile variants share the desktop copy and contribution data, but use
purpose-built vertical layouts. These tests pin the source parity, effective
mobile typography, animation fallbacks, deterministic output and preservation
of every approved desktop SVG.
"""

from __future__ import annotations

import hashlib
import math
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
import render_activity  # noqa: E402
import render_heatmap  # noqa: E402
import render_hero  # noqa: E402
import render_mobile  # noqa: E402
import render_mobile_achievements  # noqa: E402
import render_mobile_activity  # noqa: E402
import render_mobile_heatmap  # noqa: E402
import render_mobile_hero  # noqa: E402
import render_mobile_skills  # noqa: E402
import render_skills  # noqa: E402

pytestmark = pytest.mark.visual

SVG_NS = "{http://www.w3.org/2000/svg}"

DESKTOP_HASHES = {
    "cards/achievements.svg": "65E2CC066E9F7EBF09BDBE7C02040BC08249D341CA3A3B088FCEE864EE658514",
    "cards/contribution-ieee-web.svg": "2F4B024307E0A06E7260440F315BEA183EB91354CB9692FD26B27B838B40EC4D",
    "cards/contribution-memsim.svg": "E5B4DF7428A575672DE7CEFD5C3E599D27AAAED687B482A0DB52E39ED8EE0755",
    "cards/contribution-saarthi.svg": "6F79348154F148751B3B06C7544DDD8A35DE38298D00A1B0EA90C5C81C85FE05",
    "cards/contributions-heading.svg": "0674A8969A6D9F81E921B18176F41BB7C6A4B6CC3B5FA8DD099450FC24B65BCB",
    "cards/hero.svg": "05D48B90E7289E13D295DE9C0D75567B961D4732FF2E90E74FC98FE4413E5524",
    "cards/project-device-fault-detection.svg": "1BE9DD6A6D797FF74AFCD731942DAF3606A3DF0196323681D92A7E7C40D28BB3",
    "cards/projects-heading.svg": "3C23411EC94936CD5AA188AE60FC75C63F0D43894B6EF41ACCC3E785075ADDE6",
    "cards/project-mini-cache.svg": "CAD4B30FE4C7154C0D9EE4D82312DFA4831707042E11D72CB3B9CB6D7A8A0AFB",
    "cards/project-smartslot.svg": "6C76CB4E3D246C680E70B3DD8180FC12062319F1E2F643DD2BD0B84DC6548377",
    "cards/skills.svg": "8DF8B321C4DC451E15D6032F27EA87D512FECD1CAA3A5CE5861028B226C2BC91",
}

MOBILE_FILES = {
    "hero": ROOT / "cards" / "hero-mobile.svg",
    "heatmap": ROOT / "cards" / "heatmap-mobile.svg",
    "activity": ROOT / "cards" / "activity-mobile.svg",
    "achievements": ROOT / "cards" / "achievements-mobile.svg",
    "skills": ROOT / "cards" / "skills-mobile.svg",
}

FROZEN_MOBILE_SHA256 = {
    "heatmap": "41A28DC305AE66703558ECB725522E0664F90A5FA7C1671A174E6E463CBC6D6E",
    "activity": "DC635F569D0BFD7268BDCEAEF7513ADC24DC96D15F1440E14516DFD1B3F711F3",
}

MINIMUM_EFFECTIVE = {
    "major": 20.0,
    "card-heading": 18.0,
    "body": 12.0,
    "metadata": 11.0,
    "chart-label": 11.0,
    "achievement-result": 28.0,
}

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}


@pytest.fixture(scope="module")
def dataset() -> dict:
    data, issues = render_heatmap.load_dataset(
        ROOT / "tests" / "fixtures" / "contributions.json"
    )
    assert issues == []
    return data


@pytest.fixture(scope="module")
def portrait_rows() -> list[str]:
    return render_hero.load_rows(ROOT / "data" / "portrait-ascii.txt")


@pytest.fixture(scope="module")
def animated(dataset: dict, portrait_rows: list[str]) -> dict[str, str]:
    return {
        "hero": render_mobile_hero.build_mobile_hero(portrait_rows),
        "heatmap": render_mobile_heatmap.build_mobile_heatmap_svg(dataset),
        "activity": render_mobile_activity.build_mobile_activity_svg(dataset),
        "achievements": render_mobile_achievements.build_mobile_achievements_svg(),
        "skills": render_mobile_skills.build_mobile_skills_svg(),
    }


@pytest.fixture(scope="module")
def static(dataset: dict, portrait_rows: list[str]) -> dict[str, str]:
    return {
        "hero": render_mobile_hero.build_mobile_hero(portrait_rows, static=True),
        "heatmap": render_mobile_heatmap.build_mobile_heatmap_svg(dataset, static=True),
        "activity": render_mobile_activity.build_mobile_activity_svg(dataset, static=True),
        "achievements": render_mobile_achievements.build_mobile_achievements_svg(static=True),
        "skills": render_mobile_skills.build_mobile_skills_svg(static=True),
    }


def _text(element: ET.Element) -> str:
    return "".join(element.itertext())


def _normalise(value: str) -> str:
    return " ".join(value.replace("\u00a0", " ").split())


def _font_for(element: ET.Element) -> TTFont:
    family = (element.get("font-family") or "Geist").split(",")[0]
    style = element.get("font-style") or "normal"
    return TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])


def _ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    """Tight bounds for plain text and single-row tspan compositions."""
    font = _font_for(element)
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    origin = float(element.get("x", "0"))
    baseline = float(element.get("y", "0"))
    scale = float(element.get("font-size", "0")) / font["head"].unitsPerEm
    track = float(element.get("letter-spacing", "0"))
    anchor = element.get("text-anchor", "start")
    text = _text(element)
    boxes: list[tuple[float, float, float, float]] = []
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
    if not boxes:
        return (origin, baseline, origin, baseline)
    left = min(box[0] for box in boxes)
    right = max(box[2] for box in boxes)
    if anchor == "middle":
        shift = (pen_x - track) / 2
        left -= shift
        right -= shift
    elif anchor == "end":
        left -= pen_x - track
        right -= pen_x - track
    return (left, min(box[1] for box in boxes), right, max(box[3] for box in boxes))


def _relative_luminance(colour: str) -> float:
    def channel(value: int) -> float:
        srgb = value / 255
        return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4

    red, green, blue = (int(colour[index : index + 2], 16) for index in (1, 3, 5))
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def _contrast(foreground: str, background: str) -> float:
    first = _relative_luminance(foreground)
    second = _relative_luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def _desktop_card_claims() -> list[tuple[str, str, str, str]]:
    root = ET.fromstring((ROOT / "cards" / "achievements.svg").read_text(encoding="utf-8"))
    claims = []
    for group in root.iter(f"{SVG_NS}g"):
        if group.get("class") != "card":
            continue
        texts = list(group.iter(f"{SVG_NS}text"))
        claims.append(
            (
                _text(texts[0]),
                _normalise(_text(texts[1])),
                _text(texts[2]),
                _normalise(" ".join(_text(item) for item in texts[3:])),
            )
        )
    return claims


def _mobile_card_claims() -> list[tuple[str, str, str, str]]:
    root = ET.fromstring(
        MOBILE_FILES["achievements"].read_text(encoding="utf-8")
    )
    claims = []
    for group in root.iter(f"{SVG_NS}g"):
        if group.get("class") != "card":
            continue
        by_class = {
            semantic: [
                _normalise(_text(element))
                for element in group.iter(f"{SVG_NS}text")
                if element.get("class") == semantic
            ]
            for semantic in ("metadata", "achievement-result", "card-heading", "body")
        }
        claims.append(
            (
                by_class["metadata"][0],
                "".join(by_class["achievement-result"]),
                " ".join(by_class["card-heading"]),
                " ".join(by_class["body"]),
            )
        )
    return claims


@pytest.mark.static
def test_all_approved_static_desktop_svgs_remain_byte_identical() -> None:
    for relative, expected in DESKTOP_HASHES.items():
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest().upper()
        assert actual == expected, relative


def test_mobile_files_are_valid_standalone_svgs(animated: dict[str, str]) -> None:
    for name, path in MOBILE_FILES.items():
        assert path.is_file(), name
        root = ET.fromstring(animated[name])
        assert root.tag == f"{SVG_NS}svg"
        assert root.get("role") == "img"
        assert root.get("viewBox")
        assert root.find(f"{SVG_NS}title") is not None
        assert root.find(f"{SVG_NS}desc") is not None or name == "hero"
        assert animated[name].count("@font-face{") == 4
        assert "src:url(data:font/woff;base64," in animated[name]


def test_mobile_svgs_have_no_scripts_or_external_requests(
    animated: dict[str, str],
) -> None:
    for name, svg in animated.items():
        lowered = svg.lower()
        assert "<script" not in lowered, name
        assert "https://" not in lowered, name
        assert "http://" not in lowered.replace(
            "http://www.w3.org/2000/svg", ""
        ), name
        assert "@import" not in lowered, name


def test_mobile_hero_has_no_orphaned_accent_marker(animated: dict[str, str]) -> None:
    rects = list(ET.fromstring(animated["hero"]).iter(f"{SVG_NS}rect"))
    assert len(rects) == 1
    assert rects[0].get("width") == "440" and rects[0].get("height") == "690"
    assert 'rx="1"' not in animated["hero"]
    assert "TECHNICAL HEAD" not in animated["hero"]


def test_hero_reuses_the_exact_approved_portrait_rows(
    animated: dict[str, str], portrait_rows: list[str]
) -> None:
    desktop = ET.fromstring((ROOT / "cards" / "hero.svg").read_text(encoding="utf-8"))
    mobile = ET.fromstring(animated["hero"])
    desktop_rows = [
        _text(element).replace("\u00a0", " ")
        for element in desktop.iter(f"{SVG_NS}text")
        if element.get("textLength")
    ]
    mobile_rows = [
        _text(element).replace("\u00a0", " ")
        for element in mobile.iter(f"{SVG_NS}text")
        if element.get("textLength")
    ]
    assert mobile_rows == desktop_rows == portrait_rows
    assert len(mobile_rows) == 85


def test_heatmap_preserves_every_real_daily_cell(
    animated: dict[str, str], dataset: dict
) -> None:
    desktop = ET.fromstring(render_heatmap.build_heatmap_svg(dataset))
    mobile = ET.fromstring(animated["heatmap"])

    def titles(root: ET.Element) -> list[str]:
        return [
            rect.find(f"{SVG_NS}title").text
            for rect in root.iter(f"{SVG_NS}rect")
            if rect.find(f"{SVG_NS}title") is not None
            and "contribution" in rect.find(f"{SVG_NS}title").text
        ]

    assert len(titles(mobile)) == len(dataset["days"])
    assert titles(mobile) == titles(desktop)


def test_activity_chart_and_statistics_reconcile_with_daily_data(
    animated: dict[str, str], dataset: dict
) -> None:
    stats = render_activity.compute_stats(dataset["days"])
    desktop = ET.fromstring(render_activity.build_activity_svg(dataset))
    mobile = ET.fromstring(animated["activity"])

    def bar_titles(root: ET.Element) -> list[str]:
        return [
            rect.find(f"{SVG_NS}title").text
            for rect in root.iter(f"{SVG_NS}rect")
            if rect.find(f"{SVG_NS}title") is not None
            and "contributions" in rect.find(f"{SVG_NS}title").text
        ]

    assert bar_titles(mobile) == bar_titles(desktop)
    rendered = _normalise(" ".join(_text(item) for item in mobile.iter(f"{SVG_NS}text")))
    assert str(stats["total"]) in rendered
    assert str(stats["active_days"]) in rendered
    assert str(stats["longest_streak"]) in rendered
    assert str(stats["current_streak"]) in rendered
    assert str(stats["busiest_day_count"]) in rendered
    assert stats["busiest_day"].strftime("%b").upper() in rendered


def test_achievement_claims_order_and_colours_match_desktop(
    animated: dict[str, str],
) -> None:
    assert _mobile_card_claims() == _desktop_card_claims()
    desktop = ET.fromstring((ROOT / "cards" / "achievements.svg").read_text(encoding="utf-8"))
    mobile = ET.fromstring(animated["achievements"])
    desktop_fills = [
        group.find(f"{SVG_NS}rect").get("fill")
        for group in desktop.iter(f"{SVG_NS}g")
        if group.get("class") == "card"
    ]
    mobile_fills = [
        group.find(f"{SVG_NS}rect").get("fill")
        for group in mobile.iter(f"{SVG_NS}g")
        if group.get("class") == "card"
    ]
    assert mobile_fills == desktop_fills == [
        "#304ffe",
        "#f03830",
        "#ffc928",
        "#d3e7d4",
    ]


def test_achievement_cards_are_a_single_vertical_stack(
    animated: dict[str, str],
) -> None:
    root = ET.fromstring(animated["achievements"])
    cards = [
        group
        for group in root.iter(f"{SVG_NS}g")
        if group.get("class") == "card"
    ]
    positions = []
    for group in cards:
        surface = group.find(f"{SVG_NS}rect")
        positions.append(
            (float(surface.get("x")), float(surface.get("y")))
        )
        assert surface.get("width") == "392"
        assert surface.get("height") == "244"
    assert len(positions) == 4
    assert {x for x, _y in positions} == {24.0}
    assert positions[1][1] - positions[0][1] == 260
    assert positions[2][1] - positions[1][1] == 260
    assert positions[3][1] - positions[2][1] == 260


def test_activity_chart_uses_the_mobile_width_and_stats_follow_it(
    animated: dict[str, str],
) -> None:
    root = ET.fromstring(animated["activity"])
    bars = [
        rect
        for rect in root.iter(f"{SVG_NS}rect")
        if rect.find(f"{SVG_NS}title") is not None
        and "contributions" in rect.find(f"{SVG_NS}title").text
    ]
    assert bars
    assert min(float(rect.get("x")) for rect in bars) >= 24
    assert max(float(rect.get("x")) + float(rect.get("width")) for rect in bars) <= 416
    stats_heading = next(
        element
        for element in root.iter(f"{SVG_NS}text")
        if "SNAPSHOT STATISTICS" in _text(element)
    )
    assert float(stats_heading.get("y")) > max(
        float(rect.get("y")) + float(rect.get("height")) for rect in bars
    )


def test_skill_classifications_and_entries_match_desktop(
    animated: dict[str, str],
) -> None:
    desktop = ET.fromstring((ROOT / "cards" / "skills.svg").read_text(encoding="utf-8"))
    mobile = ET.fromstring(animated["skills"])

    def categories(root: ET.Element) -> list[tuple[str, list[str]]]:
        parsed = []
        for group in root.iter(f"{SVG_NS}g"):
            if group.get("class") != "category":
                continue
            texts = list(group.iter(f"{SVG_NS}text"))
            label = _text(texts[0])
            skills = []
            for line in texts[1:]:
                skills.extend(_text(line).split(render_skills.SEPARATOR))
            parsed.append((label, skills))
        return parsed

    desktop_cats = categories(desktop)
    mobile_cats = categories(mobile)
    assert mobile_cats == desktop_cats
    assert [label for label, _ in desktop_cats] == [
        "PROGRAMMING",
        "AI & MACHINE LEARNING",
        "WEB DEVELOPMENT",
        "CORE AREAS",
        "OPERATING SYSTEMS",
        "DATABASES",
        "TOOLS & PLATFORMS",
    ]
    all_skills = [s for _label, skills in desktop_cats for s in skills]
    assert len(all_skills) == 68
    assert len(set(all_skills)) == 68
    # skills requested for the toolkit expansion
    for required in [
        "Python", "C", "C++", "Java", "JavaScript", "TypeScript", "HTML", "CSS", "SQL",
        "Machine Learning", "Deep Learning", "NLP", "Computer Vision",
        "Reinforcement Learning", "Generative AI", "LLMs", "Prompt Engineering",
        "PyTorch", "Scikit-learn", "Pandas", "NumPy", "OpenCV",
        "React", "React Native", "Next.js", "Node.js", "Express.js", "Flask",
        "Django", "FastAPI", "Spring Boot", "REST APIs",
        "Data Structures & Algorithms", "DBMS", "Software Development",
        "Data Analytics", "Testing", "JWT", "RBAC", "API Integration",
        "Windows", "Linux (Ubuntu)",
        "MySQL", "PostgreSQL", "MongoDB", "Neo4j", "Oracle Database", "Firebase",
        "Git", "GitHub", "VS Code", "Cisco Packet Tracer", "Google Workspace",
        "Microsoft Office", "Canva", "Cloudinary", "Vercel",
    ]:
        assert required in all_skills, required
    # previously approved skills preserved without duplication
    for extra in [
        "TensorFlow", "XGBoost", "TF-IDF", "ARIMA/SARIMA", "OOP", "Database design",
        "Low-latency system design", "Agile/Scrum", "Docker", "Postman", "CMake",
    ]:
        assert all_skills.count(extra) == 1, extra
    assert "CORE STACK" in _text(mobile)
    assert "C/C++, Python, TypeScript, Java" in _text(mobile)


@pytest.mark.parametrize("viewport", (375, 430))
def test_effective_mobile_typography_meets_acceptance_targets(
    animated: dict[str, str], viewport: int
) -> None:
    content_width = viewport - 32
    scale = content_width / render_mobile_hero.WIDTH
    for name, svg in animated.items():
        root = ET.fromstring(svg)
        for element in root.iter(f"{SVG_NS}text"):
            semantic = element.get("class")
            if semantic not in MINIMUM_EFFECTIVE:
                continue
            effective = float(element.get("font-size", "0")) * scale
            assert effective >= MINIMUM_EFFECTIVE[semantic] - 0.01, (
                name,
                semantic,
                effective,
                element.get("font-size"),
            )


def test_mobile_text_stays_inside_each_canvas(animated: dict[str, str]) -> None:
    for name, svg in animated.items():
        root = ET.fromstring(svg)
        width = float(root.get("width"))
        height = float(root.get("height"))
        for element in root.iter(f"{SVG_NS}text"):
            if element.get("textLength"):
                continue
            left, top, right, bottom = _ink_bounds(element)
            assert left >= -1, (name, element.get("class"), _text(element))
            assert right <= width + 1, (name, element.get("class"), _text(element))
            assert top >= -1, (name, element.get("class"), _text(element))
            assert bottom <= height + 1, (name, element.get("class"), _text(element))


def test_mobile_contrast_meets_wcag_aa(animated: dict[str, str]) -> None:
    paper = "#f1f1ed"
    for name, svg in animated.items():
        root = ET.fromstring(svg)
        for group in root.iter(f"{SVG_NS}g"):
            surface = group.find(f"{SVG_NS}rect")
            if group.get("class") == "card":
                background = surface.get("fill", paper)
            else:
                background = paper
            for element in group.iter(f"{SVG_NS}text"):
                foreground = element.get("fill", "#111111")
                ratio = _contrast(foreground, background)
                assert ratio >= 4.5, (name, foreground, background, ratio)


def test_animated_builds_are_one_shot_and_reduced_motion_safe(
    animated: dict[str, str],
) -> None:
    for name, svg in animated.items():
        assert "@keyframes" in svg, name
        assert "@media (prefers-reduced-motion: reduce)" in svg, name
        assert "animation:none!important" in svg, name
        assert "infinite" not in svg, name
        assert "alternate" not in svg, name


def test_animations_complete_in_bounded_time_from_a_visible_final_state(
    animated: dict[str, str],
) -> None:
    expected = {
        "hero": (2.42, 0.36, 2.78),
        "heatmap": (1.64, 0.30, 1.94),
        "activity": (1.26, 0.50, 1.76),
        "achievements": (0.62, 0.40, 1.02),
        "skills": (0.94, 0.42, 1.36),
    }
    for name, (span, duration, total) in expected.items():
        svg = animated[name]
        delays = [float(value) for value in re.findall(r"animation-delay:([\d.]+)s", svg)]
        assert delays, name
        assert max(delays) == pytest.approx(span), name
        assert f"{duration:.2f}s" in svg, name
        assert max(delays) + duration == pytest.approx(total), name
        assert "opacity:1" in svg, name


def test_static_builds_contain_no_animation(static: dict[str, str]) -> None:
    for name, svg in static.items():
        assert "animation" not in svg.lower(), name
        assert "@keyframes" not in svg, name


def test_mobile_builds_are_deterministic(animated: dict[str, str]) -> None:
    current_builds = render_mobile.build_all()
    for name in ("hero", "achievements", "skills"):
        assert current_builds[name] == animated[name]
        assert MOBILE_FILES[name].read_text(encoding="utf-8") == animated[name]
    for name, expected in FROZEN_MOBILE_SHA256.items():
        digest = hashlib.sha256(animated[name].encode("utf-8")).hexdigest().upper()
        assert digest == expected, name


def test_static_cli_output_matches_static_builders(
    static: dict[str, str], tmp_path: Path
) -> None:
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "render_mobile.py"),
            "--out-dir",
            str(tmp_path),
            "--input",
            str(ROOT / "tests" / "fixtures" / "contributions.json"),
            "--static",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    for name, svg in static.items():
        path = tmp_path / f"{name}-mobile.svg"
        assert path.read_text(encoding="utf-8") == svg
