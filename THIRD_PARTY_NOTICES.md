# Third-party notices and provenance

This file records third-party material included in this repository. It does
not grant a license for the original profile content, portrait, copy or design,
and it does not assign a repository-wide license.

## Fonts

The profile cards use two font families under the SIL Open Font License,
Version 1.1. The complete license texts are retained in `fonts/`.

| Font | Verified origin and copyright notice | License text |
| --- | --- | --- |
| Instrument Serif (regular and italic) | `Instrument/instrument-serif`, version 1.000 metadata; Copyright 2022 The Instrument Serif Project Authors (https://github.com/Instrument/instrument-serif) | `fonts/OFL-InstrumentSerif.txt` |
| Geist and Geist Mono (regular) | `vercel/geist-font` official 1.8.0 distribution (Geist 1.800, Geist Mono 1.700); Copyright 2024 The Geist Project Authors (https://github.com/vercel/geist-font.git) | `fonts/OFL-Geist-1.8.0.txt` (release-specific 2024 notice) and `fonts/OFL-Geist.txt` (retained upstream `main` text) |

The Geist WOFF version identifiers and copyright metadata match the regular
TTFs in the official `geist-font-1.8.0.zip` release at tag `1.8.0` (commit
`91158e012bdc4abd59fa066d0eae9fc11c2c9f24`). That distribution's `OFL.txt`
carries the 2024 notice above and is retained verbatim as
`fonts/OFL-Geist-1.8.0.txt` (SHA-256
`1781D2806A07D91C4EDF4740B88449FAB7D0EADAD53F7C351B94CD4D4EB8C00F`).
The separately retained `fonts/OFL-Geist.txt` is unchanged and matches upstream
`main` at `d07fbc10040381664adb11ca590ba9402ee1914c`, whose notice says
Copyright 2026 The Geist Project Authors (https://github.com/vercel/geist-font).
The year difference therefore comes from two verified upstream notices, not from
an altered local license. Both texts are included so the distributed subsets
carry the applicable license text from the exact release and from current
upstream.

The Instrument Serif license text matches upstream `main` at
`65c0ef225f386a3c7e87570a4aa9cc0262c2fd81`; the local WOFF metadata carries
the same 2022 notice and version 1.000 identifiers.

The SVG cards embed base64 WOFF subsets of these fonts so the cards remain
standalone. Those subsets are modified Font Software under the same SIL Open
Font License 1.1 and are distributed with the notices and license texts above.
The supplied license files do not declare a Reserved Font Name.

## Portrait and profile content

The portrait source, the prepped portrait, the ASCII rows derived from it, and
the legacy portrait assets are owner-provided material. The same applies to the
profile copy, contact link and other personal content in `README.md` and the
cards. In the Phase 11.2 release review, the owner explicitly approved
publication of the original portrait, processed portrait and derived ASCII
artwork, and approved `yashgudiyal2028@gmail.com` as the public contact email.
These publication approvals do not grant a license for this material.

## Original implementation

The README layout, SVG renderers, preview tooling, tests, refresh pipeline and
publication guards are original implementation work for this repository. No
third-party source code is vendored. A separate reference profile informed the
visual direction only; the implementation and copy here are independent, and
the regression tests reject reference-owner names and legacy terminal content.

## Referenced projects

The profile links to owner projects (SmartSlot and Device Fault Detection) and
to contribution repositories (MemSim, SAARTHI-26 and ieee.web). No source code
from those repositories is copied into this repository. Contribution cards are
limited to verified public history. MemSim is described as a public commit that
is not merged to upstream `main`, and no card claims an open-source license for
that repository.

## Python dependencies

Python packages are not vendored. They are installed from PyPI using the
hash-pinned `requirements/ci.lock` and `requirements/refresh.lock` files. Each
package remains under its own upstream license; the lockfiles are the
authoritative record of the versions used. Key packages include requests,
beautifulsoup4, fonttools, Pillow, numpy, pytest, PyYAML and websockets.

## No repository-wide license

This repository does not include a root `LICENSE` file and does not grant a
repository-wide license. Third-party components remain under the licenses
stated above or in their upstream distributions. Do not reuse the original
profile content or portrait without the owner's permission.
