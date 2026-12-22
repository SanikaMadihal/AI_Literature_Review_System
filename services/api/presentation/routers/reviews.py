import os
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List, Optional
from datetime import datetime

from services.api.application.dto.review_dto import ReviewRequest, ReviewResponse
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.worker.tasks.review_task import generate_review_task
from services.api.domain.entities.literature_review import LiteratureReview
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("presentation.routers.reviews")

router = APIRouter(prefix="/reviews", tags=["reviews"])


def get_settings() -> Settings:
    return Settings()


def get_paper_repo(settings: Settings = Depends(get_settings)) -> PostgresPaperRepository:
    db_url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
    return PostgresPaperRepository(db_url)


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate_review(
    request: ReviewRequest,
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo)
) -> dict:
    review_id = uuid4()
    
    # Pre-save literature review in pending state
    pending_review = LiteratureReview(
        id=str(review_id),
        title=request.title or f"Literature Review: {request.query}",
        query=request.query,
        sections={},
        paper_ids=[str(pid) for pid in request.paper_ids] if request.paper_ids else [],
        docx_path=None,
        pdf_path=None,
        status="pending",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    await paper_repo.save_review(pending_review)
    
    # Dispatch Celery background task
    task = generate_review_task.delay(str(review_id), request.model_dump(mode="json"))
    
    return {
        "job_id": task.id,
        "review_id": str(review_id),
        "data": {
            "job_id": task.id,
            "review_id": str(review_id),
            "status": "accepted"
        },
        "meta": {},
        "errors": []
    }


@router.get("/{review_id}", response_model=ReviewResponse)
async def get_review(
    review_id: UUID,
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo)
) -> ReviewResponse:
    review = await paper_repo.get_review(review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
        
    return ReviewResponse(
        id=UUID(review.id),
        title=review.title,
        query=review.query,
        sections=review.sections,
        paper_count=len(review.paper_ids),
        created_at=review.created_at,
        status=review.status,
        docx_path=review.docx_path,
        pdf_path=review.pdf_path
    )


@router.get("", response_model=List[ReviewResponse])
async def list_reviews(
    skip: int = 0,
    limit: int = 10,
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo)
) -> List[ReviewResponse]:
    reviews = await paper_repo.list_reviews(skip=skip, limit=limit)
    return [
        ReviewResponse(
            id=UUID(review.id),
            title=review.title,
            query=review.query,
            sections=review.sections,
            paper_count=len(review.paper_ids),
            created_at=review.created_at,
            status=review.status,
            docx_path=review.docx_path,
            pdf_path=review.pdf_path
        )
        for review in reviews
    ]


@router.delete("/{review_id}")
async def delete_review(
    review_id: UUID,
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo)
) -> dict:
    review = await paper_repo.get_review(review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
        
    for path_str in [review.docx_path, review.pdf_path]:
        if path_str:
            try:
                if os.path.exists(path_str):
                    os.remove(path_str)
            except Exception as e:
                logger.warning("failed_to_delete_file", path=path_str, error=str(e))
                
    success = await paper_repo.delete_review(review_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete review")
        
    return {
        "data": {"deleted": str(review_id)},
        "meta": {},
        "errors": []
    }
