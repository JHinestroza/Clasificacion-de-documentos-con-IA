"""Additive upgrade and least privilege checks; all online data is synthetic and retained."""

import json
import os
import re
from io import StringIO
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from psycopg import sql
from psycopg.types.json import Jsonb

from document_platform.config import DatabaseAdminSettings
from document_platform.domain.identity.models import (
    PERMISSIONS,
    SUPERUSER_ONLY_PERMISSIONS,
    PermissionDenied,
)
from document_platform.identity_admin import initialize_database, migration_config
from document_platform.infrastructure.persistence.database import connect_database

from .conftest import ROOT, TEST_PASSWORD


def test_series_context_offline_upgrade_is_additive_and_needs_no_credentials(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in tuple(os.environ):
        if name.startswith("APP_"):
            monkeypatch.delenv(name)
    output = StringIO()
    configuration = migration_config()
    configuration.output_buffer = output
    command.upgrade(configuration, "0003_processing:head", sql=True)
    text = output.getvalue()
    for table in ("series", "series_revisions", "document_context_revisions"):
        assert "CREATE TABLE ingestion." + table in text
    assert "series.manage" in text and "documents.context.update" in text
    assert "INSERT INTO identity.user_permissions" not in text
    assert "DROP " not in text and "ALTER TABLE ingestion.documents" not in text
    assert "APP_DB_PASSWORD" not in text and "CREATE ROLE" not in text


def test_series_context_destructive_downgrade_is_refused():
    configuration = migration_config()
    configuration.output_buffer = StringIO()
    with pytest.raises(RuntimeError, match="separately approved"):
        command.downgrade(configuration, "0004_series_context:0003_processing", sql=True)


@pytest.fixture(scope="module")
def upgraded_legacy_environment():
    """Create only a freshly named test database, seed 0003, then expand to the head."""
    if os.environ.get("RUN_PG_INTEGRATION") != "1":
        pytest.skip("Synthetic PostgreSQL upgrade requires RUN_PG_INTEGRATION=1")
    settings = DatabaseAdminSettings(_env_file=ROOT / ".env")
    synthetic_name = "document_platform_test_" + uuid4().hex[:16]
    assert re.fullmatch(r"document_platform_test_[a-f0-9]{16}", synthetic_name)
    assert synthetic_name != settings.db_name
    settings = settings.model_copy(
        update={
            "db_name": synthetic_name,
            "ai_enabled": False,
            "ai_api_key": None,
            "tls_ca_file": settings.tls_ca_file.resolve(),
        }
    )
    # The administrative maintenance connection only creates the new synthetic DB.
    # Every migration and data statement below targets that checked database name.
    with connect_database(settings, database="postgres", admin=True, autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(settings.db_name), sql.Identifier(settings.db_admin_user)
            )
        )
    record = ROOT / ".local/identity-test-databases.json"
    names = json.loads(record.read_text(encoding="utf-8")) if record.exists() else []
    names.append(settings.db_name)
    record.write_text(json.dumps(names, indent=2), encoding="utf-8")

    command.upgrade(migration_config(settings), "0003_processing")
    ids = {
        key: uuid4()
        for key in ("actor", "fonds", "other_fonds", "batch", "item", "document", "job", "profile")
    }
    profile = {
        "name": "Perfil histórico sintético",
        "instructions": "Conservar la versión histórica.",
        "fields": [{"key": "serie", "label": "Serie anterior", "type": "string"}],
    }
    payload = {"fields": {"serie": {"value": "Dato anterior", "pages": [1]}}, "warnings": []}
    with connect_database(settings, admin=True) as connection:
        assert connection.pgconn.ssl_in_use
        connection.execute(
            """INSERT INTO identity.users(
            id,username,password_hash,is_active,is_superuser,created_at,updated_at)
            VALUES(%s,'legacy_admin','$argon2id$synthetic-fixture',true,true,now(),now())""",
            (ids["actor"],),
        )
        for fonds_id, name, key in (
            (ids["fonds"], "Fondo sintético", "UFM"),
            (ids["other_fonds"], "Otro fondo sintético", "OTHER"),
        ):
            connection.execute(
                "INSERT INTO ingestion.fonds(id,name,storage_key) VALUES(%s,%s,%s)",
                (fonds_id, name, key),
            )
        connection.execute(
            "INSERT INTO ingestion.batches(id,fonds_id,actor_id,state) "
            "VALUES(%s,%s,%s,'completed')",
            (ids["batch"], ids["fonds"], ids["actor"]),
        )
        connection.execute(
            """INSERT INTO ingestion.intake_items(
            id,batch_id,original_name,fingerprint,code,state,size_bytes,sha256,pages,relative_path)
            VALUES(%s,%s,'CAB001.pdf',%s,'CAB001','admitted',100,%s,1,%s)""",
            (
                ids["item"],
                ids["batch"],
                Jsonb({"dev": 1, "ino": 1, "size": 100, "mtime": 1}),
                "a" * 64,
                "UFM/processing/" + str(ids["item"]) + ".pdf",
            ),
        )
        connection.execute(
            """INSERT INTO ingestion.documents(
            id,fonds_id,item_id,code,sha256,size_bytes,pages,relative_path)
            VALUES(%s,%s,%s,'CAB001',%s,100,1,%s)""",
            (
                ids["document"],
                ids["fonds"],
                ids["item"],
                "a" * 64,
                "UFM/processing/" + str(ids["item"]) + ".pdf",
            ),
        )
        connection.execute(
            "INSERT INTO ingestion.jobs(id,document_id,attempt,state) VALUES(%s,%s,1,'queued')",
            (ids["job"], ids["document"]),
        )
        connection.execute(
            """INSERT INTO processing.profiles(id,fonds_id,version,definition,actor_id)
            VALUES(%s,%s,1,%s,%s)""",
            (ids["profile"], ids["fonds"], Jsonb(profile), ids["actor"]),
        )
        connection.execute(
            """INSERT INTO processing.executions(
            job_id,document_id,fonds_id,actor_id,permission,profile_id,model,state)
            VALUES(%s,%s,%s,%s,'processing.start',%s,'synthetic-legacy-model','succeeded')""",
            (ids["job"], ids["document"], ids["fonds"], ids["actor"], ids["profile"]),
        )
        connection.execute(
            "INSERT INTO processing.results(job_id,payload) VALUES(%s,%s)",
            (ids["job"], Jsonb(payload)),
        )

    legacy_tables = (
        "ingestion.documents",
        "ingestion.intake_items",
        "ingestion.jobs",
        "processing.profiles",
        "processing.executions",
        "processing.results",
    )

    def snapshot():
        with connect_database(settings, admin=True) as connection:
            return {
                table: connection.execute(
                    sql.SQL("SELECT * FROM {} ORDER BY 1").format(sql.Identifier(*table.split(".")))
                ).fetchall()
                for table in legacy_tables
            }

    before = snapshot()
    command.upgrade(migration_config(settings), "head")
    assert snapshot() == before
    with connect_database(settings, admin=True) as connection:
        for table in ("series", "series_revisions", "document_context_revisions"):
            count = connection.execute(
                sql.SQL("SELECT count(*) AS n FROM ingestion.{}").format(sql.Identifier(table))
            ).fetchone()["n"]
            assert count == 0, "The expansion must not invent historical assignments"
    initialize_database(settings)
    assert snapshot() == before
    return SimpleNamespace(settings=settings, ids=ids, before=before, snapshot=snapshot)


