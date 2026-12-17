# Data problems — CER pipeline incidents

**Source:** `data/raw/pipeline-incidents-comprehensive-data.csv` (CER "Pipeline Incident Data", comprehensive file)
**Shape:** 2,034 rows × 102 columns
**Encoding:** UTF-8 raised a decode error; `latin-1` loads. Accented place names verified (e.g. Nédélec, Saint-André-Est). The importer must declare encoding="latin-1".
**Reproduce:** `python scripts/profile_incidents.py > docs/profile_output.txt` · timezone diagnostics in `scripts/dateformatcheck.py`

**Actions:** **fix** = normalised automatically · **flag** = row loads and a `validation_issue` row records the reason code · **reject** = row is not loaded; it stays in `stg_incident_raw` with outcome `rejected`, and a `validation_issue` row records the reason code · **allow NULL** = a blank value is accepted, no flag · **set NULL** = a placeholder value is replaced by NULL, no flag · **planned** = documented but not implemented yet.
No real row needs rejecting today. The reject rules that protect against future bad files are listed under "Checks on the real file".

## Summary: what the importer must handle

| # | Problem | Rows | Action | Reason code | In code? |
|---|---------|------|--------|-------------|----------|
| 1 | Timezone word at the end of timestamp strings | 1,529 + 2,030 | fix (keep original) | none | yes |
| 2 | Volume text markers; two overlapping volume columns | 252 (221 recoverable) | fix; flag 31 | `MISSING_VOLUME` | yes |
| 3 | Discovered earlier than Occurred | 14 real (23 raw) | flag | `DATE_ORDER` | yes |
| 4 | Reported earlier than Discovered | 4 | flag | `REPORTED_BEFORE_DISCOVERED` | yes |
| 5 | Occurrence timestamp missing | 505 (~25%) | allow NULL | none | yes |
| 6 | Record outside Canada | 1 | flag | `NON_CANADIAN` | yes |
| 7 | Legacy "Unknown" categories and placeholder strings | 718 (Land use) / 580 (Population Density) / 10 (hidden strings) | set NULL | none | Land Use only |
| 8 | Inconsistent or error-labelled category values | see details | planned: mapping table + flag | `UNKNOWN_CATEGORY` | no |
| 9 | Related event number partly unresolved | 214 of 388 | planned: store as text | none | no |
| 10 | Populated centre looks numeric | 11 | planned: flag | none yet | no |
| 11 | Fatality and injury fields disagree (non-core) | 7 | planned: flag | none yet | no |
| 12 | Partly-text or multi-value numeric columns (non-core) | 494 / 547 / 284 | keep raw text | none | raw staging only |

## Details

<details>
<summary>1. Timezone word at the end of timestamp strings</summary>

- **Evidence:** Occurrence and Discovered look like `2017/02/21 05:00:00 PM Mountain`. The default parser failed on 1,529 of 1,529 and 2,030 of 2,030 values. Words seen on Occurrence: Mountain 891, Pacific 320, Eastern 143, Central 95, Atlantic 80.
- **Rule:** strip the zone word to parse with `%Y/%m/%d %I:%M:%S %p` and store the zone word in its own column. Keep the original string in raw staging. Timestamps are compared only within one row, and only when both carry the same zone word (this is what `DATE_ORDER` does).
- **Result after fix:** 0 unparseable in all four date columns.
</details>

<details>
<summary>2. Volume: text markers and two overlapping columns</summary>

- **Evidence:** 846 release rows (Gas 673, Liquid 97, Misc 76). `Approximate Volume Released (m3)` is numeric in 594, "Not Provided" in 252 (Gas 244, Liquid 2, Misc 6), and "Not Applicable" in 1,188. `Released volume (m3)` is numeric in 815: identical to Approximate on all 594 rows where both exist, and the only numeric source for 221 of the 252 "Not Provided" rows. 31 release rows have no volume in either column (for example INC2010-053, INC2010-054, INC2010-057, INC2010-058, INC2010-159). They split into Gas 30 and Miscellaneous 1.
- **Rule:** `volume_m3 = Approximate if numeric, otherwise Released`. Set `volume_status` to `reported` or `not_provided`, and record the source column in `volume_source`. Flag the 31 as `MISSING_VOLUME`. "Not Applicable" appears only where Release Type is "Not Applicable" (1,188 of 1,188); those rows get no `incident_release` row. Keep the original text in staging.
- **Examples:** INC2007-097, INC2008-119, INC2008-120.
</details>

<details>
<summary>3. Discovered earlier than Occurred</summary>

