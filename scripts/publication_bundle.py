"""Build and validate the contribution publication bundle.

All generation happens in a temporary directory. The tracked repository is not
mutated by bundle construction. During publication, validated files are
applied to the checkout and the durable boundary is one Git commit followed by
an exact-lease fast-forward push; this module does not claim a cross-file
filesystem transaction.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Protocol

try:
    from .contribution_data import (
        ContributionDataError,
        meaningful_snapshot,
        serialize_snapshot,
        snapshots_meaningfully_equal,
        validate_known_good_snapshot,
        validate_snapshot,
    )
    from .render_dynamic_assets import render_dynamic_assets
    from .update_readme_stats import write_synchronized_readme
except ImportError:  # direct script execution
    from contribution_data import (  # type: ignore
        ContributionDataError,
        meaningful_snapshot,
        serialize_snapshot,
        snapshots_meaningfully_equal,
        validate_known_good_snapshot,
        validate_snapshot,
    )
    from render_dynamic_assets import render_dynamic_assets  # type: ignore
    from update_readme_stats import write_synchronized_readme  # type: ignore

PUBLICATION_PATHS = (
    "data/contributions.json",
    "cards/heatmap.svg",
    "cards/activity.svg",
    "cards/heatmap-mobile.svg",
    "cards/activity-mobile.svg",
    "README.md",
)
MANIFEST_NAME = "publication-manifest.json"
MANIFEST_VERSION = 1
MANIFEST_FIELDS = frozenset(
    {
        "version",
        "base_sha",
        "base_snapshot_sha256",
        "candidate_snapshot_sha256",
        "meaningful_sha256",
        "base_meaningful_sha256",
        "changed",
        "changed_paths",
        "paths",
        "files",
        "username",
        "period_start",
        "period_end",
    }
)
FILE_RECORD_FIELDS = frozenset({"sha256", "size"})


class PublicationError(RuntimeError):
    """Raised when a publication bundle is incomplete, unsafe, or inconsistent."""


class ConcurrentBaseChangeError(PublicationError):
    """Raised when the remote branch no longer matches the validated base."""


class GitClient(Protocol):
    def head(self) -> str: ...

    def remote_head(self, remote: str, branch: str) -> str: ...

    def status_paths(self) -> set[str]: ...

    def add(self, paths: list[str]) -> None: ...

    def staged_paths_set(self) -> set[str]: ...

    def diff_check(self) -> None: ...

    def unstage_paths(self, paths: list[str]) -> None: ...

    def commit(self, message: str, expected_parent: str) -> str: ...

    def commits_since(self, base: str) -> int: ...

    def push(
        self,
        remote: str,
        branch: str,
        expected_base_sha: str,
        commit_sha: str,
    ) -> None: ...


def sha256_file(path: Path) -> str:
    """Return the lowercase SHA-256 digest of one regular file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _meaningful_digest(snapshot: dict[str, Any]) -> str:
    payload = json.dumps(
        meaningful_snapshot(snapshot),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _load_snapshot(
    path: Path,
    *,
    legacy: bool = False,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PublicationError(f"cannot read contribution snapshot: {exc}") from exc
    if legacy:
        return validate_known_good_snapshot(payload, now=now)
    return validate_snapshot(payload, now=now)


def _safe_destination(root: Path, relative: str) -> Path:
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise PublicationError(f"unsafe publication path: {relative}")
    destination = root / relative_path
    try:
        destination.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise PublicationError(f"publication path escapes its root: {relative}") from exc
    current = root
    for part in relative_path.parts:
        current = current / part
        if current.is_symlink():
            raise PublicationError(f"publication path contains a symlink: {relative}")
    return destination


def _file_record(path: Path) -> dict[str, Any]:
    return {"sha256": sha256_file(path), "size": path.stat().st_size}


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_bytes(
            (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _copy_atomic(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        shutil.copyfile(source, temporary)
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def _restore_bytes(path: Path, content: bytes) -> None:
    temporary = path.with_name(path.name + ".rollback")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def build_publication_bundle(
    candidate_path: Path,
    *,
    repository_root: Path,
    output_dir: Path,
    base_sha: str,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Validate one candidate and build an isolated publication bundle."""
    repository_root = Path(repository_root)
    output_dir = Path(output_dir)
    candidate_path = Path(candidate_path)
    if output_dir.exists():
        raise PublicationError(f"bundle output already exists: {output_dir}")
    if not re.fullmatch(r"[0-9a-f]{40}", base_sha):
        raise PublicationError("base_sha must be a full lowercase commit SHA")

    snapshot = _load_snapshot(candidate_path, now=now)
    base_snapshot_path = repository_root / "data" / "contributions.json"
    base_snapshot = _load_snapshot(base_snapshot_path, legacy=True, now=now)
    if snapshot["username"] != base_snapshot["username"]:
        raise ContributionDataError(
            "candidate username does not match the known-good public account"
        )
    changed = not snapshots_meaningfully_equal(base_snapshot, snapshot)

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="contribution-bundle-",
        dir=output_dir.parent,
    ) as temporary_name:
        staging = Path(temporary_name)
        (staging / "data").mkdir(parents=True, exist_ok=True)
        staged_candidate = staging / "data" / "contributions.json"
        staged_candidate.write_bytes(serialize_snapshot(snapshot).encode("utf-8"))
        render_dynamic_assets(staged_candidate, staging / "cards", now=now)
        write_synchronized_readme(
            repository_root / "README.md",
            snapshot,
            staging / "README.md",
            now=now,
        )

        files = {
            relative: _file_record(staging / relative)
            for relative in PUBLICATION_PATHS
        }
        changed_paths = (
            [
                relative
                for relative in PUBLICATION_PATHS
                if files[relative]["sha256"]
                != sha256_file(repository_root / relative)
            ]
            if changed
            else []
        )
        manifest: dict[str, Any] = {
            "version": MANIFEST_VERSION,
            "base_sha": base_sha,
            "base_snapshot_sha256": sha256_file(base_snapshot_path),
            "candidate_snapshot_sha256": sha256_file(staging / "data" / "contributions.json"),
            "meaningful_sha256": _meaningful_digest(snapshot),
            "base_meaningful_sha256": _meaningful_digest(base_snapshot),
            "changed": changed,
            "changed_paths": changed_paths,
            "paths": list(PUBLICATION_PATHS),
            "files": files,
            "username": snapshot["username"],
            "period_start": snapshot["days"][0]["date"],
            "period_end": snapshot["days"][-1]["date"],
        }

        output_dir.mkdir(parents=True)
        if changed:
            for relative in PUBLICATION_PATHS:
                destination = _safe_destination(output_dir, relative)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(staging / relative, destination)
        _write_json_atomic(output_dir / MANIFEST_NAME, manifest)

    return manifest


def _read_manifest(bundle_dir: Path) -> dict[str, Any]:
    manifest_path = bundle_dir / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PublicationError(f"invalid publication manifest: {exc}") from exc
    if not isinstance(manifest, dict):
        raise PublicationError("publication manifest must be an object")
    if set(manifest) != MANIFEST_FIELDS:
        raise PublicationError("publication manifest fields are invalid")
    if type(manifest.get("version")) is not int or manifest["version"] != MANIFEST_VERSION:
        raise PublicationError("unsupported publication manifest")
    return manifest


def validate_publication_bundle(
    bundle_dir: Path,
    *,
    repository_root: Path,
    expected_base_sha: str,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Validate every bundle path, digest, regenerated asset, and README change."""
    bundle_dir = Path(bundle_dir)
    repository_root = Path(repository_root)
    manifest = _read_manifest(bundle_dir)
    if not re.fullmatch(r"[0-9a-f]{40}", expected_base_sha):
        raise PublicationError("expected_base_sha must be a full lowercase commit SHA")
    if manifest.get("base_sha") != expected_base_sha:
        raise PublicationError("bundle base SHA does not match the publication base")
    if manifest.get("paths") != list(PUBLICATION_PATHS):
        raise PublicationError("publication allowlist is invalid")
    changed = manifest.get("changed")
    if not isinstance(changed, bool):
        raise PublicationError("publication manifest has no boolean changed flag")
    changed_paths = manifest.get("changed_paths")
    if not isinstance(changed_paths, list) or not set(changed_paths) <= set(PUBLICATION_PATHS):
        raise PublicationError("publication allowlist is invalid")
    manifest_files = manifest.get("files")
    if not isinstance(manifest_files, dict) or set(manifest_files) != set(PUBLICATION_PATHS):
        raise PublicationError("publication manifest file records are invalid")
    for relative, record in manifest_files.items():
        if not isinstance(record, dict) or set(record) != FILE_RECORD_FIELDS:
            raise PublicationError(f"publication manifest has no record for {relative}")
        if not re.fullmatch(r"[0-9a-f]{64}", str(record.get("sha256", ""))):
            raise PublicationError(f"publication manifest hash is invalid for {relative}")
        if type(record.get("size")) is not int or record["size"] < 0:
            raise PublicationError(f"publication manifest size is invalid for {relative}")
    if manifest_files["data/contributions.json"]["sha256"] != manifest.get(
        "candidate_snapshot_sha256"
    ):
        raise PublicationError("publication manifest candidate hash is inconsistent")
    if not re.fullmatch(
        r"[0-9a-f]{64}", str(manifest.get("meaningful_sha256", ""))
    ):
        raise PublicationError("publication manifest meaningful-data hash is invalid")

    expected_files = {
        *PUBLICATION_PATHS,
        MANIFEST_NAME,
    } if changed else {MANIFEST_NAME}
    actual_files = {
        path.relative_to(bundle_dir).as_posix()
        for path in bundle_dir.rglob("*")
        if path.is_file() or path.is_symlink()
    }
    if actual_files != expected_files:
        raise PublicationError(
            f"publication bundle contains unexpected paths: {sorted(actual_files ^ expected_files)}"
        )

    if changed:
        for relative in PUBLICATION_PATHS:
            path = bundle_dir / relative
            if path.is_symlink() or not path.is_file():
                raise PublicationError(
                    f"publication path is a symlink or not a file: {relative}"
                )
            record = manifest_files[relative]
            if sha256_file(path) != record["sha256"]:
                raise PublicationError(f"publication hash mismatch for {relative}")
            if path.stat().st_size != record["size"]:
                raise PublicationError(f"publication size mismatch for {relative}")

    base_snapshot_path = repository_root / "data" / "contributions.json"
    if sha256_file(base_snapshot_path) != manifest.get("base_snapshot_sha256"):
        raise PublicationError("repository snapshot changed after bundle generation")
    base_snapshot = _load_snapshot(base_snapshot_path, legacy=True, now=now)
    base_meaningful_digest = _meaningful_digest(base_snapshot)
    if manifest.get("base_meaningful_sha256") != base_meaningful_digest:
        raise PublicationError("publication manifest base data hash is inconsistent")

    if not changed:
        if changed_paths:
            raise PublicationError("unchanged bundle must not list changed paths")
        if manifest.get("meaningful_sha256") != base_meaningful_digest:
            raise PublicationError("unchanged bundle contains changed contribution data")
        if manifest.get("username") != base_snapshot["username"]:
            raise PublicationError("unchanged bundle username is inconsistent")
        if manifest.get("period_start") != base_snapshot["days"][0]["date"]:
            raise PublicationError("unchanged bundle period start is inconsistent")
        if manifest.get("period_end") != base_snapshot["days"][-1]["date"]:
            raise PublicationError("unchanged bundle period end is inconsistent")
        for relative in PUBLICATION_PATHS:
            if relative == "data/contributions.json":
                continue
            repository_path = repository_root / relative
            if manifest_files[relative]["sha256"] != sha256_file(repository_path):
                raise PublicationError(
                    f"unchanged bundle contains a changed generated path: {relative}"
                )
        return manifest

    candidate_path = bundle_dir / "data" / "contributions.json"
    candidate = _load_snapshot(candidate_path, now=now)
    canonical_candidate = serialize_snapshot(candidate).encode("utf-8")
    if candidate_path.read_bytes() != canonical_candidate:
        raise PublicationError(
            "publication candidate is not in canonical snapshot form"
        )
    if candidate["username"] != base_snapshot["username"]:
        raise PublicationError("candidate username does not match the known-good account")
    if manifest.get("meaningful_sha256") != _meaningful_digest(candidate):
        raise PublicationError("publication manifest candidate data hash is inconsistent")
    if manifest.get("username") != candidate["username"]:
        raise PublicationError("publication manifest candidate username is inconsistent")
    if manifest.get("period_start") != candidate["days"][0]["date"]:
        raise PublicationError("publication manifest candidate period start is inconsistent")
    if manifest.get("period_end") != candidate["days"][-1]["date"]:
        raise PublicationError("publication manifest candidate period end is inconsistent")
    if snapshots_meaningfully_equal(base_snapshot, candidate):
        raise PublicationError("bundle is marked changed but contribution data is unchanged")
    actual_changed_paths = [
        relative
        for relative in PUBLICATION_PATHS
        if manifest_files[relative]["sha256"]
        != sha256_file(repository_root / relative)
    ]
    if changed_paths != actual_changed_paths:
        raise PublicationError(
            "publication changed paths do not match the generated file differences"
        )

    with tempfile.TemporaryDirectory(prefix="publication-verify-") as temporary_name:
        verification = Path(temporary_name)
        render_dynamic_assets(
            bundle_dir / "data" / "contributions.json",
            verification / "cards",
            now=now,
        )
        for name in (
            "heatmap.svg",
            "activity.svg",
            "heatmap-mobile.svg",
            "activity-mobile.svg",
        ):
            relative = f"cards/{name}"
            if (verification / "cards" / name).read_bytes() != (
                bundle_dir / "cards" / name
            ).read_bytes():
                raise PublicationError(f"regenerated asset does not match bundle: {relative}")

        expected_readme = write_synchronized_readme(
            repository_root / "README.md",
            candidate,
            verification / "README.md",
            now=now,
        ).read_text(encoding="utf-8")
        actual_readme = (bundle_dir / "README.md").read_text(encoding="utf-8")
        if actual_readme != expected_readme:
            raise PublicationError("README contains changes outside the authorized statistics")

    return manifest


def publish_publication_bundle(
    bundle_dir: Path,
    *,
    repository_root: Path,
    expected_base_sha: str,
    git_client: GitClient,
    remote: str = "origin",
    branch: str = "main",
    push: bool = False,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Apply one validated bundle and create one guarded Git commit."""
    repository_root = Path(repository_root)
    manifest = validate_publication_bundle(
        bundle_dir,
        repository_root=repository_root,
        expected_base_sha=expected_base_sha,
        now=now,
    )
    if not manifest["changed"]:
        return {"changed": False, "commit_count": 0, "commit": None}

    local_head = git_client.head()
    if local_head != expected_base_sha:
        raise ConcurrentBaseChangeError(
            f"local base changed: expected {expected_base_sha}, found {local_head}"
        )
    remote_head = git_client.remote_head(remote, branch)
    if remote_head != expected_base_sha:
        raise ConcurrentBaseChangeError(
            f"remote base changed: expected {expected_base_sha}, found {remote_head}"
        )
    if git_client.status_paths():
        raise PublicationError("publication checkout is not clean")

    destinations: dict[str, Path] = {}
    originals: dict[str, bytes] = {}
    for relative in PUBLICATION_PATHS:
        destination = _safe_destination(repository_root, relative)
        if not destination.is_file():
            raise PublicationError(
                f"publication destination is missing or not a file: {relative}"
            )
        destinations[relative] = destination
        originals[relative] = destination.read_bytes()

    try:
        for relative in PUBLICATION_PATHS:
            _copy_atomic(Path(bundle_dir) / relative, destinations[relative])

        git_client.add(list(PUBLICATION_PATHS))
        staged = git_client.staged_paths_set()
        expected_staged = set(manifest["changed_paths"])
        if staged != expected_staged:
            raise PublicationError(
                f"staged publication paths do not match the allowlist: {sorted(staged)}"
            )
        git_client.diff_check()
        commit = git_client.commit(
            "chore: refresh public contribution data",
            expected_base_sha,
        )
    except Exception as publication_error:
        rollback_errors: list[str] = []
        for relative, content in originals.items():
            try:
                _restore_bytes(destinations[relative], content)
            except OSError as exc:
                rollback_errors.append(f"{relative}: {exc}")
        try:
            git_client.unstage_paths(list(PUBLICATION_PATHS))
        except Exception as rollback_error:
            rollback_errors.append(f"index: {rollback_error}")
        if rollback_errors:
            raise PublicationError(
                "publication failed and rollback was incomplete: "
                + "; ".join(rollback_errors)
            ) from publication_error
        raise
    if git_client.commits_since(expected_base_sha) != 1:
        raise PublicationError("publication must create exactly one commit")
    if git_client.head() != commit:
        raise ConcurrentBaseChangeError(
            "local HEAD changed after the publication commit was created"
        )

    # The push uses an exact lease for this base SHA. If the branch advances,
    # rewinds, or is deleted after this check, Git rejects the push and the
    # remote remains on its known-good history.
    remote_head = git_client.remote_head(remote, branch)
    if remote_head != expected_base_sha:
        raise ConcurrentBaseChangeError(
            f"remote base changed before push: expected {expected_base_sha}, found {remote_head}"
        )
    if push:
        git_client.push(remote, branch, expected_base_sha, commit)

    return {
        "changed": True,
        "commit_count": 1,
        "commit": commit,
        "changed_paths": manifest["changed_paths"],
    }
