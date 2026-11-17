import os

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.importer import import_file
from tests.helpers import make_row, write_csv

load_dotenv()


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


def scalar(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar_one()


def test_loaded_plus_rejected_equals_rows_read(engine, tmp_path):
    rows = [
        make_row({"Incident Number": "INC2020-001"}),
        make_row({"Incident Number": "INC2020-002", "Company": ""}),   # rejected
        make_row({"Incident Number": "INC2020-003", "Release Type": "Gas",
                  "Approximate Volume Released (m3)": "Not Provided"}),  # loaded + flagged
    ]
    path = write_csv(tmp_path / "a.csv", rows)
    run_id, counts = import_file(path, engine)
    assert counts == {"loaded": 2, "rejected": 1}
    with engine.connect() as conn:
        read, loaded, rejected = conn.execute(
            text("SELECT rows_read, rows_loaded, rows_rejected FROM import_run")).one()
    assert read == loaded + rejected == 3
    assert scalar(engine, "SELECT count(*) FROM incident") == 2
    assert scalar(engine, "SELECT count(*) FROM validation_issue WHERE severity = 'reject'") == 1
    assert scalar(engine, "SELECT count(*) FROM validation_issue WHERE reason_code = 'MISSING_VOLUME'") == 1


def test_reimporting_the_same_file_changes_nothing(engine, tmp_path):
    path = write_csv(tmp_path / "a.csv", [make_row({"Incident Number": "INC2020-001"}),
                                          make_row({"Incident Number": "INC2020-002"})])
    import_file(path, engine)
    import_file(path, engine)
    assert scalar(engine, "SELECT count(*) FROM incident") == 2
    assert scalar(engine, "SELECT count(*) FROM stg_incident_raw") == 2
    assert scalar(engine, "SELECT count(*) FROM import_run") == 1


def test_corrected_file_updates_instead_of_duplicating(engine, tmp_path):
    first = write_csv(tmp_path / "a.csv", [make_row({"Incident Number": "INC2020-001",
                                                      "Nearest Populated Centre": "Calgary"})])
    second = write_csv(tmp_path / "b.csv", [make_row({"Incident Number": "INC2020-001",
                                                       "Nearest Populated Centre": "Edmonton"})])
    import_file(first, engine)
    import_file(second, engine)
    assert scalar(engine, "SELECT count(*) FROM incident") == 1
    assert scalar(engine, "SELECT nearest_populated_centre FROM incident") == "Edmonton"
    assert scalar(engine, "SELECT count(*) FROM stg_incident_raw") == 2   # history kept in staging


def test_rejected_row_is_fixed_by_a_later_file(engine, tmp_path):
    bad = write_csv(tmp_path / "a.csv", [make_row({"Incident Number": "INC2020-001", "Company": ""})])
    good = write_csv(tmp_path / "b.csv", [make_row({"Incident Number": "INC2020-001"})])
    import_file(bad, engine)
    assert scalar(engine, "SELECT count(*) FROM incident") == 0
    import_file(good, engine)
    assert scalar(engine, "SELECT count(*) FROM incident") == 1


def test_duplicate_id_in_one_file_keeps_only_the_first(engine, tmp_path):
    path = write_csv(tmp_path / "a.csv", [make_row({"Incident Number": "INC2020-001"}),
                                          make_row({"Incident Number": "INC2020-001", "Province": "Ontario"})])
    _, counts = import_file(path, engine)
    assert counts == {"loaded": 1, "rejected": 1}
    assert scalar(engine, "SELECT province FROM incident") == "Alberta"
    assert scalar(engine, "SELECT count(*) FROM validation_issue WHERE reason_code = 'DUPLICATE_ID'") == 1


def test_release_row_is_created_only_for_releases(engine, tmp_path):
    path = write_csv(tmp_path / "a.csv", [
        make_row({"Incident Number": "INC2020-001"}),
        make_row({"Incident Number": "INC2020-002", "Release Type": "Liquid",
                  "Approximate Volume Released (m3)": "Not Provided", "Released volume (m3)": "3.5"}),
    ])
    import_file(path, engine)
    assert scalar(engine, "SELECT count(*) FROM incident_release") == 1
    assert scalar(engine, "SELECT volume_source FROM incident_release") == "released_column"