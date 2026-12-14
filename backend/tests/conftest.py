from uuid import uuid4

import pytest
from atelier import db
from psycopg import sql


@pytest.fixture(autouse=True)
def isolated_catalogue(monkeypatch):
    # Allocate a fresh schema even when pytest reuses a temporary directory.
    schema = "strate_test_" + uuid4().hex
    monkeypatch.setattr(db, "namespace", lambda: schema)
    try:
        yield
    finally:
        with db.database() as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
