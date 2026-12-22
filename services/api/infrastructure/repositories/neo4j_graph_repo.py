from __future__ import annotations
import asyncio
from typing import Any, List, Dict
from uuid import UUID
import neo4j
from neo4j import AsyncGraphDatabase

from services.api.domain.interfaces.i_graph_repository import IGraphRepository
from services.api.domain.entities.paper import Paper
from services.api.domain.entities.author import Author
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("infrastructure.repositories.neo4j_graph_repo")


class Neo4jGraphRepository(IGraphRepository):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        uri = settings.neo4j_uri
        user = settings.neo4j_user
        password = settings.neo4j_password.get_secret_value()
        self._driver = AsyncGraphDatabase.driver(uri, auth=(user, password))
        self._initialized = False

    async def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        try:
            async with self._driver.session() as session:
                # Create unique constraints for Paper and Author nodes
                await session.run(
                    "CREATE CONSTRAINT paper_id_unique IF NOT EXISTS "
                    "FOR (p:Paper) REQUIRE p.id IS UNIQUE"
                )
                await session.run(
                    "CREATE CONSTRAINT author_id_unique IF NOT EXISTS "
                    "FOR (a:Author) REQUIRE a.id IS UNIQUE"
                )
            self._initialized = True
            logger.info("neo4j.constraints.created")
        except Exception as e:
            logger.error("neo4j.initialization.failed", error=str(e))
            # Do not re-raise to allow database fallback/mocking during tests if offline

    async def upsert_paper_node(self, paper: Paper) -> None:
        await self._ensure_initialized()
        query = (
            "MERGE (p:Paper {id: $id})\n"
            "SET p.title = $title,\n"
            "    p.doi = $doi,\n"
            "    p.abstract = $abstract,\n"
            "    p.updated_at = $updated_at"
        )
        params = {
            "id": str(paper.id),
            "title": paper.title or "",
            "doi": paper.doi or "",
            "abstract": paper.abstract or "",
            "updated_at": str(paper.updated_at) if paper.updated_at else ""
        }
        async with self._driver.session() as session:
            await session.run(query, params)

    async def upsert_author_node(self, author: Author) -> None:
        await self._ensure_initialized()
        query = (
            "MERGE (a:Author {id: $id})\n"
            "SET a.name = $name,\n"
            "    a.affiliation = $affiliation,\n"
            "    a.email = $email,\n"
            "    a.orcid = $orcid,\n"
            "    a.updated_at = $updated_at"
        )
        params = {
            "id": str(author.id),
            "name": author.name or "",
            "affiliation": author.affiliation or "",
            "email": author.email or "",
            "orcid": author.orcid or "",
            "updated_at": str(author.updated_at) if author.updated_at else ""
        }
        async with self._driver.session() as session:
            await session.run(query, params)

    async def upsert_citation_edge(self, source_id: UUID, target_id: UUID, context: str) -> None:
        await self._ensure_initialized()
        query = (
            "MERGE (source:Paper {id: $source_id})\n"
            "MERGE (target:Paper {id: $target_id})\n"
            "MERGE (source)-[r:CITES]->(target)\n"
            "SET r.context = $context"
        )
        params = {
            "source_id": str(source_id),
            "target_id": str(target_id),
            "context": context or ""
        }
        async with self._driver.session() as session:
            await session.run(query, params)

    async def get_citation_subgraph(self, paper_id: UUID, depth: int) -> dict[str, Any]:
        await self._ensure_initialized()
        query = (
            "MATCH (p:Paper {id: $paper_id})\n"
            "OPTIONAL MATCH path = (p)-[:CITES*1..$depth]-(other:Paper)\n"
            "WITH p, path\n"
            "UNWIND (CASE WHEN path IS NULL THEN [p] ELSE nodes(path) END) as n\n"
            "WITH p, path, collect(DISTINCT n) as distinctNodes\n"
            "UNWIND (CASE WHEN path IS NULL THEN [] ELSE relationships(path) END) as rel\n"
            "WITH distinctNodes, collect(DISTINCT rel) as distinctRels\n"
            "RETURN [n in distinctNodes | {id: n.id, title: n.title, doi: n.doi, abstract: n.abstract}] as nodes,\n"
            "       [r in distinctRels | {source: startNode(r).id, target: endNode(r).id, context: r.context}] as edges"
        )
        params = {"paper_id": str(paper_id), "depth": int(depth)}
        async with self._driver.session() as session:
            result = await session.run(query, params)
            record = await result.single()
            if record:
                return {
                    "nodes": record.get("nodes") or [],
                    "edges": record.get("edges") or []
                }
            return {"nodes": [], "edges": []}

    async def get_co_author_network(self, author_id: UUID) -> dict[str, Any]:
        await self._ensure_initialized()
        query = (
            "MATCH (a:Author {id: $author_id})\n"
            "OPTIONAL MATCH (a)-[:AUTHORED_BY]-(p:Paper)-[:AUTHORED_BY]-(co:Author)\n"
            "WHERE a.id <> co.id\n"
            "RETURN a.id as main_id, a.name as main_name,\n"
            "       collect(distinct {id: co.id, name: co.name}) as co_authors,\n"
            "       collect(distinct {source: a.id, target: co.id, paper_id: p.id, paper_title: p.title}) as links"
        )
        params = {"author_id": str(author_id)}
        async with self._driver.session() as session:
            result = await session.run(query, params)
            record = await result.single()
            if not record:
                return {"nodes": [], "edges": []}

            main_id = record.get("main_id")
            if not main_id:
                return {"nodes": [], "edges": []}

            nodes = [{"id": main_id, "name": record.get("main_name") or "", "label": "Author"}]
            co_authors = record.get("co_authors") or []
            for ca in co_authors:
                nodes.append({"id": ca["id"], "name": ca["name"] or "", "label": "Author"})

            edges = []
            links = record.get("links") or []
            for link in links:
                edges.append({
                    "source": link["source"],
                    "target": link["target"],
                    "paper_id": link["paper_id"],
                    "paper_title": link["paper_title"] or "",
                    "type": "COLLABORATED_WITH"
                })

            return {"nodes": nodes, "edges": edges}

    async def run_pagerank(self) -> list[dict[str, Any]]:
        await self._ensure_initialized()
        # 1. Try GDS PageRank
        try:
            logger.info("neo4j.pagerank.try_gds")
            async with self._driver.session() as session:
                # Drop projection first if exists to prevent conflicts
                try:
                    await session.run("CALL gds.graph.drop('citationGraph', false)")
                except Exception:
                    pass
                # Project graph
                await session.run(
                    "CALL gds.graph.project('citationGraph', 'Paper', 'CITES')"
                )
                # Compute PageRank
                result = await session.run(
                    "CALL gds.pageRank.stream('citationGraph')\n"
                    "YIELD nodeId, score\n"
                    "RETURN gds.util.asNode(nodeId).id AS id, score\n"
                    "ORDER BY score DESC"
                )
                records = await result.data()
                # Clean up projection
                await session.run("CALL gds.graph.drop('citationGraph')")
                logger.info("neo4j.pagerank.gds.success", count=len(records))
                return records
        except Exception as gds_err:
            logger.warning("neo4j.pagerank.gds.failed", error=str(gds_err))

        # 2. Try APOC PageRank
        try:
            logger.info("neo4j.pagerank.try_apoc")
            async with self._driver.session() as session:
                result = await session.run(
                    "MATCH (p:Paper)\n"
                    "WITH collect(p) as nodes\n"
                    "CALL apoc.algo.pageRank(nodes) YIELD node, score\n"
                    "RETURN node.id as id, score\n"
                    "ORDER BY score DESC"
                )
                records = await result.data()
                logger.info("neo4j.pagerank.apoc.success", count=len(records))
                return records
        except Exception as apoc_err:
            logger.warning("neo4j.pagerank.apoc.failed", error=str(apoc_err))

        # 3. Fallback: Pure Cypher In-Degree Centrality
        logger.info("neo4j.pagerank.fallback_indegree")
        try:
            async with self._driver.session() as session:
                result = await session.run(
                    "MATCH (p:Paper)\n"
                    "OPTIONAL MATCH (other:Paper)-[:CITES]->(p)\n"
                    "WITH p, count(other) as in_degree\n"
                    "RETURN p.id as id, toFloat(in_degree + 1.0) as score\n"
                    "ORDER BY score DESC"
                )
                records = await result.data()
                logger.info("neo4j.pagerank.fallback.success", count=len(records))
                return records
        except Exception as fallback_err:
            logger.error("neo4j.pagerank.all_failed", error=str(fallback_err))
            return []

    async def close(self) -> None:
        await self._driver.close()
        logger.info("neo4j.driver.closed")
