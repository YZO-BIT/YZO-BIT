"""Focused checks for the production README integration.

The README is the only file changed in this phase. These tests pin the
section order, the card inventory, the approved repository and contribution
links, the verified contact footer, accessibility affordances and the
GitHub-compatible constraints (no scripts, styles or inline styling, no
absolute paths, no legacy terminal references and no reference-owner content).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import pytest
from PIL import Image

pytestmark = pytest.mark.visual

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
README = ROOT / "README.md"

FULL_WIDTH_CARDS = (
    "./cards/hero.svg",
    "./cards/heatmap.svg",
    "./cards/activity.svg",
    "./cards/achievements.svg",
    "./cards/skills.svg",
)

MOBILE_COMPONENTS = {
    "./cards/hero.svg": "./cards/hero-mobile.svg",
    "./cards/heatmap.svg": "./cards/heatmap-mobile.svg",
    "./cards/activity.svg": "./cards/activity-mobile.svg",
    "./cards/achievements.svg": "./cards/achievements-mobile.svg",
    "./cards/skills.svg": "./cards/skills-mobile.svg",
}

PROJECT_LINKS = (
    ("https://github.com/YZO-BIT/SmartSlot", "./cards/project-smartslot.svg"),
    (
        "https://github.com/YZO-BIT/Ml-Alrieeena",
        "./cards/project-device-fault-detection.svg",
    ),
    ("https://github.com/YZO-BIT/mini-cache", "./cards/project-mini-cache.svg"),
)

CONTRIBUTION_LINKS = (
    (
        "https://github.com/abhinavv-codes/MemSim/commit/"
        "fc7b1f15eed3b5f50c36085bc72cbd5c278c972f",
        "./cards/contribution-memsim.svg",
    ),
    (
        "https://github.com/IEEE-Student-Branch-GEHU/SAARTHI-26",
        "./cards/contribution-saarthi.svg",
    ),
    (
        "https://github.com/IEEE-Student-Branch-GEHU/ieee.web/pull/90",
        "./cards/contribution-ieee-web.svg",
    ),
)

CONTACT_LINKS = (
    ("https://github.com/YZO-BIT", "GitHub"),
    ("https://x.com/YZO_BIT", "X"),
    ("https://www.instagram.com/yash_gudiyal/", "Instagram"),
    ("mailto:yashgudiyal2028@gmail.com", "Email"),
)

REQUIRED_ORDER = (
    *FULL_WIDTH_CARDS,
    "./cards/projects-heading.svg",
    "./cards/project-smartslot.svg",
    "./cards/project-device-fault-detection.svg",
    "./cards/project-mini-cache.svg",
    "./cards/contributions-heading.svg",
    "./cards/contribution-memsim.svg",
    "./cards/contribution-saarthi.svg",
    "./cards/contribution-ieee-web.svg",
)

GENERIC_ALT_WORDS = {"image", "picture", "svg", "graphic", "card", "logo", "icon"}


class _Document(HTMLParser):
    """Minimal collector for the README's raw HTML blocks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.imgs: list[dict[str, str]] = []
        self.sources: list[dict[str, str]] = []
        self.pictures: list[dict[str, object]] = []
        self.links: list[dict[str, object]] = []
        self.paragraphs: list[dict[str, object]] = []
        self.tags: list[str] = []
        self.text: list[str] = []
        self._stack: list[dict[str, object]] = []
        self._picture: dict[str, object] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: (value or "") for key, value in attrs}
        self.tags.append(tag)
        if tag == "p":
            self.paragraphs.append({"attrs": attributes, "imgs": []})
        if tag == "picture":
            self._picture = {"attrs": attributes, "sources": [], "imgs": []}
            self.pictures.append(self._picture)
        if tag == "source":
            self.sources.append(attributes)
            if self._picture is not None:
                self._picture["sources"].append(attributes)  # type: ignore[union-attr]
        if tag == "img":
            self.imgs.append(attributes)
            if self.paragraphs:
                self.paragraphs[-1]["imgs"].append(attributes)  # type: ignore[union-attr]
            if self._picture is not None:
                self._picture["imgs"].append(attributes)  # type: ignore[union-attr]
        if tag == "a":
            record: dict[str, object] = {
                "href": attributes.get("href", ""),
                "attrs": attributes,
                "text": [],
                "imgs": [],
            }
            self.links.append(record)
            self._stack.append(record)
        elif self._stack and tag == "img":
            self._stack[-1]["imgs"].append(attributes)  # type: ignore[index]

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "picture":
            self._picture = None
        if tag == "a" and self._stack:
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        for record in self._stack:
            record["text"].append(data)  # type: ignore[index]

    @property
    def link_texts(self) -> list[str]:
        return [" ".join(str(part) for part in rec["text"]).strip() for rec in self.links]  # type: ignore[index]


