"""Joint entrance merging: dedup, deferral, withdrawal survival, determinism."""
from src.domain import algorithm, decision, joint
from src.domain.contract import Parameters
from src.domain.fixture import sample_rows


def source(dataset_id, rows):
    return {"id": dataset_id, "rows": rows}


def label(label_id, desk="DESK-01", verdict="release", contrast=80.0):
    return {
        "id": label_id, "desk": desk, "verdict": verdict,
        "label_contrast": contrast, "label_blank_mm": 30.0, "closure_overlap_mm": 15.0,
        "marker_smear_mm": 3.0, "paper_gsm": 120.0, "bag_width_mm": 100.0,
    }


def test_identical_copies_count_once():
    rows = [label(f"label-{i:03d}") for i in range(4)]
    merged, report = joint.merge([source("entrance-a", rows), source("entrance-b", list(rows))])
    assert merged == sorted(rows, key=lambda row: row["id"])
    assert report["unique_labels"] == 4
    assert report["shared_labels"] == 4
    assert report["duplicate_rows_removed"] == 4
    assert report["deferred_count"] == 0
    assert report["source_rows"] == {"entrance-a": 4, "entrance-b": 4}


def test_conflicting_label_is_deferred():
    original = label("label-001", contrast=80.0)
    altered = label("label-001", contrast=55.5)
    merged, report = joint.merge([source("entrance-a", [original]), source("entrance-b", [altered])])
    assert merged == []
    assert report["deferred_count"] == 1
    assert report["deferred"] == [{"id": "label-001", "dataset_ids": ["entrance-a", "entrance-b"]}]
    assert report["unique_labels"] == 0


def test_labels_survive_through_remaining_entrance():
    shared = [label(f"shared-{i:03d}") for i in range(3)]
    only_a = [label("only-a-001")]
    merged_both, _ = joint.merge([source("entrance-a", shared + only_a), source("entrance-b", list(shared))])
    merged_after_withdrawal, report = joint.merge([source("entrance-b", list(shared))])
    assert {row["id"] for row in merged_both} == {row["id"] for row in shared + only_a}
    assert {row["id"] for row in merged_after_withdrawal} == {row["id"] for row in shared}
    assert report["unique_labels"] == 3


def test_merge_is_order_independent():
    rows_a = [label(f"label-{i:03d}") for i in range(3)]
    rows_b = [label(f"label-{i:03d}") for i in range(1, 4)]
    first, _ = joint.merge([source("entrance-a", rows_a), source("entrance-b", rows_b)])
    second, _ = joint.merge([source("entrance-b", rows_b), source("entrance-a", rows_a)])
    assert first == second
    assert joint.digest(first) == joint.digest(second)


def test_joint_evaluation_matches_single_source_when_b_duplicates_a():
    rows_a = sample_rows()
    merged, report = joint.merge([source("entrance-a", rows_a), source("entrance-b", list(rows_a))])
    assert report["unique_labels"] == len(rows_a)
    parameters = Parameters()
    joint_result = algorithm.evaluate(merged, parameters)
    single_result = algorithm.evaluate(rows_a, parameters)
    assert joint_result["metrics"] == single_result["metrics"]
    assert joint_result["diagnostics"]["holdout_desks"] == single_result["diagnostics"]["holdout_desks"]
    holdout = set(joint_result["diagnostics"]["holdout_desks"])
    assert holdout and holdout.isdisjoint({row["desk"] for row in rows_a} - holdout)
    assert decision.handoff(joint_result)["eligible"] is True


def test_deferred_labels_leave_the_valid_set():
    rows_a = sample_rows()
    conflicting = [dict(row, label_contrast=row["label_contrast"] - 30.0) for row in rows_a[:10]]
    merged, report = joint.merge([source("entrance-a", rows_a), source("entrance-b", conflicting)])
    assert report["deferred_count"] == 10
    assert report["unique_labels"] == len(rows_a) - 10
    assert {row["id"] for row in merged}.isdisjoint({row["id"] for row in conflicting})
    result = algorithm.evaluate(merged, Parameters())
    assert result["diagnostics"]["training_rows"] + result["diagnostics"]["holdout_rows"] == len(merged)
