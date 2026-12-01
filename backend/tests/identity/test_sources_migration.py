"""F010B additive upgrade and exact privileges on retained synthetic PostgreSQL data."""

import json
import os
import re
from io import StringIO
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from psycopg import sql
from psycopg.types.json import Jsonb

from document_platform.config import DatabaseAdminSettings
from document_platform.identity_admin import initialize_database, migration_config
from document_platform.infrastructure.persistence.database import connect_database

from .conftest import ROOT

TABLES = (
    "sources",
    "source_scopes",
    "source_admin_events",
    "source_previews",
    "source_observations",
)
UPDATES = {
    "sources": {
        "label",
        "binding_ref",
        "binding_revision",
        "binding_fingerprint",
        "revision",
        "active",
        "actor_id",
        "updated_at",
    },
    "source_scopes": {
        "label",
        "prefix_components",
        "code_convention",
        "revision",
        "active",
        "actor_id",
        "updated_at",
    },
    "source_previews": {
        "state",
        "reason",
        "counters",
        "metadata_bytes",
        "observation_bytes",
        "step",
        "execution_expires_at",
        "scan_finished",
        "coverage",
    },
}


def test_sources_offline_upgrade_is_additive_without_credentials(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in tuple(os.environ):
        if name.startswith("APP_"):
            monkeypatch.delenv(name)
    config = migration_config()
    config.output_buffer = StringIO()
    command.upgrade(config, "0004_series_context:head", sql=True)
    text = config.output_buffer.getvalue()
    for table in TABLES:
        assert "CREATE TABLE ingestion." + table in text
    assert "sources.manage" in text and "sources.explore" in text
    for forbidden in (
        "DROP ",
        "ALTER TABLE ingestion.documents",
        "INSERT INTO identity.user_permissions",
        "CREATE ROLE",
        "APP_DB_PASSWORD",
    ):
        assert forbidden not in text


def test_sources_destructive_downgrade_is_refused():
    config = migration_config()
    config.output_buffer = StringIO()
    with pytest.raises(RuntimeError, match="separately approved"):
        command.downgrade(config, "0005_sources:0004_series_context", sql=True)


@pytest.fixture(scope="module")
def sources_upgrade():
    if os.environ.get("RUN_PG_INTEGRATION") != "1":
        pytest.skip("Synthetic source upgrade requires RUN_PG_INTEGRATION=1")
    original = DatabaseAdminSettings(_env_file=ROOT / ".env")
    name = "document_platform_test_" + uuid4().hex[:16]
    assert name != original.db_name and re.fullmatch(r"document_platform_test_[a-f0-9]{16}", name)
    settings = original.model_copy(
        update={
            "db_name": name,
            "ai_enabled": False,
            "ai_api_key": None,
            "tls_ca_file": original.tls_ca_file.resolve(),
        }
    )
    with connect_database(settings, database="postgres", admin=True, autocommit=True) as db:
        db.execute(
            sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(name), sql.Identifier(settings.db_admin_user)
            )
        )
    record = ROOT / ".local/identity-test-databases.json"
    names = json.loads(record.read_text(encoding="utf-8")) if record.exists() else []
    record.write_text(json.dumps([*names, name], indent=2), encoding="utf-8")
    command.upgrade(migration_config(settings), "0004_series_context")
    ids = {
        key: uuid4() for key in ("actor", "fonds", "other", "series", "batch", "item", "document")
    }
    with connect_database(settings, admin=True) as db:
        assert db.pgconn.ssl_in_use
        db.execute(
            "INSERT INTO "
            "identity.users(id,username,password_hash,is_active,is_superuser,created_at,updated_at)"
            " VALUES(%s,'upgrade_admin','$argon2id$synthetic-fixture',true,true,now(),now())",
            (ids["actor"],),
        )
        for key, storage_key in (("fonds", "UFM"), ("other", "OTHER")):
            db.execute(
                "INSERT INTO ingestion.fonds(id,name,storage_key) VALUES(%s,%s,%s)",
                (ids[key], "Fondo sintético " + key, storage_key),
            )
        db.execute(
            "INSERT INTO ingestion.series(id,fonds_id) VALUES(%s,%s)", (ids["series"], ids["fonds"])
        )
        for revision in (1, 2):
            db.execute(
                "INSERT INTO "
                "ingestion.series_revisions(series_id,fonds_id,revision,name,active,actor_id,reason)"
                " VALUES(%s,%s,%s,%s,true,%s,'Historia sintética')",
                (ids["series"], ids["fonds"], revision, "Serie " + str(revision), ids["actor"]),
            )
        db.execute(
            "INSERT INTO ingestion.batches(id,fonds_id,actor_id,state) "
            "VALUES(%s,%s,%s,'completed')",
            (ids["batch"], ids["fonds"], ids["actor"]),
        )
        db.execute(
            "INSERT INTO "
            "ingestion.intake_items(id,batch_id,original_name,fingerprint,code,state,size_bytes,sha256,pages,relative_path)"
            " "
            "VALUES(%s,%s,'CAB001.pdf',%s,'CAB001','admitted',100,%s,1,'UFM/processing/fixture.pdf')",
            (
                ids["item"],
                ids["batch"],
                Jsonb({"dev": 1, "ino": 1, "size": 100, "mtime": 1}),
                "a" * 64,
            ),
        )
        db.execute(
            "INSERT INTO "
            "ingestion.documents(id,fonds_id,item_id,code,sha256,size_bytes,pages,relative_path)"
            " VALUES(%s,%s,%s,'CAB001',%s,100,1,'UFM/processing/fixture.pdf')",
            (ids["document"], ids["fonds"], ids["item"], "a" * 64),
        )
        db.execute(
            "INSERT INTO "
            "ingestion.document_context_revisions(document_id,fonds_id,revision,series_id,series_revision,box_number,actor_id,reason)"
            " VALUES(%s,%s,1,%s,2,'0001',%s,'Contexto sintético')",
            (ids["document"], ids["fonds"], ids["series"], ids["actor"]),
        )
    historical = (
        "documents",
        "intake_items",
        "batches",
        "series",
        "series_revisions",
        "document_context_revisions",
        "jobs",
        "outbox",
    )

    def snapshot():
        with connect_database(settings, admin=True) as db:
            return {
                table: db.execute(
                    sql.SQL("SELECT * FROM ingestion.{} ORDER BY 1").format(sql.Identifier(table))
                ).fetchall()
                for table in historical
            }

    before = snapshot()
    command.upgrade(migration_config(settings), "head")
    assert snapshot() == before
    initialize_database(settings)
    assert snapshot() == before
    return settings, ids


