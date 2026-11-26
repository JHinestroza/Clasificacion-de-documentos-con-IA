"""PostgreSQL profiles, scoped inventory, failures and authorized retry intents."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from document_platform.application.processing.ports import Repository
from document_platform.config import Settings
from document_platform.domain.identity.models import ConflictError
from document_platform.domain.processing.models import Profile, Record
from document_platform.infrastructure.persistence.database import connect_database
from document_platform.infrastructure.persistence.processing_moves import ProcessingMovesRepository
from document_platform.infrastructure.persistence.processing_state import task_payload


class ProcessingRepository(ProcessingMovesRepository):
    def profiles(self, fonds_id: UUID) -> list[Record]:
        return self.connection.execute(
            """SELECT p.*,a.profile_id=p.id AS active FROM processing.profiles p
            LEFT JOIN processing.assignments a ON a.fonds_id=p.fonds_id
            WHERE p.fonds_id=%s ORDER BY p.version DESC""",
            (fonds_id,),
        ).fetchall()

    def active_profile(self, fonds_id: UUID) -> Record | None:
        return self.connection.execute(
            """SELECT p.* FROM processing.profiles p JOIN processing.assignments a
            ON a.profile_id=p.id WHERE a.fonds_id=%s""",
            (fonds_id,),
        ).fetchone()

    def save_profile(self, fonds_id: UUID, actor_id: UUID, profile: Profile) -> Record:
        row = self.connection.execute(
            """INSERT INTO processing.profiles(id,fonds_id,version,definition,actor_id)
            SELECT %s,%s,COALESCE(max(version),0)+1,%s,%s FROM processing.profiles
            WHERE fonds_id=%s RETURNING *""",
            (uuid4(), fonds_id, Jsonb(profile.model_dump()), actor_id, fonds_id),
        ).fetchone()
        assert row is not None
        self.connection.execute(
            """INSERT INTO processing.assignments(fonds_id,profile_id) VALUES(%s,%s)
            ON CONFLICT(fonds_id) DO UPDATE SET profile_id=EXCLUDED.profile_id""",
            (fonds_id, row["id"]),
        )
        return row

    def documents(self, fonds_id: UUID, limit: int, offset: int, state: str) -> list[Record]:
        return self.connection.execute(
            """SELECT d.id,d.code,d.fonds_id,d.pages,d.size_bytes,d.created_at,j.attempt,
            j.id AS job_id,COALESCE(NULLIF(e.state,'pending'),j.state) AS state,
            e.reason,p.version AS profile_version
            FROM ingestion.documents d
            JOIN LATERAL (SELECT * FROM ingestion.jobs WHERE document_id=d.id
                          ORDER BY attempt DESC LIMIT 1) j ON true
            LEFT JOIN processing.executions e ON e.job_id=j.id
            LEFT JOIN processing.profiles p ON p.id=e.profile_id
            WHERE d.fonds_id=%s AND (%s='' OR COALESCE(NULLIF(e.state,'pending'),j.state)=%s)
            ORDER BY d.created_at DESC,d.id LIMIT %s OFFSET %s""",
            (fonds_id, state, state, limit, offset),
        ).fetchall()

    def document(self, document_id: UUID) -> Record | None:
        return self.connection.execute(
            """SELECT d.*,i.batch_id,f.storage_key FROM ingestion.documents d
            JOIN ingestion.intake_items i ON i.id=d.item_id
            JOIN ingestion.fonds f ON f.id=d.fonds_id WHERE d.id=%s""",
            (document_id,),
        ).fetchone()

    def executions(self, document_id: UUID) -> list[Record]:
        return self.connection.execute(
            """SELECT j.id AS job_id,j.attempt,
            COALESCE(NULLIF(e.state,'pending'),j.state) AS state,e.reason,
            e.model,p.version AS profile_version,e.created_at,e.updated_at,
            (SELECT COALESCE(sum((c.usage->>'input_tokens')::bigint),0)::bigint
              FROM processing.provider_calls c WHERE c.job_id=j.id) AS input_tokens,
            (SELECT COALESCE(sum((c.usage->>'output_tokens')::bigint),0)::bigint
              FROM processing.provider_calls c WHERE c.job_id=j.id) AS output_tokens
            FROM ingestion.jobs j LEFT JOIN processing.executions e ON e.job_id=j.id
            LEFT JOIN processing.profiles p ON p.id=e.profile_id
            WHERE j.document_id=%s ORDER BY j.attempt DESC""",
            (document_id,),
        ).fetchall()

    def result(self, job_id: UUID) -> Record | None:
        return self.connection.execute(
            """SELECT r.payload FROM processing.results r JOIN processing.executions e
            ON e.job_id=r.job_id WHERE r.job_id=%s AND e.state='succeeded'""",
            (job_id,),
        ).fetchone()

    def register_admission_failures(self, fonds_id: UUID | None = None) -> None:
        self.connection.execute(
            """INSERT INTO processing.failures(id,fonds_id,item_id,stage,reason)
            SELECT gen_random_uuid(),b.fonds_id,i.id,'admission',COALESCE(i.reason,'invalid_pdf')
            FROM ingestion.intake_items i JOIN ingestion.batches b ON b.id=i.batch_id
            WHERE i.state='failed' AND (%s::uuid IS NULL OR b.fonds_id=%s)
            ON CONFLICT(item_id) WHERE job_id IS NULL DO NOTHING""",
            (fonds_id, fonds_id),
        )

    def list_failures(self, fonds_id: UUID, limit: int, offset: int) -> list[Record]:
        return self.connection.execute(
            """SELECT x.id,x.item_id,x.job_id,x.stage,x.reason,x.state,x.created_at,
            i.original_name,COALESCE(d.code,i.code) AS code,e.state AS execution_state
            FROM processing.failures x JOIN ingestion.intake_items i ON i.id=x.item_id
            LEFT JOIN ingestion.documents d ON d.item_id=i.id
            LEFT JOIN processing.executions e ON e.job_id=x.job_id
            WHERE x.fonds_id=%s AND x.state='active' ORDER BY x.created_at,x.id
            LIMIT %s OFFSET %s""",
            (fonds_id, limit, offset),
        ).fetchall()

    def failure(self, failure_id: UUID) -> Record | None:
        return self.connection.execute(
            """SELECT x.*,i.original_name,i.fingerprint,i.batch_id,
            COALESCE(l.relative_path,i.relative_path) AS relative_path,
            d.id AS document_id,e.state AS execution_state,f.storage_key
            FROM processing.failures x JOIN ingestion.intake_items i ON i.id=x.item_id
            JOIN ingestion.fonds f ON f.id=x.fonds_id
            LEFT JOIN ingestion.documents d ON d.item_id=i.id
            LEFT JOIN processing.locations l ON l.document_id=d.id
            LEFT JOIN processing.executions e ON e.job_id=x.job_id WHERE x.id=%s""",
            (failure_id,),
        ).fetchone()

    def dismiss(self, failure_id: UUID, actor: UUID, reason: str) -> None:
        row = self.connection.execute(
            """UPDATE processing.failures SET state='dismissed',actor_id=%s,action_reason=%s,
            updated_at=now() WHERE id=%s AND state='active' RETURNING id""",
            (actor, reason, failure_id),
        ).fetchone()
        if row is None:
            raise ConflictError("Failure is no longer eligible")

    def retry(self, failure: Record, actor: UUID, reason: str, model: str) -> Record:
        if failure["state"] != "active":
            raise ConflictError("Failure is no longer eligible")
        if failure["stage"] == "admission":
            if not failure["relative_path"] or failure["fingerprint"].get("unsafe"):
                raise ConflictError("Stored PDF is unavailable; preserve it for inspection")
            batch = self.start(
                failure["fonds_id"],
                actor,
                [
                    {
                        "name": failure["original_name"],
                        "fingerprint": failure["fingerprint"],
                    }
                ],
            )
            item = self.connection.execute(
                "SELECT id FROM ingestion.intake_items WHERE batch_id=%s",
                (batch["id"],),
            ).fetchone()
            assert item is not None
            self.make_move(
                item["id"],
                failure["relative_path"],
                f"{failure['storage_key']}/processing/{item['id']}.pdf",
                failure["fingerprint"],
                "validating",
            )
            result = {"batch_id": batch["id"], "item_id": item["id"]}
            retry_job = None
            retry_item = item["id"]
        else:
            if failure["execution_state"] not in {"failed", "blocked"}:
                raise ConflictError("Wait for the current file operation before retrying")
            profile = self.active_profile(failure["fonds_id"])
            if profile is None:
                raise ConflictError("Configure an active metadata profile first")
            job_id, event_id = uuid4(), uuid4()
            self.connection.execute(
                """INSERT INTO ingestion.jobs(id,document_id,attempt,state)
                SELECT %s,%s,max(attempt)+1,'pending_publish'
                FROM ingestion.jobs WHERE document_id=%s""",
                (job_id, failure["document_id"], failure["document_id"]),
            )
            self.connection.execute(
                """INSERT INTO processing.executions(
                job_id,document_id,fonds_id,actor_id,permission,profile_id,model)
                VALUES(%s,%s,%s,%s,'failed.retry',%s,%s)""",
                (job_id, failure["document_id"], failure["fonds_id"], actor, profile["id"], model),
            )
            context = self.execution(job_id)
            assert context is not None
            self.connection.execute(
                "INSERT INTO ingestion.outbox(id,job_id,payload) VALUES(%s,%s,%s)",
                (event_id, job_id, Jsonb(task_payload(context, event_id))),
            )
            result = {"job_id": job_id}
            retry_job, retry_item = job_id, None
        self.connection.execute(
            """UPDATE processing.failures SET state='retried',actor_id=%s,action_reason=%s,
            updated_at=now(),retry_job_id=%s,retry_item_id=%s WHERE id=%s""",
            (actor, reason, retry_job, retry_item, failure["id"]),
        )
        return result


class ProcessingUnitOfWork:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @contextmanager
    def __call__(self) -> Iterator[Repository]:
        with connect_database(self.settings) as connection:
            yield ProcessingRepository(connection)

    @contextmanager
    def runner_lock(self) -> Iterator[bool]:
        with connect_database(self.settings, autocommit=True) as connection:
            row = connection.execute(
                "SELECT pg_try_advisory_lock(417005005) AS acquired"
            ).fetchone()
            assert row is not None
            yield bool(row["acquired"])
