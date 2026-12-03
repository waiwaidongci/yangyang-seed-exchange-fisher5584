from psycopg.types.json import Jsonb


def retrieve(conn, run_id):
    return conn.execute(
        "SELECT run_id, signed_by, snapshot, created_at FROM releases WHERE run_id=%s", (run_id,),
    ).fetchone()


def exists(conn, run_id):
    return conn.execute("SELECT 1 FROM releases WHERE run_id=%s", (run_id,)).fetchone() is not None


def insert(conn, run_id, actor_id, snapshot):
    conn.execute(
        "INSERT INTO releases(run_id,signed_by,snapshot) VALUES (%s,%s,%s) ON CONFLICT(run_id) DO NOTHING",
        (run_id, actor_id, Jsonb(snapshot)),
    )
    return retrieve(conn, run_id)
