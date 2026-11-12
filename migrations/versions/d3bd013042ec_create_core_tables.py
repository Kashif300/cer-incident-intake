"""create core tables

Revision ID: d3bd013042ec
Revises: 
Create Date: 2026-11-12 17:23:37.262597

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd3bd013042ec'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE company (
          company_id    serial PRIMARY KEY,
          company_name  text NOT NULL UNIQUE
        )
    """)

    op.execute("""
        CREATE TABLE import_run (
          import_run_id  serial PRIMARY KEY,
          file_name      text NOT NULL,
          file_sha256    text NOT NULL,
          status         text NOT NULL,
          started_at     timestamptz NOT NULL,
          finished_at    timestamptz,
          rows_read      integer,
          rows_loaded    integer,
          rows_rejected  integer
        )
    """)

    op.execute("""
        CREATE TABLE stg_incident_raw (
          stg_row_id           serial PRIMARY KEY,
          import_run_id        integer NOT NULL REFERENCES import_run(import_run_id),
          source_row_number    integer NOT NULL,
          incident_number_raw  text,
          raw_row              jsonb NOT NULL,
          row_hash             text NOT NULL,
          outcome              text NOT NULL
        )
    """)

    op.execute("""
        CREATE TABLE incident (
          incident_number           text PRIMARY KEY,
          company_id                integer NOT NULL REFERENCES company(company_id),
          status                    text NOT NULL,
          reported_date             date NOT NULL,
          occurred_at_local         timestamp,
          occurred_tz               text,
          discovered_at_local       timestamp,
          discovered_tz             text,
          closed_date               date,
          incident_type             text NOT NULL,
          substance                 text NOT NULL,
          significant               boolean NOT NULL,
          what_happened_category    text NOT NULL,
          why_it_happened_category  text NOT NULL,
          activity_at_incident      text NOT NULL,
          province                  text NOT NULL,
          country                   text NOT NULL,
          nearest_populated_centre  text,
          latitude                  numeric(9,6) NOT NULL,
          longitude                 numeric(9,6) NOT NULL,
          people_evacuated          integer NOT NULL,
          land_use                  text,
          row_hash                  text NOT NULL,
          last_import_run_id        integer NOT NULL REFERENCES import_run(import_run_id)
        )
    """)

    op.execute("""
        CREATE TABLE incident_release (
          incident_number          text PRIMARY KEY REFERENCES incident(incident_number),
          release_type             text NOT NULL,
          volume_m3                numeric,
          volume_status            text NOT NULL,
          volume_source            text,
          released_substance_type  text
        )
    """)

    op.execute("""
        CREATE TABLE validation_issue (
          issue_id         serial PRIMARY KEY,
          import_run_id    integer NOT NULL REFERENCES import_run(import_run_id),
          stg_row_id       integer NOT NULL REFERENCES stg_incident_raw(stg_row_id),
          incident_number  text,
          severity         text NOT NULL,
          reason_code      text NOT NULL,
          detail           text
        )
    """)

    # constraints
    op.execute("ALTER TABLE stg_incident_raw ADD CONSTRAINT uq_stg_run_row UNIQUE (import_run_id, source_row_number)")
    op.execute("CREATE UNIQUE INDEX uq_import_run_file_succeeded ON import_run (file_sha256) WHERE status = 'succeeded'")
    op.execute("ALTER TABLE import_run ADD CONSTRAINT ck_run_status CHECK (status IN ('running','succeeded','failed'))")
    op.execute("ALTER TABLE stg_incident_raw ADD CONSTRAINT ck_stg_outcome CHECK (outcome IN ('pending','loaded','rejected'))")
    op.execute("ALTER TABLE validation_issue ADD CONSTRAINT ck_issue_severity CHECK (severity IN ('reject','flag'))")
    op.execute("ALTER TABLE incident_release ADD CONSTRAINT ck_release_volume_status CHECK (volume_status IN ('reported','not_provided'))")
    op.execute("ALTER TABLE incident_release ADD CONSTRAINT ck_release_volume_source CHECK (volume_source IN ('approximate','released_column'))")


def downgrade() -> None:
    op.execute("DROP TABLE validation_issue")
    op.execute("DROP TABLE incident_release")
    op.execute("DROP TABLE incident")
    op.execute("DROP TABLE stg_incident_raw")
    op.execute("DROP TABLE import_run")
    op.execute("DROP TABLE company")