@pytest.fixture(scope="module")
def readme_text() -> str:
    return README.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def document(readme_text: str) -> _Document:
    parser = _Document()
    parser.feed(readme_text)
    return parser


def _chrome_executable() -> Path | None:
    candidates = []
    configured = os.environ.get("CHROME_PATH")
    if configured:
        candidates.append(Path(configured))
    candidates.extend(
        (
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
            Path("/usr/bin/google-chrome"),
            Path("/usr/bin/chromium"),
        )
    )
    return next((path for path in candidates if path.is_file()), None)


def _browser_probe(
    preview_html: str, width: int, tmp_path: Path
) -> dict:
    """Run the production preview in Chrome and return layout/source metrics."""
    chrome = _chrome_executable()
    if chrome is None:
        pytest.fail("Chrome is not available for responsive browser checks")
    try:
        from websockets.sync.client import connect
    except ImportError:
        pytest.fail("websockets is not available for responsive browser checks")

    preview_path = tmp_path / f"preview-{width}.html"
    preview_path.write_text(preview_html, encoding="utf-8")
    profile = tmp_path / f"chrome-profile-{width}"
    with socket.socket() as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        port = port_socket.getsockname()[1]

    process = subprocess.Popen(
        [
            str(chrome),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    def cdp(websocket, command_id: int, method: str, params: dict) -> dict:
        websocket.send(
            json.dumps({"id": command_id, "method": method, "params": params})
        )
        while True:
            message = json.loads(websocket.recv())
            if message.get("id") != command_id:
                continue
            if "error" in message:
                raise RuntimeError(message["error"])
            return message.get("result", {})

    try:
        deadline = time.time() + 15
        targets = []
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/json/list", timeout=1
                ) as response:
                    targets = json.loads(response.read().decode("utf-8"))
                break
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.1)
        page = next((target for target in targets if target.get("type") == "page"), None)
        assert page is not None, "Chrome did not expose a page target"

        with connect(page["webSocketDebuggerUrl"], open_timeout=10) as websocket:
            cdp(websocket, 1, "Page.enable", {})
            cdp(
                websocket,
                2,
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": width,
                    "height": 900,
                    "deviceScaleFactor": 1,
                    "mobile": False,
                },
            )
            cdp(
                websocket,
                3,
                "Emulation.setEmulatedMedia",
                {
                    "features": [
                        {"name": "prefers-color-scheme", "value": "light"},
                        {"name": "prefers-reduced-motion", "value": "no-preference"},
                    ]
                },
            )
            cdp(
                websocket,
                4,
                "Page.navigate",
                {"url": preview_path.resolve().as_uri()},
            )
            deadline = time.time() + 15
            while time.time() < deadline:
                result = cdp(
                    websocket,
                    5,
                    "Runtime.evaluate",
                    {"expression": "document.readyState", "returnByValue": True},
                )
                if result.get("result", {}).get("value") == "complete":
                    break
                time.sleep(0.05)

            expression = """
(async () => {
  const images = Array.from(document.querySelectorAll('.markdown-body picture img'));
  await Promise.all(images.map((image) => image.complete
    ? Promise.resolve()
    : new Promise((resolve) => { image.onload = image.onerror = resolve; })));
  const cardImages = Array.from(document.querySelectorAll('.markdown-body img'))
    .filter((image) => /^(project|contribution)-/.test(
      (image.getAttribute('src') || '').split('/').pop()
    ));
  const hits = [];
  for (const image of cardImages) {
    image.scrollIntoView({ block: 'center', inline: 'center' });
    await new Promise((resolve) => requestAnimationFrame(resolve));
    const rect = image.getBoundingClientRect();
    const href = image.closest('a')?.getAttribute('href') || null;
    const points = [[0.5, 0.5], [0.25, 0.25], [0.75, 0.75]];
    const pointHits = points.map(([px, py]) => {
      const hit = document.elementFromPoint(
        rect.x + rect.width * px,
        rect.y + rect.height * py
      );
      return {
        withinImage: hit === image || Boolean(hit && image.contains(hit)),
        href: hit?.closest?.('a')?.getAttribute('href') || null
      };
    });
    hits.push({
      src: (image.getAttribute('src') || '').split('/').pop(),
      href,
      allClickable: pointHits.every((hit) => hit.withinImage && hit.href === href)
    });
  }
  window.scrollTo(0, 0);
  return {
    innerWidth: window.innerWidth,
    currentSources: images.map((image) => (image.currentSrc || '').split('/').pop()),
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
    hits
  };
})()
"""
            result = cdp(
                websocket,
                6,
                "Runtime.evaluate",
                {
                    "expression": expression,
                    "awaitPromise": True,
                    "returnByValue": True,
                },
            )
            return result["result"]["value"]
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


