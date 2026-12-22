from __future__ import annotations
from typing import Any, Dict, List
from pydantic import BaseModel, Field

from services.api.infrastructure.analytics.bertopic_service import BERTopicService
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from shared.logging import get_logger

logger = get_logger("application.use_cases.analyze_trends")


class TrendAnalysisResult(BaseModel):
    papers_per_year: dict[int, int] = Field(
        ..., description="Mapping of publication year to the number of papers published"
    )
    topics_over_time: list[dict[str, Any]] = Field(
        ..., description="Topic distribution over time: [{'topic': int, 'year': int, 'frequency': int, 'words': str}]"
    )
    top_venues_per_year: dict[int, list[str]] = Field(
        ..., description="Mapping of publication year to the list of top publishing venues"
    )


class TrendAnalysisUseCase:
    def __init__(
        self,
        paper_repo: PostgresPaperRepository,
        bertopic_service: BERTopicService
    ) -> None:
        self.paper_repo = paper_repo
        self.bertopic_service = bertopic_service

    async def execute(self) -> TrendAnalysisResult:
        """Analyze publication trends including papers per year, dynamic topics, and top venues."""
        logger.info("trend_analysis.started")

        # 1. Fetch all papers
        await self.paper_repo.connect()
        papers = await self.paper_repo.list_all({"limit": 1000, "offset": 0})

        # Calculate metrics
        papers_per_year: dict[int, int] = {}
        venues_per_year: dict[int, list[str]] = {}

        texts: list[str] = []
        timestamps: list[int] = []

        for paper in papers:
            if paper.year:
                year = int(paper.year)
                papers_per_year[year] = papers_per_year.get(year, 0) + 1

                if paper.venue:
                    if year not in venues_per_year:
                        venues_per_year[year] = []
                    venues_per_year[year].append(paper.venue)

                if paper.abstract:
                    texts.append(paper.abstract)
                    timestamps.append(year)

        # Compute top venues per year
        from collections import Counter
        top_venues_per_year: dict[int, list[str]] = {}
        for year, venues in venues_per_year.items():
            counter = Counter(venues)
            # Keep top 3 venues
            top_venues_per_year[year] = [item[0] for item in counter.most_common(3)]

        # 2. Get dynamic topics over time
        topics_over_time_list: list[dict[str, Any]] = []

        if texts:
            # Self-heal: fit topic model if not yet fitted
            if not self.bertopic_service._fitted:
                logger.info("trend_analysis.topic_model_not_fitted.fitting_now")
                paper_ids = [str(p.id) for p in papers if p.abstract and p.id]
                self.bertopic_service.fit(texts, paper_ids)

            # Get topics over time
            res = self.bertopic_service.get_dynamic_topics(texts, timestamps)
            topics_over_time_list = res.get("topics_over_time", []) or []

        return TrendAnalysisResult(
            papers_per_year=papers_per_year,
            topics_over_time=topics_over_time_list,
            top_venues_per_year=top_venues_per_year
        )
