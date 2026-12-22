from __future__ import annotations
import uuid
from typing import List
from uuid import UUID

from services.api.domain.entities.theme import Theme
from services.api.infrastructure.analytics.bertopic_service import BERTopicService
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.api.infrastructure.repositories.neo4j_graph_repo import Neo4jGraphRepository
from services.api.domain.interfaces.i_vector_repository import IVectorRepository
from shared.logging import get_logger

logger = get_logger("application.use_cases.discover_themes")


class ThemeDiscoveryUseCase:
    def __init__(
        self,
        bertopic_service: BERTopicService,
        paper_repo: PostgresPaperRepository,
        vector_repo: IVectorRepository,
        graph_repo: Neo4jGraphRepository
    ) -> None:
        self.bertopic_service = bertopic_service
        self.paper_repo = paper_repo
        self.vector_repo = vector_repo
        self.graph_repo = graph_repo

    async def execute(self, refit: bool = False) -> list[Theme]:
        """Discover research themes from the paper corpus and save to SQL and Graph databases."""
        logger.info("theme_discovery.started", refit=refit)

        # 1. Fetch all papers
        await self.paper_repo.connect()
        assert self.paper_repo.pool is not None
        papers = await self.paper_repo.list_all({"limit": 1000, "offset": 0})

        # Filter papers with abstracts
        papers_with_abstract = [p for p in papers if p.abstract and p.id]
        if not papers_with_abstract:
            logger.warning("theme_discovery.no_papers_with_abstracts")
            return []

        texts = [p.abstract for p in papers_with_abstract]
        paper_ids = [str(p.id) for p in papers_with_abstract]

        # Ensure database tables exist
        async with self.paper_repo.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS themes (
                    id          UUID PRIMARY KEY,
                    label       TEXT NOT NULL,
                    keywords    TEXT[] NOT NULL,
                    description TEXT,
                    paper_count INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS paper_themes (
                    paper_id    UUID REFERENCES papers(id) ON DELETE CASCADE,
                    theme_id    UUID REFERENCES themes(id) ON DELETE CASCADE,
                    PRIMARY KEY (paper_id, theme_id)
                );
                """
            )

        themes: list[Theme] = []
        topics: list[int] = []

        # 2. Fit or transform
        is_fitted = self.bertopic_service._fitted
        if refit or not is_fitted:
            themes = self.bertopic_service.fit(texts, paper_ids)
            # Retrieve topics after fit
            if hasattr(self.bertopic_service.model, "topics_"):
                topics = list(self.bertopic_service.model.topics_)
            else:
                topics = self.bertopic_service.transform(texts)
        else:
            topics = self.bertopic_service.transform(texts)
            # Reconstruct Themes from fitted model
            info = self.bertopic_service.get_topic_info()
            from collections import Counter
            topic_counts = Counter(topics)

            for item in info:
                topic_id = int(item["Topic"])
                if topic_id == -1:
                    continue
                label = item.get("Name") or item.get("label") or f"Theme {topic_id}"
                kws = item.get("Keywords") or item.get("keywords") or []
                themes.append(
                    Theme(
                        id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"topic_{topic_id}_{label}")),
                        label=label,
                        keywords=kws,
                        description=f"Auto-generated theme from topic {topic_id}",
                        paper_count=topic_counts.get(topic_id, 0)
                    )
                )

        if not themes:
            logger.warning("theme_discovery.no_themes_generated")
            return []

        # Create a mapping from topic index to theme UUID
        # topics index in the list matches the order of themes generated
        topic_to_theme_uuid = {}
        for theme in themes:
            # Parse topic index from theme description or label
            # E.g. "Auto-generated theme from topic 0"
            try:
                desc_parts = theme.description.split("topic ")
                topic_id = int(desc_parts[-1])
                topic_to_theme_uuid[topic_id] = theme.id
            except Exception:
                pass

        # 3. Save Theme entities to PostgreSQL
        async with self.paper_repo.pool.acquire() as conn:
            async with conn.transaction():
                # Clear existing themes and mappings for a clean sync if refitting
                if refit:
                    await conn.execute("DELETE FROM paper_themes")
                    await conn.execute("DELETE FROM themes")

                for theme in themes:
                    await conn.execute(
                        """
                        INSERT INTO themes (id, label, keywords, description, paper_count)
                        VALUES ($1, $2, $3, $4, $5)
                        ON CONFLICT (id) DO UPDATE SET
                            label = EXCLUDED.label,
                            keywords = EXCLUDED.keywords,
                            description = EXCLUDED.description,
                            paper_count = EXCLUDED.paper_count;
                        """,
                        UUID(theme.id),
                        theme.label,
                        theme.keywords,
                        theme.description,
                        theme.paper_count
                    )

                # 4. Save paper_themes mappings
                for pid, topic_id in zip(paper_ids, topics):
                    if topic_id == -1:
                        continue
                    theme_uuid = topic_to_theme_uuid.get(topic_id)
                    if theme_uuid:
                        await conn.execute(
                            """
                            INSERT INTO paper_themes (paper_id, theme_id)
                            VALUES ($1, $2)
                            ON CONFLICT DO NOTHING;
                            """,
                            UUID(pid),
                            UUID(theme_uuid)
                        )

        # 5. Save Theme nodes & BELONGS_TO edges to Neo4j
        await self.graph_repo._ensure_initialized()
        async with self.graph_repo._driver.session() as session:
            # Upsert Theme nodes
            for theme in themes:
                await session.run(
                    "MERGE (t:Theme {id: $id})\n"
                    "SET t.label = $label,\n"
                    "    t.keywords = $keywords,\n"
                    "    t.description = $description",
                    {
                        "id": str(theme.id),
                        "label": theme.label,
                        "keywords": theme.keywords,
                        "description": theme.description or ""
                    }
                )

            # Create BELONGS_TO edges
            for pid, topic_id in zip(paper_ids, topics):
                if topic_id == -1:
                    continue
                theme_uuid = topic_to_theme_uuid.get(topic_id)
                if theme_uuid:
                    await session.run(
                        "MATCH (p:Paper {id: $paper_id})\n"
                        "MATCH (t:Theme {id: $theme_id})\n"
                        "MERGE (p)-[:BELONGS_TO]->(t)",
                        {
                            "paper_id": str(pid),
                            "theme_id": str(theme_uuid)
                        }
                    )

        logger.info("theme_discovery.completed", theme_count=len(themes))
        return themes