def test_sources_upgrade_creates_no_origins_documents_or_assignments(sources_upgrade):
    settings, _ = sources_upgrade
    with connect_database(settings, admin=True) as db:
        assert (
            db.execute("SELECT version_num FROM public.alembic_version").fetchone()["version_num"]
            == "0005_sources"
        )
    with connect_database(settings) as db:
        assert db.pgconn.ssl_in_use
        for table in TABLES:
            assert (
                db.execute(
                    sql.SQL("SELECT count(*) AS n FROM ingestion.{}").format(sql.Identifier(table))
                ).fetchone()["n"]
                == 0
            )
        assert (
            db.execute(
                "SELECT count(*) AS n FROM identity.user_permissions WHERE "
                "permission_code LIKE 'sources.%'"
            ).fetchone()["n"]
            == 0
        )


def test_sources_reprovision_restores_exact_column_grants(sources_upgrade):
    settings, _ = sources_upgrade
    with connect_database(settings, admin=True) as db:
        db.execute(
            sql.SQL("GRANT UPDATE,DELETE ON ingestion.source_observations TO {}").format(
                sql.Identifier(settings.db_user)
            )
        )
        db.execute(
            sql.SQL("GRANT UPDATE ON ingestion.source_scopes TO {}").format(
                sql.Identifier(settings.db_user)
            )
        )
    initialize_database(settings)
    with connect_database(settings) as db:
        for table in TABLES:
            qualified = "ingestion." + table
            for privilege in (
                "SELECT",
                "INSERT",
                "UPDATE",
                "DELETE",
                "TRUNCATE",
                "TRIGGER",
                "REFERENCES",
            ):
                allowed = db.execute(
                    "SELECT has_table_privilege(current_user,%s,%s) AS ok", (qualified, privilege)
                ).fetchone()["ok"]
                assert allowed == (privilege in {"SELECT", "INSERT"}), (table, privilege)
            columns = db.execute(
                "SELECT column_name FROM information_schema.columns WHERE "
                "table_schema='ingestion' AND table_name=%s",
                (table,),
            ).fetchall()
            for column in columns:
                allowed = db.execute(
                    "SELECT has_column_privilege(current_user,%s,%s,'UPDATE') AS ok",
                    (qualified, column["column_name"]),
                ).fetchone()["ok"]
                assert allowed == (column["column_name"] in UPDATES.get(table, set())), (
                    table,
                    column,
                )
    for table in TABLES:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), connect_database(settings) as db:
            db.execute(
                sql.SQL("DELETE FROM ingestion.{} WHERE false").format(sql.Identifier(table))
            )


def test_sources_sql_rejects_cross_fonds_series_and_negative_accounting(sources_upgrade):
    settings, ids = sources_upgrade
    source_id, scope_id = uuid4(), uuid4()
    with connect_database(settings) as db:
        db.execute(
            "INSERT INTO "
            "ingestion.sources(id,label,binding_ref,binding_revision,binding_fingerprint,revision,active,actor_id)"
            " VALUES(%s,'Synthetic','fixture',1,%s,1,true,%s)",
            (source_id, "a" * 64, ids["actor"]),
        )
        db.execute(
            "INSERT INTO "
            "ingestion.source_scopes(id,source_id,fonds_id,label,prefix_components,revision,active,actor_id)"
            " VALUES(%s,%s,%s,'Other','[]',1,true,%s)",
            (scope_id, source_id, ids["other"], ids["actor"]),
        )
    statement = """INSERT INTO ingestion.source_previews(id,actor_id,scope_id,fonds_id,
    source_revision,scope_revision,binding_fingerprint,session_hash,instance_id,path_components,
    series_id,created_at,expires_at,execution_expires_at,state,counters,selection_bytes,metadata_bytes)
    VALUES(%s,%s,%s,%s,1,1,%s,%s,%s,'[]',%s,now(),now()+interval '1 day',
    now()+interval '15 minutes','ready','{}',%s,%s)"""
    for series_id, size, error in (
        (ids["series"], 100, psycopg.errors.ForeignKeyViolation),
        (None, -1, psycopg.errors.CheckViolation),
    ):
        with pytest.raises(error), connect_database(settings) as db:
            db.execute(
                statement,
                (
                    uuid4(),
                    ids["actor"],
                    scope_id,
                    ids["other"],
                    "a" * 64,
                    "b" * 64,
                    uuid4(),
                    series_id,
                    size,
                    size,
                ),
            )