- **Evidence:** 23 raw rows = 14 genuine errors, 6 date-only artefacts (Discovered defaults to 00:00:00 on the same day), and 3 timezone artefacts (different zone words on the two timestamps).
- **Genuine:** INC2020-056, INC2022-193, INC2023-138, INC2011-119, INC2012-127, INC2017-043, INC2011-174 (about 7.5 h), INC2015-139, INC2017-081, INC2017-161 (about 2.5 h), INC2019-034, INC2021-112, INC2010-145, INC2016-018.
- **Artefacts:** INC2009-048, INC2011-158, INC2010-042, INC2010-148, INC2010-149, INC2012-173 (midnight default); INC2012-054, INC2011-157, INC2010-147 (timezone).
- **Rule:** Discovered must be at or after Occurred, ignoring same-day midnight values and rows with differing zone words. Reason code `DATE_ORDER`.
</details>

<details>
<summary>4. Reported earlier than Discovered</summary>

- **Evidence:** 4 rows, all genuine (Reported is date-only): INC2018-136 (7 days), INC2022-185 (9 days), INC2023-109 (73 days), INC2011-186 (6 days).
- **Rule:** flag. Check the dictionary for what "Reported Date" means before making this a hard rule.
</details>

<details>
<summary>5. Occurrence timestamp missing</summary>

- **Evidence:** 505 blank (about 25%). Discovered is blank in 4 rows.
- **Rule:** allow NULL, no flag. For ages and durations, fall back to Discovered, then Reported.
- **Examples:** INC2017-039, INC2017-099, INC2017-100.
</details>

<details>
<summary>6. Record outside Canada</summary>

- **Evidence:** one row, INC2026-062: Province "Maine", Country "United States". The coordinate range check passed for it, because the rough Canada box includes northern US states.
- **Rule:** flag any row whose Country is not Canada (`NON_CANADIAN`); the row still loads. There is no province allow-list, so the check uses Country only. 
</details>

<details>
<summary>7. Legacy "Unknown" categories and placeholder strings</summary>

- **Evidence:** Land Use "Unknown Land Use (Historical Data Migration)" in 718 rows; Population Density "Unknown Population Density (Historical Data Migration)" in 580. Hidden placeholders: Pipeline Name "UNKNOWN" (2), Kilometre post "N/A " and "n/A" (1 each), Design standard "Unknown" (4), Coating type "Unknown" (2).
- **Rule:** Land Use "Historical Data Migration" is set to NULL on load, with no flag, because it is a known legacy value rather than an error. Population Density and the hidden placeholder strings are raw staging only, so nothing is normalised for them yet.
- **Examples:** INC2007-097, INC2008-115, INC2008-119, INC2008-001, INC2008-128.
</details>

<details>
<summary>8. Inconsistent or error-labelled category values</summary>

- **Evidence:** the conditions column has "Over Pressure" (174), "Overpressure - Maximum Operating Pressure" (26) and "Overpressure - Self-Imposed Pressure Restriction" (8). Population Density has inconsistent capitalisation and wording of the "within 200 m…" labels, and one label (20 rows) ends mid-sentence without its closing parenthesis. Investigation Type contains "Inactive Investigation Level in Error" (780 rows) and maps exactly 1:1 to Emergency Level, so it is redundant.
- **Rule (planned):** map to a canonical list through a mapping table. Flag unknown labels (`UNKNOWN_CATEGORY`). Don't use Investigation Type for analysis. Check whether the Over Pressure variants are the same category or different ones. UNKNOWN_CATEGORY exists in the code today, but it only checks Status and Release Type.
</details>

<details>
<summary>9. Related event number partly unresolved</summary>

- **Evidence:** 388 non-blank; 214 match no Incident Number and 174 do. The dictionary says this field can refer to non-incident events, so non-matches are expected.
- **Rule (planned):** store as free text. Do not use it as a foreign key.
- **Examples:** INC2017-099, INC2017-114, INC2017-120.
</details>

<details>
<summary>10. Populated centre looks numeric</summary>

- **Evidence:** 11 values parse as numbers (plus 2 blanks).
- **Rule (planned):** validate as a place name; flag numeric-looking values.
- **Examples:** INC2022-008, INC2016-028, INC2016-033.
</details>

<details>
<summary>11. Fatality and injury fields disagree (non-core)</summary>

- **Evidence:** activity at time of fatality is present in 7 rows, but the fatality count in only 6 (INC2011-054). Injury type is present in 126 rows and an injured count in 124. 4 rows have a type but no count (INC2012-026, INC2012-070, INC2012-005, INC2012-078), so the counts imply 2 rows with a count but no type (INC2010-165 and INC2010-123).
- **Rule (planned):** the pair must both be present or both blank. Flag.
</details>

<details>
<summary>12. Partly-text or multi-value numeric columns (non-core)</summary>

- **Evidence:** Kilometre post has 876 non-blank and 382 numeric (text such as "Mainline Valve + Offset (km)", "Legal Subdivision"). Pipeline outside diameter (NPS) has 1,130 non-blank and 583 numeric, and many are multi-value strings (e.g. "762.00000000, 914.00000000" in 158 rows). Design wall thickness has 284 non-blank and 0 numeric (e.g. "9.5 mm = 0.375 in").
- **Rule:** keep the original text, parse number and unit later, and split multi-value diameters into a child table. These columns stay in raw staging only.
</details>

