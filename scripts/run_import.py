import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.importer import import_file

load_dotenv()
url = (
    f"postgresql+psycopg://{os.environ['POSTGRES_USER']}:{os.environ['POSTGRES_PASSWORD']}"
    f"@localhost:5432/{os.environ['POSTGRES_DB']}"
)
engine = create_engine(url)

path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/pipeline-incidents-comprehensive-data.csv"
run_id, counts = import_file(path, engine)
print("import_run_id:", run_id, counts)

with engine.connect() as conn:
    rows = conn.execute(text(
        "SELECT severity, reason_code, count(*) FROM validation_issue "
        "WHERE import_run_id = :r GROUP BY 1, 2 ORDER BY 1, 3 DESC"), {"r": run_id})
    for severity, code, n in rows:
        print(f"{severity:<7} {code:<28} {n}")