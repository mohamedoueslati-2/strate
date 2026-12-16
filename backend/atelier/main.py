from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import auth, config, db, providers, retrieval, workflow
from .mcp_server import mcp


@asynccontextmanager
async def lifespan(_):
    db.initialize()
    workflow.recover()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Strate", version="1.0.0", lifespan=lifespan)
example_import_lock = Lock()
app.include_router(auth.router)
app.include_router(providers.router)
origins = {
    f"http://127.0.0.1:{config.FRONTEND_PORT}",
    f"http://localhost:{config.FRONTEND_PORT}",
    config.API_URL,
}
public = {
    "/api/health",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/logout",
    "/api/auth/me",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/docs/oauth2-redirect",
}


@app.middleware("http")
async def local_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin not in origins:
        return JSONResponse({"detail": "Origine non autorisée."}, status_code=403)
    account = (
        await run_in_threadpool(auth.identity, request)
        if request.url.path not in public or request.url.path == "/api/auth/me"
        else None
    )
    if not account and request.url.path not in public:
        return JSONResponse({"detail": "Connexion requise."}, status_code=401)
    request.state.account = account
    token = db.owner.set(account["id"] if account else "")
    try:
        path = request.url.path
        needs_key = path.startswith("/mcp") or (
            request.method == "POST"
            and (
                path in {"/api/ask", "/api/examples", "/api/sources", "/api/auth/token"}
                or path.startswith("/api/sources/")
            )
        )
        if account and needs_key and config.MODE != "local":
            status = await run_in_threadpool(providers.settings)
            if status["keys"]["gemini"] != "personal":
                return JSONResponse(
                    {
                        "detail": "Enregistrez votre clé personnelle Google AI Studio dans les paramètres."
                    },
                    status_code=403,
                )
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response
    finally:
        db.owner.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def invalid_input(_, exc):
    return JSONResponse({"detail": "Vérifiez les champs saisis."}, status_code=422)


@app.exception_handler(workflow.Conflict)
async def conflict(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(ValueError)
async def bad_request(_, exc):
    return JSONResponse({"detail": workflow.friendly_error(exc)}, status_code=400)


@app.get("/api/health")
def health():
    return {
        "app": "strate",
        "status": "ok",
        "mode": "gemini" if config.MODE != "local" else "local",
        "model": config.MODEL if config.MODE != "local" else None,
        "embedding_model": config.EMBEDDING_MODEL if config.MODE != "local" else None,
        "mcp_url": config.API_URL + "/mcp/",
    }


@app.get("/api/sources")
def sources():
    return db.list_sources()


@app.post("/api/sources", status_code=202)
def upload(file: UploadFile = File(...)):
    return workflow.register(file.file, file.filename or "")


@app.get("/api/sources/{source_id}")
def detail(source_id: str):
    if result := db.source_detail(source_id):
        return result
    raise HTTPException(404, "Source introuvable.")


@app.patch("/api/sources/{source_id}")
def rename(source_id: str, body: workflow.Rename):
    try:
        return workflow.rename(source_id, body)
    except KeyError:
        raise HTTPException(404, "Source introuvable.")


@app.delete("/api/sources/{source_id}")
def remove(source_id: str, revision: int):
    try:
        workflow.remove(source_id, revision)
    except KeyError:
        raise HTTPException(404, "Source introuvable.")
    return {"deleted": True}


@app.post("/api/sources/{source_id}/review")
def review(source_id: str, body: workflow.Review):
    try:
        return workflow.review(source_id, body)
    except KeyError:
        raise HTTPException(404, "Source introuvable.")


@app.post("/api/sources/{source_id}/retry", status_code=202)
def retry(source_id: str):
    detail(source_id)
    return workflow.retry(source_id)


@app.get("/api/sources/{source_id}/file")
def original(source_id: str):
    item = detail(source_id)
    path = config.directory(source_id) / ("original" + item["extension"])
    return FileResponse(
        path,
        filename=item["name"],
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/sources/{source_id}/preview/{position}")
def preview(source_id: str, position: int):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT visual FROM passages JOIN sources ON sources.id=source_id WHERE source_id=%s AND position=%s",
            (source_id, position),
        ).fetchone()
    if not row or not row["visual"]:
        raise HTTPException(404, "Aperçu indisponible.")
    return FileResponse(config.directory(source_id) / row["visual"], media_type="image/jpeg")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    source_id: str | None = None


@app.post("/api/ask")
def ask(body: Question):
    if not body.question.strip():
        raise HTTPException(400, "Saisissez une question.")
    try:
        return retrieval.ask(body.question.strip(), body.source_id)
    except Exception as exc:
        raise HTTPException(503, workflow.friendly_error(exc)) from None


@app.post("/api/examples", status_code=202)
def import_examples():
    folder = config.ROOT / "examples"
    imported = []
    with example_import_lock:
        with db.connect() as conn:
            existing = {r["name"] for r in conn.execute("SELECT name FROM sources WHERE example=1")}
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() in config.FORMATS and path.name not in existing:
                with path.open("rb") as stream:
                    imported.append(workflow.register(stream, path.name, example=True))
    return imported


app.mount("/mcp", mcp.streamable_http_app())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=config.API_PORT)
