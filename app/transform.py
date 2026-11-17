"""Pure functions: one raw staged row (dict of text) -> clean values + issues.
No database access in this file, so it is easy to unit test."""
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, time

import pandas as pd

ID_RE = re.compile(r"^INC\d{4}-\d{3}$")
TZ_RE = re.compile(
    r"\s+(?:Mountain|Pacific|Central|Eastern|Atlantic|Newfoundland|Yukon|Saskatchewan)\s*$",
    re.IGNORECASE,
)
TS_FORMAT = "%Y/%m/%d %I:%M:%S %p"
RELEASE_TYPES = {"Gas", "Liquid", "Miscellaneous"}
STATUSES = {"Closed", "Submitted", "Initially Submitted"}

# target column -> source column, for required text fields
REQUIRED_TEXT = {
    "status": "Status",
    "incident_type": "Incident type",
    "substance": "Substance",
    "what_happened_category": "What happened category",
    "why_it_happened_category": "Why it happened category",
    "activity_at_incident": "Activity being performed at time of incident",
    "province": "Province",
    "country": "Country",
}


@dataclass
class Result:
    incident: dict | None = None
    release: dict | None = None
    company_name: str | None = None
    issues: list = field(default_factory=list)  # (severity, reason_code, detail)

    @property
    def rejected(self) -> bool:
        return any(severity == "reject" for severity, _, _ in self.issues)


def blank_to_none(value):
    value = (value or "").strip()
    return value or None


def to_number(value):
    """'12.5' -> 12.5. Text that is not a finite number -> None."""
    try:
        number = float((value or "").strip())
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def parse_timestamp(value):
    """'2017/02/21 05:00:00 PM Mountain' -> (datetime, 'Mountain').
    Blank -> (None, None). Unreadable -> raises ValueError."""
    value = (value or "").strip()
    if not value:
        return None, None
    match = TZ_RE.search(value)
    tz = match.group(0).strip().title() if match else None
    core = TZ_RE.sub("", value)
    return datetime.strptime(core, TS_FORMAT), tz


def parse_date(value):
    """'2017-02-21' -> date. Blank -> None. Unreadable -> raises ValueError."""
    value = (value or "").strip()
    if not value:
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"unreadable date: {value!r}")
    return parsed.date()


