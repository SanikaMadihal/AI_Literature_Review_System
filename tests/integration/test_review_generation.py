from __future__ import annotations
import os
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from services.api.domain.entities.paper import Paper
from services.api.application.dto.review_dto import ReviewRequest
from services.api.application.use_cases.generate_review import GenerateLiteratureReviewUseCase
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository

from services.worker.tasks.review_task import export_review_task
from shared.config import Settings

pytestmark = pytest.mark.asyncio


async def _get_repo() -> PostgresPaperRepository:
    settings = Settings()
    db_url = str(settings.test_database_url).replace("postgresql+psycopg://", "postgresql://")
    repo = PostgresPaperRepository(db_url)
    await repo.connect()
    return repo


async def test_review_generation_and_export_flow(tmp_path, monkeypatch) -> None:
    # 1. Configure export_dir settings dynamically to use pytest's tmp_path
    settings = Settings()
    settings.export_dir = tmp_path
    monkeypatch.setattr("services.worker.tasks.review_task.Settings", lambda *a, **k: settings)

    # 2. Setup mock LLM generator responses to simulate quality checks and self-healing
    calls = []
    
    async def mock_generate(prompt: str, system: str | None = None) -> str:
        calls.append(prompt)
        
        # Peer review quality check prompt
        if "peer reviewer verifying" in prompt:
            return "FAIL: The [introduction] section is too brief and lacks details."
            
        # Regeneration prompt
        elif "previous draft, the peer reviewer noted the following issue" in prompt:
            return "Refined Introduction Section Content (Self-Healed)"
            
        # Standard section generation
        else:
            for sec in ["conclusion", "research_gaps", "trend_analysis", "thematic_analysis", "key_findings", "methodology_comparison", "introduction"]:
                if sec in prompt or sec.replace("_", " ") in prompt:
                    return f"Content of {sec} section."
            return "General default section content."

    mock_llm = MagicMock()
    mock_llm.generate = AsyncMock(side_effect=mock_generate)
    mock_llm.embed = AsyncMock(return_value=[0.1] * 384)
    monkeypatch.setattr(
        "services.api.infrastructure.llm.ollama_service.OllamaService",
        lambda *args, **kwargs: mock_llm
    )

    # 3. Initialize repository and use case
    repo = await _get_repo()
    
    # Pre-seed a paper in DB for reference lookup during exporter run
    paper = Paper(
        id="00000000-0000-0000-0000-000000000111",
        source="test",
        external_id="ref-ext-111",
        title="Attention is All You Need",
        abstract="Transformers abstract",
        year=2017,
        venue="NeurIPS",
        doi="10.1000/attention111"
    )
    await repo.save(paper)

    # Instantiate mock vector and graph repositories
    mock_vector = MagicMock()
    mock_vector.query_similar = AsyncMock(return_value=[
        {"paper_id": "00000000-0000-0000-0000-000000000111", "text": "Deep Learning chunk text", "score": 0.9}
    ])
    
    mock_graph = MagicMock()
    mock_graph.get_citation_subgraph = AsyncMock(return_value={"nodes": [], "edges": []})
    mock_graph.run_pagerank = AsyncMock(return_value=[])

    from services.api.infrastructure.analytics.bertopic_service import BERTopicService
    mock_bertopic = MagicMock()
    mock_bertopic.get_topic_info.return_value = []

    use_case = GenerateLiteratureReviewUseCase(
        vector_repo=mock_vector,
        graph_repo=mock_graph,
        llm_service=mock_llm,
        postgres_repo=repo,
        bertopic_service=mock_bertopic
    )

    # 4. Execute Review Generation
    review_id = uuid4()
    request = ReviewRequest(
        review_id=review_id,
        title="Transformer Literature Review",
        query="Self-Attention Networks",
        sections=[
            "introduction",
            "methodology_comparison",
            "key_findings",
            "thematic_analysis",
            "trend_analysis",
            "research_gaps",
            "conclusion"
        ],
        paper_ids=["00000000-0000-0000-0000-000000000111"]
    )

    review = await use_case.execute(request)
    
    # 5. Verify Quality Self-Healing and Generation Output
    assert review is not None
    assert review.status == "completed"
    assert review.sections["introduction"] == "Refined Introduction Section Content (Self-Healed)"
    assert review.sections["conclusion"] == "Content of conclusion section."
    assert len(review.sections) == 7
    
    # Verify review persisted correctly in DB
    db_review = await repo.get_review(review_id)
    assert db_review is not None
    assert db_review.title == "Transformer Literature Review"
    
    # 6. Execute Export Background Task
    export_res = export_review_task(str(review_id))
    assert export_res["status"] == "success"

    # 7. Verify Document Creation in tmp_path
    docx_file = tmp_path / f"{review_id}.docx"
    pdf_file = tmp_path / f"{review_id}.pdf"

    assert docx_file.exists()
    assert pdf_file.exists()
    assert docx_file.stat().st_size > 0
    assert pdf_file.stat().st_size > 0
    
    await repo.close()
