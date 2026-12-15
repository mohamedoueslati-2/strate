import math
import re

import lancedb
import pyarrow as pa
from google import genai
from google.genai import types

from . import agents, config, providers, quota
from .db import connect

DIMENSIONS = 768
TABLE = "gemini_embedding_2_768"
STOP = set(
    "a à au aux ce ces comment dans de des du en est et la le les l d qu que quel quelle quelles quels qui sur un une the is of what are".split()
)


def client(key):
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(
            timeout=90000, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )


def vectors():
    db = lancedb.connect(str(config.DATA / "lance"))
    schema = pa.schema(
        [
            ("passage_id", pa.string()),
            ("source_id", pa.string()),
            ("vector", pa.list_(pa.float32(), DIMENSIONS)),
        ]
    )
    return db.create_table(TABLE, schema=schema, exist_ok=True)


def verify_embedding_key(key):
    with client(key) as google:
        _embed(google, "Vérification de la clé personnelle Gemini.")


def embed(text, media=None):
    key = providers.current().embedding_key.get_secret_value()
    if not key:
        raise ValueError("Clé personnelle Gemini manquante.")
    with client(key) as google:
        return _embed(google, text, media)


def _embed(google, text, media=None):
    parts = [types.Part.from_text(text=text)]
    if media:
        mime = "video/mp4" if media.suffix == ".mp4" else "image/jpeg"
        parts.append(types.Part.from_bytes(data=media.read_bytes(), mime_type=mime))
    result = quota.request(
        config.EMBEDDING_MODEL,
        lambda: google.models.embed_content(
            model=config.EMBEDDING_MODEL,
            contents=types.Content(parts=parts),
            config=types.EmbedContentConfig(output_dimensionality=DIMENSIONS),
        ),
    )
    vector = result.embeddings[0].values if result.embeddings else []
    if not vector or len(vector) != DIMENSIONS or not all(math.isfinite(x) for x in vector):
        raise ValueError("Gemini a renvoyé un vecteur incomplet. Relancez l’indexation.")
    return vector


def remove_vectors(source_id):
    escaped = source_id.replace("'", "''")
    vectors().delete(f"source_id = '{escaped}'")


def index(source, passages):
    if config.MODE == "local":
        return "local"
    folder = config.directory(source["id"])
    rows = []
    for p in passages:
        media = p["clip"] or p["visual"]
        text = f"{source['name']} · {p['title']}\n{p['text']}"
        vector = embed(
            text if media else f"title: {p['title']} | text: {p['text']}",
            folder / media if media else None,
        )
        rows.append({"passage_id": p["id"], "source_id": source["id"], "vector": vector})
    vectors().merge_insert(
        "passage_id"
    ).when_matched_update_all().when_not_matched_insert_all().execute(rows)
    return "gemini"


def search(question, limit=5, source_id=None):
    with connect() as db:
        sources = db.execute(
            """SELECT id, index_engine FROM sources WHERE status='ready'
                             AND (%s::text IS NULL OR id=%s)""",
            (source_id, source_id),
        ).fetchall()
        if not sources:
            return []
        words = [w for w in re.findall(r"[^\W_]+", question.lower()) if w not in STOP][:32]
        lexical_ids = []
        if words:
            pattern = " | ".join(dict.fromkeys(words))
            lexical_ids = [
                row["id"]
                for row in db.execute(
                    """
                SELECT p.id FROM passages p JOIN sources s ON s.id=p.source_id,
                  to_tsquery('french', %s) AS query
                WHERE s.status='ready' AND (%s::text IS NULL OR s.id=%s)
                AND to_tsvector('french',p.title || ' ' || p.text) @@ query
                ORDER BY ts_rank(to_tsvector('french',p.title || ' ' || p.text),query) DESC, p.position
                LIMIT %s""",
                    (pattern, source_id, source_id, limit * 3),
                )
            ]
        vector_ids = []
        approved = [r["id"] for r in sources if r["index_engine"] == "gemini"]
        if config.MODE != "local" and approved:
            # IDs originate from our UUID column, never from a user-supplied filter expression.
            where = "source_id IN (" + ",".join(f"'{identifier}'" for identifier in approved) + ")"
            vector = embed(f"task: question answering | query: {question}")
            results = (
                vectors()
                .search(vector)
                .distance_type("cosine")
                .where(where, prefilter=True)
                .select(["passage_id", "_distance"])
                .limit(limit * 3)
                .to_list()
            )
            vector_ids = [r["passage_id"] for r in results]
        scores = {}
        for ordered in (vector_ids, lexical_ids):
            for rank, pid in enumerate(ordered):
                scores[pid] = scores.get(pid, 0) + 1 / (30 + rank)
        hits = []
        for pid in sorted(scores, key=scores.get, reverse=True)[:limit]:
            row = db.execute(
                """
                SELECT p.id, p.source_id, p.position, p.title, p.text, p.locator, p.page, p.start,
                       p."end", s.name, s.kind FROM passages p JOIN sources s ON s.id=p.source_id
                WHERE p.id=%s AND s.status='ready'
            """,
                (pid,),
            ).fetchone()
            if row:
                hit = dict(row)
                fragment = f"#t={hit['start']}" if hit["start"] is not None else ""
                if hit["kind"] == "pdf":
                    fragment = f"#page={hit['page']}"
                hit["original_url"] = (
                    f"{config.API_URL}/api/sources/{hit['source_id']}/file{fragment}"
                )
                hits.append(hit)
        return hits


def ask(question, source_id=None):
    with providers.using(providers.current()):
        return _answer(question, source_id)


def _answer(question, source_id):
    active = providers.current()
    hits = search(question, source_id=source_id)
    claims = []
    if hits and active.provider != "local":
        answer = agents.answer(question, hits)
        for claim in answer.claims:
            refs = list(dict.fromkeys(claim.references))
            if refs and all(1 <= n <= len(hits) for n in refs):
                claims.append({"text": claim.text, "references": refs})
    elif hits:
        claims = [{"text": h["text"][:800], "references": [i]} for i, h in enumerate(hits[:3], 1)]
    used = sorted({n for claim in claims for n in claim["references"]})
    return {
        "mode": active.provider,
        "model": active.model,
        "claims": claims,
        "citations": [{"number": n, **hits[n - 1]} for n in used],
    }
