"""Static contracts for the read-only CI and guarded publication workflows."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.static

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
UPDATE_WORKFLOW = WORKFLOWS / "update-profile-art.yml"
CI_WORKFLOW = WORKFLOWS / "ci.yml"
LOCKS = (
    ROOT / "requirements" / "refresh.lock",
    ROOT / "requirements" / "ci.lock",
)
PINNED_ACTIONS = {
    "actions/checkout",
    "actions/setup-python",
    "actions/upload-artifact",
    "actions/download-artifact",
}
EXPECTED_LOCK_PACKAGES = {
    "ci.lock": {
        "beautifulsoup4",
        "certifi",
        "charset-normalizer",
        "colorama",
        "fonttools",
        "idna",
        "iniconfig",
        "numpy",
        "packaging",
        "pillow",
        "pluggy",
        "pygments",
        "pyyaml",
        "pytest",
        "requests",
        "soupsieve",
        "urllib3",
        "websockets",
    },
    "refresh.lock": {
        "beautifulsoup4",
        "certifi",
        "charset-normalizer",
        "fonttools",
        "idna",
        "requests",
        "soupsieve",
        "urllib3",
    },
}


def load_workflow(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def steps(workflow: dict) -> list[dict]:
    return [
        step
        for job in workflow["jobs"].values()
        for step in job.get("steps", [])
    ]


def test_update_workflow_has_only_schedule_and_main_dispatch() -> None:
    workflow = load_workflow(UPDATE_WORKFLOW)
    triggers = workflow["on"]

    assert set(triggers) == {"schedule", "workflow_dispatch"}
    assert triggers["schedule"] == [{"cron": "17 6 * * *"}]
    assert "push" not in triggers
    assert "pull_request_target" not in triggers
    assert "github.ref == 'refs/heads/main'" in workflow["jobs"]["refresh"]["if"]


def test_update_workflow_concurrency_does_not_cancel_runs() -> None:
    workflow = load_workflow(UPDATE_WORKFLOW)
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    assert workflow["concurrency"]["group"]


def test_ci_concurrency_does_not_cancel_runs() -> None:
    workflow = load_workflow(CI_WORKFLOW)
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    assert workflow["concurrency"]["group"]


def test_update_workflow_separates_read_and_write_permissions() -> None:
    workflow = load_workflow(UPDATE_WORKFLOW)
    assert workflow["permissions"] == {"contents": "read"}

    for name in ("refresh", "validate"):
        assert workflow["jobs"][name]["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["publish"]["permissions"] == {"contents": "write"}
    assert workflow["jobs"]["publish"]["needs"] == ["refresh", "validate"]


def test_all_workflow_jobs_have_explicit_runner_and_timeout() -> None:
    for path in (UPDATE_WORKFLOW, CI_WORKFLOW):
        workflow = load_workflow(path)
        for name, job in workflow["jobs"].items():
            assert job["runs-on"] == "ubuntu-24.04", (path.name, name)
            assert int(job["timeout-minutes"]) > 0, (path.name, name)


def test_actions_and_python_are_fully_pinned() -> None:
    for path in (UPDATE_WORKFLOW, CI_WORKFLOW):
        workflow = load_workflow(path)
        for step in steps(workflow):
            if "uses" not in step:
                continue
            action, revision = step["uses"].split("@", 1)
            assert action in PINNED_ACTIONS, (path.name, action)
            assert re.fullmatch(r"[0-9a-f]{40}", revision), (path.name, step["uses"])

        setup_steps = [
            step
            for step in steps(workflow)
            if step.get("uses", "").startswith("actions/setup-python@")
        ]
        assert setup_steps
        assert all(
            step["with"]["python-version"] == "3.11.14"
            for step in setup_steps
        )


def test_checkouts_never_persist_credentials() -> None:
    for path in (UPDATE_WORKFLOW, CI_WORKFLOW):
        workflow = load_workflow(path)
        checkouts = [
            step
            for step in steps(workflow)
            if step.get("uses", "").startswith("actions/checkout@")
        ]
        assert checkouts
        assert all(
            step["with"]["persist-credentials"] == "false"
            for step in checkouts
        )


def test_workflows_install_only_hash_pinned_dependencies() -> None:
    for path in (UPDATE_WORKFLOW, CI_WORKFLOW):
        text = path.read_text(encoding="utf-8")
        assert "--require-hashes" in text
        assert "--only-binary=:all:" in text
        assert "requirements/refresh.lock" in text or "requirements/ci.lock" in text
        assert "pip install --upgrade pip" not in text
        assert "requests==" not in text
        assert "beautifulsoup4==" not in text


def test_no_third_party_commit_action_or_unconditional_force_push_exists() -> None:
    for path in (UPDATE_WORKFLOW, CI_WORKFLOW):
        text = path.read_text(encoding="utf-8").lower()
        assert "git-auto-commit-action" not in text
        assert "push --force" not in text
        assert "pull_request_target" not in text
    git_source = (ROOT / "scripts" / "publication_git.py").read_text(encoding="utf-8")
    assert '"push",' in git_source
    assert '"--force-with-lease={reference}:{expected_base_sha}"' in git_source
    assert '"merge-base",' in git_source
    assert re.search(r'"--force(?:[ =]|$)', git_source) is None


def test_update_workflow_uses_only_the_built_in_github_token() -> None:
    text = UPDATE_WORKFLOW.read_text(encoding="utf-8")
    assert "${{ github.token }}" in text
    assert "secrets." not in text
    assert "GITHUB_TOKEN" in text


def test_update_workflow_runs_the_complete_offline_suite_before_publication() -> None:
    workflow = load_workflow(UPDATE_WORKFLOW)
    validate_commands = "\n".join(
        step.get("run", "")
        for step in workflow["jobs"]["validate"].get("steps", [])
    )

    assert "not browser and not network" in validate_commands
    assert "-m browser" not in validate_commands
    assert "-m network" not in validate_commands


def test_publish_token_is_supplied_without_persistent_git_config_changes() -> None:
    text = UPDATE_WORKFLOW.read_text(encoding="utf-8")
    assert "git config --local" not in text
    assert "GIT_CONFIG_COUNT" in text
    assert "GIT_CONFIG_KEY_0" in text
    assert "GIT_CONFIG_VALUE_0" in text


def test_publish_artifact_is_downloaded_outside_the_checkout() -> None:
    workflow = load_workflow(UPDATE_WORKFLOW)
    download_steps = [
        step
        for step in steps(workflow)
        if step.get("uses", "").startswith("actions/download-artifact@")
        and step.get("with", {}).get("name", "").startswith("contribution-publication-")
    ]
    assert len(download_steps) == 1
    path = download_steps[0]["with"]["path"]
    assert "${{ runner.temp }}" in path
    assert "artifacts/bundle" not in path


def test_ci_workflow_is_read_only_and_has_isolated_categories() -> None:
    workflow = load_workflow(CI_WORKFLOW)
    assert workflow["permissions"] == {"contents": "read"}
    assert set(workflow["jobs"]) == {"offline", "browser", "network"}
    assert all(
        job["permissions"] == {"contents": "read"}
        for job in workflow["jobs"].values()
    )

    commands = "\n".join(
        step.get("run", "")
        for job in workflow["jobs"].values()
        for step in job.get("steps", [])
    )
    assert 'not browser and not network' in commands
    assert "-m browser" in commands
    assert "-m network" in commands
    assert "pull_request_target" not in workflow["on"]


@pytest.mark.parametrize("lock_path", LOCKS, ids=lambda path: path.name)
def test_dependency_locks_pin_every_package_and_hash(lock_path: Path) -> None:
    text = lock_path.read_text(encoding="utf-8")
    requirement_starts = re.findall(r"(?m)^([A-Za-z0-9_.-]+)==([^\s\\]+)", text)
    assert requirement_starts
    assert {name.lower() for name, _version in requirement_starts} == (
        EXPECTED_LOCK_PACKAGES[lock_path.name]
    )
    for name, version in requirement_starts:
        assert re.fullmatch(r"[0-9][A-Za-z0-9.!+_-]*", version), (name, version)

    blocks = re.split(r"(?m)(?=^[A-Za-z0-9_.-]+==)", text)
    for block in blocks:
        if not block.strip() or block.lstrip().startswith("#"):
            continue
        assert "--hash=sha256:" in block, block
        assert len(re.findall(r"--hash=sha256:[0-9a-f]{64}", block)) >= 1, block


def test_workflow_files_are_valid_yaml() -> None:
    for path in (UPDATE_WORKFLOW, CI_WORKFLOW):
        parsed = load_workflow(path)
        assert isinstance(parsed, dict)
        assert "jobs" in parsed
        assert "on" in parsed
