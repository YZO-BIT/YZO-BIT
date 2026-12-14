"""Tests for candidate refresh, publication bundles, and guarded publication."""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import contribution_data  # noqa: E402
import publication_git  # noqa: E402
import refresh_contributions  # noqa: E402
import render_dynamic_assets  # noqa: E402

pytestmark = pytest.mark.production

NOW = dt.datetime(2026, 12, 14, 6, 17, tzinfo=dt.timezone.utc)
BASE_SHA = "a" * 40
FIXTURE = ROOT / "tests" / "fixtures" / "contributions.json"
README_FIXTURE = ROOT / "tests" / "fixtures" / "README.md"


def load_fixture() -> dict:
    return json.loads(
        (ROOT / "tests" / "fixtures" / "contributions.json").read_text(encoding="utf-8")
    )


def changed_snapshot() -> dict:
    snapshot = load_fixture()
    days = copy.deepcopy(snapshot["days"])
    for row in days:
        if row["date"] == "2026-04-02":
            row["count"] = 17
            row["level"] = 4
    return contribution_data.build_snapshot(snapshot["username"], days, NOW)


def timestamp_only_snapshot() -> dict:
    snapshot = load_fixture()
    return contribution_data.build_snapshot(
        snapshot["username"],
        copy.deepcopy(snapshot["days"]),
        NOW,
    )


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "repository"
    (root / "data").mkdir(parents=True)
    (root / "cards").mkdir()
    shutil.copy2(FIXTURE, root / "data" / "contributions.json")
    shutil.copy2(README_FIXTURE, root / "README.md")
    for name in (
        "hero.svg",
        "hero-mobile.svg",
        "contributions-heading.svg",
    ):
        shutil.copy2(ROOT / "cards" / name, root / "cards" / name)
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    fetched_at = dt.datetime.fromisoformat(raw["fetched_at"]).replace(
        tzinfo=dt.timezone.utc
    )
    aware_base = contribution_data.build_snapshot(
        raw["username"],
        raw["days"],
        fetched_at,
    )
    aware_path = tmp_path / "base-aware.json"
    aware_path.write_text(
        contribution_data.serialize_snapshot(aware_base),
        encoding="utf-8",
    )
    render_dynamic_assets.render_dynamic_assets(
        aware_path,
        root / "cards",
        now=NOW,
    )
    return root


def write_candidate(path: Path, snapshot: dict) -> Path:
    path.write_text(contribution_data.serialize_snapshot(snapshot), encoding="utf-8")
    return path


def test_publication_allowlist_matches_the_dynamic_asset_contract() -> None:
    dynamic_paths = {
        f"cards/{name}" for name in render_dynamic_assets.OUTPUT_NAMES
    }

    assert dynamic_paths == {
        relative
        for relative in refresh_contributions.PUBLICATION_PATHS
        if relative.startswith("cards/")
    }
    assert len(refresh_contributions.PUBLICATION_PATHS) == 6


def test_bundle_contains_exactly_the_six_publication_paths(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())

    result = refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=tmp_path / "bundle",
        base_sha=BASE_SHA,
        now=NOW,
    )

    assert result["changed"] is True
    assert set(result["changed_paths"]) == set(refresh_contributions.PUBLICATION_PATHS)
    assert {
        path.relative_to(tmp_path / "bundle").as_posix()
        for path in (tmp_path / "bundle").rglob("*")
        if path.is_file()
    } == {
        *refresh_contributions.PUBLICATION_PATHS,
        refresh_contributions.MANIFEST_NAME,
    }


def test_bundle_generates_exactly_four_dynamic_svgs(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"

    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )

    generated_cards = {
        path.relative_to(bundle).as_posix()
        for path in (bundle / "cards").glob("*.svg")
    }
    assert generated_cards == {
        "cards/heatmap.svg",
        "cards/activity.svg",
        "cards/heatmap-mobile.svg",
        "cards/activity-mobile.svg",
    }
    assert not (bundle / "cards" / "hero.svg").exists()
    assert not (bundle / "cards" / "hero-mobile.svg").exists()


