# Development and maintenance

This repository renders the public GitHub profile for Yash Gudiyal. `README.md`
is the public-facing profile; this document is for maintainers. It records the
supported workflow, the frozen visual baselines, the contribution-data
pipeline and the operational limits that must be respected when changing the
profile.

## Runtime and setup

- Python 3.11.14 is the release runtime used by CI and the refresh workflow.
- Git is required for the publication checks.
- A local Chrome or Chromium installation is required for the browser tests.
- There is no JavaScript build step; the README and cards are static files.

Create an isolated environment and install the hash-pinned test dependencies:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install --require-hashes --only-binary=:all: -r requirements/ci.lock
```

The daily refresh workflow installs `requirements/refresh.lock` instead. Both
lockfiles are checked by the regression suite; do not replace them with
unpinned package names.

## Repository layout

| Path | Purpose |
| --- | --- |
| `README.md` | Public profile markup and links. |
| `cards/` | Standalone desktop and mobile SVG cards used by the README. |
| `data/contributions.json` | Validated production contribution snapshot (120 contributions, 365 days). |
| `data/portrait-ascii.txt` | Approved portrait rows used by the hero cards. |
| `assets/` | Owner-provided portrait source and approved prepped portrait. |
| `fonts/` | Embedded WOFF fonts and their SIL Open Font License texts. |
| `scripts/` | Rendering, validation, refresh and publication code. |
| `tests/` | Regression, preservation, workflow and browser tests. |
| `tests/fixtures/` | Frozen 118-contribution visual fixture and its README copy. |
| `previews/` | Approved visual previews and historical rendering evidence. |
| `requirements/` | Hash-pinned CI and refresh dependency locks. |
| `.github/workflows/` | Read-only CI and the guarded daily refresh workflow. |

## Generate the editorial cards

The desktop editorial cards are deterministic and use owner-approved copy plus
the approved portrait rows:

```bash
python scripts/render_hero.py
python scripts/render_achievements.py
python scripts/render_skills.py
python scripts/render_projects.py
python scripts/render_contributions.py
```

The mobile components are generated together:

```bash
python scripts/render_mobile.py
```

`render_mobile.py` writes `hero-mobile.svg`, `heatmap-mobile.svg`,
`activity-mobile.svg`, `achievements-mobile.svg` and `skills-mobile.svg`. The
heatmap and activity mobile cards are contribution-driven; the other three use
the approved portrait and copy.

The narrow-screen skills and project cards can be regenerated on their own, which
leaves the contribution-driven and hero assets untouched:

```bash
python scripts/render_mobile_skills.py
python scripts/render_mobile_projects.py
```

`render_projects.py` also draws the mini-cache architecture diagram from
`cache_diagram()`; `render_mobile_projects.py` stacks the same flow vertically.

The four contribution-driven desktop and mobile cards are also available
through the single dynamic entry point:

```bash
python scripts/render_dynamic_assets.py --input data/contributions.json --out-dir cards
```

Use `--static` on any renderer that supports it to omit reveal animations. The
renderers accept an alternate `--out` or `--out-dir` so candidate output can be
written outside `cards/` and compared before replacing approved assets.

## Synchronize README statistics

`scripts/update_readme_stats.py` updates only the three authorised statistics
locations in `README.md`: the heatmap `alt` text, the activity `alt` text and
the activity line in the text summary. It does not edit any other README text.

Preview the update without touching the public README:

```bash
python scripts/update_readme_stats.py \
  --input data/contributions.json \
  --readme README.md \
  --out artifacts/README.candidate.md
```

Compare the candidate with `README.md`; only those three lines should change.
When the candidate is verified, write the synchronized README:

```bash
python scripts/update_readme_stats.py \
  --input data/contributions.json \
  --readme README.md \
  --out README.md
