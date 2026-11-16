import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.importer import stage_file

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


def count_staged(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM stg_incident_raw")).scalar_one()


def count_runs(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM import_run")).scalar_one()


def test_first_import_stages_every_row(engine):
    stage_file(SAMPLE, engine)
    assert count_staged(engine) == 10


def test_same_file_twice_leaves_same_row_count(engine):
    stage_file(SAMPLE, engine)
    first = count_staged(engine)
    stage_file(SAMPLE, engine)
    assert count_staged(engine) == first
    assert count_runs(engine) == 1

def test_failed_import_is_recorded_and_rerun_succeeds(engine, monkeypatch):
    import app.importer as imp

    real_read_csv = imp.pd.read_csv
    calls = {"n": 0}

    def flaky_read_csv(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("simulated failure")
        return real_read_csv(*args, **kwargs)

    monkeypatch.setattr(imp.pd, "read_csv", flaky_read_csv)

    with pytest.raises(RuntimeError):
        stage_file(SAMPLE, engine)

    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM import_run")).scalar_one()
    assert status == "failed"
    assert count_staged(engine) == 0

    stage_file(SAMPLE, engine)  # same file, second attempt: now it works

    assert count_staged(engine) == 10
    with engine.connect() as conn:
        statuses = conn.execute(
            text("SELECT status FROM import_run ORDER BY import_run_id")
        ).scalars().all()
    assert statuses == ["failed", "succeeded"]   