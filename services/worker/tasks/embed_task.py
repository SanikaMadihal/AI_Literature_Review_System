import asyncio
from typing import Any

from services.worker.celery_app import app
from shared.logging import get_logger
from shared.config import Settings
from services.api.infrastructure.embeddings.bge_m3_service import BGEM3Service
from services.api.infrastructure.repositories.chroma_vector_repo import ChromaVectorRepository
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository

logger = get_logger("worker.tasks.embed")


def _normalize_database_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://")


def _chunk_text(text: str, chunk_size: int = 512, overlap: int = 64) -> list[dict[str, Any]]:
    tokens = text.split()
    if not tokens:
        return []

    step = max(chunk_size - overlap, 1)
    chunks: list[dict[str, Any]] = []
    chunk_index = 0

    for start in range(0, len(tokens), step):
        window = tokens[start : start + chunk_size]
        if not window:
            break
        chunks.append({"chunk_index": chunk_index, "text": " ".join(window)})
        chunk_index += 1
        if start + chunk_size >= len(tokens):
            break

    return chunks


@app.task(name="worker.tasks.embed_paper")
def embed_paper(paper_id: str) -> dict[str, Any]:
    logger.info("embed.paper.started", paper_id=paper_id)
    settings = Settings()
    repo = PostgresPaperRepository(_normalize_database_url(settings.database_url))
    vector_repo = ChromaVectorRepository(settings)
    paper = asyncio.run(repo.get_by_id(paper_id))

    if paper is None:
        raise ValueError(f"Paper not found: {paper_id}")
    if not paper.full_text:
        raise ValueError(f"Paper {paper_id} does not contain full text")

    chunks = _chunk_text(paper.full_text)
    if not chunks:
        raise ValueError("No text chunks extracted for embedding")

    embedder = BGEM3Service()
    embeddings = embedder.embed_texts([chunk["text"] for chunk in chunks])

    for chunk, embedding in zip(chunks, embeddings):
        chunk["embedding"] = embedding

    asyncio.run(vector_repo.upsert_chunks(paper_id, chunks))
    result = {"paper_id": paper_id, "chunk_count": len(chunks), "status": "completed"}
    logger.info("embed.paper.completed", result=result)
    return result


@app.task(name="worker.tasks.embed_documents")
def embed_documents(document_ids: list[str]) -> dict:
    """Embed multiple documents by delegating to embed_paper per document.

    Errors are captured per-document so that one failure does not prevent
    the remaining documents from being processed.
    """
    from shared.events import PaperEmbedded, event_bus

    logger.info("embed.documents.started", count=len(document_ids))

    succeeded: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []

    settings = Settings()
    repo = PostgresPaperRepository(_normalize_database_url(settings.database_url))
    vector_repo = ChromaVectorRepository(settings)
    embedder = BGEM3Service()

    for doc_id in document_ids:
        try:
            paper = asyncio.run(repo.get_by_id(doc_id))
            if paper is None:
                failed.append({"document_id": doc_id, "error": "Paper not found"})
                continue
            if not paper.full_text:
                failed.append({"document_id": doc_id, "error": "No full text available"})
                continue

            chunks = _chunk_text(paper.full_text)
            if not chunks:
                failed.append({"document_id": doc_id, "error": "No chunks extracted"})
                continue

            embeddings = embedder.embed_texts([chunk["text"] for chunk in chunks])
            for chunk, embedding in zip(chunks, embeddings):
                chunk["embedding"] = embedding

            asyncio.run(vector_repo.upsert_chunks(doc_id, chunks))

            succeeded.append({"document_id": doc_id, "chunk_count": len(chunks)})

            # Publish domain event for each successfully embedded document
            event_bus.publish(
                PaperEmbedded(paper_id=doc_id, chunk_count=len(chunks))
            )
        except Exception as exc:
            logger.error("embed.document.failed", document_id=doc_id, error=str(exc))
            failed.append({"document_id": doc_id, "error": str(exc)})

    result = {
        "total": len(document_ids),
        "succeeded": len(succeeded),
        "failed": len(failed),
        "details": succeeded,
        "errors": failed,
        "status": "completed",
    }
    logger.info("embed.documents.completed", result=result)
    return result