```

## Production data and the frozen fixture

There are two deliberately separate contribution datasets:

| File | Purpose | Expected shape |
| --- | --- | --- |
| `data/contributions.json` | Production data used to render the public cards and README statistics. | 120 contributions over 365 days; UTF-8/LF; may change when a validated refresh is published. |
| `tests/fixtures/contributions.json` | Frozen visual regression fixture. | 118 contributions over 370 days; CRLF bytes preserved with `-text`; must not be overwritten by production data. |

The fixture is historical test input, not a copy of production. Tests that
need deterministic builder output must pass the fixture explicitly, for
example `--input tests/fixtures/contributions.json`. The production snapshot is
validated separately for aggregate consistency and README/card synchronization.

## Run the test suites

```bash
python -m pytest -q
python -m pytest -q -m "not browser and not network"
python -m pytest -q -m browser
python -m pytest -q -m network
```

- The offline suite is the release gate used by CI and the refresh workflow.
- The browser suite verifies responsive rendering and requires Chrome or
  Chromium. It may be unavailable in WSL or a headless Linux image.
- The network suite uses a public endpoint and is intentionally excluded from
  the offline gate and from the refresh publication validation.
- `tests/test_static_preservation.py` checks the approved static assets and
  visual baselines byte-for-byte. Do not update those hashes casually; an
  intentional visual change needs owner approval and a new baseline.

## Daily contribution refresh

The `Update public contribution data` workflow runs at `06:17 UTC` every day
and can be dispatched manually only on `main`. It has three read-isolated jobs:

1. `refresh` fetches a validated candidate snapshot into
   `artifacts/contributions.candidate.json` and uploads it as an artifact.
2. `validate` rebuilds the four dynamic cards and the README statistics in an
   isolated publication bundle, re-validates the downloaded bundle, and runs
   the complete offline suite.
3. `publish` runs only when the validated bundle reports a meaningful change.
   It applies the bundle as one fast-forward commit and uses the existing
   exact-lease push mechanism.

The automated publication allowlist is exactly six paths:

- `data/contributions.json`
- `cards/heatmap.svg`
- `cards/activity.svg`
- `cards/heatmap-mobile.svg`
- `cards/activity-mobile.svg`
- `README.md`

No other path may be staged or published by the bundle code. The workflow uses
the built-in `GITHUB_TOKEN`, does not persist checkout credentials, and pins all
actions by commit SHA.

### Manual candidate validation

A manual refresh must stop at validation unless publication is explicitly
approved:

```bash
python scripts/refresh_contributions.py fetch YZO-BIT \
  --output artifacts/contributions.candidate.json

BASE_SHA="$(git rev-parse HEAD)"
python scripts/refresh_contributions.py bundle \
  --input artifacts/contributions.candidate.json \
  --output-dir artifacts/bundle \
  --base-sha "$BASE_SHA" \
  --result artifacts/bundle-result.json

python scripts/refresh_contributions.py validate \
  --bundle artifacts/bundle \
  --expected-base-sha "$BASE_SHA"
