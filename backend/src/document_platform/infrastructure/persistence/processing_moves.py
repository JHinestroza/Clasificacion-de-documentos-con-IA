"""Recoverable file publication and notifications; partial results remain hidden."""

from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from document_platform.domain.processing.models import Record
from document_platform.infrastructure.persistence.processing_state import (
    ProcessingStateRepository,
    task_payload,
)


class ProcessingMovesRepository(ProcessingStateRepository):
    def prepare_move(
        self, context: Record, destination: str, proof: dict[str, int], target: str
    ) -> None:
        self.fenced(context["job_id"], context["lease_token"])
        self.connection.execute(
            """INSERT INTO processing.file_moves(
            id,job_id,source,destination,fingerprint,sha256,target)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                uuid4(),
                context["job_id"],
                context["relative_path"],
                destination,
                Jsonb(proof),
                context["sha256"],
                target,
            ),
        )

    def moves(self, job_id: UUID) -> list[Record]:
        return self.connection.execute(
            "SELECT * FROM processing.file_moves WHERE job_id=%s "
            "AND state='pending' ORDER BY created_at,id",
            (job_id,),
        ).fetchall()

    def _failure(self, context: Record, reason: str) -> None:
        self.connection.execute(
            """INSERT INTO processing.failures(id,fonds_id,item_id,job_id,stage,reason)
            VALUES(%s,%s,%s,%s,'processing',%s)
            ON CONFLICT(job_id) WHERE job_id IS NOT NULL DO NOTHING""",
            (uuid4(), context["fonds_id"], context["item_id"], context["job_id"], reason),
        )

    def _failed_notice(self, context: Record, reason: str) -> None:
        event_id = uuid4()
        payload = task_payload(context, event_id)
        payload["reason"] = reason
        self.connection.execute(
            """INSERT INTO processing.outbox(id,job_id,kind,payload) VALUES(%s,%s,'failed',%s)
            ON CONFLICT(job_id) WHERE kind='failed' DO NOTHING""",
            (event_id, context["job_id"], Jsonb(payload)),
        )

    def finish(self, context: Record, payload: Record | None, reason: str | None) -> None:
        self.fenced(context["job_id"], context["lease_token"])
        if payload is not None:
            self.connection.execute(
                "INSERT INTO processing.results(job_id,payload) VALUES(%s,%s)",
                (context["job_id"], Jsonb(payload)),
            )
        if reason:
            self._failure(context, reason)
        self.connection.execute(
            """UPDATE processing.executions SET state='finalizing',reason=%s,updated_at=now()
            WHERE job_id=%s""",
            (reason, context["job_id"]),
        )
        self.record(context, "processing.prepared", reason)

    def block_without_move(self, context: Record, reason: str) -> None:
        self.fenced(context["job_id"], context["lease_token"])
        self._failure(context, reason)
        self.connection.execute(
            """UPDATE processing.executions SET state='blocked',reason=%s,lease_token=NULL,
            lease_until=NULL,updated_at=now() WHERE job_id=%s""",
            (reason, context["job_id"]),
        )
        self._failed_notice(context, reason)
        self.record(context, "processing.blocked", reason)

    def finish_processing_move(self, move: Record, blocked: str | None = None) -> None:
        context = self.execution(move["job_id"])
        assert context is not None
        if blocked:
            self.connection.execute(
                "UPDATE processing.file_moves SET state='blocked',reason=%s WHERE id=%s",
                (blocked, move["id"]),
            )
            self.block_without_move(context, blocked)
            return
        self.connection.execute(
            "UPDATE processing.file_moves SET state='done' WHERE id=%s",
            (move["id"],),
        )
        self.connection.execute(
            "UPDATE processing.locations SET relative_path=%s WHERE document_id=%s",
            (move["destination"], context["document_id"]),
        )
        if move["target"] != "running":
            self.connection.execute(
                """UPDATE processing.executions SET state=%s,lease_token=NULL,lease_until=NULL,
                updated_at=now() WHERE job_id=%s""",
                (move["target"], context["job_id"]),
            )
            if move["target"] == "failed":
                self._failed_notice(context, context["reason"] or "internal_failure")
        self.record(context, "processing." + move["target"], context["reason"])

    def notice(self) -> Record | None:
        return self.connection.execute(
            """UPDATE processing.outbox SET state='sending',attempts=attempts+1,
            lease_until=now()+interval '60 seconds'
            WHERE id=(SELECT id FROM processing.outbox
            WHERE (state='pending' AND available_at<=now()) OR
            (state='sending' AND lease_until<now()) ORDER BY available_at,id
            LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *"""
        ).fetchone()

    def settle_notice(self, notice_id: UUID, success: bool) -> None:
        if success:
            self.connection.execute(
                """UPDATE processing.outbox SET state='confirmed',confirmed_at=now(),
                lease_until=NULL,reason=NULL WHERE id=%s""",
                (notice_id,),
            )
        else:
            self.connection.execute(
                """UPDATE processing.outbox SET
                state=CASE WHEN attempts>=10 THEN 'blocked' ELSE 'pending' END,
                available_at=now()+make_interval(
                secs=>LEAST(60,power(2,LEAST(attempts,6)))::double precision),
                lease_until=NULL,reason='broker_unavailable' WHERE id=%s""",
                (notice_id,),
            )
