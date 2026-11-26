"""Fenced execution and call ledger. Every provider send has a committed intent."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from document_platform.domain.identity.models import Audit
from document_platform.domain.processing.models import ProcessingFault, Record
from document_platform.infrastructure.persistence.ingestion import IngestionRepository

CONTEXT = """SELECT e.*,j.attempt,d.code,d.sha256,d.pages,d.size_bytes,d.item_id,
 i.batch_id,f.storage_key,f.active AS fonds_active,p.definition,p.version AS profile_version,
 COALESCE(l.relative_path,d.relative_path) AS relative_path
 FROM processing.executions e JOIN ingestion.jobs j ON j.id=e.job_id
 JOIN ingestion.documents d ON d.id=e.document_id
 JOIN ingestion.intake_items i ON i.id=d.item_id JOIN ingestion.fonds f ON f.id=e.fonds_id
 LEFT JOIN processing.profiles p ON p.id=e.profile_id
 LEFT JOIN processing.locations l ON l.document_id=d.id """


def task_payload(context: Record, event_id: UUID) -> Record:
    return {
        "version": 1,
        "event_id": str(event_id),
        "job_id": str(context["job_id"]),
        "document_id": str(context["document_id"]),
        "fonds_id": str(context["fonds_id"]),
        "batch_id": str(context["batch_id"]),
        "correlation_id": str(context["item_id"]),
    }


class ProcessingStateRepository(IngestionRepository):
    def job(self, job_id: UUID) -> Record | None:
        return self.connection.execute(
            """SELECT j.id AS job_id,j.document_id,d.fonds_id,d.item_id,i.batch_id
            FROM ingestion.jobs j JOIN ingestion.documents d ON d.id=j.document_id
            JOIN ingestion.intake_items i ON i.id=d.item_id WHERE j.id=%s""",
            (job_id,),
        ).fetchone()

    def execution(self, job_id: UUID) -> Record | None:
        return self.connection.execute(CONTEXT + "WHERE e.job_id=%s", (job_id,)).fetchone()

    def claim(self, job_id: UUID, model: str, seconds: int) -> Record | None:
        self.lock_security_state()
        self.connection.execute(
            """INSERT INTO processing.executions(
            job_id,document_id,fonds_id,actor_id,permission,profile_id,model)
            SELECT j.id,d.id,d.fonds_id,COALESCE(
              (SELECT ev.actor_id FROM ingestion.events ev WHERE ev.item_id=i.id
               AND ev.action='intake.admitted' ORDER BY ev.occurred_at DESC,ev.id DESC LIMIT 1),
              b.actor_id),'processing.start',a.profile_id,%s
            FROM ingestion.jobs j JOIN ingestion.documents d ON d.id=j.document_id
            JOIN ingestion.intake_items i ON i.id=d.item_id
            JOIN ingestion.batches b ON b.id=i.batch_id
            LEFT JOIN processing.assignments a ON a.fonds_id=d.fonds_id
            WHERE j.id=%s ON CONFLICT(job_id) DO NOTHING""",
            (model, job_id),
        )
        row = self.connection.execute(
            "SELECT *,next_at<=now() AS due FROM processing.executions WHERE job_id=%s FOR UPDATE",
            (job_id,),
        ).fetchone()
        if row is None or row["state"] in {"succeeded", "failed", "blocked"} or not row["due"]:
            return None
        self.connection.execute(
            """INSERT INTO processing.locations(document_id,fonds_id,relative_path)
            SELECT d.id,d.fonds_id,d.relative_path FROM ingestion.documents d WHERE d.id=%s
            ON CONFLICT(document_id) DO NOTHING""",
            (row["document_id"],),
        )
        self.connection.execute(
            """UPDATE processing.executions SET lease_token=%s,generation=generation+1,
            lease_until=now()+make_interval(secs=>%s),updated_at=now(),
            state=CASE WHEN state='finalizing' THEN state ELSE 'running' END
            WHERE job_id=%s""",
            (uuid4(), seconds, job_id),
        )
        self.connection.execute(
            "UPDATE processing.provider_calls SET state='unknown', "
            "reason='provider_outcome_unknown' WHERE job_id=%s AND state='sent'",
            (job_id,),
        )
        context = self.execution(job_id)
        assert context is not None
        self.record(context, "processing.claimed")
        return context

    def fenced(self, job_id: UUID, token: UUID) -> Record:
        row = self.connection.execute(
            """SELECT job_id FROM processing.executions WHERE job_id=%s AND lease_token=%s
            AND lease_until>now() AND state IN ('running','finalizing') FOR UPDATE""",
            (job_id, token),
        ).fetchone()
        if row is None:
            raise ProcessingFault("lease_lost")
        context = self.execution(job_id)
        assert context is not None
        return context

    def renew(self, job_id: UUID, token: UUID, seconds: int) -> Record:
        self.lock_security_state()
        context = self.fenced(job_id, token)
        user = self.user_by_id(context["actor_id"])
        if (
            not user
            or not user.is_active
            or not context["fonds_active"]
            or (not user.is_superuser and context["permission"] not in user.permissions)
            or not self.has_access(user, context["fonds_id"])
        ):
            raise ProcessingFault("access_revoked")
        self.connection.execute(
            "UPDATE processing.executions SET lease_until=now()+make_interval(secs=>%s) "
            "WHERE job_id=%s",
            (seconds, job_id),
        )
        return context

    def record(self, context: Record, action: str, reason: str | None = None) -> None:
        self.event(
            context["fonds_id"],
            context["batch_id"],
            context["item_id"],
            context["actor_id"],
            action,
            reason,
        )
        self.audit(
            Audit(
                uuid4(),
                context["actor_id"],
                action,
                context["job_id"],
                "ok",
                datetime.now(UTC),
                reason,
                fonds_id=context["fonds_id"],
            )
        )

    def calls(self, job_id: UUID, ordinal: int | None = None) -> list[Record]:
        return self.connection.execute(
            """SELECT * FROM processing.provider_calls WHERE job_id=%s AND (%s::integer IS NULL
            OR ordinal=%s) ORDER BY created_at,id""",
            (job_id, ordinal, ordinal),
        ).fetchall()

    def call_context(self, call_id: UUID) -> Record | None:
        """Bind a payment allowance to the committed call intent and immutable source."""
        return self.connection.execute(
            """SELECT c.id,c.job_id,c.state,e.model,e.profile_id,d.sha256,d.pages,
            (SELECT count(*) FROM processing.provider_calls x WHERE x.job_id=c.job_id) AS calls,
            (SELECT count(*) FROM processing.provider_calls) AS pilot_calls
            FROM processing.provider_calls c JOIN processing.executions e ON e.job_id=c.job_id
            JOIN ingestion.documents d ON d.id=e.document_id WHERE c.id=%s""",
            (call_id,),
        ).fetchone()

    def begin_call(self, job_id: UUID, token: UUID, ordinal: int, sha256: str) -> UUID:
        self.fenced(job_id, token)
        call_id = uuid4()
        self.connection.execute(
            """INSERT INTO processing.provider_calls(id,job_id,ordinal,input_hash,state)
            VALUES(%s,%s,%s,%s,'sent')""",
            (call_id, job_id, ordinal, sha256),
        )
        return call_id

    def finish_call(self, call_id: UUID, state: str, **values: object) -> None:
        if state not in {"completed", "rejected", "unknown"} or not values.keys() <= {
            "reason",
            "request_id",
            "usage",
            "artifact_path",
            "artifact_hash",
        }:
            raise ValueError("Invalid call update")
        fields: list[sql.Composable] = [sql.SQL("state=%s"), sql.SQL("completed_at=now()")]
        params: list[object] = [state]
        for key, value in values.items():
            fields.append(sql.SQL("{}=%s").format(sql.Identifier(key)))
            params.append(Jsonb(value) if key == "usage" else value)
        self.connection.execute(
            sql.SQL("UPDATE processing.provider_calls SET {} WHERE id=%s").format(
                sql.SQL(",").join(fields)
            ),
            (*params, call_id),
        )

    def defer(
        self, context: Record, token: UUID, delay: int, reason: str = "provider_transient"
    ) -> None:
        self.fenced(context["job_id"], token)
        delay = max(1, min(delay, 300))
        self.connection.execute(
            """UPDATE processing.executions SET
            state=CASE WHEN state='finalizing' THEN state ELSE 'waiting' END,
            reason=CASE WHEN state='finalizing' THEN reason ELSE %s END,
            next_at=now()+make_interval(secs=>%s),lease_token=NULL,lease_until=NULL
            WHERE job_id=%s""",
            (reason, delay, context["job_id"]),
        )
        event_id = uuid4()
        self.connection.execute(
            """INSERT INTO processing.outbox(id,job_id,kind,payload,available_at)
            VALUES(%s,%s,'task',%s,now()+make_interval(secs=>%s))""",
            (event_id, context["job_id"], Jsonb(task_payload(context, event_id)), delay),
        )
        self.record(context, "processing.deferred", reason)
