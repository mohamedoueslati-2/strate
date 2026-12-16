import hashlib
import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from . import config

owner = ContextVar("owner", default="")


def namespace():
    return "strate_" + hashlib.sha256(str(config.DATA.resolve()).encode()).hexdigest()[:20]


def database():
    url = os.getenv("STRATE_DATABASE_URL")
    if url:
        return psycopg.connect(url, row_factory=dict_row)
    password = os.getenv("LOCAL_DB_PASSWORD")
    if not password:
        raise RuntimeError("Renseignez LOCAL_DB_PASSWORD dans le fichier .env.")
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=int(os.getenv("LOCAL_DB_PORT", "15432")),
        user="strate",
        dbname="postgres",
        password=password,
        row_factory=dict_row,
    )


@contextmanager
def connect():
    with database() as conn:
        conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(namespace())))
        conn.execute("SELECT set_config('strate.owner', %s, true)", (owner.get(),))
        yield conn


def initialize():
    config.DATA.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext('strate-pgvector-extension'))")
        db.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (namespace(),))
        db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(namespace())))
        db.execute("""
            CREATE TABLE IF NOT EXISTS accounts(
                id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
                password_hash TEXT NOT NULL, mcp_hash TEXT UNIQUE
            );
            CREATE TABLE IF NOT EXISTS sessions(
                digest TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                expires_at TIMESTAMPTZ NOT NULL DEFAULT now()+interval '7 days'
            );
            CREATE TABLE IF NOT EXISTS model_settings (
                account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
                preference JSONB NOT NULL, credentials JSONB NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY, claim_hash TEXT);
            CREATE TABLE IF NOT EXISTS source_records (
                owner_id TEXT NOT NULL DEFAULT current_setting('strate.owner') REFERENCES accounts(id),
                id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
                extension TEXT NOT NULL, size INTEGER NOT NULL, created_at TEXT NOT NULL,
                status TEXT NOT NULL, stage TEXT NOT NULL, example INTEGER NOT NULL DEFAULT 0,
                summary TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
                engine TEXT NOT NULL DEFAULT '', index_engine TEXT NOT NULL DEFAULT '',
                revision INTEGER NOT NULL DEFAULT 1, duration DOUBLE PRECISION, reviewed_at TEXT, quota_retry_at DOUBLE PRECISION
            );
            CREATE TABLE IF NOT EXISTS passages (
                id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES source_records(id),
                position INTEGER NOT NULL, locator TEXT NOT NULL, page INTEGER,
                start DOUBLE PRECISION, "end" DOUBLE PRECISION, raw TEXT NOT NULL, title TEXT NOT NULL,
                text TEXT NOT NULL, visual TEXT, clip TEXT, UNIQUE(source_id, position)
            );
            CREATE INDEX IF NOT EXISTS passages_source ON passages(source_id, position);
            ALTER TABLE passages ADD COLUMN IF NOT EXISTS embedding public.vector(768);
            CREATE TABLE IF NOT EXISTS analysis_checkpoints (
                source_id TEXT NOT NULL REFERENCES source_records(id) ON DELETE CASCADE,
                position INTEGER NOT NULL, input_hash TEXT NOT NULL, title TEXT NOT NULL,
                text TEXT NOT NULL, PRIMARY KEY(source_id, position)
            );
            CREATE TABLE IF NOT EXISTS gemini_request_windows (
                model TEXT PRIMARY KEY, next_request_at DOUBLE PRECISION NOT NULL
            );

            ALTER TABLE source_records ADD COLUMN IF NOT EXISTS quota_retry_at DOUBLE PRECISION;
            ALTER TABLE source_records ADD COLUMN IF NOT EXISTS job_settings JSONB;
            CREATE INDEX IF NOT EXISTS owner_sources ON source_records(owner_id,created_at);
            CREATE OR REPLACE VIEW sources WITH (security_barrier=true) AS
              SELECT * FROM source_records WHERE owner_id=current_setting('strate.owner',true)
              WITH LOCAL CHECK OPTION;
            CREATE INDEX IF NOT EXISTS passage_search ON passages USING gin
              (to_tsvector('french',title || ' ' || text));
        """)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def public_source(row):
    source = dict(row)
    source.pop("owner_id", None)
    source.pop("job_settings", None)
    source["example"] = bool(source["example"])
    return source


def list_sources():
    with connect() as db:
        return [
            public_source(row)
            for row in db.execute("""
            SELECT s.*, (SELECT COUNT(*) FROM passages WHERE source_id = s.id) AS passage_count
            FROM sources s ORDER BY s.created_at DESC
        """)
        ]


def public_passage(row):
    item = dict(row)
    item.pop("embedding", None)
    visual = item.pop("visual")
    item.pop("clip", None)
    item["preview_url"] = (
        f"/api/sources/{item['source_id']}/preview/{item['position']}" if visual else None
    )
    return item


def source_detail(source_id):
    with connect() as db:
        source = db.execute("SELECT * FROM sources WHERE id = %s", (source_id,)).fetchone()
        if source is None:
            return None
        items = db.execute(
            """SELECT id, source_id, position, locator, page, start, "end", raw, title, text, visual
               FROM passages WHERE source_id = %s ORDER BY position""", (source_id,)
        )
        passages = [public_passage(row) for row in items]
        return {**public_source(source), "passage_count": len(passages), "passages": passages}