def transform_row(raw: dict) -> Result:
    issues = []

    def reject(code, detail):
        issues.append(("reject", code, detail))

    def flag(code, detail):
        issues.append(("flag", code, detail))

    def get(column):
        return (raw.get(column) or "").strip()

    # --- identifier -------------------------------------------------------
    incident_number = get("Incident Number")
    if not ID_RE.match(incident_number):
        reject("BAD_ID", f"Incident Number {incident_number!r} does not look like INC####-###")

    # --- required text columns ---------------------------------------------
    values = {}
    for target, source in REQUIRED_TEXT.items():
        values[target] = get(source)
        if not values[target]:
            reject("MISSING_REQUIRED", f"{source} is blank")

    company_name = get("Company")
    if not company_name:
        reject("MISSING_REQUIRED", "Company is blank")

    significant = None
    if get("Significant") in ("Yes", "No"):
        significant = get("Significant") == "Yes"
    else:
        reject("MISSING_REQUIRED", f"Significant must be Yes or No, got {get('Significant')!r}")

    # --- reported date (required) -------------------------------------------
    reported = None
    try:
        reported = parse_date(get("Reported Date"))
    except ValueError:
        pass
    if reported is None:
        reject("BAD_REPORTED_DATE", f"Reported Date {get('Reported Date')!r} is blank or unreadable")

    # --- coordinates ----------------------------------------------------------
    latitude = to_number(get("Latitude"))
    longitude = to_number(get("Longitude"))
    if latitude is None or longitude is None:
        reject("BAD_COORDINATES", f"Latitude {get('Latitude')!r} / Longitude {get('Longitude')!r} not numeric")

    # --- people evacuated ------------------------------------------------------
    evacuated = to_number(get("Number of people evacuated"))
    if evacuated is None or evacuated != int(evacuated):
        reject("MISSING_REQUIRED", f"Number of people evacuated {get('Number of people evacuated')!r} is not a whole number")
        evacuated = None
    else:
        evacuated = int(evacuated)

    # --- optional timestamps and dates (bad value -> NULL plus a flag) -----------
    occurred, occurred_tz = None, None
    try:
        occurred, occurred_tz = parse_timestamp(get("Occurrence Date and Time"))
    except ValueError:
        flag("BAD_DATE", f"Occurrence Date and Time {get('Occurrence Date and Time')!r} unreadable")

    discovered, discovered_tz = None, None
    try:
        discovered, discovered_tz = parse_timestamp(get("Discovered Date and Time"))
    except ValueError:
        flag("BAD_DATE", f"Discovered Date and Time {get('Discovered Date and Time')!r} unreadable")

    closed = None
    try:
        closed = parse_date(get("Closed Date"))
    except ValueError:
        flag("BAD_DATE", f"Closed Date {get('Closed Date')!r} unreadable")

    # --- flags (row still loads) --------------------------------------------------
    if values["country"] and values["country"] != "Canada":
        flag("NON_CANADIAN", f"Country is {values['country']!r}, Province {values['province']!r}")
    if values["status"] and values["status"] not in STATUSES:
        flag("UNKNOWN_CATEGORY", f"Status {values['status']!r} is not a known value")

    if occurred and discovered and occurred_tz == discovered_tz and discovered < occurred:
        midnight_same_day = discovered.time() == time(0, 0) and discovered.date() == occurred.date()
        if not midnight_same_day:  # date-only entries default to midnight: not a real error
            flag("DATE_ORDER", f"Discovered {discovered} is before Occurred {occurred}")
    if reported and discovered and reported < discovered.date():
        flag("REPORTED_BEFORE_DISCOVERED", f"Reported {reported} is before Discovered {discovered.date()}")

    # --- release (only when something was released) -------------------------------
    release = None
    release_type = get("Release Type")
    if release_type in RELEASE_TYPES:
        approx = to_number(get("Approximate Volume Released (m3)"))
        released = to_number(get("Released volume (m3)"))
        if approx is not None:
            volume, source, status = approx, "approximate", "reported"
        elif released is not None:
            volume, source, status = released, "released_column", "reported"
        else:
            volume, source, status = None, None, "not_provided"
            flag("MISSING_VOLUME", f"{release_type} release with no volume in either column")
        release = {
            "incident_number": incident_number,
            "release_type": release_type,
            "volume_m3": volume,
            "volume_status": status,
            "volume_source": source,
            "released_substance_type": blank_to_none(get("Released substance type")),
        }
    elif release_type != "Not Applicable":
        flag("UNKNOWN_CATEGORY", f"Release Type {release_type!r} is not a known value")

    # --- land use: legacy "unknown" placeholder becomes NULL -------------------------
    land_use = blank_to_none(get("Land Use"))
    if land_use and "Historical Data Migration" in land_use:
        land_use = None

    if any(severity == "reject" for severity, _, _ in issues):
        return Result(issues=issues)

    incident = {
        "incident_number": incident_number,
        "status": values["status"],
        "reported_date": reported,
        "occurred_at_local": occurred,
        "occurred_tz": occurred_tz,
        "discovered_at_local": discovered,
        "discovered_tz": discovered_tz,
        "closed_date": closed,
        "incident_type": values["incident_type"],
        "substance": values["substance"],
        "significant": significant,
        "what_happened_category": values["what_happened_category"],
        "why_it_happened_category": values["why_it_happened_category"],
        "activity_at_incident": values["activity_at_incident"],
        "province": values["province"],
        "country": values["country"],
        "nearest_populated_centre": blank_to_none(get("Nearest Populated Centre")),
        "latitude": latitude,
        "longitude": longitude,
        "people_evacuated": evacuated,
        "land_use": land_use,
    }
    return Result(incident=incident, release=release, company_name=company_name, issues=issues)