"""Local workflow regressions. Run from backend with python -m pytest."""

import io
import subprocess

import pytest
from atelier import config, db, retrieval, workflow
from atelier.main import app
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def http(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config, "DATA", tmp_path_factory.mktemp("strate"))
        patch.setattr(config, "MODE", "local")
        with TestClient(app, base_url="http://127.0.0.1:8010") as client:
            yield client


@pytest.fixture
def client(http, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(workflow, "schedule", workflow.run)
    db.initialize()
    http.cookies.clear()
    response = http.post(
        "/api/auth/register",
        json={
            "name": "Test",
            "email": "test@example.org",
            "password": "test-workflow-2026",
        },
    )
    assert response.status_code == 201
    token = db.owner.set(response.json()["id"])
    try:
        yield http
    finally:
        db.owner.reset(token)


def sample(client, extension):
    path = next((config.ROOT / "examples").glob("*" + extension))
    with path.open("rb") as stream:
        response = client.post("/api/sources", files={"file": (path.name, stream)})
    assert response.status_code == 202
    return response.json()


def review(client, doc, decision, **updates):
    return client.post(
        f"/api/sources/{doc['id']}/review",
        json={
            "revision": doc["revision"],
            "decision": decision,
            "summary": doc["summary"],
            **updates,
        },
    )


@pytest.mark.parametrize(
    ("ext", "locator"),
    [(".pdf", "Page 1"), (".docx", "Section 1"), (".pptx", "Diapositive 1")],
)
def test_document_formats(client, ext, locator):
    doc = sample(client, ext)
    assert doc["status"] == "review", doc["error"]
    assert doc["passages"][0]["locator"] == locator
    assert any(p["raw"] for p in doc["passages"])
    assert client.get(f"/api/sources/{doc['id']}/file").status_code == 200
    if ext != ".docx":
        assert client.get(doc["passages"][0]["preview_url"]).headers["content-type"] == "image/jpeg"


def test_corrections_gate_search_and_reopening(client):
    doc = sample(client, ".pdf")
    question = {"question": "balise azimutale"}
    assert not client.post("/api/ask", json=question).json()["citations"]
    passage = doc["passages"][0]
    edits = [
        {
            "id": passage["id"],
            "title": "Observation revue",
            "text": "La balise azimutale porte le code STR-42.",
        }
    ]
    saved = review(client, doc, "save", passages=edits, summary="Synthèse corrigée.").json()
    assert review(client, doc, "approve").status_code == 409
    approved = review(client, saved, "approve").json()
    assert approved["status"] == "ready"
    assert approved["summary"] == "Synthèse corrigée."
    answer = client.post("/api/ask", json=question).json()
    assert "STR-42" in answer["claims"][0]["text"]
    assert answer["citations"][0]["original_url"].endswith("#page=1")
    opened = review(client, approved, "reopen").json()
    assert not client.post("/api/ask", json=question).json()["citations"]
    assert review(client, opened, "reject").json()["status"] == "rejected"


def test_failed_index_is_hidden_until_retry(client, monkeypatch):
    doc = sample(client, ".docx")
    original = retrieval.index

    def unavailable(*args):
        raise ValueError("Service temporairement indisponible.")

    monkeypatch.setattr(retrieval, "index", unavailable)
    assert review(client, doc, "approve").json()["status"] == "error"
    assert retrieval.search("Aulnes") == []
    monkeypatch.setattr(retrieval, "index", original)
    assert client.post(f"/api/sources/{doc['id']}/retry").json()["status"] == "ready"
    assert retrieval.search("Aulnes", source_id=doc["id"])


def test_silent_video_preserves_time_and_manual_visual_description(client, tmp_path):
    path = tmp_path / "silence.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=160x96:d=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    with path.open("rb") as stream:
        doc = client.post("/api/sources", files={"file": (path.name, stream)}).json()
    assert doc["status"] == "review"
    part = doc["passages"][0]
    assert part["start"] == 0 and part["end"] > 0
    assert review(client, doc, "approve").status_code == 400
    edits = [
        {
            "id": part["id"],
            "title": "Fond bleu",
            "text": "La séquence affiche un fond bleu.",
        }
    ]
    assert review(client, doc, "approve", passages=edits).json()["status"] == "ready"
    assert retrieval.search("bleu")[0]["original_url"].endswith("#t=0.0")


def test_invalid_file_and_unavailable_source(client):
    assert client.post("/api/sources", files={"file": ("test.exe", b"a")}).status_code == 400
    assert (
        client.post("/api/sources", files={"file": ("vide.pdf", io.BytesIO())}).status_code == 400
    )
    doc = client.post("/api/sources", files={"file": ("invalide.docx", b"document")}).json()
    assert doc["status"] == "error"
    assert client.get("/api/sources/inconnue").status_code == 404


def test_mcp_never_exposes_unreviewed_passages(client):
    doc = sample(client, ".pdf")

    def tool(name, arguments=None):
        response = client.post(
            "/mcp/",
            headers={"Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            },
        )
        assert response.status_code == 200
        return response.json()["result"]

    assert tool("list_sources")["structuredContent"]["result"] == []
    args = {"source_id": doc["id"], "position": 1}
    assert tool("read_passage", args)["isError"]
    approved = review(client, doc, "approve").json()
    passage = tool("read_passage", args)["structuredContent"]
    assert passage["original_url"].endswith("#page=1")
    assert passage["source_id"] == approved["id"]
    review(client, approved, "reopen")
    assert tool("read_passage", args)["isError"]


def test_restart_resumes_analysis_and_approved_indexing(client, monkeypatch):
    # Simulate a process ending after each queued state has been committed.
    monkeypatch.setattr(workflow, "schedule", lambda source_id: None)
    pending = sample(client, ".docx")
    assert pending["status"] == "processing"
    monkeypatch.setattr(workflow, "schedule", workflow.run)
    workflow.recover()
    draft = client.get("/api/sources/" + pending["id"]).json()
    assert draft["status"] == "review"
    assert not retrieval.search("Aulnes")

    monkeypatch.setattr(workflow, "schedule", lambda source_id: None)
    assert review(client, draft, "approve").json()["status"] == "indexing"
    monkeypatch.setattr(workflow, "schedule", workflow.run)
    workflow.recover()
    assert client.get("/api/sources/" + pending["id"]).json()["status"] == "ready"
    assert retrieval.search("Aulnes", source_id=pending["id"])


@pytest.mark.parametrize("failure", ["second_slide", "synthesis"])
def test_retry_reuses_completed_slides_until_review(client, monkeypatch, failure):
    original_structure = workflow.agents.structure
    original_summary = workflow.agents.summarize
    attempted = []
    interrupted = True

    def structure(passage, folder):
        attempted.append(passage.locator)
        if interrupted and failure == "second_slide" and passage.locator == "Diapositive 2":
            raise ValueError("Interruption temporaire.")
        return original_structure(passage, folder)

    def summarize(passages, folder):
        if interrupted and failure == "synthesis":
            raise ValueError("Interruption avant synthèse.")
        return original_summary(passages, folder)

    monkeypatch.setattr(workflow.agents, "structure", structure)
    monkeypatch.setattr(workflow.agents, "summarize", summarize)
    doc = sample(client, ".pptx")
    assert doc["status"] == "error" and not doc["passages"]
    assert not retrieval.search("septembre")
    interrupted = False
    attempted.clear()
    repaired = client.post("/api/sources/" + doc["id"] + "/retry").json()
    assert repaired["status"] == "review" and repaired["passage_count"] == 2
    assert attempted == (["Diapositive 2"] if failure == "second_slide" else [])
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM analysis_checkpoints").fetchone()["count"] == 0


def test_account_boundaries(client):
    doc = review(client, sample(client, ".pdf"), "approve").json()
    url = "/api/sources/" + doc["id"]
    cookie = client.cookies.get("strate_session")
    bearer = client.post("/api/auth/token").json()["token"]
    headers = {
        "Authorization": "Bearer " + bearer,
        "Accept": "application/json, text/event-stream",
    }
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "list_sources", "arguments": {}},
    }
    assert client.post("/api/auth/logout").is_success
    client.cookies.clear()
    assert client.get(url, headers={"Cookie": "strate_session=" + cookie}).status_code == 401
    assert client.get(url + "/file", headers=headers).status_code == 401
    records = client.post("/mcp/", headers=headers, json=request).json()["result"][
        "structuredContent"
    ]["result"]
    assert len(records) == 1
    credentials = {"email": "test@example.org", "password": "test-workflow-2026"}
    assert (
        client.post(
            "/api/auth/login", json={**credentials, "password": "wrong-password"}
        ).status_code
        == 401
    )
    assert client.post("/api/auth/login", json=credentials).is_success
    assert client.post("/api/auth/revoke").is_success
    assert client.post("/mcp/", headers=headers, json=request).status_code == 401
    bob = dict(credentials, name="Bob", email="bob@example.org")
    assert client.post("/api/auth/register", json=bob).status_code == 201
    assert client.get("/api/sources").json() == []
    for path in (url, url + "/file", doc["passages"][0]["preview_url"]):
        assert client.get(path).status_code == 404
    assert client.post(url + "/retry").status_code == 404
    assert client.delete(url, params={"revision": doc["revision"]}).status_code == 404
    assert client.patch(url, json={"revision": doc["revision"], "name": "test"}).status_code == 404
    assert review(client, doc, "reopen").status_code == 404
    assert not client.post(
        "/api/ask",
        json={"question": doc["passages"][0]["title"], "source_id": doc["id"]},
    ).json()["citations"]
    headers["Authorization"] = "Bearer " + client.post("/api/auth/token").json()["token"]
    client.cookies.clear()
    assert (
        client.post("/mcp/", headers=headers, json=request).json()["result"]["structuredContent"][
            "result"
        ]
        == []
    )


