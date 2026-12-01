"""Add append-only series and administrative context; preserve admitted identity."""

from alembic import op

revision = "0004_series_context"
down_revision = "0003_processing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE ingestion.series (
        id UUID PRIMARY KEY, fonds_id UUID NOT NULL REFERENCES ingestion.fonds(id),
        UNIQUE(id,fonds_id))""")
    op.execute("CREATE INDEX ix_series_fonds ON ingestion.series(fonds_id)")
    op.execute("""CREATE TABLE ingestion.series_revisions (
        series_id UUID NOT NULL, fonds_id UUID NOT NULL,
        revision INTEGER NOT NULL CHECK(revision>0),
        name VARCHAR(200) NOT NULL CHECK(length(btrim(name))>0 AND name !~ '[[:cntrl:]]'),
        active BOOLEAN NOT NULL, actor_id UUID NOT NULL REFERENCES identity.users(id),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        reason VARCHAR(500) NOT NULL
          CHECK(length(btrim(reason)) BETWEEN 3 AND 500 AND reason !~ '[[:cntrl:]]'),
        PRIMARY KEY(series_id,revision),
        FOREIGN KEY(series_id,fonds_id) REFERENCES ingestion.series(id,fonds_id))""")
    op.execute("""CREATE TABLE ingestion.document_context_revisions (
        document_id UUID NOT NULL, fonds_id UUID NOT NULL,
        revision INTEGER NOT NULL CHECK(revision>0),
        series_id UUID, series_revision INTEGER,
        box_number VARCHAR(100), folder_number VARCHAR(100),
        folder_name VARCHAR(255), document_number VARCHAR(100),
        actor_id UUID NOT NULL REFERENCES identity.users(id),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        reason VARCHAR(500) NOT NULL
          CHECK(length(btrim(reason)) BETWEEN 3 AND 500 AND reason !~ '[[:cntrl:]]'),
        PRIMARY KEY(document_id,revision),
        FOREIGN KEY(document_id,fonds_id) REFERENCES ingestion.documents(id,fonds_id),
        FOREIGN KEY(series_id,fonds_id) REFERENCES ingestion.series(id,fonds_id),
        FOREIGN KEY(series_id,series_revision)
          REFERENCES ingestion.series_revisions(series_id,revision),
        CHECK((series_id IS NULL)=(series_revision IS NULL)),
        CHECK(box_number IS NULL OR
          (length(btrim(box_number))>0 AND box_number !~ '[[:cntrl:]]')),
        CHECK(folder_number IS NULL OR
          (length(btrim(folder_number))>0 AND folder_number !~ '[[:cntrl:]]')),
        CHECK(folder_name IS NULL OR
          (length(btrim(folder_name))>0 AND folder_name !~ '[[:cntrl:]]')),
        CHECK(document_number IS NULL OR
          (length(btrim(document_number))>0 AND document_number !~ '[[:cntrl:]]')))""")
    # These actions describe superuser-only operations; no user grants are added.
    op.execute("""INSERT INTO identity.permissions(code)
        VALUES ('series.manage'),('documents.context.update')""")


def downgrade() -> None:
    raise RuntimeError(
        "Destructive series/context downgrade requires a separately approved recovery plan"
    )
