import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", None)

PATH = "data/raw/pipeline-incidents-comprehensive-data.csv"

df = pd.read_csv(PATH, dtype=str, encoding="latin-1")

def section(title):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


section("Overview")
print("rows, columns:", df.shape)
print(df.columns.tolist())

ID_COL = "Incident Number"

section(f"ID column: {ID_COL}")
ids = df[ID_COL]

present = ids.dropna()
print("missing:", ids.isna().sum())
print("unique:", ids.nunique(), "of", len(ids))
print("duplicates:", ids.duplicated().sum())
print("extra white spaces:", present != present.str.strip())
print("lengths seen:", present.str.len().value_counts().head())