def test_stale_known_good_base_does_not_block_a_fresh_candidate(
    repository: Path,
    tmp_path: Path,
) -> None:
    fetched_at = NOW - dt.timedelta(days=6)
    start = NOW.date() - dt.timedelta(days=370)
    stale_days = [
        {
            "date": (start + dt.timedelta(days=offset)).isoformat(),
            "count": 0,
            "level": 0,
        }
        for offset in range(365)
    ]
    stale_base = contribution_data.build_snapshot(
        "YZO-BIT",
        stale_days,
        fetched_at,
    )
    (repository / "data" / "contributions.json").write_text(
        contribution_data.serialize_snapshot(stale_base),
        encoding="utf-8",
    )
    render_dynamic_assets.render_dynamic_assets(
        repository / "data" / "contributions.json",
        repository / "cards",
        now=fetched_at,
    )
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())

    result = refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=tmp_path / "bundle",
        base_sha=BASE_SHA,
        now=NOW,
    )

    assert result["changed"] is True
    assert "data/contributions.json" in result["changed_paths"]


def test_bundle_never_modifies_the_known_good_repository(
    repository: Path,
    tmp_path: Path,
) -> None:
    before = {
        path.relative_to(repository).as_posix(): path.read_bytes()
        for path in repository.rglob("*")
        if path.is_file()
    }
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())

    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=tmp_path / "bundle",
        base_sha=BASE_SHA,
        now=NOW,
    )

    after = {
        path.relative_to(repository).as_posix(): path.read_bytes()
        for path in repository.rglob("*")
        if path.is_file()
    }
    assert after == before


def test_timestamp_only_change_produces_no_publication_bundle(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", timestamp_only_snapshot())
    bundle = tmp_path / "bundle"

    result = refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )

    assert result["changed"] is False
    assert result["changed_paths"] == []
    assert {
        path.name for path in bundle.iterdir() if path.is_file()
    } == {refresh_contributions.MANIFEST_NAME}


def test_bundle_rejects_a_candidate_fetched_after_its_validation_time(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    payload = json.loads(candidate.read_text(encoding="utf-8"))
    payload["fetched_at"] = (NOW + dt.timedelta(seconds=1)).isoformat()
    candidate.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(contribution_data.ContributionDataError, match="future"):
        refresh_contributions.build_publication_bundle(
            candidate,
            repository_root=repository,
            output_dir=tmp_path / "bundle",
            base_sha=BASE_SHA,
            now=NOW,
        )

    assert not (tmp_path / "bundle").exists()


def test_bundle_rejects_a_candidate_for_a_different_public_account(
    repository: Path,
    tmp_path: Path,
) -> None:
    snapshot = changed_snapshot()
    snapshot["username"] = "someone-else"
    candidate = write_candidate(tmp_path / "candidate.json", snapshot)

    with pytest.raises(contribution_data.ContributionDataError, match="username"):
        refresh_contributions.build_publication_bundle(
            candidate,
            repository_root=repository,
            output_dir=tmp_path / "bundle",
            base_sha=BASE_SHA,
            now=NOW,
        )

    assert not (tmp_path / "bundle").exists()


def test_invalid_candidate_preserves_known_good_state(
    repository: Path,
    tmp_path: Path,
) -> None:
    before = (repository / "data" / "contributions.json").read_bytes()
    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"username":"YZO-BIT","days":[]}', encoding="utf-8")

    with pytest.raises(contribution_data.ContributionDataError):
        refresh_contributions.build_publication_bundle(
            invalid,
            repository_root=repository,
            output_dir=tmp_path / "bundle",
            base_sha=BASE_SHA,
            now=NOW,
        )

    assert (repository / "data" / "contributions.json").read_bytes() == before
    assert not (tmp_path / "bundle").exists()