def test_upgrade_preserves_admitted_identity_profiles_results_and_attempts(
    upgraded_legacy_environment,
):
    env = upgraded_legacy_environment
    assert env.snapshot() == env.before
    with connect_database(env.settings) as connection:
        assert connection.pgconn.ssl_in_use
        catalog = connection.execute("SELECT code FROM identity.permissions").fetchall()
        assert {row["code"] for row in catalog} == PERMISSIONS
        assert (
            connection.execute(
                """SELECT count(*) AS n FROM identity.user_permissions
            WHERE permission_code IN ('series.manage','documents.context.update')"""
            ).fetchone()["n"]
            == 0
        )


def test_runtime_new_tables_are_append_only_and_reprovisioning_restores_grants(
    upgraded_legacy_environment,
):
    env = upgraded_legacy_environment
    with connect_database(env.settings, admin=True) as connection:
        connection.execute("GRANT UPDATE ON ingestion.series TO document_app")
    initialize_database(env.settings)
    with connect_database(env.settings) as connection:
        for table in ("series", "series_revisions", "document_context_revisions"):
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "TRIGGER"):
                allowed = connection.execute(
                    "SELECT has_table_privilege(current_user,%s,%s) AS allowed",
                    ("ingestion." + table, privilege),
                ).fetchone()["allowed"]
                assert allowed is (privilege in {"SELECT", "INSERT"})
            for operation in (
                sql.SQL("DELETE FROM ingestion.{} WHERE false").format(sql.Identifier(table)),
                sql.SQL("TRUNCATE ingestion.{}").format(sql.Identifier(table)),
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                    connection.execute(operation)
        with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
            connection.execute("UPDATE ingestion.series SET fonds_id=fonds_id WHERE false")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
            connection.execute(
                "UPDATE ingestion.document_context_revisions SET reason=reason WHERE false"
            )
        with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
            connection.execute("UPDATE ingestion.documents SET code=code WHERE false")
    assert env.snapshot() == env.before


def _series(connection, env, *, fonds_id=None):
    series_id = uuid4()
    fonds_id = fonds_id or env.ids["fonds"]
    connection.execute(
        "INSERT INTO ingestion.series(id,fonds_id) VALUES(%s,%s)", (series_id, fonds_id)
    )
    connection.execute(
        """INSERT INTO ingestion.series_revisions(
        series_id,fonds_id,revision,name,active,actor_id,reason)
        VALUES(%s,%s,1,'Serie sintética',true,%s,'Prueba sintética')""",
        (series_id, fonds_id, env.ids["actor"]),
    )
    return series_id


def test_context_foreign_keys_allow_unknown_series_and_reject_other_fonds(
    upgraded_legacy_environment,
):
    env = upgraded_legacy_environment
    with connect_database(env.settings) as connection:
        series_id = _series(connection, env)
        other_id = _series(connection, env, fonds_id=env.ids["other_fonds"])
        connection.execute(
            """INSERT INTO ingestion.document_context_revisions(
            document_id,fonds_id,revision,actor_id,reason,box_number,folder_number)
            VALUES(%s,%s,1,%s,'Contexto sin serie','003','001')""",
            (env.ids["document"], env.ids["fonds"], env.ids["actor"]),
        )
        row = connection.execute(
            "SELECT * FROM ingestion.document_context_revisions "
            "WHERE document_id=%s AND revision=1",
            (env.ids["document"],),
        ).fetchone()
        assert row["series_id"] is None and row["series_revision"] is None
        assert row["box_number"] == "003" and row["folder_number"] == "001"
        for fonds_id, candidate, revision in (
            (env.ids["fonds"], other_id, 1),
            (env.ids["other_fonds"], other_id, 1),
            (env.ids["fonds"], series_id, 2),
        ):
            with pytest.raises(psycopg.errors.ForeignKeyViolation), connection.transaction():
                connection.execute(
                    """INSERT INTO ingestion.document_context_revisions(
                    document_id,fonds_id,revision,series_id,series_revision,actor_id,reason)
                    VALUES(%s,%s,2,%s,%s,%s,'No debe asociarse')""",
                    (env.ids["document"], fonds_id, candidate, revision, env.ids["actor"]),
                )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                """INSERT INTO ingestion.document_context_revisions(
                document_id,fonds_id,revision,series_id,actor_id,reason)
                VALUES(%s,%s,2,%s,%s,'No debe asociarse')""",
                (env.ids["document"], env.ids["fonds"], series_id, env.ids["actor"]),
            )


