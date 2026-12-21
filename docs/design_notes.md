# Design notes

How the importer is built and why. The README says what it does; this file explains the choices and what each one costs.

## The pipeline

| Step | Code | What it does |
|---|---|---|
| Stage | `app/importer.py`, `stage_file` | Hashes the file, logs an `import_run`, stores every row as JSON in `stg_incident_raw` |
| Validate | `app/transform.py`, `transform_row` | Turns one raw row into clean values plus a list of issues. Touches no database |
| Load | `app/loader.py`, `process_run` | Applies the validator to pending rows and upserts the results in one transaction |

## Decisions

### Stage every row as JSON before validating

Rows go into `stg_incident_raw` as `jsonb` exactly as read, with a hash of the row and an outcome (`pending`, `loaded`, `rejected`).

Why: the file has 102 columns and only about 24 are modelled. Staging keeps the rest without a table design for them, and a rejected row is never lost: it stays in staging with its reason beside it. It also separates "read the file" from "judge the data", so a failure in one does not damage the other.

Cost: every value is stored twice (raw and cleaned). The row hash covers all 102 columns, so a change in an unmodelled column still counts as a changed row.

### Keep validation a pure function

`transform_row` takes a dict and returns a result. It has no database access.

Why: the rules are the part most likely to change and most worth testing. With no database involved, the 16 tests in `test_transform.py` check each rule directly. The one rule that needs memory of the whole file, `DUPLICATE_ID`, lives in the loader for that reason.

### Reject or flag

A row is rejected when a value the model relies on is missing or malformed: the incident number, the required text fields, the reported date, the coordinates or the evacuated count. A row is flagged when it loads fine but looks suspicious: discovered before occurred, outside Canada, no volume. An unreadable optional date becomes NULL with a `BAD_DATE` flag.

Why: dropping every odd row would throw away real incidents (14 real rows were discovered before they occurred), and loading everything silently would hide the problems. A reason code on every decision keeps each choice reviewable.

### Two layers of idempotency

1. **File hash.** Before staging, the importer looks for a successful run with the same SHA-256. If it finds one, it returns that run and does nothing. The database backs this up: a partial unique index (`uq_import_run_file_succeeded`) allows only one `succeeded` run per file hash.
2. **Row hash.** The `incident` upsert updates only when the incoming `row_hash` differs from the stored one (`WHERE incident.row_hash IS DISTINCT FROM EXCLUDED.row_hash`).

Why both: the file hash stops an identical file cheaply. The row hash handles a different file that overlaps an earlier one, such as a later CER release, so unchanged incidents are not rewritten.

Cost: because the file hash is permanent, re-importing an older file after a newer one does nothing.

### Transactions and recovery

Staging is one transaction: a file is staged completely or not at all, and an error marks the run `failed`. Loading (`process_run`) is also one transaction. If it fails, nothing is partly loaded and the rows stay `pending`; calling the import again picks them up. `test_import_idempotent.py` covers this.

### Natural primary key

`incident.incident_number` (the CER's `INC2020-001`) is the primary key, not a generated id.

Why: it is unique in the file (2,034 of 2,034), public, and the obvious conflict target for an upsert.

Cost: if the CER ever re-issues numbers, this breaks, and a surrogate key would be safer.

### Timestamps kept as local time plus the zone word

`occurred_at_local` and `occurred_tz` (and the same for discovered). The file gives a zone name such as "Mountain", not a UTC offset, and does not say whether daylight saving applied. Converting to UTC would add precision the source does not have. Timestamps are therefore compared only inside one row, and only when both carry the same zone word.

Cost: ordering events across incidents in different zones is not exact.

### One volume rule for two columns

`Approximate Volume Released (m3)` and `Released volume (m3)` overlap. Where both are numeric they are identical (594 rows), and the second is the only number for 221 of the 252 rows where the first says "Not Provided". The loader uses the first if numeric, otherwise the second, and records which in `volume_source`. A release with no number in either column gets a `MISSING_VOLUME` flag.

### Raw SQL through SQLAlchemy `text()`

Why: the core of the project is Postgres behaviour: `ON CONFLICT ... DO UPDATE ... WHERE`, `RETURNING` and `CAST(... AS jsonb)`. Writing the SQL keeps that visible, and SQL is the skill the target jobs ask for.

Cost: `upsert()` builds its statement from dictionary keys, so table and column names are formatted into the SQL string. That is safe only because those names are constants in the code, never values from the file. All values go through bound parameters. Keep it that way.

### Tests run against a real Postgres

Tests use a real database (`cer_incidents_test`) that is truncated before each test, instead of mocks, because what is being tested is database behaviour: upserts, transactions and jsonb. The shared fixture in `tests/conftest.py` checks that the connection is to the test database before it truncates anything. CI runs the same tests on a Postgres 16 service and builds the schema from the Alembic migration first, so it also proves the migration works on an empty database.

### The database enforces what it can

The migration puts rules in the schema, so they hold even for code that skips the importer:

- Every column the validator treats as required is `NOT NULL` in `incident`, so the reject rules line up with what the table could accept anyway.
- `CHECK` constraints limit `status`, `outcome`, `severity`, `volume_status` and `volume_source` to their allowed values.
- `incident_release` uses `incident_number` as its own primary key, which makes the relationship one incident to zero or one release.
- `(import_run_id, source_row_number)` is unique in staging.
- A partial unique index allows one `succeeded` run per file hash.

Why: the validator is the first line of defence and the schema is the last, so a bug in one should not corrupt the data.

Cost: a constraint violation raises an error and aborts the whole load instead of producing a reason code, so the validator has to catch everything first (see the coordinates weakness below).

### Alembic for the schema

The schema is a versioned migration, not a SQL file run by hand, so dev, test, CI and later RDS are all built the same way.

## Known weaknesses

- **`import_run.status = 'succeeded'` means "staged", not "loaded".** It is set when staging finishes. If loading then fails, the run still says succeeded and the rows stay pending until the import is called again.
- **`incident_release` is upserted without a change check.** Unlike `incident`, a different file that repeats an unchanged incident rewrites its release row, with the same values.
- **No removal path.** A later file that rejects an incident does not remove the good version loaded earlier.
- **No backfill for unmodelled columns.** Adding one later means a migration plus a script that reads `stg_incident_raw`. That script does not exist yet.
- **`migrations/env.py` hardcodes `localhost` and builds the URL as a plain string with the password inside.** `app/db.py` already does this correctly, and env.py should use it before the AWS deploy.
- **Documented but not built:** problems 8 to 11 in `docs/data_problems.md`.
- **`incident.substance` holds the text "Not Applicable" for incidents with no release.** The column is required and the source uses that word, so it loads as a normal value. Any report grouped by substance needs to exclude it.
- **Coordinates are checked for being numbers, not for range.** `latitude` and `longitude` are `numeric(9,6)`, which holds values below 1,000. A value of 1,000 or more makes Postgres raise an error and roll back the whole load instead of rejecting one row, and every retry fails the same way. A value like 200 would load as a real coordinate. `people_evacuated` has the same problem beyond the integer range. The real file is unaffected.
- **No secondary indexes yet.** Only keys and uniqueness constraints exist. The planned `EXPLAIN ANALYZE` work will decide which indexes to add.