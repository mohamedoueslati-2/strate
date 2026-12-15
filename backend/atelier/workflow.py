import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from . import agents, config, providers, quota, retrieval
from .db import connect, now, owner, source_detail
from .extraction import extract

worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="strate")


class Conflict(ValueError):
    pass


class PassageEdit(BaseModel):
    id: str
    title: str = Field(max_length=1000)
    text: str = Field(max_length=80000)


class Review(BaseModel):
    revision: int
    decision: Literal["save", "approve", "reject", "reopen"]
    summary: str = Field(default="", max_length=80000)
    passages: list[PassageEdit] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)


class Rename(BaseModel):
    revision: int
    name: str = Field(min_length=1, max_length=245)


def friendly_error(exc):
    if isinstance(exc, quota.GeminiQuotaError):
        return str(exc)
    if error := quota.google_error(exc):
        if error.code in {400, 401, 403, 404}:
            return f"Google a refusé la requête ({error.code}). Vérifiez la clé et la disponibilité du modèle Gemini."
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if str(code) == "429" or "RESOURCE_EXHAUSTED" in str(exc):
        return "Le quota Gemini est atteint. Réessayez après le renouvellement du quota."
    if str(code) in {"400", "401", "403", "404"} and "google" in type(exc).__module__:
        return f"Google a refusé la requête ({code}). Vérifiez la clé et le modèle Gemini."
    if isinstance(exc, ValueError) and type(exc) is ValueError:
        return str(exc)[:350]
    if "google" in type(exc).__module__ or "genai" in type(exc).__module__:
        return "Le service Gemini est indisponible pour cette requête. Réessayez."
    return f"Le traitement a échoué ({type(exc).__name__}). Vérifiez le fichier et réessayez."


def register(stream, filename, *, example=False):
    filename = Path(filename.replace("\\", "/")).name[:245]
    extension = Path(filename).suffix.lower()
    if extension not in config.FORMATS:
        raise ValueError("Format non pris en charge. Choisissez un PDF, DOCX, PPTX ou une vidéo.")
    source_id = uuid4().hex
    folder = config.directory(source_id)
    folder.mkdir(parents=True)
    size = 0
    try:
        with (folder / ("original" + extension)).open("xb") as out:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > config.MAX_BYTES:
                    raise ValueError("La limite est de 256 Mio par fichier.")
                out.write(block)
        if not size:
            raise ValueError("Le fichier est vide.")
        with connect() as db:
            db.execute(
                """INSERT INTO sources(id,name,kind,extension,size,created_at,status,stage,example,job_settings)
                       VALUES(%s,%s,%s,%s,%s,%s,'processing','extract',%s,%s)""",
                (
                    source_id,
                    filename,
                    config.FORMATS[extension],
                    extension,
                    size,
                    now(),
                    int(example),
                    providers.snapshot(db),
                ),
            )
    except Exception:
        shutil.rmtree(folder)
        raise
    schedule(source_id)
    return source_detail(source_id)


def stage(source_id, label):
    with connect() as db:
        db.execute(
            "UPDATE sources SET stage=%s,quota_retry_at=NULL WHERE id=%s",
            (label, source_id),
        )


def structure_passages(source_id, passages, folder):
    with connect() as db:
        cached = {
            r["position"]: r
            for r in db.execute(
                "SELECT * FROM analysis_checkpoints WHERE source_id=%s", (source_id,)
            )
        }
    structured = []
    for i, passage in enumerate(passages, 1):
        stage(source_id, f"structure:{i}/{len(passages)}")
        active = providers.current()
        inputs = [
            active.model_dump(exclude={"key", "embedding_key"}),
            passage.locator,
            passage.raw,
        ]
        digest = hashlib.sha256(json.dumps(inputs, ensure_ascii=False).encode())
        if media := passage.clip or passage.visual:
            with (folder / media).open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
        key = digest.hexdigest()
        saved = cached.get(i)
        if saved and saved["input_hash"] == key:
            item = agents.StructuredPassage(title=saved["title"], text=saved["text"])
        else:
            item = agents.structure(passage, folder)
            with connect() as db:
                db.execute(
                    """INSERT INTO analysis_checkpoints
                    (source_id,position,input_hash,title,text) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(source_id,position) DO UPDATE SET input_hash=excluded.input_hash,title=excluded.title,text=excluded.text""",
                    (source_id, i, key, item.title, item.text),
                )
        structured.append((passage, item))
    return structured