# --- structure ------------------------------------------------------------


def test_readme_uses_the_light_editorial_components(
    readme_text: str,
) -> None:
    for path in REQUIRED_ORDER:
        assert readme_text.count(path) == 1, path


def test_section_order_matches_the_approved_sequence(readme_text: str) -> None:
    positions = [readme_text.index(path) for path in REQUIRED_ORDER]
    assert positions == sorted(positions)


def test_section_headings_and_card_rows_are_left_aligned(document: _Document) -> None:
    left_aligned_sources = (
        "./cards/projects-heading.svg",
        "./cards/project-smartslot.svg",
        "./cards/project-device-fault-detection.svg",
        "./cards/contributions-heading.svg",
        "./cards/contribution-memsim.svg",
        "./cards/contribution-saarthi.svg",
        "./cards/contribution-ieee-web.svg",
    )
    for src in left_aligned_sources:
        paragraph = next(
            paragraph
            for paragraph in document.paragraphs
            if any(image["src"] == src for image in paragraph["imgs"])  # type: ignore[union-attr]
        )
        assert paragraph["attrs"].get("align") == "left", src  # type: ignore[union-attr]

    for src in FULL_WIDTH_CARDS:
        paragraph = next(
            paragraph
            for paragraph in document.paragraphs
            if any(image["src"] == src for image in paragraph["imgs"])  # type: ignore[union-attr]
        )
        assert paragraph["attrs"].get("align") == "center", src  # type: ignore[union-attr]


def test_full_width_components_use_mobile_picture_sources(
    document: _Document,
) -> None:
    # Top-level full-width components + project cards (which also use picture/srcset).
    picture_srcs = [img["src"] for picture in document.pictures for img in picture["imgs"]]
    for src in FULL_WIDTH_CARDS:
        assert picture_srcs.count(src) == 1, src
    # Project cards also have mobile variants.
    for _, src in PROJECT_LINKS:
        assert picture_srcs.count(src) == 1, src
    assert len(document.sources) == len(FULL_WIDTH_CARDS) + len(PROJECT_LINKS)

    by_source = {
        str(source.get("srcset", "")): source for source in document.sources
    }
    for desktop_src, mobile_src in MOBILE_COMPONENTS.items():
        assert mobile_src in by_source
        source = by_source[mobile_src]
        assert source.get("media") == "(max-width: 767px)"

        picture = next(
            picture
            for picture in document.pictures
            if any(
                source.get("srcset") == mobile_src
                for source in picture["sources"]  # type: ignore[union-attr]
            )
        )
        images = picture["imgs"]
        assert len(images) == 1
        assert images[0].get("src") == desktop_src
        assert images[0].get("alt", "").strip()


def test_mobile_sources_are_relative_and_exist(document: _Document) -> None:
    for source in document.sources:
        srcset = source.get("srcset", "")
        assert srcset.startswith("./cards/"), srcset
        assert (ROOT / srcset.removeprefix("./")).is_file(), srcset


def test_contact_footer_is_the_last_element(readme_text: str) -> None:
    last_card = readme_text.index("./cards/contribution-ieee-web.svg")
    for href, _ in CONTACT_LINKS:
        assert readme_text.index(f'href="{href}"') > last_card


def test_every_referenced_card_exists(readme_text: str) -> None:
    for src in re.findall(r'src="([^"]+)"', readme_text):
        assert src.startswith("./cards/"), src
        assert (ROOT / src.lstrip("./")).is_file(), src


