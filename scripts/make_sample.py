import pandas as pd

df = pd.read_csv(
    "data/raw/pipeline-incidents-comprehensive-data.csv",
    dtype=str,
    encoding="latin-1",
    keep_default_na=False,
)
df.head(10).to_csv("tests/data/sample_incidents.csv", index=False, encoding="latin-1")
print("wrote", len(df.head(10)), "rows")