def test_bundle_validation_rejects_hash_tampering(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    readme = bundle / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "tampered", encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="hash|digest"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


def test_bundle_validation_rejects_a_tampered_changed_path_list(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    manifest_path = bundle / refresh_contributions.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["changed_paths"] = ["README.md"]
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="changed paths"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


@pytest.mark.parametrize(
    "mutation",
    ("unknown_field", "boolean_version", "boolean_size"),
)
def test_bundle_validation_requires_an_exact_manifest_schema(
    repository: Path,
    tmp_path: Path,
    mutation: str,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    manifest_path = bundle / refresh_contributions.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if mutation == "unknown_field":
        manifest["unexpected"] = "value"
    elif mutation == "boolean_version":
        manifest["version"] = True
    else:
        manifest["files"]["README.md"]["size"] = True
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="manifest"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


def test_bundle_validation_rejects_tampered_manifest_metadata(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    manifest_path = bundle / refresh_contributions.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["base_meaningful_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="base data hash"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


def test_bundle_validation_requires_canonical_candidate_bytes(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    data_path = bundle / "data" / "contributions.json"
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    data_path.write_text(json.dumps(payload, indent=4) + "\n", encoding="utf-8")
    manifest_path = bundle / refresh_contributions.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["data/contributions.json"] = {
        "sha256": refresh_contributions.sha256_file(data_path),
        "size": data_path.stat().st_size,
    }
    manifest["candidate_snapshot_sha256"] = manifest["files"][
        "data/contributions.json"
    ]["sha256"]
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="canonical"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


def test_bundle_validation_rejects_unrelated_and_legacy_paths(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    (bundle / "contrib-heatmap.svg").write_text("legacy", encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="allowlist|unexpected"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


def test_bundle_validation_rejects_unrelated_readme_changes(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    readme = bundle / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8") + "\nUnrelated publication text.\n",
        encoding="utf-8",
    )
    manifest_path = bundle / refresh_contributions.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["README.md"]["sha256"] = refresh_contributions.sha256_file(readme)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(refresh_contributions.PublicationError, match="README"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


def test_bundle_validation_rejects_symlinks(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    readme = bundle / "README.md"
    data = bundle / "data" / "contributions.json"
    readme.unlink()
    try:
        os.symlink(data, readme)
    except OSError as exc:
        pytest.skip(f"symlinks are unavailable: {exc}")

    with pytest.raises(refresh_contributions.PublicationError, match="symlink"):
        refresh_contributions.validate_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            now=NOW,
        )


class FakeGitClient:
    def __init__(self, head: str = BASE_SHA, remote: str = BASE_SHA) -> None:
        self.current_head = head
        self.remote_sha = remote
        self.added: list[list[str]] = []
        self.commits: list[str] = []
        self.pushes: list[tuple[str, str, str, str]] = []
        self.worktree_paths: set[str] = set()
        self.staged_paths: set[str] = set()
        self.push_error: Exception | None = None
        self.commit_error: Exception | None = None
        self.unstaged: list[list[str]] = []

    def head(self) -> str:
        return self.current_head

    def remote_head(self, remote: str, branch: str) -> str:
        return self.remote_sha

    def status_paths(self) -> set[str]:
        return set(self.worktree_paths)

    def add(self, paths: list[str]) -> None:
        self.added.append(paths)
        self.staged_paths = set(paths)
        self.worktree_paths = set(paths)

    def staged_paths_set(self) -> set[str]:
        return set(self.staged_paths)

    def diff_check(self) -> None:
        return None

    def unstage_paths(self, paths: list[str]) -> None:
        self.unstaged.append(paths)
        self.staged_paths = set()
        self.worktree_paths = set()

    def commit(self, message: str, expected_parent: str) -> str:
        if self.commit_error is not None:
            raise self.commit_error
        self.commits.append(message)
        self.current_head = "b" * 40
        return self.current_head

    def commits_since(self, base: str) -> int:
        return len(self.commits)

    def push(
        self,
        remote: str,
        branch: str,
        expected_base_sha: str,
        commit_sha: str,
    ) -> None:
        self.pushes.append(
            (remote, branch, expected_base_sha, commit_sha)
        )
        if self.push_error is not None:
            raise self.push_error


def test_publication_creates_one_validated_commit_and_normal_push(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    git = FakeGitClient()

    result = refresh_contributions.publish_publication_bundle(
        bundle,
        repository_root=repository,
        expected_base_sha=BASE_SHA,
        git_client=git,
        push=True,
        now=NOW,
    )

    assert result["commit_count"] == 1
    assert len(git.commits) == 1
    assert git.pushes == [("origin", "main", BASE_SHA, "b" * 40)]
    assert git.added == [list(refresh_contributions.PUBLICATION_PATHS)]
    assert set(git.staged_paths) == set(refresh_contributions.PUBLICATION_PATHS)


def test_no_op_publication_never_commits_or_pushes(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", timestamp_only_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    git = FakeGitClient()

    result = refresh_contributions.publish_publication_bundle(
        bundle,
        repository_root=repository,
        expected_base_sha=BASE_SHA,
        git_client=git,
        push=True,
        now=NOW,
    )

    assert result == {"changed": False, "commit_count": 0, "commit": None}
    assert git.commits == []
    assert git.pushes == []


def test_concurrent_local_base_change_aborts_before_commit_or_push(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    git = FakeGitClient(head="c" * 40)

    with pytest.raises(refresh_contributions.ConcurrentBaseChangeError):
        refresh_contributions.publish_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            git_client=git,
            push=True,
            now=NOW,
        )

    assert git.commits == []
    assert git.pushes == []


def test_concurrent_remote_base_change_aborts_before_commit_or_push(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    git = FakeGitClient(remote="c" * 40)

    with pytest.raises(refresh_contributions.ConcurrentBaseChangeError):
        refresh_contributions.publish_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            git_client=git,
            push=True,
            now=NOW,
        )

    assert git.commits == []
    assert git.pushes == []


def test_concurrent_remote_change_after_commit_aborts_before_push(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )

    class RacingGitClient(FakeGitClient):
        def __init__(self) -> None:
            super().__init__()
            self.remote_checks = 0

        def remote_head(self, remote: str, branch: str) -> str:
            self.remote_checks += 1
            return BASE_SHA if self.remote_checks == 1 else "c" * 40

    git = RacingGitClient()

    with pytest.raises(refresh_contributions.ConcurrentBaseChangeError):
        refresh_contributions.publish_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            git_client=git,
            push=True,
            now=NOW,
        )

    assert len(git.commits) == 1
    assert git.pushes == []


def test_concurrent_local_head_change_after_commit_aborts_before_push(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )

    class MovingHeadGitClient(FakeGitClient):
        def __init__(self) -> None:
            super().__init__()
            self.head_checks = 0

        def head(self) -> str:
            self.head_checks += 1
            return BASE_SHA if self.head_checks == 1 else "c" * 40

    git = MovingHeadGitClient()

    with pytest.raises(refresh_contributions.ConcurrentBaseChangeError):
        refresh_contributions.publish_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            git_client=git,
            push=True,
            now=NOW,
        )

    assert git.pushes == []


def test_commit_failure_restores_the_known_good_worktree(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    before = {
        relative: (repository / relative).read_bytes()
        for relative in refresh_contributions.PUBLICATION_PATHS
    }
    git = FakeGitClient()
    git.commit_error = RuntimeError("commit failed")

    with pytest.raises(RuntimeError, match="commit failed"):
        refresh_contributions.publish_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            git_client=git,
            push=False,
            now=NOW,
        )

    after = {
        relative: (repository / relative).read_bytes()
        for relative in refresh_contributions.PUBLICATION_PATHS
    }
    assert after == before
    assert git.unstaged == [list(refresh_contributions.PUBLICATION_PATHS)]
    assert git.commits == []


def test_git_client_unstage_restores_only_the_index_entries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = publication_git.SubprocessGitClient(tmp_path)
    calls: list[tuple[str, ...]] = []

    def record_call(*arguments: str, check: bool = True):
        calls.append(arguments)
        return None

    monkeypatch.setattr(client, "_run", record_call)

    client.unstage_paths(["README.md", "data/contributions.json"])
    client.unstage_paths([])

    assert calls == [
        (
            "restore",
            "--staged",
            "--source=HEAD",
            "--",
            "README.md",
            "data/contributions.json",
        )
    ]


def _temporary_git_repository(tmp_path: Path) -> tuple[Path, str]:
    repository = tmp_path / "git-repository"
    repository.mkdir()

    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *arguments],
            cwd=repository,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    run("init")
    (repository / "tracked.txt").write_text("base\n", encoding="utf-8")
    run("add", "tracked.txt")
    run(
        "-c",
        "user.name=Fixture Author",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-m",
        "base",
    )
    base = run("rev-parse", "HEAD").stdout.strip()
    run("checkout", "--detach", base)
    return repository, base


def test_git_client_commit_uses_an_atomic_parent_check_without_mutating_config(
    tmp_path: Path,
) -> None:
    repository, base = _temporary_git_repository(tmp_path)
    config_before = (repository / ".git" / "config").read_bytes()
    (repository / "tracked.txt").write_text("candidate\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "tracked.txt"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    client = publication_git.SubprocessGitClient(repository)
    commit = client.commit("candidate", base)

    assert commit == client.head()
    assert subprocess.run(
        ["git", "rev-parse", "HEAD^"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip() == base
    assert subprocess.run(
        ["git", "show", "-s", "--format=%an <%ae>", "HEAD"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip() == "github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>"
    assert (repository / ".git" / "config").read_bytes() == config_before


def test_git_client_commit_rejects_a_concurrent_head_change(
    tmp_path: Path,
) -> None:
    repository, base = _temporary_git_repository(tmp_path)
    client = publication_git.SubprocessGitClient(repository)
    (repository / "tracked.txt").write_text("concurrent\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "tracked.txt"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    concurrent = client.commit("concurrent", base)
    (repository / "tracked.txt").write_text("candidate\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "tracked.txt"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    with pytest.raises(publication_git.GitCommandError, match="update-ref"):
        client.commit("candidate", base)

    assert client.head() == concurrent


def _temporary_remote_repository(
    tmp_path: Path,
) -> tuple[Path, Path, str, str]:
    repository = tmp_path / "remote-source"
    bare = tmp_path / "remote.git"
    repository.mkdir()

    def run(*arguments: str, cwd: Path = repository) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *arguments],
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    run("init")
    (repository / "tracked.txt").write_text("root\n", encoding="utf-8")
    run("add", "tracked.txt")
    run(
        "-c",
        "user.name=Fixture Author",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-m",
        "root",
    )
    root = run("rev-parse", "HEAD").stdout.strip()
    (repository / "tracked.txt").write_text("base\n", encoding="utf-8")
    run("add", "tracked.txt")
    run(
        "-c",
        "user.name=Fixture Author",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-m",
        "base",
    )
    base = run("rev-parse", "HEAD").stdout.strip()
    run("branch", "-M", "main")
    subprocess.run(
        ["git", "init", "--bare", str(bare)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    run("remote", "add", "origin", str(bare))
    run("push", "origin", "main:main")
    return repository, bare, root, base


def test_git_client_push_uses_an_exact_remote_lease(
    tmp_path: Path,
) -> None:
    repository, bare, _root, base = _temporary_remote_repository(tmp_path)
    client = publication_git.SubprocessGitClient(repository)
    (repository / "tracked.txt").write_text("candidate\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "tracked.txt"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    candidate = client.commit("candidate", base)

    client.push(str(bare), "main", base, candidate)

    remote = subprocess.run(
        ["git", "rev-parse", "refs/heads/main"],
        cwd=bare,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
    assert remote == candidate


@pytest.mark.parametrize("mutation", ("advance", "rewind", "delete"))
def test_git_client_push_rejects_a_concurrent_remote_rewrite(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, bare, root, base = _temporary_remote_repository(tmp_path)
    client = publication_git.SubprocessGitClient(repository)
    (repository / "tracked.txt").write_text("candidate\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "tracked.txt"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    candidate = client.commit("candidate", base)
    concurrent = ""
    if mutation == "advance":
        tree = subprocess.run(
            ["git", "rev-parse", f"{base}^{{tree}}"],
            cwd=bare,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout.strip()
        concurrent = subprocess.run(
            [
                "git",
                "-c",
                "user.name=Concurrent Author",
                "-c",
                "user.email=concurrent@example.invalid",
                "commit-tree",
                tree,
                "-p",
                base,
                "-m",
                "concurrent",
            ],
            cwd=bare,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout.strip()
        subprocess.run(
            ["git", "update-ref", "refs/heads/main", concurrent],
            cwd=bare,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    elif mutation == "rewind":
        subprocess.run(
            ["git", "update-ref", "refs/heads/main", root],
            cwd=bare,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    else:
        subprocess.run(
            ["git", "update-ref", "-d", "refs/heads/main"],
            cwd=bare,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    with pytest.raises(publication_git.GitCommandError, match="push"):
        client.push(str(bare), "main", base, candidate)

    remote = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "refs/heads/main"],
        cwd=bare,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
    expected_remote = {
        "advance": concurrent,
        "rewind": root,
        "delete": "",
    }[mutation]
    assert remote == expected_remote


def test_publication_rejects_an_unrelated_worktree_change(
    repository: Path,
    tmp_path: Path,
) -> None:
    candidate = write_candidate(tmp_path / "candidate.json", changed_snapshot())
    bundle = tmp_path / "bundle"
    refresh_contributions.build_publication_bundle(
        candidate,
        repository_root=repository,
        output_dir=bundle,
        base_sha=BASE_SHA,
        now=NOW,
    )
    git = FakeGitClient()
    git.worktree_paths.add("README.md")

    with pytest.raises(refresh_contributions.PublicationError, match="clean"):
        refresh_contributions.publish_publication_bundle(
            bundle,
            repository_root=repository,
            expected_base_sha=BASE_SHA,
            git_client=git,
            push=False,
            now=NOW,
        )

    assert git.commits == []