def test_all_approved_cards_are_present_once(readme_text: str) -> None:
    inventory = sorted(path.name for path in (ROOT / "cards").glob("*.svg"))
    for name in inventory:
        assert readme_text.count(f"./cards/{name}") == 1, name


# --- links ----------------------------------------------------------------


def test_exact_project_links(document: _Document) -> None:
    hrefs = [str(link["href"]) for link in document.links]
    for href, src in PROJECT_LINKS:
        assert hrefs.count(href) == 1, href
    for href, src in PROJECT_LINKS:
        link = next(link for link in document.links if link["href"] == href)
        images = link["imgs"]
        assert len(images) == 1
        assert images[0]["src"] == src


def test_exact_contribution_links(document: _Document) -> None:
    hrefs = [str(link["href"]) for link in document.links]
    for href, src in CONTRIBUTION_LINKS:
        assert hrefs.count(href) == 1, href
    for href, src in CONTRIBUTION_LINKS:
        link = next(link for link in document.links if link["href"] == href)
        images = link["imgs"]
        assert len(images) == 1
        assert images[0]["src"] == src


def test_only_verified_contact_links_are_present(document: _Document) -> None:
    hrefs = [str(link["href"]) for link in document.links]
    expected = [href for href, _ in PROJECT_LINKS]
    expected += [href for href, _ in CONTRIBUTION_LINKS]
    expected += [href for href, _ in CONTACT_LINKS]
    assert sorted(hrefs) == sorted(expected)


def test_contact_links_have_readable_labels(document: _Document) -> None:
    for href, label in CONTACT_LINKS:
        link = next(link for link in document.links if link["href"] == href)
        text = " ".join(str(part) for part in link["text"]).strip()
        assert text == label, (href, text)


def test_no_unverified_contact_channels(readme_text: str) -> None:
    lowered = readme_text.lower()
    assert "linkedin" not in lowered
    assert "linkedin.com" not in lowered
    assert "behance" not in lowered
    assert "dribbble" not in lowered
    assert "portfolio" not in lowered
    assert lowered.count("mailto:") == 1
    assert "mailto:yashgudiyal2028@gmail.com" in lowered


# --- accessibility --------------------------------------------------------


def test_every_image_has_meaningful_alt_text(document: _Document) -> None:
    assert len(document.imgs) == 13
    for image in document.imgs:
        alt = image.get("alt", "").strip()
        assert len(alt) >= 24, alt
        words = {word.strip(".,:;()").lower() for word in alt.split()}
        assert words & GENERIC_ALT_WORDS != words, alt
        assert alt.lower() not in {"image", "picture", "svg", "card"}


def test_card_links_have_descriptive_accessible_names(
    document: _Document,
) -> None:
    for link in document.links:
        images = link["imgs"]
        if not images:
            continue
        assert len(images) == 1
        alt = images[0].get("alt", "").strip()
        assert len(alt) >= 24, alt
        text = " ".join(str(part) for part in link["text"]).strip()
        assert text == "", "card links should be named by their image alt text"


def test_card_rows_use_github_safe_explicit_widths(document: _Document) -> None:
    widths = {image["src"]: image.get("width", "") for image in document.imgs}

    top_project_widths = {widths[src] for _, src in PROJECT_LINKS[:2]}
    full_project_widths = {widths[src] for _, src in PROJECT_LINKS[2:]}
    contribution_widths = {widths[src] for _, src in CONTRIBUTION_LINKS}
    assert top_project_widths == {"414"}
    assert full_project_widths == {"844"}
    assert contribution_widths == {"270"}


def test_explicit_widths_produce_the_target_desktop_and_mobile_rows() -> None:
    """Pin the responsive row arithmetic without relying on a browser."""
    project_width = 414
    contribution_width = 270
    separator = 18  # Three non-breaking spaces in GitHub's body font.

    # The emulated GitHub content column is 848px at the 880px breakpoint.
    desktop_content_width = 880 - 32
    assert 2 * project_width + separator <= desktop_content_width
    assert 3 * contribution_width + 2 * separator <= desktop_content_width

    # The full-width mini-cache card is sized to the same right edge as the
    # two-card row above it (828px of cards plus the inline separator).
    full_width = 844
    assert full_width <= desktop_content_width
    assert abs(full_width - (2 * project_width + separator)) <= 4

    # At the 430px breakpoint only 398px remains after the article gutters.
    mobile_content_width = 430 - 32
    assert 2 * project_width + separator > mobile_content_width
    assert 2 * contribution_width + separator > mobile_content_width


