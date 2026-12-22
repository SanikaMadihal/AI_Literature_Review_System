from __future__ import annotations
import pytest
from unittest.mock import AsyncMock, MagicMock
from services.api.domain.entities.paper import Paper
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from shared.config import Settings

pytestmark = pytest.mark.asyncio


async def _get_repo() -> PostgresPaperRepository:
    settings = Settings()
    db_url = str(settings.test_database_url).replace("postgresql+psycopg://", "postgresql://")
    repo = PostgresPaperRepository(db_url)
    await repo.connect()
    return repo


async def test_pdf_upload_flow(integration_client, monkeypatch) -> None:
    # 1. Setup mock paper return
    mock_paper = Paper(
        id="pdf-paper-123",
        source="pdf_upload",
        external_id="pdf-ext-123",
        title="Deep Learning and Transformers",
        abstract="Transformers have revolutionized natural language processing.",
        year=2026,
        venue="ArXiv",
        doi="10.1000/pdf123",
        url="http://example.com/transformer.pdf",
        pdf_path="/tmp/transformer.pdf",
        full_text="This is full text of the paper."
    )
    
    # Mock GROBID PDF parser return value
    monkeypatch.setattr(
        "services.api.infrastructure.parsers.grobid_parser.GROBIDParser.parse_pdf",
        AsyncMock(return_value=mock_paper)
    )
    
    # 2. Call PDF upload endpoint
    response = await integration_client.post(
        "/api/v1/papers/upload",
        files={"file": ("transformer.pdf", b"%PDF-1.4...", "application/pdf")}
    )
    
    assert response.status_code == 202
    data = response.json()
    assert data["data"]["status"] == "accepted"
    
    # 3. Verify in repository
    repo = await _get_repo()
    saved_paper = await repo.get_by_id("pdf-paper-123")
    await repo.close()
    
    assert saved_paper is not None
    assert saved_paper.title == "Deep Learning and Transformers"
    assert saved_paper.source == "pdf_upload"


async def test_fetch_openalex_flow(integration_client, monkeypatch) -> None:
    # 1. Setup mock paper return
    mock_paper = Paper(
        id="openalex-paper-123",
        source="openalex",
        external_id="https://openalex.org/W123",
        title="OpenAlex Discovery Paper",
        abstract="Abstract of OpenAlex paper.",
        year=2026,
        venue="Nature",
        doi="10.1000/oa123",
        url="https://doi.org/10.1000/oa123",
        pdf_path=None,
        full_text="Full text of OpenAlex paper."
    )
    
    # Mock OpenAlex fetch_by_doi
    monkeypatch.setattr(
        "services.api.infrastructure.datasets.openalex_client.OpenAlexClient.fetch_by_doi",
        AsyncMock(return_value=mock_paper)
    )
    
    # 2. Call Fetch OpenAlex endpoint
    response = await integration_client.post(
        "/api/v1/papers/fetch/openalex",
        json={"doi": "10.1000/oa123"}
    )
    
    assert response.status_code == 202
    data = response.json()
    assert data["data"]["status"] == "accepted"
    
    # 3. Verify database state
    repo = await _get_repo()
    saved_paper = await repo.get_by_id("openalex-paper-123")
    await repo.close()
    
    assert saved_paper is not None
    assert saved_paper.title == "OpenAlex Discovery Paper"
    assert saved_paper.doi == "10.1000/oa123"


async def test_fetch_arxiv_flow(integration_client, monkeypatch) -> None:
    # 1. Setup mock paper return
    mock_paper = Paper(
        id="arxiv-paper-123",
        source="arxiv",
        external_id="2101.00001",
        title="arXiv Research Paper",
        abstract="Abstract of arXiv paper.",
        year=2021,
        venue="ArXiv",
        doi=None,
        url="https://arxiv.org/abs/2101.00001",
        pdf_path=None,
        full_text="Full text of arXiv paper."
    )
    
    # Mock ArXivClient fetch_by_id
    monkeypatch.setattr(
        "services.api.infrastructure.datasets.arxiv_client.ArXivClient.fetch_by_id",
        AsyncMock(return_value=mock_paper)
    )
    
    # 2. Call Fetch arXiv endpoint
    response = await integration_client.post(
        "/api/v1/papers/fetch/arxiv",
        json={"arxiv_id": "2101.00001"}
    )
    
    assert response.status_code == 202
    data = response.json()
    assert data["data"]["status"] == "accepted"
    
    # 3. Verify database state
    repo = await _get_repo()
    saved_paper = await repo.get_by_id("arxiv-paper-123")
    await repo.close()
    
    assert saved_paper is not None
    assert saved_paper.title == "arXiv Research Paper"
    assert saved_paper.source == "arxiv"
