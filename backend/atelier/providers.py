"""Per-account generation settings and structured HTTP adapters."""

import os
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from typing import Literal

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, SecretStr, ValidationError

from . import config, db

router = APIRouter(prefix="/api/models")
Provider = Literal["gemini", "openai", "anthropic", "ollama", "lmstudio", "local"]
LOCAL_HOST = os.getenv("LOCAL_MODEL_HOST", "127.0.0.1")
BASE = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "ollama": f"http://{LOCAL_HOST}:11434/api",
    "lmstudio": f"http://{LOCAL_HOST}:1234/v1",
}
CLOUD = {"gemini", "openai", "anthropic"}
_lock = Lock()


class Selection(BaseModel):
    provider: Provider
    model: str = Field(default="", max_length=160, pattern=r"^[a-zA-Z0-9._:/-]*$")
    vision: bool = False


class Request(Selection):
    api_key: SecretStr = Field(default=SecretStr(""), max_length=512)


class Active(Selection):
    key: SecretStr = SecretStr("")
    embedding_key: SecretStr = SecretStr("")


def default():
    return (
        Selection(provider="gemini", model=config.MODEL, vision=True)
        if config.MODE != "local"
        else Selection(provider="local")
    )


def server_key(provider):
    if provider == "gemini":
        return None
    if provider in CLOUD:
        return os.getenv(provider.upper() + "_API_KEY")
    return None


def cipher():
    path = config.DATA / "models.key"
    with _lock:
        if not path.exists():
            with path.open("xb") as f:
                f.write(Fernet.generate_key())
        return Fernet(path.read_bytes())


def load(conn):
    return conn.execute(
        "SELECT preference,credentials FROM model_settings WHERE account_id=%s", (db.owner.get(),)
    ).fetchone() or {"preference": default().model_dump(), "credentials": {}}


def personal_key(credentials, provider):
    if provider not in credentials:
        return ""
    try:
        return cipher().decrypt(credentials[provider].encode()).decode()
    except InvalidToken:
        raise ValueError(
            "Clé illisible. Remplacez la clé personnelle dans les paramètres."
        ) from None


def embedding_key(credentials):
    if config.MODE == "local":
        return SecretStr("")
    key = personal_key(credentials, "gemini")
    if not key:
        raise ValueError("Enregistrez votre clé personnelle Google AI Studio dans les paramètres.")
    return SecretStr(key)


def resolve(selection, credentials, *, indexing=False):
    google = embedding_key(credentials)
    provider = selection.provider
    key = ""
    if not indexing:
        if provider in CLOUD and config.MODE == "local":
            raise ValueError("Le mode local du serveur désactive les fournisseurs cloud.")
        if provider == "gemini":
            key = google.get_secret_value()
        elif provider in CLOUD:
            key = personal_key(credentials, provider) or server_key(provider) or ""
            if not key:
                raise ValueError("Ajoutez une clé API pour ce fournisseur.")
    return Active(**selection.model_dump(), key=SecretStr(key), embedding_key=google)


_active = ContextVar("generation", default=None)


def current():
    if active := _active.get():
        return active
    with db.connect() as conn:
        row = load(conn)
    return resolve(Selection(**row["preference"]), row["credentials"])


@contextmanager
def using(active):
    token = _active.set(active)
    try:
        yield
    finally:
        _active.reset(token)


def snapshot(conn):
    row = load(conn)
    embedding_key(row["credentials"])
    return Jsonb(row["preference"])


def prepare(body, conn, need_model=True):
    selection = Selection(**body.model_dump())
    p = selection.provider
    if p == "local":
        selection = Selection(provider="local")
    elif need_model and not selection.model:
        raise ValueError("Saisissez un identifiant de modèle.")
    if p == "gemini":
        selection.vision = True
        if selection.model and (
            not selection.model.startswith("gemini-")
            or "/" in selection.model
            or "embedding" in selection.model
        ):
            raise ValueError("Utilisez un modèle de génération Gemini.")
    if p == "ollama" and selection.model.lower().endswith(("-cloud", ":cloud")):
        raise ValueError("Choisissez un modèle Ollama installé localement.")
    credentials = load(conn)["credentials"]
    key = body.api_key.get_secret_value().strip()
    if key and p == "gemini":
        raise ValueError("Utilisez le formulaire dédié à la clé Google AI Studio.")
    if key and p in CLOUD:
        if not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("Vérifiez la clé API.")
        credentials[p] = cipher().encrypt(key.encode()).decode()
    return resolve(selection, credentials), credentials


