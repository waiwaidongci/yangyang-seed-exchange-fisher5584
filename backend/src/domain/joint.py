"""Merge paper-label observations that arrive through separate entrance batches.

Raw readings stay in their own entrance batch. A joint run only borrows them:
identical copies of one paper-label id count as a single sample, while a label
whose copies disagree is deferred and left out of the valid set for this run.
"""
import hashlib
import json


DEFERRED_LIMIT = 500


def merge(sources):
    """Combine entrance batches into this run's valid labels.

    Each source is a mapping with ``id`` (entrance batch id) and ``rows``.
    Returns ``(rows, report)`` where ``rows`` are the valid labels sorted by
    paper-label id and ``report`` describes the merge for the run record.
    """
    copies = {}
    order = []
    source_rows = {}
    for source in sources:
        dataset_id = str(source["id"])
        source_rows[dataset_id] = source_rows.get(dataset_id, 0)
        for row in source["rows"]:
            if row["id"] not in copies:
                copies[row["id"]] = []
                order.append(row["id"])
            copies[row["id"]].append((dataset_id, row))
            source_rows[dataset_id] += 1
    rows = []
    deferred = []
    shared = 0
    duplicates = 0
    for label_id in order:
        entries = copies[label_id]
        first = entries[0][1]
        if all(entry == first for _, entry in entries[1:]):
            rows.append(first)
            if len(entries) > 1:
                shared += 1
                duplicates += len(entries) - 1
        else:
            deferred.append({"id": label_id, "dataset_ids": sorted({dataset for dataset, _ in entries})})
    rows.sort(key=lambda row: row["id"])
    report = {
        "source_rows": source_rows,
        "unique_labels": len(rows),
        "shared_labels": shared,
        "duplicate_rows_removed": duplicates,
        "deferred_count": len(deferred),
        "deferred": deferred[:DEFERRED_LIMIT],
        "deferred_truncated": len(deferred) > DEFERRED_LIMIT,
    }
    return rows, report


def digest(rows):
    """Pin this run's valid labels with the same canonical form used at ingest."""
    return hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
    ).hexdigest()
