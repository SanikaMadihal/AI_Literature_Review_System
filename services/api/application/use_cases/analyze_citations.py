from __future__ import annotations
from typing import Any, Dict, List
from uuid import UUID
from pydantic import BaseModel, Field

from services.api.domain.interfaces.i_graph_repository import IGraphRepository
from services.api.infrastructure.analytics.networkx_service import NetworkXService
from shared.logging import get_logger

logger = get_logger("application.use_cases.analyze_citations")


class CitationAnalysisResult(BaseModel):
    top_papers: list[dict[str, Any]] = Field(
        ..., description="List of top papers by PageRank score: [{'paper_id': str, 'score': float, 'title': str}]"
    )
    communities: list[list[str]] = Field(
        ..., description="List of community groups, where each community is a list of paper/node IDs"
    )
    betweenness_scores: dict[str, float] = Field(
        ..., description="Mapping of node ID to its betweenness centrality score"
    )
    graph_html: str = Field(
        ..., description="HTML string containing the PyVis interactive graph visualization"
    )


class CitationAnalysisUseCase:
    def __init__(self, graph_repo: IGraphRepository, networkx_service: NetworkXService) -> None:
        self.graph_repo = graph_repo
        self.networkx_service = networkx_service

    async def execute(self, paper_ids: list[UUID] | list[str]) -> CitationAnalysisResult:
        """Run graph network centrality and community analysis on the citation subgraph."""
        logger.info("citation.analysis.execute", count=len(paper_ids))

        # Convert paper_ids to UUID list
        uuids = []
        for pid in paper_ids:
            if isinstance(pid, str):
                try:
                    uuids.append(UUID(pid))
                except ValueError:
                    pass
            elif isinstance(pid, UUID):
                uuids.append(pid)

        # If empty, fetch top papers from PageRank to define the analysis context
        if not uuids:
            logger.info("citation.analysis.empty_ids.fetching_pagerank")
            pagerank_nodes = await self.graph_repo.run_pagerank()
            # Take top 5 papers as centers
            top_node_ids = [record.get("id") for record in pagerank_nodes[:5] if record.get("id")]
            for nid in top_node_ids:
                try:
                    uuids.append(UUID(nid) if isinstance(nid, str) else nid)
                except ValueError:
                    pass

        # If there are still no papers in the graph, return empty result
        if not uuids:
            return CitationAnalysisResult(
                top_papers=[],
                communities=[],
                betweenness_scores={},
                graph_html="<html><body><h3>No graph data available. Ingest papers first.</h3></body></html>"
            )

        # Retrieve and merge subgraphs for each paper_id
        combined_nodes: dict[str, dict[str, Any]] = {}
        combined_edges: set[tuple[str, str, str]] = set()  # (source, target, context)

        for pid in uuids:
            subgraph = await self.graph_repo.get_citation_subgraph(pid, depth=2)
            for node in subgraph.get("nodes", []):
                nid = node.get("id")
                if nid:
                    combined_nodes[str(nid)] = node
            for edge in subgraph.get("edges", []):
                src = edge.get("source")
                tgt = edge.get("target")
                if src and tgt:
                    combined_edges.add((str(src), str(tgt), edge.get("context") or ""))

        # Format graph data dictionary
        graph_data = {
            "nodes": list(combined_nodes.values()),
            "edges": [{"source": e[0], "target": e[1], "context": e[2]} for e in combined_edges]
        }

        # Build NetworkX representation
        G = self.networkx_service.build_digraph(graph_data)

        # Run analytics
        pr_scores = self.networkx_service.compute_pagerank(G)
        betweenness = self.networkx_service.compute_betweenness(G)
        communities = self.networkx_service.find_communities(G)
        graph_html = self.networkx_service.to_pyvis(G)

        # Format top papers sorted by PageRank
        top_papers = []
        for node_id, score in sorted(pr_scores.items(), key=lambda item: item[1], reverse=True):
            node_props = combined_nodes.get(node_id, {})
            top_papers.append({
                "paper_id": node_id,
                "score": float(score),
                "title": node_props.get("title") or node_props.get("name") or "Untitled"
            })

        return CitationAnalysisResult(
            top_papers=top_papers,
            communities=communities,
            betweenness_scores={k: float(v) for k, v in betweenness.items()},
            graph_html=graph_html
        )
