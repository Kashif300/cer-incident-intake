"""Make a deliberately messy copy of a clean incident file, and record what should happen to each messy row."""
import pandas as pd


def corrupt(df):
    """df: a text-only DataFrame of clean rows (read with dtype=str, keep_default_na=False).
    Returns (dirty_df, expected) where expected is a list of
    (incident_number, severity, reason_code) that the importer must report."""
    df = df.copy().reset_index(drop=True)
    expected = []

    def cell(i, column, value):
        df.loc[i, column] = value

    def inc(i):
        return df.loc[i, "Incident Number"]

    # --- rows that must be rejected -------------------------------------------
    cell(1, "Incident Number", "NOT-AN-ID")
    expected.append(("NOT-AN-ID", "reject", "BAD_ID"))

    cell(2, "Company", "")
    expected.append((inc(2), "reject", "MISSING_REQUIRED"))

    cell(3, "Reported Date", "2020-13-45")
    expected.append((inc(3), "reject", "BAD_REPORTED_DATE"))

    cell(4, "Latitude", "north")
    expected.append((inc(4), "reject", "BAD_COORDINATES"))

    # --- rows that load but must be flagged -----------------------------------------
    cell(5, "Status", "Pending Review")
    expected.append((inc(5), "flag", "UNKNOWN_CATEGORY"))

    cell(6, "Country", "United States")
    cell(6, "Province", "Maine")
    expected.append((inc(6), "flag", "NON_CANADIAN"))

    cell(7, "Occurrence Date and Time", "2030/01/01 05:00:00 PM Mountain")
    cell(7, "Discovered Date and Time", "2030/01/01 04:00:00 PM Mountain")
    expected.append((inc(7), "flag", "DATE_ORDER"))

    # --- a second copy of row 0 appended at the end: duplicate within one file ----------
    duplicate = df.iloc[[0]].copy()
    expected.append((inc(0), "reject", "DUPLICATE_ID"))
    df = pd.concat([df, duplicate], ignore_index=True)

    return df, expected