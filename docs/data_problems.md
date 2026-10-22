# Data problems — pipeline incidents CSV

Source: `data/raw/pipeline-incidents-comprehensive-data.csv`
Shape: 2,034 rows × 102 columns
Encoding: latin-1 required — UTF-8 raised a decode error during load. Importer must declare `encoding="latin-1"`.
Profiled by: `scripts/profile_incidents.py` (output above), plus `scripts/dateformatcheck.py` for timezone diagnostics.

---

## Real problems

| # | Column(s) | Problem | Evidence | Rule | Action |
|---|-----------|---------|----------|------|--------|
| 1 | Approximate Volume Released (m3) | Numeric field mixes numbers with text markers | 594 numeric, 252 "Not Provided", 1,188 "Not Applicable" | Store a numeric volume or NULL, plus a separate status so the marker isn't lost | fix |
| 2 | Approximate Volume vs Release Type | Release occurred but volume is "Not Provided" | 252 rows: 244 Gas, 2 Liquid, 6 Miscellaneous. Examples: INC2007-097, INC2008-119, INC2008-120 | Release Type other than "Not Applicable" must have a numeric volume, or an explicit `volume_status = not_provided` | flag |
| 3 | Province, Country | Record outside Canada | **Same row**: INC2026-062 — Province "Maine", Country "United States" | Province must be in the allowed list, or the country must be handled explicitly (reject, or route to a separate non-Canadian table) | flag |
| 4 | Land Use, Population Density | Unknown values from historical migration | 718 and 580 rows. Examples: INC2007-097, INC2008-115, INC2008-119 | Treat as NULL plus a `legacy_unknown` flag — do not coerce into a real land-use category | fix |
| 5 | Investigation Type | Category labelled as an error | 780 rows "Inactive Investigation Level in Error". Crosstab vs Emergency Level is a perfect 1:1 with "Not Emergency" | Do not rely on this column for meaningful classification; map to canonical categories or exclude | flag |
| 6 | Occurrence Date and Time | Missing key timestamp | 505 blank (~25%). Examples: INC2017-039, INC2017-099, INC2017-100. Discovered blank in 4 rows | Allow NULL and flag; use Reported Date as fallback for age calculations | flag |
| 7 | Conditions that resulted in… / Population Density | Inconsistent labels | "Over Pressure" (174) vs "Overpressure - Maximum Operating Pressure" (26) vs "Overpressure - Self-Imposed Pressure Restriction" (8). "within 200 m…" labels are inconsistently lowercased. One label is truncated: `…storage area` (missing closing paren) | Map to a canonical list; reject unknown labels at import | fix |
| 8 | Kilometre post, Pipeline outside diameter (NPS), Design wall thickness (mm) | Numeric-looking columns that are partly text | KM post 876 non-blank / 382 numeric (e.g. "Mainline Valve + Offset (km)", "Legal Subdivision", "KP 0"). NPS 1,130 / 583 — many are **multi-value** ("762.00000000, 914.00000000", 158 rows). Wall thickness 284 / 0 (e.g. "9.5 mm = 0.375 in") | Keep the original text; parse into number + unit where possible; split multi-value NPS into a child table | flag |
| 9 | Fatality and injury fields | Related fields disagree | Activity-at-fatality present in 7 rows but fatality count only 6 (INC2011-054). Injury type present in 126 rows but injured count in 124 (INC2012-026, INC2012-070, INC2012-005) | The pair must both be present or both blank | flag |
| 10 | Related NEB event number | 214 values don't match any Incident Number; 1,646 blank | Examples: INC2017-099, INC2017-114, INC2017-120 | Not a foreign key — store as free text, validate separately if linkage is needed | flag |
| 11 | Pipeline Name, Kilometre post, Design standard, Coating type | Hidden placeholder strings | "UNKNOWN" (2), "N/A " / "n/A" (2), "Unknown" (4), "Unknown" (2) | Normalise to NULL at import | fix |
| 12 | Occurrence Date and Time, Discovered Date and Time | **FIXED** — date strings carry a trailing timezone word that the default parser rejects | Format: `2017/02/21 05:00:00 PM Mountain`. Default parse failed on 1,529/1,529 and 2,030/2,030. **Fixed**: strip timezone word, parse with `format="%Y/%m/%d %I:%M:%S %p"`. Now 0 unparseable | Strip during parse; **preserve the original string in staging** so the timezone can be recovered later | fixed |
| 13 | Nearest Populated Centre | 11 rows contain purely numeric values | Examples: INC2022-008, INC2016-028, INC2016-033 | Validate as a place name; flag numeric-looking values for review | flag |
| 14 | Overlapping columns | Duplicate concepts with unclear authority | "Approximate Volume Released (m3)" vs "Released volume (m3)" (815 numeric, 1219 blank — the second one is populated only when Release Type ≠ Not Applicable?). "Substance" vs "Released substance type" vs "Substance carried". "Incident Types" vs "Incident type" | Confirm against data dictionary which is authoritative; keep the other in raw staging only | flag |
| 15 | Occurrence Date and Time, Discovered Date and Time | Timezone is embedded in the text, not a separate column | 5 words observed on Occurrence: Mountain 891, Pacific 320, Eastern 143, Central 95, Atlantic 80 (total 1,529 = all non-blank). All in `TZ_RE`, but stripping is **lossy**. 3 rows (INC2012-054, INC2011-157, INC2010-147) show "Discovered < Occurred" only because the two timestamps carry different timezone words | Store original string in raw staging; when comparing timestamps across rows, either compare date-only or convert to UTC first | flag |
| 16 | Occurrence vs Discovered Date and Time | Discovered timestamp is earlier than Occurrence (physically impossible) | 23 rows flagged by naive comparison. Split: **14 genuine errors** (real times, same timezone) — INC2020-056, INC2022-193, INC2023-138, INC2011-119, INC2012-127, INC2017-043, INC2011-174 (~7.5 h), INC2015-139, INC2017-081, INC2017-161 (~2.5 h), INC2019-034, INC2021-112, INC2010-145, INC2016-018. **6 formatting artifacts** — `discovered_time = 00:00:00` on the same day as Occurred (date-only entry, midnight default): INC2009-048, INC2011-158, INC2010-042, INC2010-148, INC2010-149, INC2012-173. **3 timezone artifacts** — different timezone words on the two timestamps (see #15) | Discovered must be ≥ Occurred. Import check should ignore rows where `discovered_time = 00:00:00` on same calendar day, and rows with differing timezone words | flag |
| 17 | Reported vs Discovered Date and Time | Reported date is earlier than Discovered date (incident reported before it was discovered) | 4 rows, all genuine (Reported is date-only — no timezone ambiguity possible). Gaps: INC2018-136 (7 days), INC2022-185 (9 days), **INC2023-109 (73 days)**, INC2011-186 (6 days) | Reported must be ≥ Discovered. The 73-day case suggests either a typo or that "Reported Date" means something other than "date reported to regulator" — needs data-dictionary clarification before treating this as a hard rule | flag |

---

## Expected and fine (not errors)

- **32 blank `Closed Date` rows** — exactly the 17 `Initially Submitted` + 15 `Submitted` rows. Status ↔ Closed Date is internally consistent.
- **Columns > 98 % blank** (`Source of Explosion` 2003/2034 blank, `Weld type` 1999/2034, `Seam clock position` 1979, coating and maintenance fields). These stay in raw staging and out of core tables.
- **`Duration of interruption` blank on 754 rows** — the other rows are "No pipeline interruption" (1110), "Short-term" (151), "Long-term" (19). Blank means "not applicable", not "unknown".
- **`Facility latitude/longitude` blank on 1,610 rows** — same pattern: facility-only fields, blank for pipeline incidents.

---

## Checks that passed (become regression tests for the importer)

- **`Incident Number`**: 2,034 of 2,034 unique, 0 blank, 0 duplicates, all length 11, 0 with leading/trailing whitespace.
- **`Reported Date`**: 0 blank, 0 unparseable. Range 2008-01-02 → 2026-09-25.
- **All four date columns** (Occurrence, Discovered, Reported, Closed): 0 unparseable after timezone-word stripping. All 5 observed timezone words (Mountain, Pacific, Eastern, Central, Atlantic) are covered by `TZ_RE`.
- **`Year`** always equals the Reported Date year (0 mismatches).
- **Status ↔ Closed Date**: 0 "not closed but has Closed Date"; 0 "Closed but no Closed Date".
- **`Closed before reported`**: 0 rows.
- **Coordinates**: 0 positive Longitudes; 0 rows outside rough Canada box (lat 41–84, lon −141 to −52).
- **`Not Applicable` volume** appears only where `Release Type = Not Applicable` (1,188 / 1,188 — exact match).
- **`Investigation Type` ↔ `Emergency Level`** crosstab is exactly 1:1 across all five categories (Standard Review ↔ Level I, Category B ↔ Level II, Category C ↔ Level III, Category E ↔ Emergency, Inactive ↔ Not Emergency).
- **Volume**: 0 negatives, 0 zeros.

---

## Column deduplication — for the importer

Several columns look like duplicates. Suggested authority:

- **Volume**: `Approximate Volume Released (m3)` is the primary column (populated for all 846 release rows). `Released volume (m3)` is the subset where Release Type ≠ Not Applicable (815 numeric). Use the first.
- **Substance**: `Substance` is populated for all 2,034 rows (32 unique). `Released substance type` only for release rows (846). `Substance carried` only for pipeline rows. Use `Substance` as the authoritative type; the others as refinements.
- **Incident type**: `Incident Types` (16 unique, all 2,034 rows) vs `Incident type` (24 unique, all 2,034 rows). Confirm against data dictionary which is the canonical one — likely `Incident type` is the newer canonical field, `Incident Types` is a legacy free-text rollup.