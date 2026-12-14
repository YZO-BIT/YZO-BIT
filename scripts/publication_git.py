"""Small, explicit Git interface used by the publication boundary."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


class GitCommandError(RuntimeError):
    """Raised when a required Git command fails."""


class SubprocessGitClient:
    """Run only the narrow set of Git commands needed for guarded publication."""

    def __init__(self, repository_root: Path) -> None:
        self.repository_root = Path(repository_root)

    def _run(
        self,
        *arguments: str,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["git", *arguments],
            cwd=self.repository_root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if check and result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise GitCommandError(f"git {' '.join(arguments)} failed: {detail}")
        return result

    def head(self) -> str:
        return self._run("rev-parse", "HEAD").stdout.strip()

    def remote_head(self, remote: str, branch: str) -> str:
        result = self._run(
            "ls-remote",
            "--refs",
            remote,
            f"refs/heads/{branch}",
            check=False,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise GitCommandError(f"cannot read {remote}/{branch}: {detail}")
        first_line = result.stdout.strip().splitlines()
        if not first_line:
            raise GitCommandError(f"remote branch {remote}/{branch} does not exist")
        return first_line[0].split()[0]

    def status_paths(self) -> set[str]:
        changed = self._run("diff", "--name-only", "-z", "HEAD", "--").stdout
        untracked = self._run(
            "ls-files",
            "--others",
            "--exclude-standard",
            "-z",
        ).stdout
        paths = {
            item
            for item in f"{changed}\0{untracked}".split("\0")
            if item
        }
        return paths

    def add(self, paths: list[str]) -> None:
        if not paths:
            return
        self._run("add", "--", *paths)

    def staged_paths_set(self) -> set[str]:
        output = self._run(
            "diff",
            "--cached",
            "--name-only",
            "-z",
            "HEAD",
            "--",
        ).stdout
        return {item for item in output.split("\0") if item}

    def diff_check(self) -> None:
        self._run("diff", "--cached", "--check")

    def unstage_paths(self, paths: list[str]) -> None:
        if not paths:
            return
        self._run(
            "restore",
            "--staged",
            "--source=HEAD",
            "--",
            *paths,
        )

    def commit(self, message: str, expected_parent: str) -> str:
        tree = self._run("write-tree").stdout.strip()
        commit = self._run(
            "-c",
            "user.name=github-actions[bot]",
            "-c",
            "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit-tree",
            tree,
            "-p",
            expected_parent,
            "-m",
            message,
        ).stdout.strip()
        self._run("update-ref", "HEAD", commit, expected_parent)
        return commit

    def commits_since(self, base: str) -> int:
        output = self._run("rev-list", "--count", f"{base}..HEAD").stdout.strip()
        return int(output)

    def push(
        self,
        remote: str,
        branch: str,
        expected_base_sha: str,
        commit_sha: str,
    ) -> None:
        """Fast-forward one child commit while leasing the exact remote base."""
        if not re.fullmatch(r"[0-9a-f]{40}", expected_base_sha):
            raise GitCommandError("expected base SHA is invalid")
        if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
            raise GitCommandError("publication commit SHA is invalid")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch):
            raise GitCommandError("branch name is invalid")
        if any(part in {"", ".", ".."} for part in branch.split("/")):
            raise GitCommandError("branch name is invalid")

        resolved_commit = self._run(
            "rev-parse",
            f"{commit_sha}^{{commit}}",
        ).stdout.strip()
        if resolved_commit != commit_sha:
            raise GitCommandError("publication commit is not a commit object")
        parent = self._run(
            "rev-parse",
            f"{commit_sha}^",
        ).stdout.strip()
        if parent != expected_base_sha:
            raise GitCommandError(
                "publication commit is not the exact fast-forward child "
                f"of {expected_base_sha}"
            )
        ancestry = self._run(
            "merge-base",
            "--is-ancestor",
            expected_base_sha,
            commit_sha,
            check=False,
        )
        if ancestry.returncode != 0:
            raise GitCommandError("publication commit is not a fast-forward")

        reference = f"refs/heads/{branch}"
        self._run(
            "push",
            f"--force-with-lease={reference}:{expected_base_sha}",
            remote,
            f"{commit_sha}:{reference}",
        )
