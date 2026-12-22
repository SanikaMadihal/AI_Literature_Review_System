from pathlib import Path
from typing import Any

from services.worker.celery_app import app
from services.worker.tasks.embed_task import embed_documents
from services.worker.tasks.analysis_task import build_citation_graph, understand_paper_task
from services.api.domain.entities.paper import Paper
from services.api.infrastructure.parsers.grobid_parser import GROBIDParser
from services.api.infrastructure.parsers.pymupdf_parser import PyMuPDFParser
from services.api.infrastructure.datasets.openalex_client import OpenAlexClient
from services.api.infrastructure.datasets.arxiv_client import ArXivClient
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from shared.config import Settings
from shared.logging import get_logger
from shared.utils import run_async

logger = get_logger("worker.tasks.ingest")


def _normalize_database_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://")


def _load_paper_from_openalex(payload: dict[str, Any]) -> Paper:
    client = OpenAlexClient()
    if doi := payload.get("doi") or payload.get("external_id"):
        paper = run_async(client.fetch_by_doi(doi))
    else:
        query = payload.get("query", "")
        papers = run_async(client.search_works(query, per_page=1))
        paper = papers[0] if papers else None
    run_async(client.close())
    if paper is None:
        raise ValueError("OpenAlex lookup returned no paper")
    return paper


def _load_paper_from_arxiv(payload: dict[str, Any]) -> Paper:
    client = ArXivClient()
    arxiv_id = payload.get("arxiv_id") or payload.get("external_id") or payload.get("query")
    if not arxiv_id:
        raise ValueError("arXiv identifier is required")
    paper = run_async(client.fetch_by_id(arxiv_id))
    run_async(client.close())
    if paper is None:
        raise ValueError("arXiv lookup returned no paper")
    return paper


def _load_paper_from_pdf(pdf_path: str) -> Paper:
    settings = Settings()
    grobid_parser = GROBIDParser(settings.grobid_url)
    try:
        return run_async(grobid_parser.parse_pdf(pdf_path))
    except Exception as primary_error:
        logger.warning("grobid.fallback", error=str(primary_error))
        fallback = PyMuPDFParser()
        return run_async(fallback.parse_pdf(pdf_path))


@app.task(name="worker.tasks.ingest_papers")
def ingest_papers(source: str, payload: dict[str, Any]) -> dict[str, Any]:
    logger.info("ingest.papers.started", source=source, payload=payload)
    settings = Settings()
    repo = PostgresPaperRepository(_normalize_database_url(settings.database_url))

    if source == "pdf_upload":
        pdf_path = payload.get("file_path")
        if not pdf_path or not Path(pdf_path).exists():
            raise ValueError("file_path must be provided and point to an existing PDF")
        paper = _load_paper_from_pdf(pdf_path)
    elif source == "openalex":
        paper = _load_paper_from_openalex(payload)
    elif source == "arxiv":
        paper = _load_paper_from_arxiv(payload)
    else:
        raise ValueError(f"Unsupported ingest source: {source}")

    saved = run_async(repo.save(paper))
    embed_documents.delay([saved.id])
    build_citation_graph.delay(saved.id)
    understand_paper_task.delay(saved.id)
    result = {"paper_id": saved.id, "source": source, "status": "completed"}
    logger.info("ingest.papers.completed", result=result)
    return result
