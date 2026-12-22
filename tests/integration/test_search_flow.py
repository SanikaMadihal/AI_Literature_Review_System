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


async def test_semantic_search_flow(integration_client, monkeypatch) -> None:
    # 1. Mock ChromaVectorRepository query_similar to return ranked semantic matches
    mock_matches = [
        {
            "paper_id": "semantic-paper-123",
            "chunk_index": 0,
            "text": "Deep Learning models achieve state-of-the-art results.",
            "score": 0.85,
            "metadata": {"title": "DL State of the Art", "year": 2026, "venue": "NeurIPS"}
        }
    ]
    
    # Locate the active Chroma mock from conftest / monkeypatch
    mock_chroma = MagicMock()
    mock_chroma.query_similar = AsyncMock(return_value=mock_matches)
    monkeypatch.setattr(
        "services.api.presentation.routers.search.ChromaVectorRepository",
        lambda *args, **kwargs: mock_chroma
    )

    # 2. Call semantic search endpoint
    response = await integration_client.post(
        "/api/v1/search/semantic",
        json={"query": "deep learning state of the art", "top_k": 5}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["paper_id"] == "semantic-paper-123"
    assert data["data"][0]["score"] == 0.85
    assert data["data"][0]["metadata"]["title"] == "DL State of the Art"


async def test_keyword_search_flow(integration_client) -> None:
    # 1. Insert a paper into SQLite test DB to search via keyword
    repo = await _get_repo()
    paper = Paper(
        id="key-paper-999",
        source="test",
        external_id="key-ext-999",
        title="Attention Mechanism Explored",
        abstract="This paper explores self-attention mechanisms in Transformer networks.",
        year=2017,
        venue="NeurIPS"
    )
    await repo.save(paper)
    await repo.close()

    # 2. Call keyword search endpoint
    response = await integration_client.post(
        "/api/v1/search/keyword",
        json={"query": "self-attention", "limit": 10}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["paper_id"] == "key-paper-999"
    assert "self-attention" in data["data"][0]["text"].lower()


async def test_hybrid_search_flow_blending(integration_client, monkeypatch) -> None:
    # 1. Setup DB paper with same ID as semantic mock so they blend
    repo = await _get_repo()
    paper = Paper(
        id="blend-paper-123",
        source="test",
        external_id="blend-ext-123",
        title="Hybrid Neural Model",
        abstract="A unified neural model combining logic rules.",
        year=2026,
        venue="ICML"
    )
    await repo.save(paper)
    await repo.close()

    # 2. Mock ChromaVectorRepository query_similar to return semantic match
    mock_matches = [
        {
            "paper_id": "blend-paper-123",
            "chunk_index": 0,
            "text": "Semantic model text chunk",
            "score": 0.8,
            "metadata": {"title": "Hybrid Neural Model"}
        }
    ]
    mock_chroma = MagicMock()
    mock_chroma.query_similar = AsyncMock(return_value=mock_matches)
    monkeypatch.setattr(
        "services.api.presentation.routers.search.ChromaVectorRepository",
        lambda *args, **kwargs: mock_chroma
    )

    # 3. Call hybrid search with alpha = 0.5
    # Formula in router.py:
    # combined[key].score = (semantic_score * alpha) + (keyword_score * (1.0 - alpha))
    # here: (0.8 * 0.5) + (1.0 * 0.5) = 0.4 + 0.5 = 0.9
    response = await integration_client.post(
        "/api/v1/search/hybrid",
        json={"query": "unified neural model", "top_k": 5, "alpha": 0.5}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["paper_id"] == "blend-paper-123"
    assert abs(data["data"][0]["score"] - 0.9) < 1e-5


async def test_hybrid_search_alpha_0_pure_keyword(integration_client, monkeypatch) -> None:
    # 1. Setup DB paper
    repo = await _get_repo()
    paper = Paper(
        id="blend-paper-123",
        source="test",
        external_id="blend-ext-123",
        title="Hybrid Neural Model",
        abstract="A unified neural model combining logic rules.",
        year=2026,
        venue="ICML"
    )
    await repo.save(paper)
    await repo.close()

    # 2. Mock ChromaVectorRepository to return a semantic match (score = 0.8)
    mock_matches = [
        {
            "paper_id": "blend-paper-123",
            "chunk_index": 0,
            "text": "Semantic model text chunk",
            "score": 0.8,
            "metadata": {"title": "Hybrid Neural Model"}
        }
    ]
    mock_chroma = MagicMock()
    mock_chroma.query_similar = AsyncMock(return_value=mock_matches)
    monkeypatch.setattr(
        "services.api.presentation.routers.search.ChromaVectorRepository",
        lambda *args, **kwargs: mock_chroma
    )

    # 3. Call hybrid search with alpha = 0.0 (pure keyword)
    # Expected score: 1.0 * (1.0 - 0.0) = 1.0
    response = await integration_client.post(
        "/api/v1/search/hybrid",
        json={"query": "unified neural model", "top_k": 5, "alpha": 0.0}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["paper_id"] == "blend-paper-123"
    assert data["data"][0]["score"] == 1.0


async def test_hybrid_search_alpha_1_pure_semantic(integration_client, monkeypatch) -> None:
    # 1. Setup DB paper
    repo = await _get_repo()
    paper = Paper(
        id="blend-paper-123",
        source="test",
        external_id="blend-ext-123",
        title="Hybrid Neural Model",
        abstract="A unified neural model combining logic rules.",
        year=2026,
        venue="ICML"
    )
    await repo.save(paper)
    await repo.close()

    # 2. Mock ChromaVectorRepository to return a semantic match (score = 0.8)
    mock_matches = [
        {
            "paper_id": "blend-paper-123",
            "chunk_index": 0,
            "text": "Semantic model text chunk",
            "score": 0.8,
            "metadata": {"title": "Hybrid Neural Model"}
        }
    ]
    mock_chroma = MagicMock()
    mock_chroma.query_similar = AsyncMock(return_value=mock_matches)
    monkeypatch.setattr(
        "services.api.presentation.routers.search.ChromaVectorRepository",
        lambda *args, **kwargs: mock_chroma
    )

    # 3. Call hybrid search with alpha = 1.0 (pure semantic)
    # Expected score: 0.8 * 1.0 = 0.8
    response = await integration_client.post(
        "/api/v1/search/hybrid",
        json={"query": "unified neural model", "top_k": 5, "alpha": 1.0}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["paper_id"] == "blend-paper-123"
    assert data["data"][0]["score"] == 0.8
