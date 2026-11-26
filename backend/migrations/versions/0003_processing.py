"""Add recoverable metadata execution; preserve immutable admission identity."""

from alembic import op

revision = "0003_processing"
down_revision = "0002_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    statements = [
        "CREATE SCHEMA processing",
        "ALTER TABLE ingestion.documents ADD UNIQUE(id,fonds_id)",
        "ALTER TABLE ingestion.jobs ADD UNIQUE(id,document_id)",
        """
            CREATE TABLE processing.profiles(         id UUID PRIMARY KEY, fonds_id UUID NOT
            NULL REFERENCES ingestion.fonds(id),         version INTEGER NOT NULL
            CHECK(version>0), definition JSONB NOT NULL,         actor_id UUID NOT NULL
            REFERENCES identity.users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(fonds_id,version), UNIQUE(id,fonds_id))
        """,
        """CREATE TABLE processing.assignments(
        fonds_id UUID PRIMARY KEY REFERENCES ingestion.fonds(id), profile_id UUID NOT NULL,
        FOREIGN KEY(profile_id,fonds_id) REFERENCES processing.profiles(id,fonds_id))""",
        """
            CREATE TABLE processing.executions(         job_id UUID PRIMARY KEY, document_id
            UUID NOT NULL, fonds_id UUID NOT NULL,         actor_id UUID NOT NULL REFERENCES
            identity.users(id), permission VARCHAR(32) NOT NULL,         profile_id UUID,
            model VARCHAR(100) NOT NULL, state VARCHAR(24) NOT NULL DEFAULT 'pending',
            generation INTEGER NOT NULL DEFAULT 0 CHECK(generation>=0), lease_token UUID,
            lease_until TIMESTAMPTZ, reason VARCHAR(64), next_at TIMESTAMPTZ NOT NULL
            DEFAULT now(),         created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at
            TIMESTAMPTZ NOT NULL DEFAULT now(),         FOREIGN KEY(job_id,document_id)
            REFERENCES ingestion.jobs(id,document_id),         FOREIGN
            KEY(document_id,fonds_id) REFERENCES ingestion.documents(id,fonds_id),
            FOREIGN KEY(profile_id,fonds_id) REFERENCES processing.profiles(id,fonds_id),
            CHECK(permission IN ('processing.start','failed.retry')),         CHECK(state IN
            ('pending','running','waiting','finalizing','succeeded','failed','blocked')))
        """,
        """CREATE TABLE processing.locations(
        document_id UUID PRIMARY KEY, fonds_id UUID NOT NULL, relative_path TEXT NOT NULL,
        FOREIGN KEY(document_id,fonds_id) REFERENCES ingestion.documents(id,fonds_id),
        UNIQUE(relative_path))""",
        """CREATE TABLE processing.provider_calls(
        id UUID PRIMARY KEY, job_id UUID NOT NULL REFERENCES processing.executions(job_id),
        ordinal INTEGER NOT NULL CHECK(ordinal>=0), input_hash CHAR(64) NOT NULL,
        state VARCHAR(16) NOT NULL CHECK(state IN ('sent','completed','rejected','unknown')),
        reason VARCHAR(64), request_id VARCHAR(200), usage JSONB,
        artifact_path TEXT, artifact_hash CHAR(64), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        completed_at TIMESTAMPTZ, CHECK(input_hash ~ '^[a-f0-9]{64}$'))""",
        "CREATE INDEX ix_calls_job ON processing.provider_calls(job_id,ordinal,created_at,id)",
        """CREATE TABLE processing.results(
        job_id UUID PRIMARY KEY REFERENCES processing.executions(job_id),
        payload JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE processing.file_moves(
        id UUID PRIMARY KEY, job_id UUID NOT NULL REFERENCES processing.executions(job_id),
        source TEXT NOT NULL, destination TEXT NOT NULL, fingerprint JSONB NOT NULL,
        sha256 CHAR(64) NOT NULL, target VARCHAR(16) NOT NULL,
        state VARCHAR(16) NOT NULL DEFAULT 'pending', reason VARCHAR(64),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CHECK(target IN ('running','succeeded','failed')),
        CHECK(state IN ('pending','done','blocked')), CHECK(sha256 ~ '^[a-f0-9]{64}$'))""",
        """
            CREATE UNIQUE INDEX ix_processing_move ON processing.file_moves(job_id) WHERE
            state='pending'
        """,
        """
            CREATE TABLE processing.failures(         id UUID PRIMARY KEY, fonds_id UUID NOT
            NULL REFERENCES ingestion.fonds(id),         item_id UUID NOT NULL REFERENCES
            ingestion.intake_items(id),         job_id UUID REFERENCES
            processing.executions(job_id),         stage VARCHAR(16) NOT NULL CHECK(stage IN
            ('admission','processing')),         reason VARCHAR(64) NOT NULL, state
            VARCHAR(16) NOT NULL DEFAULT 'active',         created_at TIMESTAMPTZ NOT NULL
            DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),         actor_id
            UUID REFERENCES identity.users(id), action_reason VARCHAR(500),
            retry_job_id UUID REFERENCES ingestion.jobs(id), retry_item_id UUID REFERENCES
            ingestion.intake_items(id),         CHECK(state IN
            ('active','retried','dismissed')),         CHECK((stage='admission')=(job_id IS
            NULL)))
        """,
        """
            CREATE UNIQUE INDEX ix_failure_job ON processing.failures(job_id) WHERE job_id
            IS NOT NULL
        """,
        """
            CREATE UNIQUE INDEX ix_failure_admission ON processing.failures(item_id) WHERE
            job_id IS NULL
        """,
        """CREATE TABLE processing.outbox(
        id UUID PRIMARY KEY, job_id UUID NOT NULL REFERENCES processing.executions(job_id),
        kind VARCHAR(16) NOT NULL CHECK(kind IN ('task','failed')), payload JSONB NOT NULL,
        state VARCHAR(16) NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
        available_at TIMESTAMPTZ NOT NULL DEFAULT now(), lease_until TIMESTAMPTZ,
        reason VARCHAR(64), confirmed_at TIMESTAMPTZ,
        CHECK(state IN ('pending','sending','confirmed','blocked')))""",
        "CREATE UNIQUE INDEX ix_failure_notice ON processing.outbox(job_id) WHERE kind='failed'",
    ]
    for statement in statements:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Destructive processing downgrade requires a separately approved recovery plan"
    )
