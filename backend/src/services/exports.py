import csv
import io

from src.domain import handoff
from src.services import releases


def render_csv(release):
    artifact = release["artifact"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=artifact["columns"])
    writer.writeheader()
    for row in artifact["records"]:
        # Untrusted sample IDs and categories must not become spreadsheet formulas.
        safe = {
            key: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
            for key, value in row.items()
        }
        writer.writerow(safe)
    return buffer.getvalue()


def allocation(run_id, capacity):
    released = releases.read(run_id)
    plan = handoff.plan(released["artifact"]["records"], capacity)
    return {
        **plan,
        "capacity": capacity,
        "release_id": released["release_id"],
        "dataset_sha256": released["dataset_sha256"],
        "action": released["handoff"]["action"],
    }