def test_activation_once(http, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    db.initialize()
    with db.connect() as conn:
        conn.execute("INSERT INTO accounts VALUES ('legacy','old@example.org','Old','',NULL)")
        conn.execute("INSERT INTO migrations VALUES ('legacy',%s)", (db.digest("test-code"),))
        conn.execute("""INSERT INTO source_records
            (owner_id,id,name,kind,extension,size,created_at,status,stage)
            VALUES ('legacy','old','old.pptx','slides','.pptx',100,'now','review','review')""")
    http.cookies.clear()
    user = {"email": "new@example.org", "password": "test-workflow-2026", "name": "New"}
    assert http.post("/api/auth/register", json=user).status_code == 201
    assert http.get("/api/sources").json() == []
    user.update(email="owner@example.org", activation="bad")
    assert http.post("/api/auth/register", json=user).status_code == 400
    user["activation"] = "test-code"
    assert http.post("/api/auth/register", json=user).status_code == 201
    assert http.get("/api/sources").json()[0]["id"] == "old"
    assert (
        http.post("/api/auth/register", json=dict(user, email="other@example.org")).status_code
        == 400
    )


@pytest.mark.parametrize("provider", ["anthropic", "openai", "ollama", "lmstudio"])
def test_custom_models(client, monkeypatch, provider):
    import json

    import httpx
    from atelier import providers

    monkeypatch.setattr(config, "MODE", "auto")
    embeddings = []
    from unittest.mock import MagicMock

    def google_client(key):
        assert key == "account-google-key"
        mock = MagicMock()
        mock.__enter__.return_value.models.embed_content.return_value.embeddings[0].values = [
            0.1
        ] * retrieval.DIMENSIONS
        embeddings.append(key)
        return mock

    monkeypatch.setattr(retrieval, "client", google_client)
    assert client.post("/api/models/gemini-key", json={"api_key": "account-google-key"}).is_success
    calls = []
    secret = "test-secret-no-leak"

    def request(method, url, **kwargs):
        assert url.startswith(providers.BASE[provider])
        headers = kwargs["headers"]
        if provider == "openai":
            assert headers["Authorization"] == "Bearer " + secret
        elif provider == "anthropic":
            assert headers["x-api-key"] == secret
        else:
            assert not headers
        if method == "GET":
            return httpx.Response(
                200, json={"models": [{"name": "model"}], "data": [{"id": "gpt-test"}]}
            )
        payload = kwargs["json"]
        calls.append(payload["model"])
        if provider == "anthropic":
            schema = payload["output_config"]["format"]["schema"]
        elif provider == "ollama":
            schema = payload["format"]
        else:
            schema = payload["response_format"]["json_schema"]["schema"]
        raw = json.dumps(
            {
                "StructuredPassage": {"title": "Balise", "text": "Balise STR-55"},
                "Synthesis": {"summary": "Test"},
                "Answer": {"claims": [{"text": "STR-55", "references": [1]}]},
            }[schema["title"]]
        )
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": raw}],
                "choices": [{"message": {"content": raw}}],
                "message": {"content": raw},
            },
        )

    monkeypatch.setattr(providers.httpx, "request", request)
    payload = {
        "provider": provider,
        "model": "gpt-test",
        "api_key": secret,
        "vision": True,
    }
    assert client.post("/api/models/list", json=payload).is_success
    assert client.post("/api/models/test", json=payload).is_success
    saved = client.post("/api/models", json=payload)
    assert saved.json()["mode"] == provider and secret not in saved.text
    with db.connect() as conn:
        assert secret not in str(providers.load(conn))
    doc = sample(client, ".pdf")
    assert doc["engine"] == "gpt-test"
    assert review(client, doc, "approve").json()["index_engine"] == "gemini"
    assert "embedding" not in db.source_detail(doc["id"])["passages"][0]
    with db.connect() as conn:
        dims = conn.execute(
            "SELECT public.vector_dims(embedding) AS dim FROM passages WHERE source_id=%s",
            (doc["id"],),
        ).fetchall()
        assert dims and all(row["dim"] == 768 for row in dims)
    answer = client.post("/api/ask", json={"question": "balise"}).json()
    assert answer["mode"] == provider and answer["citations"]
    assert calls == ["gpt-test"] * 5
    assert len(embeddings) == 4
    assert client.get("/api/models").json()["embedding_model"] == config.EMBEDDING_MODEL
    assert client.post("/api/models/forget", json={"provider": provider}).is_success
    assert client.post(
        "/api/auth/register",
        json={
            "name": "Other",
            "email": "other@example.org",
            "password": "other-test-2026",
        },
    ).is_success
    assert client.get("/api/models").json()["mode"] == "gemini"
    assert client.get("/api/models").json()["keys"]["gemini"] == "missing"


