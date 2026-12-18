"""Exercise the actual Actions sweep with a controlled external measurement."""
import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = yaml.load(Path(".github/workflows/refresh.yml").read_text(), Loader=yaml.BaseLoader)
JOBS = WORKFLOW["jobs"]
STEPS = JOBS["refresh"]["steps"]
SWEEP = next(step for step in STEPS if step.get("id") == "sweep")


def test_all_triggers_serialize_rolling_drift_issue_updates():
    assert WORKFLOW["concurrency"] == {"group": "refresh", "cancel-in-progress": "false"}
    assert WORKFLOW["on"]["schedule"] == [{"cron": "0 6 * * *"}]
    assert "workflow_dispatch" in WORKFLOW["on"]


def test_only_proposals_can_write_branches_or_pull_requests():
    assert WORKFLOW["permissions"] == {}
    assert JOBS["refresh"]["permissions"] == {"contents": "read", "issues": "write"}
    assert JOBS["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    proposal = JOBS["propose"]
    assert proposal["permissions"] == {"contents": "write", "pull-requests": "write"}
    assert proposal["if"] == "github.event_name != 'push'"
    assert proposal["needs"] == "refresh"
    upload = next(step for step in STEPS if "actions/upload-artifact@" in step.get("uses", ""))
    assert JOBS["refresh"]["outputs"]["attempt"] == "${{ github.run_attempt }}"
    assert upload["with"]["name"] == "proposal-${{ github.run_attempt }}"
    assert upload["with"]["if-no-files-found"] == "error"
    assert upload["with"]["path"] == "${{ runner.temp }}/reconciliation.json"
    assert upload["if"] == "github.event_name != 'push'"
    download = next(step for step in proposal["steps"] if "download-artifact" in step.get("uses", ""))
    assert download["with"]["name"] == "proposal-${{ needs.refresh.outputs.attempt }}"
    assert download["with"]["path"] == "state"


@pytest.mark.parametrize("event", ["push", "schedule", "workflow_dispatch"])
@pytest.mark.parametrize("code", [0, 1, 2, 3, 4])
def test_sweep_preserves_reviewed_snapshot_for_every_trigger(tmp_path, event, code):
    snapshot = tmp_path / "state/reconciliation.json"
    snapshot.parent.mkdir()
    snapshot.write_text("reviewed")
    output = tmp_path / "output"
    probe = 'python3() { echo measured > "${4:-state/reconciliation.json}"; return "$RESULT"; }\n'
    subprocess.run(["bash", "-e", "-c", probe + SWEEP["run"]], cwd=tmp_path, check=True,
                   env={"PATH": os.environ["PATH"], "RESULT": str(code), "GITHUB_EVENT_NAME": event,
                        "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": str(tmp_path)})
    assert output.read_text().strip() == f"code={code}"
    assert snapshot.read_text() == "reviewed"
    assert (tmp_path / "reconciliation.json").read_text().strip() == "measured"


def test_publication_requires_successful_checks_for_every_trigger():
    assert JOBS["refresh"]["if"] == "github.ref == 'refs/heads/main'"
    assert JOBS["deploy"]["needs"] == ["refresh", "propose"]
    assert JOBS["deploy"]["if"] == (
        "!cancelled() && needs.refresh.result == 'success' && "
        "(github.event_name == 'push' || needs.propose.result == 'success')"
    )
    gate = next(step for step in STEPS if step.get("name", "").startswith("Refuse to publish"))
    assert gate["if"] == "steps.sweep.outputs.code != '0' && steps.sweep.outputs.code != '2'"
    assert gate["run"].strip().endswith("exit 1")
    upload = next(step for step in STEPS if "upload-pages-artifact" in step.get("uses", ""))
    validate = next(step for step in STEPS if 'cp "$RUNNER_TEMP/reconciliation.json"' in step.get("run", ""))
    assert STEPS.index(gate) < STEPS.index(upload) < STEPS.index(validate)
    assert "if" not in upload


def test_missing_sweep_log_stops_publication(tmp_path):
    probe = 'python3() { return 0; }\ntee() { return 1; }\n'
    result = subprocess.run(["bash", "-e", "-c", probe + SWEEP["run"]], cwd=tmp_path,
                            env={"GITHUB_EVENT_NAME": "push", "RUNNER_TEMP": str(tmp_path),
                                 "GITHUB_OUTPUT": str(tmp_path / "output")})
    assert result.returncode != 0


@pytest.mark.parametrize("code", ["3", "4"])
def test_failure_report_before_a_measurement_is_written(tmp_path, code):
    report = next(step for step in STEPS if "github-script" in step.get("uses", ""))
    (tmp_path / "state").mkdir()
    (tmp_path / "state/reconciliation.json").write_text(
        '{"article":{"message_id":"123"},"checked_at":"2026-08-18T06:00:00Z"}'
    )
    # Execute the workflow's reporter with a local issue sink.
    script = """
        const context = {repo: {owner: 'owner', repo: 'project'}, runId: 456};
        const issues = {listForRepo: async () => ({data: []}), create: async i => console.log(i.body)};
        const github = {rest: {issues}};
        (async () => {
    """ + report["with"]["script"] + "\n})();"
    body = subprocess.check_output(
        ["node", "-e", script], cwd=tmp_path, text=True,
        env={"PATH": os.environ["PATH"], "RUNNER_TEMP": str(tmp_path), "FAILED": "true",
             "PHASE": "Refresh", "SWEEP_CODE": code, "GITHUB_SERVER_URL": "https://example.invalid",
             "GITHUB_REPOSITORY": "owner/project"},
    )
    assert "https://example.invalid/owner/project/actions/runs/456" in body
    if code == "3":
        assert "Article 123  2026-08-18T06:00:00Z -> UNREACHABLE" in body
    else:
        assert "UNREACHABLE" not in body


def test_failed_proposal_validation_stops_deployment_but_reports_evidence(tmp_path):
    validation = next(step for step in STEPS if step.get("id") == "candidate")
    report = next(step for step in STEPS if "github-script" in step.get("uses", ""))
    assert STEPS.index(validation) < STEPS.index(report)
    assert report["if"] == "!cancelled() && (failure() || steps.sweep.outputs.code == '2')"
    assert "steps.candidate.outcome" in report["env"]["PHASE"]
    assert "context.runId" in report["with"]["script"]
    (tmp_path / "state").mkdir()
    (tmp_path / "reconciliation.json").write_text("candidate")
    commands = 'pytest() { return "$TEST"; }\npython3() { return "$LINK"; }\n'
    for test, link, expected in [(1, 0, 1), (0, 4, 4), (0, 0, 0)]:
        result = subprocess.run(["bash", "-e", "-c", commands + validation["run"]], cwd=tmp_path,
                                env={"RUNNER_TEMP": str(tmp_path), "TEST": str(test), "LINK": str(link)})
        assert result.returncode == expected
        assert (tmp_path / "state/reconciliation.json").read_text() == "candidate"
