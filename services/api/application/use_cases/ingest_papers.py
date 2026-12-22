from typing import Any


def ingest_papers_use_case(source: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "paper_1",
        "source": source,
        "external_id": payload.get("external_id"),
        "title": payload.get("title"),
        "abstract": payload.get("abstract"),
    }
