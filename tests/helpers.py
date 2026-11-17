import pandas as pd

BASE = {
    "Incident Number": "INC2020-001",
    "Reported Date": "2020-03-05",
    "Company": "Acme Pipelines",
    "Status": "Closed",
    "Incident type": "Fire",
    "Substance": "Natural Gas - Sweet",
    "Significant": "No",
    "What happened category": "Equipment failure",
    "Why it happened category": "Corrosion",
    "Activity being performed at time of incident": "Operation",
    "Province": "Alberta",
    "Country": "Canada",
    "Nearest Populated Centre": "Calgary",
    "Latitude": "51.05",
    "Longitude": "-114.07",
    "Number of people evacuated": "0",
    "Land Use": "Forests",
    "Release Type": "Not Applicable",
    "Approximate Volume Released (m3)": "Not Applicable",
    "Released volume (m3)": "",
    "Released substance type": "",
    "Occurrence Date and Time": "2020/03/04 05:00:00 PM Mountain",
    "Discovered Date and Time": "2020/03/04 06:30:00 PM Mountain",
    "Closed Date": "2020-04-01",
}


def make_row(overrides=None):
    """A valid raw row (dict of text). Pass a dict to change fields."""
    row = dict(BASE)
    row.update(overrides or {})
    return row


def write_csv(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False, encoding="latin-1")
    return path