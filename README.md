# cer-incident-intake

![tests](https://github.com/Kashif300/cer-incident-intake/actions/workflows/tests.yml/badge.svg)

Loads the Canada Energy Regulator's public pipeline incident file into PostgreSQL. Every row is validated, good rows are loaded, bad rows are rejected or flagged with a reason code, and importing the same file twice changes nothing.

## Problem

Public CSVs are messy, and a one-line `to_sql` call hides the mess. The CER incident file is not UTF-8, its timestamps end in a timezone word ("2017/02/21 05:00:00 PM Mountain"), release volumes are sometimes text ("Not Provided") and spread over two overlapping columns, and a few records break basic rules (one incident is in Maine, 14 were discovered before they occurred).

This project treats the import as something that must be auditable: for any row you can see what happened to it and why, and re-running an import is always safe.

## Data source

Three public files from the Canada Energy Regulator:

- [Comprehensive incident data](https://www.cer-rec.gc.ca/open/incident/pipeline-incidents-comprehensive-data.csv): the file used here. 2,034 incidents, 102 columns.
- [Incident data (16 columns)](https://www.cer-rec.gc.ca/open/incident/pipeline-incidents-data.csv): the same 2,034 incidents, all columns populated.
- [Data dictionary](https://www.cer-rec.gc.ca/open/incident/pipeline-incidents-data-dictionary.csv)

Both incident files are keyed by `Incident Number`. I chose the comprehensive file because it is the harder one: 102 columns, many partly blank, four date fields and about 20 category fields. That gives validation, NULL handling and reject reporting real work to do. The 16-column file has nothing to validate.

The raw file is not committed (download it into `data/raw/`). A 10-row sample is committed in `tests/data/`.
Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada). The data dictionary is out of date (it predates several columns the project reads), so the rules are checked against the data itself; see [docs/data_problems.md](docs/data_problems.md).

## How it works

1. **Stage.** The file is hashed (SHA-256). If that exact file already imported successfully, nothing happens. Otherwise every row is stored as JSON in `stg_incident_raw` with its own row hash, and the run is logged in `import_run`.
2. **Validate and load.** `transform_row` is a pure function: one raw row in, the cleaned incident, release record, company name and a list of issues out. The loader applies it to all pending rows in a single transaction, so a run either completes or leaves nothing half-loaded.
3. **Reject or flag.** Rows that break a hard rule are rejected and not loaded. Rows that look wrong but are usable are loaded and flagged. Either way a `validation_issue` row records the reason code. Rejected rows stay in staging, so nothing is lost.
4. **Re-import safely.** The file hash blocks the same file twice, and an incident is only updated when its row hash changes.

Reject codes: `BAD_ID`, `MISSING_REQUIRED`, `BAD_REPORTED_DATE`, `BAD_COORDINATES`, `DUPLICATE_ID` (first occurrence kept).
Flag codes: `NON_CANADIAN`, `DATE_ORDER`, `REPORTED_BEFORE_DISCOVERED`, `MISSING_VOLUME`, `UNKNOWN_CATEGORY`, `BAD_DATE`.

Every problem found in the real file, with counts and example IDs, is in [docs/data_problems.md](docs/data_problems.md).

Why it is built this way, and what each choice costs: [docs/design_notes.md](docs/design_notes.md).

## Data model

![ER diagram](docs/er_diagram.drawio.png)

| Table | Holds |
|---|---|
| `import_run` | one row per import attempt: file name, hash, status, counts |
| `stg_incident_raw` | every source row as JSON, with its row hash and outcome (pending, loaded, rejected) |
| `validation_issue` | one row per reject or flag, with severity and reason code |
| `company` | distinct company names |
| `incident` | the validated incident, keyed by the CER incident number |
| `incident_release` | volume released; at most one per incident, absent when Release Type is "Not Applicable" |

## Results on the real file

- 2,034 rows read, 2,034 loaded, 0 rejected.
- Flags raised: `MISSING_VOLUME` 31, `DATE_ORDER` 14, `REPORTED_BEFORE_DISCOVERED` 4, `NON_CANADIAN` 1.
- A second import of the same file changes nothing.

## How to run

Tested on Windows 11 (PowerShell) and, in CI, on Ubuntu. You need Python 3.15 and a local PostgreSQL (16 in CI).

**1. Install**

```powershell
git clone https://github.com/Kashif300/cer-incident-intake.git
cd cer-incident-intake
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell refuses to run the activation script, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process` and activate again. PostgreSQL must be running for steps 4 to 6.

On macOS or Linux, activate with `source .venv/bin/activate`.

**2. Create the user and databases** (in psql, as a superuser)

```sql
CREATE USER cer WITH PASSWORD 'choose-a-password';
CREATE DATABASE cer_incidents OWNER cer;
CREATE DATABASE cer_incidents_test OWNER cer;
```

**3. Configure.** Create a `.env` file in the project root:

```
POSTGRES_USER=cer
POSTGRES_PASSWORD=choose-a-password
POSTGRES_DB=cer_incidents
```

`POSTGRES_HOST` and `POSTGRES_PORT` are optional (default `localhost` and `5432`).

**4. Create the tables** in both databases

```powershell
alembic upgrade head
$env:POSTGRES_DB = "cer_incidents_test"; alembic upgrade head; Remove-Item Env:POSTGRES_DB
```

**5. Import**

```powershell
python scripts\run_import.py tests\data\sample_incidents.csv
```

To import the full file, download it into `data\raw\` and run `python scripts\run_import.py` with no argument.

**6. Run the tests**

```powershell
python -m pytest -v
```

## Tests

28 tests with pytest: parsers and row rules (`test_transform.py`), loading and reject/flag handling (`test_load.py`), idempotency including recovery after a failed import (`test_import_idempotent.py`), and a deliberately corrupted file (`test_dirty_file.py`). GitHub Actions runs them on every push against a Postgres 16 service on Ubuntu, building the schema from the Alembic migration first.

## Demo

A deliberately corrupted copy of the real file (`scripts/make_dirty_file.py`) plants 8 known problems.

1. 1. Import the messy file: 2,030 rows load and 5 are rejected, each with a reason code. The messy file has 2,035 rows because one planted problem is an extra duplicate row.
2. Import it again: nothing changes (same run id, same counts).
3. Import the clean file: all 2,034 incidents are now loaded.

![Dirty import](docs/demo/dirty_import_1.png)
![Reject reasons](docs/demo/reject_reasons.png)
![After correction](docs/demo/fixed_import1.png)
![After correction](docs/demo/fixed_import2.png)
![Tests](docs/demo/tests.png)

## Known limitations

- A later file that rejects an incident does not remove the good version loaded earlier.
- Re-importing an older file after a newer one does nothing, because its hash was already seen.
- Most of the 102 columns (population density, injury and fatality fields, pipe specifications and others) are kept only as raw JSON in staging, not modelled.
- Some problems in `docs/data_problems.md` are documented but not yet implemented; its table says which.