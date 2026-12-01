"""Private source policy and metadata spool; source I/O never occurs in SQL transactions."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from document_platform.application.sources.ports import Repository
from document_platform.config import Settings
from document_platform.domain.ingestion.models import Record
from document_platform.infrastructure.persistence.database import connect_database
from document_platform.infrastructure.persistence.ingestion import IngestionRepository

SCOPE = """SELECT sc.*,s.label AS source_label,s.revision AS source_revision,
 s.active AS source_active,s.binding_ref,s.binding_revision,s.binding_fingerprint
 FROM ingestion.source_scopes sc JOIN ingestion.sources s ON s.id=sc.source_id """
PREVIEW = """SELECT p.*,sc.source_id,sc.label AS scope_label,sc.prefix_components,
 sc.code_convention,sc.active AS scope_active,sc.revision AS current_scope_revision,
 s.revision AS current_source_revision,s.active AS source_active,
 s.binding_ref,s.binding_revision,s.binding_fingerprint AS current_binding_fingerprint
 FROM ingestion.source_previews p JOIN ingestion.source_scopes sc ON sc.id=p.scope_id
 JOIN ingestion.sources s ON s.id=sc.source_id """


class SourceRepository(IngestionRepository):
    def source(self, source_id: UUID) -> Record | None:
        return self.connection.execute(
            "SELECT * FROM ingestion.sources WHERE id=%s", (source_id,)
        ).fetchone()

    def sources(self, limit: int, offset: int) -> list[Record]:
        return self.connection.execute(
            "SELECT * FROM ingestion.sources ORDER BY label,id LIMIT %s OFFSET %s", (limit, offset)
        ).fetchall()

    def insert_source(self, row: Record) -> Record:
        result = self.connection.execute(
            """INSERT INTO ingestion.sources
        (id,label,binding_ref,binding_revision,binding_fingerprint,revision,active,actor_id)
        VALUES(%(id)s,%(label)s,%(binding_ref)s,%(binding_revision)s,%(binding_fingerprint)s,
        %(revision)s,%(active)s,%(actor_id)s) RETURNING *""",
            row,
        ).fetchone()
        assert result is not None
        return result

    def update_source(self, source_id: UUID, row: Record) -> Record:
        result = self.connection.execute(
            """UPDATE ingestion.sources SET label=%(label)s,
        binding_ref=%(binding_ref)s,binding_revision=%(binding_revision)s,
        binding_fingerprint=%(binding_fingerprint)s,revision=%(revision)s,active=%(active)s,
        actor_id=%(actor_id)s,updated_at=now() WHERE id=%(id)s RETURNING *""",
            row | {"id": source_id},
        ).fetchone()
        assert result is not None
        return result

    def scope(self, scope_id: UUID) -> Record | None:
        return self.connection.execute(SCOPE + "WHERE sc.id=%s", (scope_id,)).fetchone()

    def source_scopes(
        self, fonds_id: UUID, include_inactive: bool, limit: int, offset: int
    ) -> list[Record]:
        return self.connection.execute(
            SCOPE
            + """WHERE sc.fonds_id=%s AND (%s OR (sc.active AND s.active))
        ORDER BY sc.label,sc.id LIMIT %s OFFSET %s""",
            (fonds_id, include_inactive, limit, offset),
        ).fetchall()

    def active_scopes(self) -> list[Record]:
        return self.connection.execute(SCOPE + "WHERE sc.active AND s.active").fetchall()

    def source_active_scopes(self, source_id: UUID) -> list[Record]:
        return self.connection.execute(
            SCOPE + "WHERE sc.active AND sc.source_id=%s", (source_id,)
        ).fetchall()

    def insert_scope(self, row: Record) -> Record:
        result = self.connection.execute(
            """INSERT INTO ingestion.source_scopes
        (id,source_id,fonds_id,label,prefix_components,code_convention,revision,active,actor_id)
        VALUES(%(id)s,%(source_id)s,%(fonds_id)s,%(label)s,%(prefix_components)s,
        %(code_convention)s,%(revision)s,%(active)s,%(actor_id)s) RETURNING *""",
            row | {"prefix_components": Jsonb(row["prefix_components"])},
        ).fetchone()
        assert result is not None
        return result

    def update_scope(self, scope_id: UUID, row: Record) -> Record:
        result = self.connection.execute(
            """UPDATE ingestion.source_scopes SET label=%(label)s,
        prefix_components=%(prefix_components)s,code_convention=%(code_convention)s,
        revision=%(revision)s,active=%(active)s,actor_id=%(actor_id)s,updated_at=now()
        WHERE id=%(id)s RETURNING *""",
            row | {"id": scope_id, "prefix_components": Jsonb(row["prefix_components"])},
        ).fetchone()
        assert result is not None
        return result

    def source_event(
        self, row: Record, actor: UUID, action: str, reason: str, *, scope: bool = False
    ) -> None:
        snapshot = {
            key: value
            for key, value in row.items()
            if key not in {"binding_fingerprint", "current_binding_fingerprint"}
            and key
            in {
                "id",
                "source_id",
                "fonds_id",
                "label",
                "binding_ref",
                "binding_revision",
                "revision",
                "active",
                "prefix_components",
                "code_convention",
            }
        }
        snapshot = {
            key: str(value) if isinstance(value, UUID) else value for key, value in snapshot.items()
        }
        self.connection.execute(
            """INSERT INTO ingestion.source_admin_events
        (id,source_id,scope_id,fonds_id,actor_id,action,reason,snapshot)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                uuid4(),
                row["source_id"] if scope else row["id"],
                row["id"] if scope else None,
                row["fonds_id"] if scope else None,
                actor,
                action,
                reason,
                Jsonb(snapshot),
            ),
        )

    def source_events(self, source_id: UUID, limit: int, offset: int) -> list[Record]:
        return self.connection.execute(
            """SELECT id,source_id,scope_id,fonds_id,actor_id,action,
        occurred_at,reason,snapshot FROM ingestion.source_admin_events WHERE source_id=%s
        ORDER BY occurred_at DESC,id DESC LIMIT %s OFFSET %s""",
            (source_id, limit, offset),
        ).fetchall()

    def recover_previews(self, instance_id: UUID, known: list[UUID], now: object) -> None:
        self.connection.execute(
            """UPDATE ingestion.source_previews SET state='expired',reason='result_expired'
        WHERE expires_at<=%s AND state<>'expired'""",
            (now,),
        )
        self.connection.execute(
            """UPDATE ingestion.source_previews
        SET state='interrupted',reason=CASE WHEN execution_expires_at<=%s THEN 'cursor_expired'
          ELSE 'execution_interrupted' END
        WHERE state IN ('ready','scanning','paused') AND
          (instance_id<>%s OR execution_expires_at<=%s OR NOT(id=ANY(%s::uuid[])))""",
            (now, instance_id, now, known),
        )

    def active_preview_count(self, actor_id: UUID | None = None) -> int:
        result = self.connection.execute(
            """SELECT count(*) AS n FROM ingestion.source_previews
        WHERE state IN ('ready','scanning','paused') AND (%s::uuid IS NULL OR actor_id=%s)""",
            (actor_id, actor_id),
        ).fetchone()
        assert result is not None
        return int(result["n"])

    def total_metadata_bytes(self) -> int:
        result = self.connection.execute(
            "SELECT COALESCE(sum(metadata_bytes),0) AS n FROM ingestion.source_previews"
        ).fetchone()
        assert result is not None
        return int(result["n"])

    def preview(self, preview_id: UUID) -> Record | None:
        return self.connection.execute(PREVIEW + "WHERE p.id=%s", (preview_id,)).fetchone()

    def insert_preview(self, row: Record) -> Record:
        values = row | {
            "path_components": Jsonb(row["path_components"]),
            "counters": Jsonb(row["counters"]),
        }
        self.connection.execute(
            """INSERT INTO ingestion.source_previews
        (id,actor_id,scope_id,fonds_id,source_revision,scope_revision,binding_fingerprint,
        session_hash,instance_id,path_components,series_id,created_at,expires_at,execution_expires_at,
        state,reason,counters,selection_bytes,observation_bytes,metadata_bytes,step,scan_finished,coverage)
        VALUES(%(id)s,%(actor_id)s,%(scope_id)s,%(fonds_id)s,%(source_revision)s,%(scope_revision)s,
        %(binding_fingerprint)s,%(session_hash)s,%(instance_id)s,%(path_components)s,%(series_id)s,
        %(created_at)s,%(expires_at)s,%(execution_expires_at)s,%(state)s,%(reason)s,%(counters)s,
        %(selection_bytes)s,%(observation_bytes)s,%(metadata_bytes)s,%(step)s,%(scan_finished)s,%(coverage)s)""",
            values,
        )
        result = self.preview(row["id"])
        assert result is not None
        return result

    def update_preview(self, preview_id: UUID, **values: object) -> Record:
        allowed = {
            "state",
            "reason",
            "counters",
            "metadata_bytes",
            "observation_bytes",
            "step",
            "execution_expires_at",
            "scan_finished",
            "coverage",
        }
        if not values or not set(values) <= allowed:
            raise ValueError("Unsupported preview change")
        keys = tuple(values)
        query = sql.SQL("UPDATE ingestion.source_previews SET {} WHERE id=%s").format(
            sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(key)) for key in keys)
        )
        parameters = [Jsonb(value) if key == "counters" else value for key, value in values.items()]
        self.connection.execute(query, (*parameters, preview_id))
        result = self.preview(preview_id)
        assert result is not None
        return result

    def append_observations(self, preview_id: UUID, start: int, rows: list[Record]) -> None:
        for index, row in enumerate(rows, start=start):
            self.connection.execute(
                """INSERT INTO ingestion.source_observations
            (preview_id,ordinal,payload,code_candidate,metadata_bytes) VALUES(%s,%s,%s,%s,%s)""",
                (
                    preview_id,
                    index,
                    Jsonb(row["payload"]),
                    row["code_candidate"],
                    row["metadata_bytes"],
                ),
            )

    def observations(
        self, preview_id: UUID, after: int, limit: int, fonds_id: UUID
    ) -> list[Record]:
        return self.connection.execute(
            """SELECT o.ordinal,o.payload,
        CASE WHEN o.code_candidate IS NULL THEN NULL ELSE
          EXISTS(SELECT 1 FROM ingestion.source_observations other
             WHERE other.preview_id=o.preview_id
            AND other.code_candidate=o.code_candidate AND other.ordinal<>o.ordinal)
          OR EXISTS(SELECT 1 FROM ingestion.documents d
             WHERE d.fonds_id=%s AND d.code=o.code_candidate)
        END AS potential_duplicate
        FROM ingestion.source_observations o WHERE o.preview_id=%s AND o.ordinal>%s
        ORDER BY o.ordinal LIMIT %s""",
            (fonds_id, preview_id, after, limit),
        ).fetchall()

    def duplicate_count(self, preview_id: UUID, fonds_id: UUID) -> int:
        result = self.connection.execute(
            """SELECT count(DISTINCT o.code_candidate) AS n FROM ingestion.source_observations o
        WHERE o.preview_id=%s AND o.code_candidate IS NOT NULL AND
          (EXISTS(SELECT 1 FROM ingestion.source_observations other
             WHERE other.preview_id=o.preview_id
             AND other.code_candidate=o.code_candidate AND other.ordinal<>o.ordinal)
          OR EXISTS(SELECT 1 FROM ingestion.documents d
             WHERE d.fonds_id=%s AND d.code=o.code_candidate))""",
            (preview_id, fonds_id),
        ).fetchone()
        assert result is not None
        return int(result["n"])


class SourceUnitOfWork:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @contextmanager
    def __call__(self) -> Iterator[Repository]:
        with connect_database(self.settings) as connection:
            yield SourceRepository(connection)
