import pytest
from sqlalchemy import text

from app.db import get_engine

TEST_DB = "cer_incidents_test"


@pytest.fixture
def engine():
    eng = get_engine(TEST_DB)
    with eng.begin() as conn:
        # Safety check: refuse to truncate anything but the test database.
        current = conn.execute(text("SELECT current_database()")).scalar_one()
        assert current == TEST_DB, f"refusing to truncate {current}"
        conn.execute(text(
            "TRUNCATE validation_issue, stg_incident_raw, incident_release, "
            "incident, company, import_run RESTART IDENTITY CASCADE"
        ))
    yield eng
    eng.dispose()