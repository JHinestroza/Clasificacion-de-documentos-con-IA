"""Add private source policy and bounded preview metadata, never document admission."""

from alembic import op

revision = "0005_sources"
down_revision = "0004_series_context"
branch_labels = None
depends_on = None


def upgrade() -> None:
    statements = [
        """CREATE TABLE ingestion.sources(
        id UUID PRIMARY KEY, label VARCHAR(100) NOT NULL
          CHECK(length(btrim(label))>0 AND label !~ '[[:cntrl:]]'),
        binding_ref VARCHAR(64) NOT NULL,
        binding_revision INTEGER NOT NULL CHECK(binding_revision>0),
        binding_fingerprint CHAR(64) NOT NULL CHECK(binding_fingerprint ~ '^[a-f0-9]{64}$'),
        revision INTEGER NOT NULL CHECK(revision>0), active BOOLEAN NOT NULL,
        actor_id UUID NOT NULL REFERENCES identity.users(id),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE ingestion.source_scopes(
        id UUID PRIMARY KEY, source_id UUID NOT NULL REFERENCES ingestion.sources(id),
        fonds_id UUID NOT NULL REFERENCES ingestion.fonds(id),
        label VARCHAR(100) NOT NULL CHECK(length(btrim(label))>0 AND label !~ '[[:cntrl:]]'),
        prefix_components JSONB NOT NULL CHECK(jsonb_typeof(prefix_components)='array'
          AND jsonb_array_length(prefix_components)<=128),
        code_convention VARCHAR(24) NOT NULL DEFAULT 'not_checked'
          CHECK(code_convention IN ('not_checked','filename_v1')),
        revision INTEGER NOT NULL CHECK(revision>0), active BOOLEAN NOT NULL,
        actor_id UUID NOT NULL REFERENCES identity.users(id),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE(id,fonds_id),UNIQUE(id,source_id,fonds_id))""",
        "CREATE INDEX ix_source_scopes_fonds ON ingestion.source_scopes(fonds_id,id)",
        """CREATE TABLE ingestion.source_admin_events(
        id UUID PRIMARY KEY, source_id UUID NOT NULL REFERENCES ingestion.sources(id),
        scope_id UUID, fonds_id UUID REFERENCES ingestion.fonds(id),
        actor_id UUID NOT NULL REFERENCES identity.users(id),
        action VARCHAR(64) NOT NULL, occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        reason VARCHAR(500) NOT NULL
          CHECK(length(btrim(reason)) BETWEEN 3 AND 500 AND reason !~ '[[:cntrl:]]'),
        snapshot JSONB NOT NULL CHECK(jsonb_typeof(snapshot)='object'),
        FOREIGN KEY(scope_id,source_id,fonds_id)
          REFERENCES ingestion.source_scopes(id,source_id,fonds_id),
        CHECK((scope_id IS NULL)=(fonds_id IS NULL)))""",
        "CREATE INDEX ix_source_admin_events "
        "ON ingestion.source_admin_events(source_id,occurred_at,id)",
        """CREATE TABLE ingestion.source_previews(
        id UUID PRIMARY KEY, actor_id UUID NOT NULL REFERENCES identity.users(id),
        scope_id UUID NOT NULL, fonds_id UUID NOT NULL,
        source_revision INTEGER NOT NULL CHECK(source_revision>0),
        scope_revision INTEGER NOT NULL CHECK(scope_revision>0),
        binding_fingerprint CHAR(64) NOT NULL CHECK(binding_fingerprint ~ '^[a-f0-9]{64}$'),
        session_hash CHAR(64) NOT NULL CHECK(session_hash ~ '^[a-f0-9]{64}$'),
        instance_id UUID NOT NULL,
        path_components JSONB NOT NULL CHECK(jsonb_typeof(path_components)='array'
          AND jsonb_array_length(path_components)<=128),
        series_id UUID, created_at TIMESTAMPTZ NOT NULL, expires_at TIMESTAMPTZ NOT NULL,
        execution_expires_at TIMESTAMPTZ NOT NULL,
        state VARCHAR(16) NOT NULL CHECK(state IN
          ('ready','scanning','paused','finished','cancelled','expired','interrupted')),
        reason VARCHAR(64), counters JSONB NOT NULL CHECK(jsonb_typeof(counters)='object'),
        selection_bytes BIGINT NOT NULL CHECK(selection_bytes>=0),
        observation_bytes BIGINT NOT NULL DEFAULT 0 CHECK(observation_bytes>=0),
        metadata_bytes BIGINT NOT NULL CHECK(metadata_bytes>=0),
        step INTEGER NOT NULL DEFAULT 0 CHECK(step>=0),
        scan_finished BOOLEAN NOT NULL DEFAULT false,
        coverage VARCHAR(8) NOT NULL DEFAULT 'partial' CHECK(coverage IN ('partial','complete')),
        FOREIGN KEY(scope_id,fonds_id) REFERENCES ingestion.source_scopes(id,fonds_id),
        FOREIGN KEY(series_id,fonds_id) REFERENCES ingestion.series(id,fonds_id),
        CHECK(expires_at>created_at),CHECK(execution_expires_at>created_at))""",
        """CREATE UNIQUE INDEX ix_source_preview_actor_active ON ingestion.source_previews(actor_id)
        WHERE state IN ('ready','scanning','paused')""",
        "CREATE INDEX ix_source_previews_expiry ON ingestion.source_previews(state,expires_at)",
        """CREATE TABLE ingestion.source_observations(
        preview_id UUID NOT NULL REFERENCES ingestion.source_previews(id),
        ordinal BIGINT NOT NULL CHECK(ordinal>0),
        payload JSONB NOT NULL CHECK(jsonb_typeof(payload)='object'),
        code_candidate VARCHAR(64), metadata_bytes BIGINT NOT NULL CHECK(metadata_bytes>0),
        PRIMARY KEY(preview_id,ordinal))""",
        """CREATE INDEX ix_source_observation_codes
        ON ingestion.source_observations(preview_id,code_candidate)
        WHERE code_candidate IS NOT NULL""",
        """INSERT INTO identity.permissions(code) VALUES ('sources.manage'),('sources.explore')""",
    ]
    for statement in statements:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError("Destructive source downgrade requires a separately approved recovery plan")
