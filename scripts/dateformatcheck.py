import pandas as pd

df = pd.read_csv(
    "data/raw/pipeline-incidents-comprehensive-data.csv",
    dtype=str,
    encoding="latin-1",
)

TZ_STRIP = r"\s+(?:Mountain|Pacific|Central|Eastern|Atlantic|Newfoundland|Yukon|Saskatchewan)\s*$"
TZ_EXTRACT = r"\s+([A-Za-z]+)\s*$"
FMT = "%Y/%m/%d %I:%M:%S %p"

# ---------- 1. Raw samples ----------
print(repr(df["Occurrence Date and Time"].dropna().iloc[0]))
print(repr(df["Discovered Date and Time"].dropna().iloc[0]))

# ---------- 2. Timezone vocabulary ----------
print("\nTimezone words on Occurrence:")
print(df["Occurrence Date and Time"].dropna().str.extract(TZ_EXTRACT)[0].value_counts())

# ---------- 3. Parse naive timestamps + keep the tz word ----------
oc_tz = df["Occurrence Date and Time"].str.extract(TZ_EXTRACT)[0]
di_tz = df["Discovered Date and Time"].str.extract(TZ_EXTRACT)[0]

occ = pd.to_datetime(
    df["Occurrence Date and Time"].str.replace(TZ_STRIP, "", regex=True),
    format=FMT, errors="coerce",
)
disc = pd.to_datetime(
    df["Discovered Date and Time"].str.replace(TZ_STRIP, "", regex=True),
    format=FMT, errors="coerce",
)

# ---------- 4. Discovered < Occurred: split by tz alignment ----------
mask = disc < occ
same_tz = oc_tz == di_tz
print("\nDiscovered < Occurred  —  total:", mask.sum())
print("  same timezone on both timestamps (real data errors):", (mask & same_tz).sum())
print("  different timezone (naive-comparison artifact):     ", (mask & ~same_tz).sum())

print("\nCrosstab of flagged rows (diagonal = real errors):")
print(pd.crosstab(oc_tz[mask], di_tz[mask], rownames=["Occurrence TZ"], colnames=["Discovered TZ"]))

print("\nAll flagged rows:")
print(pd.DataFrame({
    "id":         df.loc[mask, "Incident Number"],
    "occ_raw":    df.loc[mask, "Occurrence Date and Time"],
    "disc_raw":   df.loc[mask, "Discovered Date and Time"],
    "occ_tz":     oc_tz[mask],
    "disc_tz":    di_tz[mask],
}).to_string(index=False))

# ---------- 5. Reported < Discovered (Reported is date-only, no tz ambiguity) ----------
rep = pd.to_datetime(df["Reported Date"], errors="coerce")
rep_mask = rep < disc.dt.normalize()
print("\nReported < Discovered — total:", rep_mask.sum())
print(pd.DataFrame({
    "id":              df.loc[rep_mask, "Incident Number"],
    "reported":        df.loc[rep_mask, "Reported Date"],
    "discovered_raw":  df.loc[rep_mask, "Discovered Date and Time"],
}).to_string(index=False))

c = df["Nearest Populated Centre"]
print(ascii(c[c.str.contains(r"[^\x00-\x7F]", na=False)].iloc[0]))