import json
import logging

from src.database import pool
from src.domain import algorithm, decision, joint
from src.domain.contract import Parameters
from src.models import audit, datasets, runs


logger = logging.getLogger(__name__)


def process_one():
    with pool.connection() as conn:
        job = runs.claim(conn)
        if job is None:
            return False
        dataset_ids = runs.inputs_of(conn, job["id"])
        if not dataset_ids and job["dataset_id"] is not None:
            dataset_ids = [job["dataset_id"]]
        # Withdrawn batches drop out here; labels still recorded in a surviving
        # entrance keep counting through that entrance's copy.
        sources = []
        for dataset_id in dataset_ids:
            dataset = datasets.retrieve(conn, dataset_id)
            if dataset is not None and dataset["withdrawn_at"] is None:
                sources.append(dataset)
    report = None
    failure = None
    try:
        if not sources:
            raise ValueError("Every input batch for this run has been withdrawn.")
        parameters = Parameters.model_validate(job["parameters"])
        merged, merge_report = joint.merge(sources)
        result = algorithm.evaluate(merged, parameters)
        records = result["records"]
        if not records or any(set(record) != set(records[0]) for record in records):
            raise ValueError("Calculation returned inconsistent output rows.")
        inputs = [{"dataset_id": str(source["id"]), "sha256": source["checksum"]} for source in sources]
        report = {
            "inputs": inputs,
            "dataset_sha256": inputs[0]["sha256"] if len(inputs) == 1 else joint.digest(merged),
            "observations": len(merged),
            "merge": merge_report,
            "metrics": result["metrics"],
            "diagnostics": result["diagnostics"],
            "handoff": decision.handoff(result),
            "artifact": {"columns": list(records[0]), "records": records},
        }
        json.dumps(report, allow_nan=False)
    except ValueError as error:
        failure = str(error)[:300]
        report = None
    except Exception:
        logger.exception("Run %s failed", job["id"])
        failure = "Calculation failed. Review the runtime log and submit a new run."
        report = None
    with pool.connection() as conn:
        saved = runs.finish(conn, job["id"], job["claim_token"], report, failure)
        if saved:
            audit.record(conn, job["created_by"], "run.failed" if failure else "run.succeeded", job["id"], {"attempt": job["attempts"]})
    return True
