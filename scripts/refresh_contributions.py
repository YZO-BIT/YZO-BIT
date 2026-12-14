#!/usr/bin/env python3
"""Coordinate public contribution refreshes without touching production data.

Commands:

* ``fetch`` writes a validated candidate snapshot only.
* ``bundle`` validates a candidate and builds an isolated publication bundle.
* ``validate`` verifies a downloaded bundle against a known base checkout.
* ``publish`` applies a validated bundle as one guarded Git commit.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

try:
    from .contribution_data import ContributionDataError
    from .fetch_contributions import (
        DEFAULT_OUTPUT as DEFAULT_CANDIDATE,
        DEFAULT_USERNAME,
        FetchError,
        ensure_candidate_output,
        fetch_snapshot,
        write_candidate_snapshot,
    )
    from .publication_bundle import (
        MANIFEST_NAME,
        PUBLICATION_PATHS,
        ConcurrentBaseChangeError,
        PublicationError,
        build_publication_bundle,
        publish_publication_bundle,
        sha256_file,
        validate_publication_bundle,
    )
    from .publication_git import GitCommandError, SubprocessGitClient
except ImportError:  # direct script execution
    from contribution_data import ContributionDataError  # type: ignore
    from fetch_contributions import (  # type: ignore
        DEFAULT_OUTPUT as DEFAULT_CANDIDATE,
        DEFAULT_USERNAME,
        FetchError,
        ensure_candidate_output,
        fetch_snapshot,
        write_candidate_snapshot,
    )
    from publication_bundle import (  # type: ignore
        MANIFEST_NAME,
        PUBLICATION_PATHS,
        ConcurrentBaseChangeError,
        PublicationError,
        build_publication_bundle,
        publish_publication_bundle,
        sha256_file,
        validate_publication_bundle,
    )
    from publication_git import GitCommandError, SubprocessGitClient  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
PRODUCTION_SNAPSHOT = ROOT / "data" / "contributions.json"


def _git_head(repository_root: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repository_root,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise PublicationError(f"cannot resolve repository HEAD: {result.stderr.strip()}")
    return result.stdout.strip()


def _append_github_outputs(path: Path, values: dict[str, str]) -> None:
    with Path(path).open("a", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def _fetch(args: argparse.Namespace) -> int:
    output = ensure_candidate_output(Path(args.output))
    snapshot = fetch_snapshot(args.username)
    write_candidate_snapshot(snapshot, output)
    print(
        f"candidate: {output} ({len(snapshot['days'])} days, "
        f"total={snapshot['total']})"
    )
    return 0


def _bundle(args: argparse.Namespace) -> int:
    repository_root = Path(args.repository_root)
    base_sha = args.base_sha or _git_head(repository_root)
    manifest = build_publication_bundle(
        Path(args.input),
        repository_root=repository_root,
        output_dir=Path(args.output_dir),
        base_sha=base_sha,
    )
    result = Path(args.result) if args.result else None
    if result:
        result.parent.mkdir(parents=True, exist_ok=True)
        result.write_bytes(
            (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )
    if args.github_output:
        _append_github_outputs(
            Path(args.github_output),
            {
                "changed": str(manifest["changed"]).lower(),
                "base_sha": manifest["base_sha"],
            },
        )
    print(
        f"bundle: {args.output_dir} "
        f"({'changed' if manifest['changed'] else 'no meaningful change'})"
    )
    return 0


def _validate(args: argparse.Namespace) -> int:
    manifest = validate_publication_bundle(
        Path(args.bundle),
        repository_root=Path(args.repository_root),
        expected_base_sha=args.expected_base_sha,
    )
    print(
        f"validated {len(manifest['paths'])} allowlisted paths "
        f"({'changed' if manifest['changed'] else 'no meaningful change'})"
    )
    return 0


def _publish(args: argparse.Namespace) -> int:
    repository_root = Path(args.repository_root)
    result = publish_publication_bundle(
        Path(args.bundle),
        repository_root=repository_root,
        expected_base_sha=args.expected_base_sha,
        git_client=SubprocessGitClient(repository_root),
        remote=args.remote,
        branch=args.branch,
        push=args.push,
    )
    if result["changed"]:
        print(f"published commit {result['commit']}")
    else:
        print("no meaningful contribution change; no commit created")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="fetch and validate a candidate snapshot")
    fetch.add_argument("username", nargs="?", default=DEFAULT_USERNAME)
    fetch.add_argument("--output", type=Path, default=DEFAULT_CANDIDATE)
    fetch.set_defaults(handler=_fetch)

    bundle = commands.add_parser("bundle", help="build an isolated publication bundle")
    bundle.add_argument("--input", type=Path, required=True)
    bundle.add_argument("--output-dir", type=Path, required=True)
    bundle.add_argument("--repository-root", type=Path, default=ROOT)
    bundle.add_argument("--base-sha")
    bundle.add_argument("--result", type=Path)
    bundle.add_argument("--github-output", type=Path)
    bundle.set_defaults(handler=_bundle)

    validate = commands.add_parser("validate", help="validate a publication bundle")
    validate.add_argument("--bundle", type=Path, required=True)
    validate.add_argument("--repository-root", type=Path, default=ROOT)
    validate.add_argument("--expected-base-sha", required=True)
    validate.set_defaults(handler=_validate)

    publish = commands.add_parser("publish", help="publish one validated bundle")
    publish.add_argument("--bundle", type=Path, required=True)
    publish.add_argument("--repository-root", type=Path, default=ROOT)
    publish.add_argument("--expected-base-sha", required=True)
    publish.add_argument("--remote", default="origin")
    publish.add_argument("--branch", default="main")
    publish.add_argument("--push", action="store_true")
    publish.set_defaults(handler=_publish)
    return parser


def main() -> None:
    args = _parser().parse_args()
    try:
        code = args.handler(args)
    except (
        ConcurrentBaseChangeError,
        ContributionDataError,
        FetchError,
        GitCommandError,
        PublicationError,
    ) as exc:
        print(f"Contribution refresh failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    raise SystemExit(code)


if __name__ == "__main__":
    main()
