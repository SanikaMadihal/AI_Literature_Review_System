from __future__ import annotations
import os
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.api.infrastructure.exporters.docx_exporter import DOCXExporter
from services.api.infrastructure.exporters.pdf_exporter import PDFExporter
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("presentation.routers.exports")

router = APIRouter(prefix="/exports", tags=["exports"])


def get_settings() -> Settings:
    return Settings()


def get_paper_repo(settings: Settings = Depends(get_settings)) -> PostgresPaperRepository:
    db_url = str(settings.database_url).replace("postgresql+psycopg://", "postgresql://")
    return PostgresPaperRepository(db_url)


@router.get("/{review_id}/docx")
async def download_docx(
    review_id: UUID,
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo),
    settings: Settings = Depends(get_settings)
) -> FileResponse:
    logger.info("download_docx.started", review_id=review_id)
    review = await paper_repo.get_review(review_id)
    if not review:
        logger.warning("download_docx.not_found", review_id=review_id)
        raise HTTPException(status_code=404, detail="Review not found")
        
    docx_path = review.docx_path
    if not docx_path or not os.path.exists(docx_path):
        logger.info("download_docx.generating", review_id=review_id)
        exporter = DOCXExporter(settings)
        docx_path = await exporter.export(review)
        review.docx_path = docx_path
        await paper_repo.save_review(review)
        
    filename = f"{review.id}.docx"
    return FileResponse(
        path=docx_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename
    )


@router.get("/{review_id}/pdf")
async def download_pdf(
    review_id: UUID,
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo),
    settings: Settings = Depends(get_settings)
) -> FileResponse:
    logger.info("download_pdf.started", review_id=review_id)
    review = await paper_repo.get_review(review_id)
    if not review:
        logger.warning("download_pdf.not_found", review_id=review_id)
        raise HTTPException(status_code=404, detail="Review not found")
        
    pdf_path = review.pdf_path
    if not pdf_path or not os.path.exists(pdf_path):
        logger.info("download_pdf.generating", review_id=review_id)
        exporter = PDFExporter(settings)
        pdf_path = await exporter.export(review)
        review.pdf_path = pdf_path
        await paper_repo.save_review(review)
        
    filename = f"{review.id}.pdf"
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=filename
    )
