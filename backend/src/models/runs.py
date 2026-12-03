from uuid import uuid4

from psycopg.types.json import Jsonb


SUMMARY = "id, dataset_id, parameters, state, attempts, created_at, finished_at, failure"
INPUTS = """COALESCE((SELECT array_agg(ri.dataset_id ORDER BY ri.dataset_id)
    FROM run_inputs ri WHERE ri.run_id = runs.id), '{}'::uuid[]) AS dataset_ids"""


def enqueue(conn, data, dataset_ids, actor, key):
    params = Jsonb(data.parameters.model_dump())
    created = conn.execute(
        """INSERT INTO runs(id,dataset_id,parameters,created_by,request_key)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT(created_by,request_key) DO NOTHING RETURNING id""",
        (uuid4(), data.dataset_id, params, actor, key),
    ).fetchone()
    if created is None:
        row = conn.execute("SELECT id FROM runs WHERE created_by=%s AND request_key=%s", (actor, key)).fetchone()
        return row["id"], False
    for dataset_id in dataset_ids:
        conn.execute("INSERT INTO run_inputs(run_id,dataset_id) VALUES (%s,%s)", (created["id"], dataset_id))
    return created["id"], True


def inputs_of(conn, run_id):
    return [
        row["dataset_id"]
        for row in conn.execute(
            "SELECT dataset_id FROM run_inputs WHERE run_id=%s ORDER BY dataset_id", (run_id,),
        ).fetchall()
    ]


def retrieve(conn, run_id, lock=False):
    statement = "SELECT * FROM runs WHERE id=%s FOR UPDATE" if lock else "SELECT * FROM runs WHERE id=%s"
    return conn.execute(statement, (run_id,)).fetchone()


def latest(conn, state, limit, offset):
    if state is None:
        query = f"SELECT {SUMMARY}, {INPUTS} FROM runs"
        args = ()
    else:
        query = f"SELECT {SUMMARY}, {INPUTS} FROM runs WHERE state=%s"
        args = (state,)
    return conn.execute(query + " ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s", (*args, limit, offset)).fetchall()


def affected_by_dataset(conn, dataset_id):
    """Lock every unfinished or unsigned run that reads the given entrance batch."""
    return conn.execute(
        """SELECT r.id FROM runs r
        WHERE (r.dataset_id=%s OR EXISTS (SELECT 1 FROM run_inputs ri WHERE ri.run_id=r.id AND ri.dataset_id=%s))
        AND r.state IN ('queued','running','succeeded')
        ORDER BY r.created_at, r.id FOR UPDATE""",
        (dataset_id, dataset_id),
    ).fetchall()


def requeue(conn, run_id):
    return conn.execute(
        """UPDATE runs SET state='queued', attempts=0, report=NULL, failure=NULL, finished_at=NULL,
        claim_token=NULL, lease_until=NULL WHERE id=%s AND state IN ('queued','running','succeeded') RETURNING id""",
        (run_id,),
    ).fetchone()


def claim(conn):
    job = conn.execute(
        """WITH candidate AS (
            SELECT id FROM runs
            WHERE state='queued' OR (state='running' AND lease_until<now() AND attempts<3)
            ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1
        ) UPDATE runs r SET state='running', attempts=r.attempts+1, claim_token=%s,
            lease_until=now()+interval '3 minutes'
        FROM candidate c WHERE r.id=c.id RETURNING r.*""", (uuid4(),),
    ).fetchone()
    if job is None:
        conn.execute(
            """UPDATE runs SET state='failed', failure='Worker lease expired three times.',
            finished_at=now(), claim_token=NULL, lease_until=NULL
            WHERE state='running' AND lease_until<now() AND attempts>=3"""
        )
    return job


def finish(conn, run_id, claim_token, report, failure):
    state = "failed" if failure else "succeeded"
    payload = Jsonb(report) if report is not None else None
    return conn.execute(
        """UPDATE runs SET state=%s, report=%s, failure=%s, finished_at=now(),
        lease_until=NULL, claim_token=NULL WHERE id=%s AND claim_token=%s AND state='running' RETURNING id""",
        (state, payload, failure, run_id, claim_token),
    ).fetchone()
