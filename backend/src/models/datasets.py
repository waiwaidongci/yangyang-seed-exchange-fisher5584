from uuid import uuid4

from psycopg.types.json import Jsonb


SUMMARY = "id, name, checksum, row_count, created_at, withdrawn_at"


def insert(conn, name, checksum, rows, actor_id):
    created = conn.execute(
        f"INSERT INTO datasets(id,name,checksum,rows,row_count,created_by) "
        f"VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(name) DO NOTHING RETURNING {SUMMARY}",
        (uuid4(), name, checksum, Jsonb(rows), len(rows), actor_id),
    ).fetchone()
    if created:
        return created, True
    return conn.execute(f"SELECT {SUMMARY} FROM datasets WHERE name=%s", (name,)).fetchone(), False


def retrieve(conn, dataset_id, lock=False):
    statement = "SELECT * FROM datasets WHERE id=%s FOR UPDATE" if lock else "SELECT * FROM datasets WHERE id=%s"
    return conn.execute(statement, (dataset_id,)).fetchone()


def summary(conn, dataset_id):
    return conn.execute(f"SELECT {SUMMARY} FROM datasets WHERE id=%s", (dataset_id,)).fetchone()


def latest(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUMMARY} FROM datasets ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def missing_ids(conn, dataset_ids):
    found = {
        row["id"]
        for row in conn.execute("SELECT id FROM datasets WHERE id = ANY(%s::uuid[])", (dataset_ids,)).fetchall()
    }
    return [dataset_id for dataset_id in dataset_ids if dataset_id not in found]


def withdrawn_ids(conn, dataset_ids):
    return [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM datasets WHERE id = ANY(%s::uuid[]) AND withdrawn_at IS NOT NULL", (dataset_ids,),
        ).fetchall()
    ]


def mark_withdrawn(conn, dataset_id):
    return conn.execute(
        "UPDATE datasets SET withdrawn_at=now() WHERE id=%s AND withdrawn_at IS NULL RETURNING id",
        (dataset_id,),
    ).fetchone()
