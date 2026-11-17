from datetime import date, datetime

from app.transform import parse_timestamp, transform_row
from tests.helpers import make_row


def codes(result, severity=None):
    return [c for s, c, _ in result.issues if severity in (None, s)]


def test_timestamp_zone_is_split_off():
    assert parse_timestamp("2017/02/21 05:00:00 PM Mountain") == (datetime(2017, 2, 21, 17, 0), "Mountain")


def test_blank_timestamp_is_none():
    assert parse_timestamp("") == (None, None)


def test_good_row_loads_without_issues():
    result = transform_row(make_row())
    assert not result.rejected
    assert result.issues == []
    assert result.incident["reported_date"] == date(2020, 3, 5)
    assert result.incident["occurred_tz"] == "Mountain"
    assert result.release is None  # Release Type is Not Applicable


def test_bad_id_is_rejected():
    assert "BAD_ID" in codes(transform_row(make_row({"Incident Number": "XYZ"})), "reject")


def test_blank_company_is_rejected():
    assert "MISSING_REQUIRED" in codes(transform_row(make_row({"Company": ""})), "reject")


def test_bad_reported_date_is_rejected():
    assert "BAD_REPORTED_DATE" in codes(transform_row(make_row({"Reported Date": "not a date"})), "reject")


def test_bad_coordinates_are_rejected():
    assert "BAD_COORDINATES" in codes(transform_row(make_row({"Latitude": "abc"})), "reject")


def test_non_canadian_row_loads_with_a_flag():
    result = transform_row(make_row({"Province": "Maine", "Country": "United States"}))
    assert not result.rejected
    assert "NON_CANADIAN" in codes(result, "flag")


def test_discovered_before_occurred_is_flagged():
    result = transform_row(make_row({"Discovered Date and Time": "2020/03/04 04:00:00 PM Mountain"}))
    assert "DATE_ORDER" in codes(result, "flag")


def test_midnight_discovered_same_day_is_not_flagged():
    result = transform_row(make_row({"Discovered Date and Time": "2020/03/04 12:00:00 AM Mountain"}))
    assert "DATE_ORDER" not in codes(result)


def test_different_timezones_are_not_compared():
    result = transform_row(make_row({"Discovered Date and Time": "2020/03/04 04:00:00 PM Eastern"}))
    assert "DATE_ORDER" not in codes(result)


def test_reported_before_discovered_is_flagged():
    result = transform_row(make_row({"Reported Date": "2020-03-01"}))
    assert "REPORTED_BEFORE_DISCOVERED" in codes(result, "flag")


def test_volume_prefers_approximate_column():
    result = transform_row(make_row({"Release Type": "Gas",
                                     "Approximate Volume Released (m3)": "12.5",
                                     "Released volume (m3)": "99"}))
    assert result.release["volume_m3"] == 12.5
    assert result.release["volume_source"] == "approximate"


def test_volume_falls_back_to_released_column():
    result = transform_row(make_row({"Release Type": "Gas",
                                     "Approximate Volume Released (m3)": "Not Provided",
                                     "Released volume (m3)": "7"}))
    assert result.release["volume_m3"] == 7.0
    assert result.release["volume_source"] == "released_column"
    assert result.release["volume_status"] == "reported"
    assert "MISSING_VOLUME" not in codes(result)


def test_no_volume_anywhere_is_flagged():
    result = transform_row(make_row({"Release Type": "Gas",
                                     "Approximate Volume Released (m3)": "Not Provided",
                                     "Released volume (m3)": ""}))
    assert result.release["volume_m3"] is None
    assert result.release["volume_status"] == "not_provided"
    assert "MISSING_VOLUME" in codes(result, "flag")


def test_legacy_unknown_land_use_becomes_none():
    result = transform_row(make_row({"Land Use": "Unknown Land Use (Historical Data Migration)"}))
    assert result.incident["land_use"] is None