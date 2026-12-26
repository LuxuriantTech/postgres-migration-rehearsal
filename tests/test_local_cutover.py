"""Run five migration files in a disposable, socket-only local PostgreSQL cluster."""

import os
from collections.abc import Iterator
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from typing import Any

import psycopg
import pytest

from migration_rehearsal import contract
from migration_rehearsal.reconciliation import verify_cutover

ROLES = Path(__file__).resolve().parents[1] / "docker/init/001_roles.sql"


@pytest.fixture(scope="module")
def fresh_cluster() -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
    binaries = Path("/usr/lib/postgresql/16/bin")
    if not (binaries / "initdb").is_file():
        pytest.skip("local integration exercise requires PostgreSQL 16 binaries")
    if os.environ.get("PGHOSTADDR") or os.environ.get("PGSERVICE"):
        pytest.skip("unset libpq connection overrides to use the disposable socket")
    with TemporaryDirectory(prefix="pmr-") as tmp:
        data = Path(tmp) / "data"
        ctl = [str(binaries / "pg_ctl"), "-D", str(data), "-w"]
        run(
            [
                str(binaries / "initdb"),
                "-D",
                str(data),
                "-U",
                "exercise",
                "--auth-local=trust",
                "--auth-host=reject",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        with (data / "postgresql.conf").open("a") as conf:
            conf.write(
                f"\nlisten_addresses = ''\nunix_socket_directories = '{tmp}'\n"
                "unix_socket_permissions = 0700\nport = 54561\n"
            )
        run([*ctl, "-l", str(Path(tmp) / "postgres.log"), "start"], check=True, timeout=60)
        try:
            with psycopg.connect(
                host=tmp,
                port=54561,
                dbname="postgres",
                user="exercise",
                autocommit=True,
                connect_timeout=5,
            ) as conn:
                assert conn.info.host == tmp and conn.info.port == 54561
                conn.execute("CREATE ROLE rehearsal_app LOGIN NOSUPERUSER NOINHERIT")
                conn.execute("CREATE DATABASE migration_rehearsal_test")
                conn.execute(ROLES.read_text())
                with psycopg.connect(
                    host=tmp,
                    port=54561,
                    dbname="migration_rehearsal_test",
                    user="rehearsal_app",
                    autocommit=True,
                    connect_timeout=5,
                ) as client:
                    assert client.execute("SHOW is_superuser").fetchone() == ("off",)
                    yield client
        finally:
            run([*ctl, "-m", "fast", "stop"], check=True, timeout=60)


def test_cutover_and_rollback(fresh_cluster: psycopg.Connection[tuple[Any, ...]]) -> None:
    db = fresh_cluster

    dsn = db.info.dsn
    contract._bootstrap(dsn, "0003")
    contract._enter_backfill(dsn)
    with db.transaction():
        db.execute("SET LOCAL ROLE pmr_app_v1")
        db.execute("UPDATE invoices SET amount_cents = 0 WHERE id = 513")
    db.execute("SET ROLE pmr_observer")
    before = db.execute("SELECT id, amount_cents FROM invoices ORDER BY id DESC").fetchall()
    assert len(before) == 4096 and (513, 0) in before
    assert contract._apply_migration(dsn, "0004")
    verify_cutover(db, before)
    with db.transaction(force_rollback=True):
        db.execute("SET LOCAL ROLE pmr_migrator")
        db.execute(
            "UPDATE invoices SET amount_minor = %s - amount_minor WHERE id IN (1, 2)",
            (sum(cents for key, cents in before if key in (1, 2)),),
        )
        assert db.execute("SELECT sum(amount_minor) FROM invoices").fetchone() == (
            sum(cents for _, cents in before),
        )
        with pytest.raises(RuntimeError, match="invoice"):
            verify_cutover(db, before)
    verify_cutover(db, before)
    with pytest.raises(RuntimeError, match="injected migration failure for 0005"):
        contract._apply_migration(dsn, "0005", fail_before_commit=True)
    assert db.execute("SELECT phase FROM migration_control").fetchone() == ("switch",)
    assert db.execute("SELECT count(*) FROM schema_migrations").fetchone() == (4,)
    assert db.execute("SELECT id, amount_cents FROM invoices ORDER BY id DESC").fetchall() == before
    verify_cutover(db, before)
    assert contract._apply_migration(dsn, "0005")
    assert not contract._apply_migration(dsn, "0005")
    assert db.execute("SELECT phase FROM migration_control").fetchone() == ("contract",)
    assert db.execute("SELECT count(*) FROM schema_migrations").fetchone() == (5,)
    with pytest.raises(psycopg.errors.UndefinedColumn):
        db.execute("SELECT amount_cents FROM invoices LIMIT 1")
    verify_cutover(db, before)