def test_pending_job_keeps_model(client, monkeypatch):
    monkeypatch.setattr(workflow, "schedule", lambda _: None)
    doc = sample(client, ".docx")
    assert client.post("/api/models", json={"provider": "ollama", "model": "local-test"}).is_success
    monkeypatch.setattr(workflow, "schedule", workflow.run)
    workflow.recover()
    assert client.get("/api/sources/" + doc["id"]).json()["engine"] == "local"
    assert client.get("/api/models").json()["model"] == "local-test"


def test_personal_gemini_required_and_rotated(client, monkeypatch):
    from atelier import providers

    monkeypatch.setattr(config, "MODE", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "server-key-ignored")
    monkeypatch.setenv("GOOGLE_API_KEY", "server-key-ignored")
    models = "/api/models"
    setup = models + "/gemini-key"
    initial = client.get(models).json()
    assert initial["mode"] == "gemini" and initial["keys"]["gemini"] == "missing"
    assert client.post("/api/examples").status_code == 403
    assert client.post("/api/ask", json={"question": "test"}).status_code == 403
    assert client.post("/mcp/").status_code == 403
    option = {"provider": "ollama", "model": "offline"}
    assert client.post(models, json=option).status_code == 400

    def verify(key):
        if key == "bad":
            raise ValueError("Clé invalide")

    monkeypatch.setattr(retrieval, "verify_embedding_key", verify)
    first = client.post(setup, json={"api_key": "test-user-key-1"})
    assert first.is_success and "test-user-key-1" not in first.text
    assert client.post(models, json=option).is_success
    assert client.post(setup, json={"api_key": "bad"}).status_code == 400
    assert providers.current().embedding_key.get_secret_value() == "test-user-key-1"
    assert client.post(setup, json={"api_key": "test-user-key-2"}).json()["mode"] == "ollama"
    assert providers.current().embedding_key.get_secret_value() == "test-user-key-2"
    assert client.post(models + "/forget", json={"provider": "gemini"}).is_success
    assert client.post("/api/examples").status_code == 403