@router.get("")
def settings():
    with db.connect() as conn:
        row = load(conn)
    selection = Selection(**row["preference"])
    if config.MODE == "local" and selection.provider in CLOUD:
        selection = default()
    return {
        "status": "ok",
        "mode": selection.provider,
        "model": selection.model or None,
        "vision": selection.vision,
        "embedding_model": config.EMBEDDING_MODEL if config.MODE != "local" else None,
        "mcp_url": config.API_URL + "/mcp/",
        "default_gemini": config.MODEL,
        "cloud": config.MODE != "local",
        "keys": {
            p: ("personal" if p in row["credentials"] else "server" if server_key(p) else "missing")
            for p in CLOUD
        },
    }


class GeminiCredential(BaseModel):
    api_key: SecretStr = Field(min_length=1, max_length=512)


@router.post("/gemini-key")
def save_gemini_key(body: GeminiCredential):
    from . import retrieval, workflow

    if config.MODE == "local":
        raise ValueError("Le serveur est en mode hors ligne.")
    key = body.api_key.get_secret_value().strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("Vérifiez la clé Google AI Studio.")
    try:
        retrieval.verify_embedding_key(key)
    except Exception as exc:
        raise HTTPException(
            400, "Échec du test Gemini Embedding 2. " + workflow.friendly_error(exc)
        ) from None
    encrypted = cipher().encrypt(key.encode()).decode()
    with db.connect() as conn:
        conn.execute("SELECT id FROM accounts WHERE id=%s FOR UPDATE", (db.owner.get(),))
        conn.execute(
            """INSERT INTO model_settings(account_id,preference,credentials) VALUES (%s,%s,%s)
            ON CONFLICT(account_id) DO UPDATE SET credentials=model_settings.credentials || excluded.credentials""",
            (db.owner.get(), Jsonb(default().model_dump()), Jsonb({"gemini": encrypted})),
        )
    return settings()


@router.post("")
def save(body: Request):
    with db.connect() as conn:
        conn.execute("SELECT id FROM accounts WHERE id=%s FOR UPDATE", (db.owner.get(),))
        active, credentials = prepare(body, conn)
        conn.execute(
            """INSERT INTO model_settings VALUES(%s,%s,%s)
            ON CONFLICT(account_id) DO UPDATE SET preference=excluded.preference,credentials=excluded.credentials""",
            (
                db.owner.get(),
                Jsonb(active.model_dump(exclude={"key", "embedding_key"})),
                Jsonb(credentials),
            ),
        )
    return settings()


@router.post("/forget")
def forget(body: Selection):
    with db.connect() as conn:
        conn.execute("SELECT id FROM accounts WHERE id=%s FOR UPDATE", (db.owner.get(),))
        row = load(conn)
        active = row["preference"]["provider"] == body.provider
        if active and body.provider != "gemini" and not server_key(body.provider):
            row["preference"] = default().model_dump()
        conn.execute(
            "UPDATE model_settings SET credentials=credentials - %s::text,preference=%s WHERE account_id=%s",
            (body.provider, Jsonb(row["preference"]), db.owner.get()),
        )
    return settings()


