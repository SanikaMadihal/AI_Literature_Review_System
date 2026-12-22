import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4, UUID
from datetime import datetime

from services.api.main import app
from services.api.presentation.routers.reviews import get_paper_repo
from services.api.domain.entities.literature_review import LiteratureReview


@pytest.fixture
def mock_paper_repo():
    repo = MagicMock()
    repo.connect = AsyncMock()
    repo.save_review = AsyncMock()
    repo.get_review = AsyncMock()
    repo.list_reviews = AsyncMock()
    repo.delete_review = AsyncMock()
    repo.update_review_status = AsyncMock()
    repo.get_research_gaps = AsyncMock()
    return repo


def test_generate_review_endpoint(client, mock_paper_repo, monkeypatch):
    app.dependency_overrides[get_paper_repo] = lambda: mock_paper_repo
    
    mock_task = MagicMock()
    mock_task.id = "task-12345"
    
    from services.worker.tasks import review_task
    monkeypatch.setattr(review_task.generate_review_task, "delay", lambda *args, **kwargs: mock_task)
    
    review_id = str(uuid4())
    mock_paper_repo.save_review.return_value = LiteratureReview(
        id=review_id,
        title="Literature Review: AI Agent",
        query="AI Agent",
        sections={},
        paper_ids=[],
        status="pending",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    response = client.post("/api/v1/reviews/generate", json={
        "query": "AI Agent",
        "sections": ["introduction", "conclusion"]
    })
    
    assert response.status_code == 202
    data = response.json()
    assert "job_id" in data
    assert "review_id" in data
    assert data["job_id"] == "task-12345"
    
    app.dependency_overrides.clear()


def test_get_review_endpoint(client, mock_paper_repo):
    app.dependency_overrides[get_paper_repo] = lambda: mock_paper_repo
    
    review_id = uuid4()
    mock_paper_repo.get_review.return_value = LiteratureReview(
        id=str(review_id),
        title="Literature Review: AI Agent",
        query="AI Agent",
        sections={"introduction": "Intro content"},
        paper_ids=["paper-1"],
        status="completed",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    response = client.get(f"/api/v1/reviews/{review_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(review_id)
    assert data["title"] == "Literature Review: AI Agent"
    assert data["sections"]["introduction"] == "Intro content"
    assert data["paper_count"] == 1
    
    mock_paper_repo.get_review.return_value = None
    response = client.get(f"/api/v1/reviews/{uuid4()}")
    assert response.status_code == 404
    
    app.dependency_overrides.clear()


def test_list_reviews_endpoint(client, mock_paper_repo):
    app.dependency_overrides[get_paper_repo] = lambda: mock_paper_repo
    
    review_id = uuid4()
    mock_paper_repo.list_reviews.return_value = [
        LiteratureReview(
            id=str(review_id),
            title="Literature Review: AI Agent",
            query="AI Agent",
            sections={},
            paper_ids=[],
            status="completed",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
    ]
    
    response = client.get("/api/v1/reviews")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == str(review_id)
    
    app.dependency_overrides.clear()


def test_delete_review_endpoint(client, mock_paper_repo):
    app.dependency_overrides[get_paper_repo] = lambda: mock_paper_repo
    
    review_id = uuid4()
    mock_paper_repo.get_review.return_value = LiteratureReview(
        id=str(review_id),
        title="Literature Review: AI Agent",
        query="AI Agent",
        sections={},
        paper_ids=[],
        status="completed",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    mock_paper_repo.delete_review.return_value = True
    
    response = client.delete(f"/api/v1/reviews/{review_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["data"]["deleted"] == str(review_id)
    
    app.dependency_overrides.clear()
