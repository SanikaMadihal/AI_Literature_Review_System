from __future__ import annotations
import os
from pathlib import Path
from uuid import UUID

from services.worker.celery_app import app
from services.api.application.dto.review_dto import ReviewRequest
from services.api.application.use_cases.generate_review import GenerateLiteratureReviewUseCase
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.api.infrastructure.repositories.chroma_vector_repo import ChromaVectorRepository
from services.api.infrastructure.repositories.neo4j_graph_repo import Neo4jGraphRepository
from services.api.infrastructure.llm.ollama_service import OllamaService
from services.api.infrastructure.analytics.bertopic_service import BERTopicService
from services.api.infrastructure.exporters.docx_exporter import DOCXExporter
from services.api.infrastructure.exporters.pdf_exporter import PDFExporter
from shared.config import Settings
from shared.logging import get_logger
from shared.utils import run_async

logger = get_logger("worker.tasks.review")

def _normalize_database_url(database_url: str | PostgresDsn) -> str:
    return str(database_url).replace("postgresql+psycopg://", "postgresql://")

@app.task(name="worker.tasks.generate_review_task")
def generate_review_task(review_id: str, request_dict: dict) -> dict:
    logger.info("generate_review_task.started", review_id=review_id)
    settings = Settings()
    db_url = _normalize_database_url(settings.database_url)
    
    postgres_repo = PostgresPaperRepository(db_url)
    
    async def run():
        try:
            # 1. Deserialize request
            request = ReviewRequest(**request_dict)
            # Ensure review_id is passed down to the use case to avoid double saving/mismatched IDs
            request.review_id = UUID(review_id)
            
            # 2. Instantiate dependencies for use case
            vector_repo = ChromaVectorRepository(settings)
            graph_repo = Neo4jGraphRepository(settings)
            llm_service = OllamaService(settings)
            bertopic_service = BERTopicService(settings)
            
            use_case = GenerateLiteratureReviewUseCase(
                vector_repo=vector_repo,
                graph_repo=graph_repo,
                llm_service=llm_service,
                postgres_repo=postgres_repo,
                bertopic_service=bertopic_service
            )
            
            # 3. Update status in postgres to 'processing'
            await postgres_repo.connect()
            await postgres_repo.update_review_status(UUID(review_id), "processing")
            
            # 4. Run execute
            review = await use_case.execute(request)
            
            # 5. Update status to 'completed'
            await postgres_repo.update_review_status(UUID(review_id), "completed")
            
            # 6. Dispatch export task
            export_review_task.delay(review_id)
            
            return {"review_id": review_id, "status": "completed"}
            
        except Exception as err:
            logger.error("generate_review_task.failed", review_id=review_id, error=str(err))
            try:
                await postgres_repo.connect()
                await postgres_repo.update_review_status(UUID(review_id), "failed")
            except Exception as db_err:
                logger.error("generate_review_task.db_update_failed", review_id=review_id, error=str(db_err))
            return {"review_id": review_id, "status": "failed", "error": str(err)}
            
    return run_async(run())


@app.task(name="worker.tasks.export_review_task")
def export_review_task(review_id: str) -> dict:
    logger.info("export_review_task.started", review_id=review_id)
    settings = Settings()
    db_url = _normalize_database_url(settings.database_url)
    postgres_repo = PostgresPaperRepository(db_url)
    
    async def run():
        try:
            await postgres_repo.connect()
            review = await postgres_repo.get_review(UUID(review_id))
            if not review:
                logger.error("export_review_task.review_not_found", review_id=review_id)
                return {"review_id": review_id, "status": "failed", "error": "Review not found"}
            
            # Instantiate DOCX and PDF Exporters
            docx_exporter = DOCXExporter(settings)
            pdf_exporter = PDFExporter(settings)
            
            # Call both export methods
            docx_path = await docx_exporter.export(review)
            pdf_path = await pdf_exporter.export(review)
            
            review.docx_path = docx_path
            review.pdf_path = pdf_path
            
            await postgres_repo.save_review(review)
            
            # Log file sizes on completion
            docx_size = os.path.getsize(docx_path) if os.path.exists(docx_path) else 0
            pdf_size = os.path.getsize(pdf_path) if os.path.exists(pdf_path) else 0
            
            logger.info(
                "export_review_task.completed",
                review_id=review_id,
                docx=docx_path,
                docx_size=docx_size,
                pdf=pdf_path,
                pdf_size=pdf_size
            )
            return {"review_id": review_id, "status": "success"}
        except Exception as err:
            logger.error("export_review_task.failed", review_id=review_id, error=str(err))
            return {"review_id": review_id, "status": "failed", "error": str(err)}
            
    return run_async(run())