def analyze(source):
    source_id = source["id"]
    folder = config.directory(source_id)
    stage(source_id, "extract")
    passages, duration = extract(folder / ("original" + source["extension"]), source["kind"])
    if not passages:
        raise ValueError("Aucun passage à analyser dans ce fichier.")
    structured = structure_passages(source_id, passages, folder)
    stage(source_id, "synthesis")
    summary = agents.summarize(structured, folder)
    with connect() as db:
        db.execute("DELETE FROM passages WHERE source_id=%s", (source_id,))
        for i, (p, item) in enumerate(structured, 1):
            db.execute(
                """INSERT INTO passages
                (id,source_id,position,locator,page,start,"end",raw,title,text,visual,clip)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    f"{source_id}-{i}",
                    source_id,
                    i,
                    p.locator,
                    p.page,
                    p.start,
                    p.end,
                    p.raw,
                    item.title,
                    item.text,
                    p.visual,
                    p.clip,
                ),
            )
        db.execute(
            """UPDATE sources SET summary=%s, duration=%s, engine=%s, status='review',
                   stage='review', error='',revision=revision+1 WHERE id=%s""",
            (summary, duration, providers.current().model or "local", source_id),
        )
        db.execute("DELETE FROM analysis_checkpoints WHERE source_id=%s", (source_id,))


def index_approved(source):
    with connect() as db:
        passages = db.execute(
            "SELECT * FROM passages WHERE source_id=%s ORDER BY position",
            (source["id"],),
        ).fetchall()
    engine = retrieval.index(source, passages)
    with connect() as db:
        db.execute(
            """UPDATE sources SET status='ready',stage='ready',index_engine=%s,error='',
                   revision=revision+1 WHERE id=%s""",
            (engine, source["id"]),
        )


def run(source_id):
    with connect() as db:
        source = db.execute("SELECT * FROM sources WHERE id=%s FOR UPDATE", (source_id,)).fetchone()
    try:
        with connect() as db:
            row = providers.load(db)
        selection = providers.Selection(**(source["job_settings"] or row["preference"]))
        with (
            providers.using(
                providers.resolve(
                    selection,
                    row["credentials"],
                    indexing=source["status"] == "indexing",
                )
            ),
            quota.for_source(source_id),
        ):
            if source["status"] == "processing":
                analyze(source)
            elif source["status"] == "indexing":
                index_approved(source)
    except Exception as exc:
        with connect() as db:
            db.execute(
                "UPDATE sources SET status='error',error=%s,quota_retry_at=NULL,revision=revision+1 WHERE id=%s",
                (friendly_error(exc), source_id),
            )


def schedule(source_id):
    worker.submit(copy_context().run, run, source_id)


def recover():
    with connect() as db:
        ids = db.execute(
            "SELECT id,owner_id FROM source_records WHERE status IN ('processing','indexing') ORDER BY created_at"
        ).fetchall()
    for row in ids:
        token = owner.set(row["owner_id"])
        try:
            schedule(row["id"])
        finally:
            owner.reset(token)


def locked_source(db, source_id, revision):
    source = db.execute("SELECT * FROM sources WHERE id=%s FOR UPDATE", (source_id,)).fetchone()
    if not source:
        raise KeyError(source_id)
    if revision != source["revision"]:
        raise Conflict("Cette source a changé. Rechargez-la avant de continuer.")
    if source["status"] in {"processing", "indexing"}:
        raise Conflict("Attendez la fin du traitement.")
    return source


def rename(source_id, body):
    with connect() as db:
        source = locked_source(db, source_id, body.revision)
        ext = source["extension"]
        name = body.name.strip()
        if name.lower().endswith(ext):
            name = name[: -len(ext)].strip()
        if not name.strip(". ") or any(c in '/\\:*?"<>|' or ord(c) < 32 for c in name):
            raise ValueError("Choisissez un nom de fichier valide.")
        db.execute(
            "UPDATE sources SET name=%s, revision=revision+1 WHERE id=%s",
            (name + ext, source_id),
        )
    return source_detail(source_id)


def remove(source_id, revision):
    with connect() as db:
        source = locked_source(db, source_id, revision)
        folder = config.directory(source_id)
        if folder.is_symlink() or folder.resolve().parent != (config.DATA / "sources").resolve():
            raise ValueError("Dossier de source invalide.")
        db.execute("DELETE FROM passages WHERE source_id=%s", (source_id,))
        db.execute("DELETE FROM sources WHERE id=%s", (source_id,))
        if source["index_engine"] == "gemini":
            retrieval.remove_vectors(source_id)
        if folder.exists():
            shutil.rmtree(folder)


def review(source_id, body):
    with connect() as db:
        source = locked_source(db, source_id, body.revision)
        if body.decision == "reopen":
            failed_index = source["status"] == "error" and source["stage"] == "index"
            if source["status"] not in {"ready", "rejected"} and not failed_index:
                raise Conflict("Cette source ne peut pas être rouverte maintenant.")
            db.execute(
                """UPDATE sources SET status='review',stage='review',reviewed_at=NULL,error='',
                       revision=revision+1 WHERE id=%s""",
                (source_id,),
            )
        else:
            if source["status"] != "review":
                raise Conflict("Seule une source en attente de validation peut être modifiée.")
            if body.removed:
                deleted = db.execute(
                    "DELETE FROM passages WHERE source_id=%s AND id=ANY(%s)",
                    (source_id, body.removed),
                )
                if deleted.rowcount != len(body.removed):
                    raise ValueError("Liste de passages invalide.")
                if not db.execute(
                    "SELECT 1 FROM passages WHERE source_id=%s LIMIT 1", (source_id,)
                ).fetchone():
                    raise ValueError("Conservez au moins un passage ou supprimez la source.")
            for edit in body.passages:
                changed = db.execute(
                    "UPDATE passages SET title=%s,text=%s WHERE id=%s AND source_id=%s",
                    (edit.title.strip(), edit.text.strip(), edit.id, source_id),
                )
                if not changed.rowcount:
                    raise ValueError("Ce passage n’appartient pas à la source.")
            status = {"approve": "indexing", "save": "review", "reject": "rejected"}[body.decision]
            if (
                status == "indexing"
                and db.execute(
                    "SELECT COUNT(*) FROM passages WHERE source_id=%s AND trim(text)=''",
                    (source_id,),
                ).fetchone()["count"]
            ):
                raise ValueError("Complétez le texte des passages vides avant de valider.")
            db.execute(
                """UPDATE sources SET summary=%s,status=%s,stage=%s,reviewed_at=%s,job_settings=%s,
                       revision=revision+1 WHERE id=%s""",
                (
                    body.summary.strip(),
                    status,
                    "index" if status == "indexing" else status,
                    now() if status != "review" else None,
                    providers.snapshot(db),
                    source_id,
                ),
            )
            if body.removed and source["index_engine"] == "gemini":
                # The entire source is hidden until all remaining passages are reindexed.
                retrieval.remove_vectors(source_id)
    if body.decision == "approve":
        schedule(source_id)
    return source_detail(source_id)


def retry(source_id):
    with connect() as db:
        cursor = db.execute(
            """UPDATE sources SET job_settings=%s,status=CASE WHEN stage='index' THEN 'indexing'
                            ELSE 'processing' END,error='',revision=revision+1 WHERE id=%s AND status='error'""",
            (providers.snapshot(db), source_id),
        )
        if not cursor.rowcount:
            raise Conflict("Aucun traitement en échec à relancer pour cette source.")
    schedule(source_id)
    return source_detail(source_id)
