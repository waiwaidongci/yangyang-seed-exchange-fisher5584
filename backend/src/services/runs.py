from src.cache import wake_worker
from src.database import pool
from src.errors import Problem
from src.models import audit, datasets, runs


def _inputs_of(conn, run):
    inputs = runs.inputs_of(conn, run["id"])
    if not inputs and run["dataset_id"] is not None:
        inputs = [run["dataset_id"]]
    return inputs


def submit(data, actor_id, key):
    dataset_ids = data.inputs()
    with pool.connection() as conn:
        if datasets.missing_ids(conn, dataset_ids):
            raise Problem(404, "dataset_missing", "Observation batch was not found.")
        run_id, created = runs.enqueue(conn, data, dataset_ids, actor_id, key)
        run = runs.retrieve(conn, run_id)
        inputs = _inputs_of(conn, run)
        if set(inputs) != set(dataset_ids) or run["parameters"] != data.parameters.model_dump():
            raise Problem(409, "request_key_conflict", "Use a different idempotency key for this run.")
        run["dataset_ids"] = inputs
        if created:
            audit.record(conn, actor_id, "run.queued", run_id, {"dataset_ids": [str(item) for item in dataset_ids]})
    if created:
        wake_worker()
    return run


def detail(run_id):
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        run["dataset_ids"] = _inputs_of(conn, run)
    return run


def list_runs(state, limit, offset):
    with pool.connection() as conn:
        return runs.latest(conn, state.value if state else None, limit, offset)
