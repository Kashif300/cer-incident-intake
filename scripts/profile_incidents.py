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
print("extra white spaces:", present.ne(present.str.strip()).sum())
print("lengths seen:", present.str.len().value_counts().head())


DATE_COL = "Reported Date"  

section(f"Date column: {DATE_COL}")
raw = df[DATE_COL]
parsed = pd.to_datetime(raw, errors="coerce")   
failed = parsed.isna() & raw.notna()           
print("blank:", raw.isna().sum())
print("present but unparseable:", failed.sum())
print("failing examples:", raw[failed].head(10).tolist())
print("earliest:", parsed.min(), "| latest:", parsed.max())
print(parsed.dt.year.value_counts().sort_index())


section("Quick pass: every column")
PLACEHOLDERS = ["n/a", "na", "unknown", "not provided", "none", "-", "null"]

for col in df.columns:
    s = df[col]
    cleaned = s.fillna("").str.strip().str.lower()
    blank = s.isna().sum()
    placeholder = cleaned.isin(PLACEHOLDERS).sum()
    numeric_ok = pd.to_numeric(s, errors="coerce").notna().sum()
    print(f"{col[:40]:<40} blank={blank:<6} placeholder={placeholder:<6} unique={s.nunique():<6} numeric_ok={numeric_ok}")
    if s.nunique() <= 15:
        print("    values:", s.value_counts(dropna=False).head(15).to_dict())

col = "Approximate Volume Released (m3)"
raw = df[col]
num = pd.to_numeric(raw, errors="coerce")        
nonnum = raw[num.isna() & raw.notna()]           

section("Volume: non-numeric values")
print(nonnum.value_counts())

section("Volume: numeric values")
print(num.describe())
print("negative:", (num < 0).sum(), "| zero:", (num == 0).sum())
print(num.sort_values(ascending=False).head(10))

kind = raw.where(num.isna(), "NUMERIC")          
print(pd.crosstab(df["Release Type"], kind))

def report(label, mask, n=3):
    mask = mask.fillna(False)
    print(f"{label}: {mask.sum()} rows | e.g. {df.loc[mask, ID_COL].head(n).tolist()}")

section("Problem checks")
VOL = "Approximate Volume Released (m3)"

# Volume
report("Volume 'Not Provided'", df[VOL] == "Not Provided")
report("Gas release with 'Not Provided' volume", (df["Release Type"] == "Gas") & (df[VOL] == "Not Provided"))

# Non-Canadian records
report("Province is Maine", df["Province"] == "Maine")
report("Country is United States", df["Country"] == "United States")

# Disguised unknowns and an error-labelled category
report("Land Use unknown (migration)", df["Land Use"].str.contains("Historical Data Migration", na=False))
report("Population Density unknown (migration)", df["Population Density"].str.contains("Historical Data Migration", na=False))
report("Investigation Type 'in Error'", df["Investigation Type"].str.contains("in Error", na=False))
print(pd.crosstab(df["Investigation Type"], df["Emergency Level"]))

# Status vs Closed Date
report("Not closed but has Closed Date", (df["Status"] != "Closed") & df["Closed Date"].notna())
report("Closed but no Closed Date", (df["Status"] == "Closed") & df["Closed Date"].isna())

# Dates
d_cols = {"Occurrence": "Occurrence Date and Time", "Discovered": "Discovered Date and Time",
          "Reported": "Reported Date", "Closed": "Closed Date"}
TZ_RE = r"\s+(?:Mountain|Pacific|Central|Eastern|Atlantic|Newfoundland|Yukon|Saskatchewan)\s*$"
FORMATS = {
    "Occurrence": "%Y/%m/%d %I:%M:%S %p",
    "Discovered": "%Y/%m/%d %I:%M:%S %p",
    "Reported":   None,
    "Closed":     None,
}

def parse_dt(s, fmt):
    if fmt:
        s = s.str.replace(TZ_RE, "", regex=True, case=False)
    return pd.to_datetime(s, format=fmt, errors="coerce")

d = {k: parse_dt(df[c], FORMATS[k]) for k, c in d_cols.items()}

# sanity check — should print 0
for k, c in d_cols.items():
    report(f"{k} present but unparseable", d[k].isna() & df[c].notna())
report("Occurrence date missing", df["Occurrence Date and Time"].isna())
report("Discovered before occurred", d["Discovered"] < d["Occurrence"])
report("Reported before discovered", d["Reported"] < d["Discovered"].dt.normalize())
report("Closed before reported", d["Closed"] < d["Reported"])
year = pd.to_numeric(df["Year"], errors="coerce")
report("Year differs from Reported year", d["Reported"].notna() & (year != d["Reported"].dt.year))

# Coordinates (rough Canada box)
lat = pd.to_numeric(df["Latitude"], errors="coerce")
lon = pd.to_numeric(df["Longitude"], errors="coerce")
report("Longitude positive", lon > 0)
report("Outside rough Canada box", ~(lat.between(41, 84) & lon.between(-141, -52)))

# Odd values
report("Populated centre looks numeric", pd.to_numeric(df["Nearest Populated Centre"], errors="coerce").notna())
report("Fatality activity but no count", df["Activity at time of fatality"].notna() & df["Number of fatalities"].isna())
report("Injury type but no injured count", df["Type of Injury"].notna() & df["Number of individuals injured"].isna(), n=4)
related = df["Related NEB event number"]
report("Related event number not in Incident Numbers", related.notna() & ~related.isin(df[ID_COL]))

# Partly-text numeric columns and hidden placeholders
for c in ["Kilometre post", "Pipeline outside diameter (NPS)", "Design wall thickness (mm)"]:
    s = df[c]
    bad = s[pd.to_numeric(s, errors="coerce").isna() & s.notna()]
    print(f"\n{c}: {len(bad)} non-numeric. Top values:\n{bad.value_counts().head(6)}")
for c in ["Pipeline Name", "Kilometre post", "Design standard", "Coating type"]:
    cleaned = df[c].fillna("").str.strip().str.lower()
    print(c, "->", df[c][cleaned.isin(PLACEHOLDERS)].value_counts().to_dict())

    rel = pd.to_numeric(df["Released volume (m3)"], errors="coerce")
approx = pd.to_numeric(df[VOL], errors="coerce")
not_prov = df[VOL] == "Not Provided"

print("Not Provided rows with a Released volume:", (not_prov & rel.notna()).sum(), "of", not_prov.sum())
both = approx.notna() & rel.notna()
print("both numeric:", both.sum(), "| identical:", (approx[both] == rel[both]).sum())
print("Released volume present, Approximate not numeric:", (rel.notna() & approx.isna()).sum())
print("release rows with neither:", ((df["Release Type"] != "Not Applicable") & approx.isna() & rel.isna()).sum())

section("Volume: rows with no volume anywhere")
neither = (df["Release Type"] != "Not Applicable") & approx.isna() & rel.isna()
report("Release rows with no volume in either column", neither, n=5)
print(df.loc[neither, "Release Type"].value_counts())

section("Extra checks")
report("Injured count but no injury type", df["Number of individuals injured"].notna() & df["Type of Injury"].isna())
c = df["Nearest Populated Centre"]
nonascii = c.str.contains(r"[^\x00-\x7F]", na=False)
print("Place names with non-ASCII characters:", nonascii.sum())
print(c[nonascii].head(10).tolist())

