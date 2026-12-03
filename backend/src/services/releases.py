"""Signing and read-back of release snapshots.

Signing is confirmed under the run row lock, in the same lock order a dataset
withdrawal takes. A withdrawal confirmed first sends the run back for
recomputation, so signing then fails; a signature confirmed first makes the
snapshot immutable, and withdrawals leave it untouched. Read-back always
returns the stored snapshot as it was signed.
"""
from datetime import datetime, timezone

from src.database import pool
from src.domain.contract import RESOURCE
from src.enums import RunState, Verdict
from src.errors import Problem
from src.models import audit, datasets, releases, reviews, runs, users


def _report_inputs(run):
    report = run["report"]
    inputs = report.get("inputs")
    if inputs:
        return inputs
    return [{"dataset_id": str(run["dataset_id"]), "sha256": report["dataset_sha256"]}]


def sign(run_id, actor_id):
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id, lock=True)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        existing = releases.retrieve(conn, run_id)
        if existing is not None:
            return existing["snapshot"]
        if run["state"] != RunState.SUCCEEDED:
            raise Problem(409, "run_not_complete", "Signing requires a successful run.")
        review = reviews.retrieve(conn, run_id)
        if review is None or review["verdict"] != Verdict.APPROVE:
            raise Problem(409, "review_required", "Signing requires an approving review.")
        report = run["report"]
        if not report["handoff"]["eligible"]:
            raise Problem(409, "gate_not_met", "The reported value did not meet the handoff rule.")
        inputs = _report_inputs(run)
        if datasets.withdrawn_ids(conn, [item["dataset_id"] for item in inputs]):
            raise Problem(409, "inputs_withdrawn", "An input batch was withdrawn; the run is being recomputed.")
        signer = users.by_id(conn, actor_id)
        snapshot = {
            "release_id": str(run_id),
            "resource": RESOURCE,
            "dataset_id": str(run["dataset_id"]) if run["dataset_id"] else None,
            "inputs": inputs,
            "dataset_sha256": report["dataset_sha256"],
            "observations": report["observations"],
            "merge": report.get("merge"),
            "metrics": report["metrics"],
            "diagnostics": report["diagnostics"],
            "handoff": report["handoff"],
            "artifact": report["artifact"],
            "review": {
                "verdict": review["verdict"],
                "note": review["note"],
                "reviewer": review["reviewer"],
                "created_at": review["created_at"].isoformat(),
            },
            "signed_by": signer["username"] if signer else None,
            "signed_at": datetime.now(timezone.utc).isoformat(),
        }
        releases.insert(conn, run_id, actor_id, snapshot)
        audit.record(
            conn, actor_id, "release.signed", run_id,
            {"inputs": [item["dataset_id"] for item in inputs], "observations": report["observations"]},
        )
        return snapshot


def read(run_id):
    with pool.connection() as conn:
        release = releases.retrieve(conn, run_id)
    if release is None:
        raise Problem(404, "release_missing", "The run has no signed release.")
    return release["snapshot"]
