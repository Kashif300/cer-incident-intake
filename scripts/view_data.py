import pandas as pd

a = pd.read_csv("data/raw/pipeline-incidents-comprehensive-data.csv", dtype=str, encoding="latin-1")
b = pd.read_csv("data/raw/pipeline-incidents-data.csv", dtype=str, encoding="latin-1")

print("comprehensive:", a.shape)   # (rows, columns)
print("other:", b.shape)
print(sorted(a.columns))
print(sorted(b.columns))
print("only in comprehensive:", set(a.columns) - set(b.columns))
print("only in the other:", set(b.columns) - set(a.columns))
