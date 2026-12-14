from contextvars import ContextVar

import httpx
import pytest
from atelier import config, db, quota
from google.genai.errors import ClientError


@pytest.fixture
def clock(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "GENERATION_RPM", 15)
    db.initialize()
    with db.connect() as conn:
        conn.execute("INSERT INTO accounts VALUES ('quota','quota@example.org','Test','',NULL)")
    monkeypatch.setattr(db, "owner", ContextVar("owner", default="quota"))
    elapsed = [1000.0]
    monkeypatch.setattr(quota, "time", lambda: elapsed[0])
    monkeypatch.setattr(
        quota, "sleep", lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds)
    )
    return elapsed


def limit_error(
    quota_id="GenerateRequestsPerMinutePerProjectPerModel-FreeTier", value="15", header="4"
):
    return ClientError(
        429,
        {
            "error": {
                "status": "RESOURCE_EXHAUSTED",
                "code": 429,
                "message": "Please retry in 51.336s.",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [{"quotaId": quota_id, "quotaValue": value}],
                    },
                    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "51s"},
                ],
            }
        },
        response=httpx.Response(429, headers={"Retry-After": header}),
    )


def test_generation_spaces_requests_across_a_25_slide_deck(clock):
    starts = [quota.request(config.MODEL, quota.time) for _ in range(26)]
    assert all(b - a >= 60 / 15 for a, b in zip(starts, starts[1:]))
    # The embedding model has its own project quota.
    assert quota.request(config.EMBEDDING_MODEL, quota.time) == starts[-1]


def test_wrapped_429_honors_google_delay_and_publishes_wait(clock, monkeypatch):
    with db.connect() as conn:
        conn.execute("""INSERT INTO sources(id,name,kind,extension,size,created_at,status,stage)
                     VALUES('test','test.pptx','slides','.pptx',100,'now','processing','structure:18/25')""")
    attempts, displayed = [], []

    def pause(seconds):
        with db.connect() as conn:
            displayed.append(
                conn.execute("SELECT quota_retry_at FROM sources WHERE id='test'").fetchone()[
                    "quota_retry_at"
                ]
            )
        clock[0] += seconds

    monkeypatch.setattr(quota, "sleep", pause)

    def operation():
        attempts.append(clock[0])
        if len(attempts) == 1:
            raise RuntimeError("LangChain wrapper") from limit_error()
        return "ok"

    with quota.for_source("test"):
        assert quota.request(config.MODEL, operation) == "ok"
    assert attempts == [1000, 1052] and displayed == [1052]
    with db.connect() as conn:
        assert (
            conn.execute("SELECT quota_retry_at FROM sources").fetchone()["quota_retry_at"] is None
        )
    assert quota.retry_delay(limit_error(header="75")) == 75


@pytest.mark.parametrize(
    ("qid", "value", "expected"),
    [
        ("GenerateRequestsPerDayPerProjectPerModel", "100", "journalier"),
        ("GenerateRequestsPerMinutePerProjectPerModel", "0", "nul"),
    ],
)
def test_long_term_quota_stops_without_short_retries(clock, qid, value, expected):
    calls = []

    def operation():
        calls.append(clock[0])
        raise limit_error(qid, value)

    with pytest.raises(quota.GeminiQuotaError, match=expected):
        quota.request(config.MODEL, operation)
    assert calls == [1000]


def test_old_catalogue_migrates_without_changing_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    import sqlite3

    with sqlite3.connect(tmp_path / "catalogue.sqlite3") as conn:
        conn.execute("CREATE TABLE sources(id,name,kind,extension,size,created_at,status,stage)")
        conn.execute(
            "INSERT INTO sources VALUES ('existing','old.pptx','slides','.pptx',100,'now','error','structure:18/25')"
        )
    db.initialize()
    db.initialize()
    assert db.source_detail("existing") is None
    token = db.owner.set("legacy")
    try:
        item = db.source_detail("existing")
        assert (item["status"], item["stage"], item["quota_retry_at"]) == (
            "error",
            "structure:18/25",
            None,
        )
    finally:
        db.owner.reset(token)