```

The candidate output must be named `contributions.candidate.json`, must remain
untracked and must not be a symbolic link. The bundle records the exact base
commit; if the base changes, rebuild the bundle instead of reusing it.

### Failure recovery

- Do not hand-edit `data/contributions.json` to repair a failed refresh.
- Keep a verified backup of the working tree before reconciliation.
- Recover the previous snapshot from the verified backup or from
  `git show HEAD:data/contributions.json`.
- Re-run the offline suite and the production consistency tests after recovery.
- If publication fails, inspect the guard error; the bundle code verifies the
  commit parent, fast-forward ancestry and exact lease before pushing.

## Publication policy

There are two distinct operations:

- **Initial release:** a normal fast-forward push of the approved release
  commit. Do not use a force push for the initial release.
- **Automated refresh:** in Phase 11.2 the owner approved the existing,
  narrowly scoped exact-lease mechanism for validated automated refreshes:

  ```bash
  git push --force-with-lease=refs/heads/main:<expected-base-sha> origin <commit>:refs/heads/main
  ```

  This is not approval for an unconditional force push or history rewriting.
  The workflow must retain all existing safeguards: an exact expected remote
  base, a verified direct parent relationship, exactly one child commit,
  verified fast-forward ancestry, the exact six-path allowlist, candidate
  bundle integrity verification, and rejection of concurrent advancement,
  rewind or branch deletion. The initial editorial release remains a normal
  fast-forward push and must not use this exception.

## Updating approved content

Achievement, skill and project copy is owner-confirmed. When changing it, edit
the copy constants in the corresponding desktop and mobile renderers, keep the
two variants consistent, regenerate the affected cards, and run the full
offline suite. Any change to a frozen static card or preview requires explicit
owner approval and an intentional baseline update; do not silently rewrite the
preservation hashes.

Phase 11.2 explicitly authorized one frozen-fixture exception: the contact link
in `tests/fixtures/README.md` was corrected to the owner-approved public email,
and only its expected SHA-256 in `tests/test_static_preservation.py` changed
from `D523C5DDF2F1F1A37185BCF7C2CE8F0BEC7636BFF20393B94A44CD4131557B48` to
`D4D0C2D65A088C42DFE5C1A4FD6339B3C25AB8BB66CD2802608F7348FE1D5787`. All
other fixture bytes and visual baselines remain unchanged.

Contribution cards describe only verified public work. MemSim is described as a
public commit that is not merged to upstream `main`; no card claims a license
for a third-party repository. Keep those claims narrow unless the owner
provides new verified evidence.

## Cross-platform line endings

- `.gitattributes` marks Markdown, JSON, Python, YAML, SVG, HTML and text files
  as `text eol=lf`.
- `data/contributions.json`, `data/portrait-ascii.txt`,
  `tests/fixtures/contributions.json`, `cards/hero.svg` and
  `cards/hero-mobile.svg` are marked `-text` so their bytes are preserved.
  Production is LF; the frozen fixture and the two approved hero baselines
  remain CRLF.
- `scripts/render_dynamic_assets.py` writes the four published contribution
  cards with an explicit LF newline, and `.gitattributes` normalises tracked
  text files to LF on commit/checkout. The standalone static and mobile
  renderers use the platform's text newline, so generate them into a temporary
  directory and compare hashes before replacing approved files.
- `cards/hero.svg` and `cards/hero-mobile.svg` are approved CRLF baselines and
  are marked `-text` so their bytes survive checkout. Do not regenerate or
  replace them without an approved baseline update.
- Do not run `git add --renormalize` or a repository-wide line-ending
  conversion.
- Check patches with `git diff --check`. Be aware that copying a Windows
  working tree into WSL can produce normalisation notices for older tracked
  files; those are copy artifacts, not repository edits, when `git diff --check`
  still succeeds.

## Known limitations

- GitHub's SVG handling and SMIL support can vary; cards are standalone and
  embed fonts rather than loading external resources.
- GitHub README column width is emulated at 896px in the local preview; the
  responsive checks cover 880/1440 desktop, 768 tablet and 320/375/430/767
  mobile widths.
- Browser tests require a local Chrome/Chromium and are not available in a
  minimal WSL image.
- Network tests require public internet access.
- Release validation is pinned to Python 3.11.14. Newer local interpreters may
  work but are not the release runtime.
- Historical preview files and some exact duplicates are retained as rendering
  evidence. They are candidates for later owner-approved rationalisation, not
  for automatic deletion.
- `contrib-heatmap.svg`, the legacy terminal cards and their generators are
  retained until the replacement refresh workflow is published and verified.
- The legacy portrait tool `scripts/prep_photo.py` also used unpinned
  `opencv-python` and `rembg`. Its old dependency list is no longer in the
  working tree but remains recoverable from Git history at
  `c5bada2:scripts/requirements.txt`; the legacy tool is a post-release
  cleanup candidate, not part of the current pipeline.
- Portrait and public-contact publication rights are owner-approved in Phase
  11.2, as recorded in `THIRD_PARTY_NOTICES.md`; no repository-wide license is
  granted by those approvals.