## Checks on the real file

Every check below held on the real file. The ones under "Enforced" run on every import. The ones under "Verified once" were checked by profiling (`scripts/profile_incidents.py`), and the importer does not check them.

**Enforced**

- **Incident Number:** 2,034 of 2,034 unique, none blank, all 11 characters, no stray spaces. Rejects: `BAD_ID` (not `INC####-###`) and `DUPLICATE_ID` (repeated within one file; first occurrence kept).
- **Reported Date:** none blank or unparseable; range 2008-01-02 to 2026-09-25. Rejects: `BAD_REPORTED_DATE`. The range itself is not checked.
- **All four date columns** parse after the timezone word is stripped. A bad Occurrence, Discovered or Closed value loads as NULL with a `BAD_DATE` flag.
- **Latitude and Longitude** are numeric in every row. Rejects: `BAD_COORDINATES`. Only "is a number" is checked.
- **Required fields** (Company, Status, Incident type, Substance, What happened category, Why it happened category, Activity, Province, Country, Significant as Yes/No, people evacuated as a whole number) are present in every row. Rejects: `MISSING_REQUIRED`.

**Verified once, not enforced**

- **Year** equals the Reported Date year in every row.
- **Status and Closed Date** agree: the 32 blank Closed Dates are exactly the 17 "Initially Submitted" and 15 "Submitted" rows.
- **Closed** is never before Reported.
- **Coordinate range:** latitudes run from 42.3 to 65.3 and longitudes from -126.9 to -61.6, all inside the rough Canada box. A box this wide cannot separate Canada from the northern US.
- **Volume:** no negatives or zeros; "Not Applicable" appears only where Release Type is "Not Applicable".
- **Investigation Type and Emergency Level** map exactly 1:1.

## Deferred: raw staging only

Pipe specifications (material, grade, wall thickness, pressures, depth of cover), coating, seam and weld fields, inspection and maintenance fields, facility fields, injury and fatality fields, and the remaining columns that are 90–99% blank (for example Source of Explosion: 2,003 of 2,034 blank).

## To verify in the data dictionary

## Checked against the data dictionary

The CER data dictionary (`pipeline-incidents-data-dictionary.csv`) has 102 entries but is out of date: it still says "NEB", it cuts long descriptions off at 255 characters, and it has no entry for several columns this project reads (Approximate Volume Released (m3), Release Type, Substance, What happened category, Why it happened category, Incident Types). Where the dictionary is silent, the rules above rest on the data itself.

**Answered**

- **Reported Date** is "the date that the incident was first reported to the NEB" (now the CER). Reported before Discovered is therefore a real inconsistency, and flagging it is justified. The dictionary does not explain the 73-day case INC2023-109.
- **Related NEB event number** can refer to other incidents, compliance verification activities, unauthorized activities or operations and maintenance notifications. That fits the 214 of 388 values that match no Incident Number, and confirms storing it as free text.
- **Coordinates.** "Latitude" and "Longitude" are where the incident occurred; "Facility latitude" and "Facility longitude" are the facility's position. The importer uses the incident coordinates. The dictionary swaps the two descriptions, which is a typo in the dictionary.

**Not settled by the dictionary**

- **Which volume column is authoritative.** The dictionary describes only "Released volume (m3)", as the approximate volume released, and has no entry for "Approximate Volume Released (m3)". The rule "Approximate first, otherwise Released" is safe anyway, because the two never disagree where both are numeric.
- **Incident type.** The data confirms the dictionary's "(s)": one incident can have several types, joined by commas in one value (for example "Fire, Release of Substance"). Splitting on commas would be wrong, because at least one category appears to contain commas in its own name ("Geo-technical, Hydro-technical or Environmental Activity that Threatens the Safe Operation of a Pipeline"). The dictionary's list of seven values is also out of date: it lacks that category and says "Serious Injury (NEB or TSB)" where the data says "Serious Injury (as defined in the OPR)". The importer stores the whole string unchanged. "Incident Types" (16 values) has no dictionary entry and the importer does not read it.
- **Substance columns.** In the first eight rows, `Substance` equals `Released substance type` when a release happened (for example "Natural Gas - Sweet", "Sulphur") and is "Not Applicable" when nothing was released. `Substance carried` is a separate field (the pipeline's product) and is filled in only some rows. This differs from the dictionary, which describes "Released Substance Type" as a category. The importer stores `Substance` as given, so incidents with no release carry the text "Not Applicable"; reports should treat it as "none".
- **Over Pressure variants.** The dictionary lists "over pressure" as a single condition and does not mention the two "Overpressure - ..." labels. They may be finer subdivisions of the same condition.
- **Blank values.** The dictionary does not say what a blank "Duration of interruption of pipeline operations" or blank facility coordinates mean.
- **Units in "Pipeline outside diameter (NPS)".** The dictionary says the size follows the Nominal Pipe Size standard and gives no units. The values look like millimetres: 168.3 is the outside diameter of NPS 6 pipe in millimetres.