def test_alt_text_preserves_the_approved_classifications(
    document: _Document,
) -> None:
    alts = {image["src"]: image.get("alt", "") for image in document.imgs}
    assert "Team project" in alts["./cards/project-smartslot.svg"]
    assert "full-stack systems" in alts["./cards/project-smartslot.svg"].lower()
    assert "Contributed to the backend" in alts["./cards/project-smartslot.svg"]
    assert "HOD approval workflows" in alts["./cards/project-smartslot.svg"]
    device = alts["./cards/project-device-fault-detection.svg"]
    for fact in (
        "47 numerical features",
        "feature engineering",
        "power transformation",
        "robust scaling",
        "variance-based selection",
        "XGBoost",
    ):
        assert fact in device, fact
    mini = alts["./cards/project-mini-cache.svg"]
    assert "mini-cache" in mini
    assert "single-flight" in mini.lower()
    for policy in ("LRU", "LFU", "FIFO"):
        assert policy in mini
    assert "C++17, CMake, Concurrency, Caching" in mini
    assert "not merged" in alts["./cards/contribution-memsim.svg"]
    assert "pull request number 90" in alts["./cards/contribution-ieee-web.svg"]
    assert "Public commit" not in alts["./cards/contribution-saarthi.svg"]


def test_unverified_cross_validation_score_is_not_displayed(readme_text: str) -> None:
    """0.984 only appears in the project's own README; the committed notebook
    stores no output for it and re-running the pipeline gives about 0.9725."""
    for source in (readme_text, (ROOT / "tests" / "fixtures" / "README.md").read_text(encoding="utf-8")):
        assert "0.984" not in source
        assert "F1" not in source
        assert "cross-validation" not in source.lower()


def test_skill_summary_lists_every_toolkit_category(readme_text: str) -> None:
    for expected in (
        "Programming: Python, C, C++, Java, JavaScript, TypeScript, HTML, CSS, SQL.",
        "Operating systems: Windows, Linux (Ubuntu).",
        "Databases: MySQL, PostgreSQL, MongoDB, Neo4j, Oracle Database, Firebase.",
        "Neo4j",
        "Cisco Packet Tracer",
        "Prompt Engineering",
        "Express.js",
    ):
        assert expected in readme_text, expected
    assert "Used in production" not in readme_text
    assert "Strong:" not in readme_text


def test_textual_summary_is_available(readme_text: str) -> None:
    snapshot = json.loads(
        (ROOT / "data" / "contributions.json").read_text(encoding="utf-8")
    )
    assert "<details>" in readme_text
    assert "<summary>Text summary of this profile</summary>" in readme_text
    for fact in (
        "Focused on systems, algorithms and applied machine learning",
        f"{snapshot['total']} contributions",
        "SmartSlot",
        "Device Fault Detection",
        "MemSim",
        "SAARTHI-26",
        "ieee.web",
    ):
        assert fact in readme_text, fact
    assert "Technical Head at IEEE Student Branch GEHU" not in readme_text


# --- github compatibility -------------------------------------------------


def test_no_script_style_or_event_attributes(readme_text: str) -> None:
    lowered = readme_text.lower()
    for banned in (
        "<script",
        "</script",
        "<style",
        "</style",
        "style=",
        "onclick",
        "onload",
        "onerror",
        "<iframe",
        "<link",
        "class=",
        "javascript:",
    ):
        assert banned not in lowered, banned


def test_no_absolute_or_embedded_asset_references(readme_text: str) -> None:
    lowered = readme_text.lower()
    for banned in (
        "c:\\",
        "c:/",
        "file://",
        "data:image",
        "base64",
        "http://",
        "\\\\",
    ):
        assert banned not in lowered, banned


def test_no_legacy_terminal_references(readme_text: str) -> None:
    lowered = readme_text.lower()
    for banned in (
        "contrib-heatmap.svg",
        "yash-ascii.svg",
        "info-card.svg",
        "source-prepped2.png",
        "contributions.sh",
        "neofetch",
        "yash@github",
        "portrait.sh",
        "<h3>",
        "<code>",
        "<table",
        "log-sentinel",
    ):
        assert banned not in lowered, banned