@pytest.mark.parametrize("value", ["", "   ", "Serie\nsintética", "x" * 201])
def test_series_labels_reject_empty_control_or_unbounded_text(upgraded_legacy_environment, value):
    env = upgraded_legacy_environment
    with connect_database(env.settings) as connection:
        series_id = _series(connection, env)
        with (
            pytest.raises(
                (psycopg.errors.CheckViolation, psycopg.errors.StringDataRightTruncation)
            ),
            connection.transaction(),
        ):
            connection.execute(
                """INSERT INTO ingestion.series_revisions(
                series_id,fonds_id,revision,name,active,actor_id,reason)
                VALUES(%s,%s,2,%s,true,%s,'Etiqueta inválida')""",
                (series_id, env.ids["fonds"], value, env.ids["actor"]),
            )


@pytest.mark.parametrize("value", ["", "   ", "00\n1", "x" * 101])
def test_context_values_reject_empty_control_or_unbounded_text(upgraded_legacy_environment, value):
    env = upgraded_legacy_environment
    with (
        connect_database(env.settings) as connection,
        pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.StringDataRightTruncation)),
        connection.transaction(),
    ):
        connection.execute(
            """INSERT INTO ingestion.document_context_revisions(
                document_id,fonds_id,revision,box_number,actor_id,reason)
                VALUES(%s,%s,3,%s,%s,'Contexto inválido')""",
            (env.ids["document"], env.ids["fonds"], value, env.ids["actor"]),
        )


def test_superuser_only_actions_cannot_be_delegated(account):
    settings, service, admin, login, user = account
    signed = service.login(user.username, TEST_PASSWORD)
    assert not (set(service.permission_catalog(login.token)) & SUPERUSER_ONLY_PERMISSIONS)
    for permission in SUPERUSER_ONLY_PERMISSIONS:
        with pytest.raises(PermissionDenied):
            service.set_permissions(
                login.token,
                login.csrf_token,
                user.id,
                frozenset({permission}),
                "No delegar acciones exclusivas",
            )
    assert service.me(signed.token).permissions == user.permissions
    with connect_database(settings) as connection:
        assert (
            connection.execute(
                "SELECT count(*) AS n FROM identity.user_permissions WHERE user_id=%s",
                (user.id,),
            ).fetchone()["n"]
            == 0
        )
