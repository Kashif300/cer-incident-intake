"""Turn pending staged rows into validated rows in the core tables."""
from sqlalchemy import text

from app.transform import transform_row


def upsert(conn, table, row, key, where=None):
    columns = list(row)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != key)
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) "
        f"VALUES ({', '.join(':' + c for c in columns)}) "
        f"ON CONFLICT ({key}) DO UPDATE SET {updates}"
    )
    if where:
        sql += f" WHERE {where}"
    conn.execute(text(sql), row)


def get_company_id(conn, name):
    return conn.execute(
        text("INSERT INTO company (company_name) VALUES (:n) "
             "ON CONFLICT (company_name) DO UPDATE SET company_name = EXCLUDED.company_name "
             "RETURNING company_id"),
        {"n": name},
    ).scalar_one()


def process_run(run_id, engine) -> dict:
    """Validate and load every 'pending' staged row of one import run.
    All-or-nothing: one transaction. Safe to call again (nothing pending = nothing to do)."""
    with engine.begin() as conn:
        pending = conn.execute(
            text("SELECT stg_row_id, raw_row, row_hash FROM stg_incident_raw "
                 "WHERE import_run_id = :run AND outcome = 'pending' "
                 "ORDER BY source_row_number"),
            {"run": run_id},
        ).all()

        seen = set()
        for stg_row_id, raw, row_hash in pending:
            result = transform_row(raw)
            incident_number = (raw.get("Incident Number") or "").strip() or None

            if not result.rejected:
                if incident_number in seen:
                    result.issues.append(
                        ("reject", "DUPLICATE_ID", f"{incident_number} appears more than once in this file"))
                else:
                    seen.add(incident_number)

            for severity, code, detail in result.issues:
                conn.execute(
                    text("INSERT INTO validation_issue "
                         "(import_run_id, stg_row_id, incident_number, severity, reason_code, detail) "
                         "VALUES (:run, :stg, :inc, :sev, :code, :detail)"),
                    {"run": run_id, "stg": stg_row_id, "inc": incident_number,
                     "sev": severity, "code": code, "detail": detail},
                )

            if result.rejected:
                outcome = "rejected"
            else:
                outcome = "loaded"
                company_id = get_company_id(conn, result.company_name)
                incident = dict(result.incident, company_id=company_id,
                                row_hash=row_hash, last_import_run_id=run_id)
                upsert(conn, "incident", incident, "incident_number",
                       where="incident.row_hash IS DISTINCT FROM EXCLUDED.row_hash")
                if result.release:
                    upsert(conn, "incident_release", result.release, "incident_number")
                else:
                    conn.execute(text("DELETE FROM incident_release WHERE incident_number = :n"),
                                 {"n": incident_number})

            conn.execute(
                text("UPDATE stg_incident_raw SET outcome = :o WHERE stg_row_id = :id"),
                {"o": outcome, "id": stg_row_id},
            )

        counts = conn.execute(
            text("SELECT count(*) FILTER (WHERE outcome = 'loaded'), "
                 "count(*) FILTER (WHERE outcome = 'rejected') "
                 "FROM stg_incident_raw WHERE import_run_id = :run"),
            {"run": run_id},
        ).one()
        conn.execute(
            text("UPDATE import_run SET rows_loaded = :l, rows_rejected = :r "
                 "WHERE import_run_id = :run"),
            {"l": counts[0], "r": counts[1], "run": run_id},
        )
    return {"loaded": counts[0], "rejected": counts[1]}