def call(active, path, payload=None):
    p = active.provider
    key = active.key.get_secret_value()
    headers = {}
    if p == "anthropic":
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    elif p == "gemini":
        headers = {"x-goog-api-key": key}
    elif p == "openai":
        headers = {"Authorization": "Bearer " + key}
    try:
        response = httpx.request(
            "POST" if payload else "GET",
            BASE[p] + path,
            headers=headers,
            json=payload,
            timeout=httpx.Timeout(180 if payload else 12, connect=5),
            trust_env=False,
        )
        if response.status_code == 429:
            raise ValueError("Quota ou limite de requêtes atteint chez ce fournisseur.")
        if response.status_code in (401, 403):
            raise ValueError("Clé API refusée ou accès au modèle non autorisé.")
        if not response.is_success:
            raise ValueError(
                f"Requête refusée ({response.status_code}). Vérifiez le modèle, la sortie JSON et la prise en charge des images."
            )
        try:
            return response.json()
        except ValueError:
            raise ValueError("Réponse du fournisseur illisible.") from None
    except httpx.HTTPError:
        raise ValueError(
            "Fournisseur inaccessible. Vérifiez la connexion ou démarrez le serveur local."
        ) from None


@router.post("/list")
def available(body: Request):
    with db.connect() as conn:
        active, _ = prepare(body, conn, False)
    p = active.provider
    if p == "local":
        return []
    if p == "ollama":
        return sorted(
            m["name"]
            for m in call(active, "/tags")["models"]
            if not m.get("remote_host") and not m["name"].endswith(("-cloud", ":cloud"))
        )
    if p == "gemini":
        return sorted(
            m["name"].removeprefix("models/")
            for m in call(active, "/models?pageSize=1000")["models"]
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and m["name"].startswith("models/gemini-")
            and not any(
                t in m["name"]
                for t in (
                    "-image",
                    "-tts",
                    "-audio",
                    "-live",
                    "robotics",
                    "-transcribe",
                    "-computer-use",
                    "-customtools",
                )
            )
        )
    data = call(active, "/models")["data"]
    return sorted(
        m["id"]
        for m in data
        if p != "openai"
        or (
            m["id"].startswith("gpt-")
            and not any(t in m["id"] for t in ("image", "audio", "realtime", "transcribe", "tts"))
        )
    )


def generate(active, instruction, blocks, schema):
    """Normalize structured generation and validate every reply before persistence."""
    spec = schema.model_json_schema()
    for node in [spec, *spec.get("$defs", {}).values()]:
        if node.get("type") == "object":
            node["additionalProperties"] = False
    text = "\n".join(b["text"] for b in blocks if b["type"] == "text")
    images = [b["data"] for b in blocks if b["type"] == "media" and active.vision]
    p = active.provider
    system = instruction + " Renvoie uniquement le JSON demandé."
    payload = {"model": active.model}
    try:
        if p == "anthropic":
            content = [{"type": "text", "text": text}] + [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": img},
                }
                for img in images
            ]
            payload.update(
                system=system,
                max_tokens=8192,
                messages=[{"role": "user", "content": content}],
                output_config={"format": {"type": "json_schema", "schema": spec}},
            )
            result = call(active, "/messages", payload)
            raw = next(b["text"] for b in result["content"] if b["type"] == "text")
        elif p == "ollama":
            user = {"role": "user", "content": text}
            if images:
                user["images"] = images
            payload.update(
                stream=False, format=spec, messages=[{"role": "system", "content": system}, user]
            )
            raw = call(active, "/chat", payload)["message"]["content"]
        else:
            content = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + img}}
                for img in images
            ]
            payload.update(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": content},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": schema.__name__, "strict": True, "schema": spec},
                },
            )
            raw = call(active, "/chat/completions", payload)["choices"][0]["message"]["content"]
        return schema.model_validate_json(raw)
    except (ValidationError, TypeError, KeyError, StopIteration, IndexError):
        raise ValueError(
            "Réponse structurée invalide. Essayez un modèle compatible JSON."
        ) from None


@router.post("/test")
def test_connection(body: Request):
    from . import agents, workflow

    with db.connect() as conn:
        active, _ = prepare(body, conn)
    try:
        with using(active):
            if active.provider != "local":
                result = agents.run_agent(
                    "synthesis", [{"type": "text", "text": "Le test de connexion a réussi."}]
                )
                if not result.summary.strip():
                    raise ValueError("Réponse vide.")
    except Exception as exc:
        raise HTTPException(503, workflow.friendly_error(exc)) from None
    return {"ok": True}
