import os
from pathlib import Path

import pandas as pd
import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.dirty import corrupt
from app.importer import import_file

load_dotenv()
SAMPLE = Path(__file__).parent / "data" / "sample_incidents.csv"


@pytest.fixture
def engine():
    url = (
        f"postgresql+psycopg://{os.environ['POSTGRES_USER']}:{os.environ['POSTGRES_PASSWORD']}"
        f"@localhost:5432/cer_incidents_test"
    )
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text(
            "TRUNCATE validation_issue, stg_incident_raw, incident_release, "
            "incident, company, import_run RESTART IDENTITY CASCADE"
        ))
    yield eng
    eng.dispose()


def read_clean():
    return pd.read_csv(SAMPLE, dtype=str, encoding="latin-1", keep_default_na=False)


def scalar(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar_one()


def test_dirty_file_reports_every_planted_problem(engine, tmp_path):
    dirty, expected = corrupt(read_clean())
    path = tmp_path / "dirty.csv"
    dirty.to_csv(path, index=False, encoding="latin-1")

    run_id, counts = import_file(path, engine)

    assert counts == {"loaded": 6, "rejected": 5}
    with engine.connect() as conn:
        found = {tuple(r) for r in conn.execute(
            text("SELECT incident_number, severity, reason_code FROM validation_issue"))}
    for item in expected:
        assert item in found, f"missing {item}"


def test_dirty_file_twice_adds_nothing(engine, tmp_path):
    dirty, _ = corrupt(read_clean())
    path = tmp_path / "dirty.csv"
    dirty.to_csv(path, index=False, encoding="latin-1")
    import_file(path, engine)
    issues = scalar(engine, "SELECT count(*) FROM validation_issue")
    import_file(path, engine)
    assert scalar(engine, "SELECT count(*) FROM validation_issue") == issues
    assert scalar(engine, "SELECT count(*) FROM import_run") == 1


def test_clean_file_afterwards_repairs_everything(engine, tmp_path):
    clean = read_clean()
    dirty, _ = corrupt(clean)
    path = tmp_path / "dirty.csv"
    dirty.to_csv(path, index=False, encoding="latin-1")
    import_file(path, engine)
    assert scalar(engine, "SELECT count(*) FROM incident") == 6

    import_file(SAMPLE, engine)   # the corrected file

    assert scalar(engine, "SELECT count(*) FROM incident") == len(clean)
    assert scalar(engine, "SELECT status FROM incident WHERE incident_number = :n",
                  n=clean.loc[5, "Incident Number"]) == clean.loc[5, "Status"]
    assert scalar(engine, "SELECT country FROM incident WHERE incident_number = :n",
                  n=clean.loc[6, "Incident Number"]) == clean.loc[6, "Country"]