def test_source_management(client):
    doc = sample(client, ".pptx")
    url = "/api/sources/" + doc["id"]
    rev = doc["revision"]
    assert client.patch(url, json={"revision": rev, "name": "../test"}).status_code == 400
    renamed = client.patch(url, json={"revision": rev, "name": "Projet été"}).json()
    assert renamed["name"] == "Projet été.pptx"
    assert client.delete(url, params={"revision": rev}).status_code == 409
    ids = [p["id"] for p in doc["passages"]]
    assert review(client, renamed, "save", removed=ids).status_code == 400
    assert review(client, renamed, "save", removed=["other"]).status_code == 400
    saved = review(
        client,
        renamed,
        "approve",
        removed=ids[:-1],
        summary="Corrigé",
        passages=[{"id": ids[-1], "title": "Titre", "text": "Azimut corrigé"}],
    ).json()
    assert saved["passage_count"] == 1 and saved["summary"] == "Corrigé"
    assert client.get(saved["passages"][0]["preview_url"]).is_success
    assert retrieval.search("azimut")[0]["position"] == len(ids)
    assert client.delete(url, params={"revision": saved["revision"]}).is_success
    assert client.get(url).status_code == 404
    assert not config.directory(doc["id"]).exists()
    assert not retrieval.search("azimut")