def test_no_reference_owner_content(readme_text: str) -> None:
    lowered = readme_text.lower()
    for banned in (
        "avivashishta",
        "avi vashishta",
        "avi_vashishta29",
        "avivashishta29",
        "linkedin.com/in/avivashishta",
        "instagram.com/avi_vashishta29",
    ):
        assert banned not in lowered, banned


def test_no_unapproved_projects(readme_text: str) -> None:
    lowered = readme_text.lower()
    for banned in (
        "movie ticket",
        "technieeeks",
        "system storage",
        "codeforces",
        "protein",
        "knack",
        "omniroute",
        "agentscope",
        "automaintainer",
        "trinetra",
        "neural nexus",
        "night-owl",
        "quickmeds",
    ):
        assert banned not in lowered, banned


def test_contribution_heading_svg_is_unchanged() -> None:
    digest = hashlib.sha256(
        (ROOT / "cards" / "contributions-heading.svg").read_bytes()
    ).hexdigest().upper()
    assert digest == (
        "0674A8969A6D9F81E921B18176F41BB7C6A4B6CC3B5FA8DD099450FC24B65BCB"
    )


@pytest.mark.network
def test_github_markdown_api_preserves_picture_and_source_markup(
    readme_text: str,
) -> None:
    request = urllib.request.Request(
        "https://api.github.com/markdown",
        data=json.dumps({"text": readme_text, "mode": "gfm"}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "README-responsive-contract-check",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            rendered = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        pytest.fail(f"GitHub Markdown API is unavailable: {exc}")

    assert len(rendered.encode("utf-8")) < 25 * 1024 * 1024
    assert rendered.count("<picture>") == 8
    assert rendered.count("<source") == 8
    assert rendered.count('media="(max-width: 767px)"') == 8
    for mobile_src in MOBILE_COMPONENTS.values():
        assert mobile_src in rendered
    assert "<script" not in rendered.lower()
    assert "<style" not in rendered.lower()


# --- local preview --------------------------------------------------------


def test_preview_html_is_generated_from_the_readme() -> None:
    out = ROOT / "previews" / "readme-preview.html"
    assert out.is_file()
    html = out.read_text(encoding="utf-8")
    for path in REQUIRED_ORDER:
        assert path.replace("./cards/", "../cards/") in html
    for path in MOBILE_COMPONENTS.values():
        assert path.replace("./cards/", "../cards/") in html
    assert "markdown-body" in html
    assert "max-width: 100%" in html


def test_preview_builder_is_deterministic(tmp_path: Path) -> None:
    outputs = []
    for name in ("first.html", "second.html"):
        out = tmp_path / name
        subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "build_readme_preview.py"),
                "--out",
                str(out),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        outputs.append(out.read_bytes())
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize(
    ("width", "mobile"),
    (
        (320, True),
        (375, True),
        (430, True),
        (767, True),
        (768, False),
        (880, False),
        (1440, False),
    ),
)
@pytest.mark.browser
def test_browser_selects_the_correct_component_and_has_no_overflow(
    readme_text: str, tmp_path: Path, width: int, mobile: bool
) -> None:
    preview_path = tmp_path / "responsive-preview.html"
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "build_readme_preview.py"),
            "--out",
            str(preview_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    metrics = _browser_probe(
        preview_path.read_text(encoding="utf-8"), width, tmp_path
    )
    assert metrics["innerWidth"] == width
    expected = [Path(path).name for path in MOBILE_COMPONENTS.values()] if mobile else [Path(path).name for path in FULL_WIDTH_CARDS]
    if mobile:
        expected += [
            "project-smartslot-mobile.svg",
            "project-device-fault-detection-mobile.svg",
            "project-mini-cache-mobile.svg",
        ]
    else:
        expected += [
            "project-smartslot.svg",
            "project-device-fault-detection.svg",
            "project-mini-cache.svg",
        ]
    assert metrics["currentSources"] == expected
    assert metrics["scrollWidth"] <= metrics["clientWidth"]
    assert len(metrics["hits"]) >= 6
    assert all(hit["allClickable"] for hit in metrics["hits"])


def test_preview_builder_can_pin_the_dark_host_theme(tmp_path: Path) -> None:
    out = tmp_path / "readme-preview-dark.html"
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "build_readme_preview.py"),
            "--out",
            str(out),
            "--theme",
            "dark",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    html = out.read_text(encoding="utf-8")
    assert 'data-preview-theme="dark"' in html
    assert 'html[data-preview-theme="dark"]' in html
    assert "--page: #0d1117" in html


