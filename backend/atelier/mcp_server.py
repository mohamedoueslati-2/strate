from typing import Any

from mcp.server.fastmcp import FastMCP

from . import config, db, retrieval

mcp = FastMCP("Strate", stateless_http=True, json_response=True, streamable_http_path="/")


@mcp.tool()
def list_sources() -> list[dict[str, Any]]:
    """Liste les sources validées et leur synthèse révisée."""
    return [
        {k: s[k] for k in ("id", "name", "kind", "summary", "passage_count")}
        for s in db.list_sources()
        if s["status"] == "ready"
    ]


@mcp.tool()
def search_passages(question: str, source_id: str | None = None) -> list[dict[str, Any]]:
    """Retrouve les passages validés avec leur page, section, diapositive ou horodatage."""
    return retrieval.search(question.strip()[:4000], source_id=source_id)


@mcp.tool()
def ask_sources(question: str, source_id: str | None = None) -> dict[str, Any]:
    """Répond à une question à partir des sources validées, avec des citations numérotées."""
    return retrieval.ask(question.strip()[:4000], source_id)


@mcp.tool()
def read_passage(source_id: str, position: int) -> dict[str, Any]:
    """Lit un passage validé et fournit le lien vers le fichier original."""
    item = db.source_detail(source_id)
    if item and item["status"] == "ready":
        for p in item["passages"]:
            if p["position"] == position:
                fragment = f"#page={p['page']}" if item["kind"] == "pdf" else ""
                if p["start"] is not None:
                    fragment = f"#t={p['start']}"
                return {
                    "source_id": source_id,
                    "position": position,
                    "name": item["name"],
                    "locator": p["locator"],
                    "text": p["text"],
                    "original_url": f"{config.API_URL}/api/sources/{source_id}/file{fragment}",
                }
    raise ValueError("Passage validé introuvable.")
