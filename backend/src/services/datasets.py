import hashlib
import json

from src.cache import wake_worker
from src.database import pool
from src.domain.contract import MIN_ROWS, normalize
from src.errors import Problem
from src.models import audit, datasets, releases, reviews, runs


def prepare(data):
    try:
        rows = normalize([row.model_dump() for row in data.rows])
    except ValueError as error:
        raise Problem(422, "invalid_observations", str(error)) from None
    if len(rows) < MIN_ROWS:
        raise Problem(422, "insufficient_rows", f"This project requires at least {MIN_ROWS} observations.")
    checksum = hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
    ).hexdigest()
    return rows, checksum


def ingest(data, actor_id):
    rows, checksum = prepare(data)
    with pool.connection() as conn:
        item, created = datasets.insert(conn, data.name, checksum, rows, actor_id)
        if item["checksum"] != checksum:
            raise Problem(409, "dataset_name_conflict", "That name already identifies different observations.")
        if created:
            audit.record(conn, actor_id, "dataset.ingested", item["id"], {"rows": len(rows), "checksum": checksum})
    return item


def withdraw(dataset_id, actor_id):
    """Confirm an entrance withdrawal once, in lock order with release signing.

    Every run that still reads the batch and has no signed release is sent back
    to the queue so it is recomputed from the surviving entrances; labels that
    remain recorded elsewhere keep counting. Reviews of those old boundaries are
    voided so they can never be signed. Signed releases are left untouched.
    """
    with pool.connection() as conn:
        dataset = datasets.retrieve(conn, dataset_id, lock=True)
        if dataset is None:
            raise Problem(404, "dataset_missing", "Observation batch was not found.")
        if dataset["withdrawn_at"] is not None:
            return datasets.summary(conn, dataset_id)
        datasets.mark_withdrawn(conn, dataset_id)
        requeued = []
        voided = 0
        for row in runs.affected_by_dataset(conn, dataset_id):
            if releases.exists(conn, row["id"]):
                continue
            if reviews.delete(conn, row["id"]) is not None:
                voided += 1
            if runs.requeue(conn, row["id"]) is not None:
                requeued.append(str(row["id"]))
        audit.record(
            conn, actor_id, "dataset.withdrawn", dataset_id,
            {"requeued_runs": requeued, "reviews_voided": voided},
        )
        item = datasets.summary(conn, dataset_id)
    if requeued:
        wake_worker()
    return item


def detail(dataset_id):
    with pool.connection() as conn:
        record = datasets.retrieve(conn, dataset_id)
    if record is None:
        raise Problem(404, "dataset_missing", "Observation batch was not found.")
    return {**record, "preview": record["rows"][:5]}


def list_batches(limit, offset):
    with pool.connection() as conn:
        return datasets.latest(conn, limit, offset)