@pytest.mark.parametrize(
    ("name", "width"),
    (
        ("readme-desktop-1440.png", 1440),
        ("readme-desktop-880.png", 880),
        ("readme-tablet-768.png", 768),
        ("readme-mobile-430.png", 430),
        ("readme-mobile-375.png", 375),
        ("readme-light.png", 1440),
        ("readme-dark.png", 1440),
    ),
)
def test_readme_previews_exist(name: str, width: int) -> None:
    path = ROOT / "previews" / name
    assert path.is_file(), name
    with Image.open(path) as image:
        assert image.size[0] == width, (name, image.size)
        assert image.size[1] > 1500, (name, image.size)


def test_desktop_previews_match_the_phase_91_visual_baseline() -> None:
    expected = {
        "readme-desktop-1440.png": "F84BCAA974A3CB977F87313F04FB70FC3ADBA868407B87B8194D5D67580E41C2",
        "readme-desktop-880.png": "AC60379765826A9022731C75942959AD2B2D68CDD52164D877B86E6A703CC99E",
        "readme-tablet-768.png": "C11E266B7183840BE3C709CA568994BC329FE3A414CB1418F1B03222DAF0FC8A",
        "readme-light.png": "F84BCAA974A3CB977F87313F04FB70FC3ADBA868407B87B8194D5D67580E41C2",
        "readme-dark.png": "9971DD5B33F64B0F84DE8D53FC0DF6E3A1B7ED607F31F01FDEB6ECB1B71F7C3A",
    }
    for name, digest in expected.items():
        actual = hashlib.sha256(
            (ROOT / "previews" / name).read_bytes()
        ).hexdigest().upper()
        assert actual == digest, name


@pytest.mark.parametrize(
    ("name", "size"),
    (
        ("readme-mobile-320.png", (320, 4911)),
        ("readme-mobile-375.png", (375, 5610)),
        ("readme-mobile-430.png", (430, 6303)),
        ("readme-mobile-767.png", (767, 6999)),
        ("readme-mobile-375-light.png", (375, 5610)),
        ("readme-mobile-375-dark.png", (375, 5610)),
        ("readme-mobile-430-light.png", (430, 6303)),
        ("readme-mobile-430-dark.png", (430, 6303)),
        ("mobile-hero.png", (440, 690)),
        ("mobile-heatmap.png", (440, 310)),
        ("mobile-activity.png", (440, 830)),
        ("mobile-achievements.png", (440, 1122)),
        ("mobile-skills.png", (440, 1322)),
    ),
)
def test_phase_92_mobile_previews_exist(name: str, size: tuple[int, int]) -> None:
    path = ROOT / "previews" / name
    assert path.is_file(), name
    with Image.open(path) as image:
        assert image.size == size, (name, image.size)


def test_mobile_light_and_dark_previews_use_distinct_host_themes() -> None:
    for width in (375, 430):
        light_path = ROOT / "previews" / f"readme-mobile-{width}-light.png"
        dark_path = ROOT / "previews" / f"readme-mobile-{width}-dark.png"
        assert light_path.read_bytes() != dark_path.read_bytes()
        with Image.open(light_path).convert("RGB") as image:
            light_corner = image.getpixel((0, 0))
            assert min(light_corner) > 245, light_corner
        with Image.open(dark_path).convert("RGB") as image:
            dark_corner = image.getpixel((0, 0))
            assert max(dark_corner) < 40, dark_corner


def test_light_and_dark_readme_previews_use_distinct_host_themes() -> None:
    light_path = ROOT / "previews" / "readme-light.png"
    dark_path = ROOT / "previews" / "readme-dark.png"
    assert light_path.read_bytes() != dark_path.read_bytes()

    with Image.open(light_path).convert("RGB") as image:
        light_corner = image.getpixel((0, 0))
        assert min(light_corner) > 245, light_corner
    with Image.open(dark_path).convert("RGB") as image:
        dark_corner = image.getpixel((0, 0))
        assert max(dark_corner) < 40, dark_corner
