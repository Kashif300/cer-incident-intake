import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from app.dirty import corrupt

source = sys.argv[1] if len(sys.argv) > 1 else "data/raw/pipeline-incidents-comprehensive-data.csv"
target = Path("data/dirty/dirty_incidents.csv")
target.parent.mkdir(parents=True, exist_ok=True)

clean = pd.read_csv(source, dtype=str, encoding="latin-1", keep_default_na=False)
dirty, expected = corrupt(clean)
dirty.to_csv(target, index=False, encoding="latin-1")

print(f"wrote {target} ({len(dirty)} rows, {len(clean)} in the clean file)")
print("planted problems:")
for incident_number, severity, code in expected:
    print(f"  {incident_number:<14} {severity:<7} {code}")