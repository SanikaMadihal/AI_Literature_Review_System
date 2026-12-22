from __future__ import annotations
import uuid
from datetime import datetime
from uuid import UUID

from services.api.domain.entities.paper_analysis import PaperAnalysis
from services.api.domain.interfaces.i_llm_service import ILLMService
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from shared.logging import get_logger

logger = get_logger("application.use_cases.understand_paper")


class UnderstandPaperUseCase:
    def __init__(
        self,
        llm_service: ILLMService,
        paper_repo: PostgresPaperRepository
    ) -> None:
        self.llm_service = llm_service
        self.paper_repo = paper_repo

    async def execute(self, paper_id: UUID) -> PaperAnalysis:
        """Fetch a paper, use LLM to analyze its content, and save the resulting analysis."""
        logger.info("understand_paper.started", paper_id=str(paper_id))

        # 1. Fetch paper from Postgres
        paper = await self.paper_repo.get_by_id(str(paper_id))
        if paper is None:
            raise ValueError(f"Paper not found: {paper_id}")

        # Determine input content (prefer full_text, fallback to abstract)
        text_to_analyze = paper.full_text or paper.abstract or ""
        # Truncate content to fit common LLM context limits safely
        text_to_analyze = text_to_analyze[:15000]

        # Initial fallback analysis values if LLM fails
        analysis_data = {
            "summary": f"Fallback summary based on abstract: {paper.abstract or 'No abstract available.'}",
            "methodology": [],
            "datasets_used": [],
            "key_findings": [],
            "limitations": [],
            "future_work": []
        }

        # 2. Extract structured analysis from LLM if content exists
        if text_to_analyze:
            prompt = (
                "You are an expert academic paper analyzer. Analyze the following academic paper and extract structured details.\n\n"
                f"Title: {paper.title}\n"
                f"Abstract: {paper.abstract or ''}\n\n"
                f"Content to analyze:\n{text_to_analyze}\n\n"
                "Extract:\n"
                "- summary (string): 2-3 sentence overview\n"
                "- methodology (list of strings): list of methods/approaches used\n"
                "- datasets_used (list of strings): list of datasets mentioned or used\n"
                "- key_findings (list of strings): list of key findings or results\n"
                "- limitations (list of strings): list of stated limitations\n"
                "- future_work (list of strings): list of future directions mentioned\n"
            )

            schema = {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "methodology": {"type": "array", "items": {"type": "string"}},
                    "datasets_used": {"type": "array", "items": {"type": "string"}},
                    "key_findings": {"type": "array", "items": {"type": "string"}},
                    "limitations": {"type": "array", "items": {"type": "string"}},
                    "future_work": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["summary", "methodology", "datasets_used", "key_findings", "limitations", "future_work"]
            }

            try:
                res = await self.llm_service.generate_structured(prompt, schema)
                if isinstance(res, dict):
                    for key in analysis_data:
                        if key in res:
                            analysis_data[key] = res[key]
            except Exception as exc:
                # Graceful timeout/error handling (User requirement 5 / timeout grace)
                logger.warning(
                    "understand_paper.llm_failed_or_timeout",
                    paper_id=str(paper_id),
                    error=str(exc)
                )

        # 3. Instantiate PaperAnalysis
        analysis = PaperAnalysis(
            id=uuid.uuid4(),
            paper_id=paper_id,
            summary=analysis_data["summary"],
            methodology=analysis_data["methodology"] or [],
            datasets_used=analysis_data["datasets_used"] or [],
            key_findings=analysis_data["key_findings"] or [],
            limitations=analysis_data["limitations"] or [],
            future_work=analysis_data["future_work"] or [],
            analyzed_at=datetime.utcnow(),
            model_used=getattr(self.llm_service, "model_name", "ollama")
        )

        # 4. Persist analysis to PostgreSQL
        await self.paper_repo.save_analysis(analysis)

        logger.info("understand_paper.completed", paper_id=str(paper_id))
        return analysis
