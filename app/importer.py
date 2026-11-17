import hashlib
import json
from pathlib import Path

import pandas as pd
from sqlalchemy import text


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def stage_file(path, engine) -> int:
    """Load a CSV into stg_incident_raw. Returns the import_run_id.
    If this exact file already succeeded, do nothing and return that run's id."""
    path = Path(path)
    sha = file_sha256(path)

    # 1. Already imported successfully? Then do nothing.
    with engine.connect() as conn:
        existing = conn.execute(
            text("SELECT import_run_id FROM import_run "
                 "WHERE file_sha256 = :sha AND status = 'succeeded'"),
            {"sha": sha},
        ).scalar_one_or_none()
    if existing is not None:
        return existing

    # 2. Record a new run.
    with engine.begin() as conn:
        run_id = conn.execute(
            text("INSERT INTO import_run (file_name, file_sha256, status, started_at) "
                 "VALUES (:name, :sha, 'running', now()) RETURNING import_run_id"),
            {"name": path.name, "sha": sha},
        ).scalar_one()

    # 3. Stage every row in one transaction. On any error: mark failed, re-raise.
    try:
        df = pd.read_csv(path, dtype=str, encoding="latin-1", keep_default_na=False)
        rows = []
        for n, record in enumerate(df.to_dict("records"), start=1):
            raw = json.dumps(record, sort_keys=True)
            rows.append({
                "run": run_id,
                "n": n,
                "inc": record["Incident Number"],
                "raw": raw,
                "h": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            })
        with engine.begin() as conn:
            if rows:
                conn.execute(
                    text("INSERT INTO stg_incident_raw "
                         "(import_run_id, source_row_number, incident_number_raw, "
                         "raw_row, row_hash, outcome) "
                         "VALUES (:run, :n, :inc, CAST(:raw AS jsonb), :h, 'pending')"),
                    rows,
                )
            conn.execute(
                text("UPDATE import_run SET status = 'succeeded', finished_at = now(), "
                     "rows_read = :n WHERE import_run_id = :run"),
                {"n": len(rows), "run": run_id},
            )
    except Exception:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE import_run SET status = 'failed', finished_at = now() "
                     "WHERE import_run_id = :run"),
                {"run": run_id},
            )
        raise
    return run_id

def import_file(path, engine):
    """Stage a file, then validate and load it. Returns (import_run_id, counts)."""
    from app.loader import process_run

    run_id = stage_file(path, engine)
    return run_id, process_run(run_id, engine)