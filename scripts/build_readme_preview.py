#!/usr/bin/env python3
"""Build a local preview of the production README.

The preview renders the *actual* README.md markup inside a container that
mimics the GitHub markdown rules verified against github.com's live
stylesheet:

  * ``.markdown-body img { box-sizing: content-box; max-width: 100% }``
    -> images never exceed the content column and shrink on narrow screens.
  * ``.markdown-body p, ... details { margin-top: 0; margin-bottom: 16px }``
    -> block spacing of 16px.
  * ``align="center"`` blocks are centred, images stay inline and wrap.

The container width defaults to 896px, the usual GitHub README column. It is
an emulation assumption, not a measured GitHub value; pass
``--container-width`` to change it.

Usage:
    python scripts/build_readme_preview.py [--out previews/readme-preview.html]
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
DEFAULT_OUT = ROOT / "previews" / "readme-preview.html"

CONTAINER_WIDTH = 896
BODY_FONT = (
    '-apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, '
    "Arial, sans-serif"
)

CSS = f"""
:root {{
  --page: #ffffff;
  --text: #1f2328;
  --muted: #59636e;
  --border: #d1d9e0;
  --link: #0969da;
  --surface: #f6f8fa;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --page: #0d1117;
    --text: #e6edf3;
    --muted: #9198a1;
    --border: #3d444d;
    --link: #4493f8;
    --surface: #161b22;
  }}
}}
/* Screenshot mode pins the host page independently of the operating system. */
html[data-preview-theme="light"] {{
  color-scheme: light;
  --page: #ffffff;
  --text: #1f2328;
  --muted: #59636e;
  --border: #d1d9e0;
  --link: #0969da;
  --surface: #f6f8fa;
}}
html[data-preview-theme="dark"] {{
  color-scheme: dark;
  --page: #0d1117;
  --text: #e6edf3;
  --muted: #9198a1;
  --border: #3d444d;
  --link: #4493f8;
  --surface: #161b22;
}}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: var(--page); }}
body {{
  color: var(--text);
  font-family: {BODY_FONT};
  font-size: 16px;
  line-height: 1.5;
}}
.markdown-body {{
  max-width: {CONTAINER_WIDTH}px;
  margin: 0 auto;
  padding: 32px 16px 48px;
  overflow-wrap: break-word;
}}
.markdown-body p {{
  margin-top: 0;
  margin-bottom: 16px;
}}
.markdown-body p[align="center"] {{ text-align: center; }}
.markdown-body img {{
  box-sizing: content-box;
  max-width: 100%;
}}
.markdown-body a {{ color: var(--link); text-decoration: none; }}
.markdown-body a:hover {{ text-decoration: underline; }}
.markdown-body details {{
  margin-top: 0;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--border);
  padding-bottom: 8px;
}}
.markdown-body summary {{
  cursor: pointer;
  font-weight: 600;
}}
.markdown-body details ul {{ margin: 12px 0 0; padding-left: 24px; }}
.markdown-body details li {{ margin-bottom: 8px; }}
.markdown-body strong {{ font-weight: 600; }}
"""


def readme_body(markdown: str) -> str:
    """Return the README markup with repository-relative paths rebased."""
    body = re.sub(r"^\s*<!--.*?-->\s*", "", markdown, count=1, flags=re.S)
    body = body.replace('src="./cards/', 'src="../cards/')
    body = body.replace('srcset="./cards/', 'srcset="../cards/')
    return body.strip()


def build(
    markdown: str,
    container_width: int = CONTAINER_WIDTH,
    theme: str = "light",
) -> str:
    css = CSS.replace(f"{CONTAINER_WIDTH}px", f"{container_width}px")
    body = readme_body(markdown)
    return (
        "<!doctype html>\n"
        f'<html lang="en" data-preview-theme="{theme}">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>README preview</title>\n"
        f"<style>{css}</style>\n"
        "</head>\n<body>\n"
        '<article class="markdown-body">\n'
        f"{body}\n"
        "</article>\n"
        "</body>\n</html>\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--container-width", type=int, default=CONTAINER_WIDTH)
    parser.add_argument(
        "--theme",
        choices=("light", "dark"),
        default="light",
        help="Pin the preview host page to a colour scheme.",
    )
    args = parser.parse_args()

    html = build(
        README.read_text(encoding="utf-8"),
        container_width=args.container_width,
        theme=args.theme,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"wrote {args.out} ({len(html.encode('utf-8')) // 1024} KB)")


if __name__ == "__main__":
    main()
