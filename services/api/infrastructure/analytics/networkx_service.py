from __future__ import annotations
import tempfile
import os
from typing import Any, Dict, List
import networkx as nx
from networkx.algorithms import community
from pyvis.network import Network

from shared.logging import get_logger

logger = get_logger("infrastructure.analytics.networkx_service")


class NetworkXService:
    def build_digraph(self, graph_data: dict[str, Any]) -> nx.DiGraph:
        """Construct a NetworkX directed graph from node and edge dictionary."""
        G = nx.DiGraph()
        nodes = graph_data.get("nodes", [])
        edges = graph_data.get("edges", [])

        for node in nodes:
            node_id = node.get("id")
            if node_id:
                # Store all node properties in NetworkX node attributes
                G.add_node(str(node_id), **node)

        for edge in edges:
            source = edge.get("source")
            target = edge.get("target")
            if source and target:
                # Store all relationship properties in edge attributes
                G.add_edge(str(source), str(target), **edge)

        logger.info("networkx.graph.built", nodes=G.number_of_nodes(), edges=G.number_of_edges())
        return G

    def compute_pagerank(self, G: nx.DiGraph) -> dict[str, float]:
        """Compute PageRank scores for all nodes."""
        if not G or G.number_of_nodes() == 0:
            return {}
        try:
            return nx.pagerank(G, alpha=0.85)
        except Exception as e:
            logger.warning("networkx.pagerank.failed", error=str(e))
            # Return uniform distribution as fallback
            val = 1.0 / G.number_of_nodes()
            return {str(node): val for node in G.nodes()}

    def compute_betweenness(self, G: nx.DiGraph) -> dict[str, float]:
        """Compute betweenness centrality scores."""
        if not G or G.number_of_nodes() == 0:
            return {}
        try:
            return nx.betweenness_centrality(G)
        except Exception as e:
            logger.warning("networkx.betweenness.failed", error=str(e))
            return {str(node): 0.0 for node in G.nodes()}

    def compute_degree_centrality(self, G: nx.DiGraph) -> dict[str, float]:
        """Compute degree centrality scores."""
        if not G or G.number_of_nodes() == 0:
            return {}
        try:
            return nx.degree_centrality(G)
        except Exception as e:
            logger.warning("networkx.degree_centrality.failed", error=str(e))
            return {str(node): 0.0 for node in G.nodes()}

    def find_communities(self, G: nx.DiGraph) -> list[list[str]]:
        """Identify communities within the graph using label propagation."""
        if not G or G.number_of_nodes() < 2:
            return [list(G.nodes())]
        try:
            # Community detection algorithms typically require undirected graph
            undirected_G = G.to_undirected()
            communities = community.label_propagation_communities(undirected_G)
            return [list(c) for c in communities]
        except Exception as e:
            logger.warning("networkx.communities.failed", error=str(e))
            return [list(G.nodes())]

    def to_pyvis(self, G: nx.DiGraph, paper_metadata: dict[str, Any] | None = None) -> str:
        """Generate interactive HTML visualization using PyVis."""
        if not G:
            return "<html><body><h3>Empty Graph</h3></body></html>"

        # Initialize network. Must set notebook=False to prevent broken output
        net = Network(
            notebook=False,
            directed=True,
            height="600px",
            width="100%",
            heading=""
        )

        # Force atlas physics
        net.force_atlas_2based()

        # Add nodes with custom color/labeling based on properties
        for node, attrs in G.nodes(data=True):
            node_id = str(node)
            title = attrs.get("title") or attrs.get("name") or node_id
            label = attrs.get("title") or attrs.get("name") or node_id
            
            # Truncate labels for UI readability
            if len(label) > 40:
                label = label[:37] + "..."

            # Apply aesthetic styling depending on entity type
            node_label = attrs.get("label", "")
            if node_label == "Author" or attrs.get("name") is not None:
                color = "#FFA726"  # Orange for Authors
                size = 15
            else:
                color = "#4CAF50"  # Green for Papers
                size = 20

            net.add_node(
                node_id,
                label=label,
                title=title,
                color=color,
                size=size
            )

        # Add edges
        for source, target, edge_attrs in G.edges(data=True):
            context = edge_attrs.get("context") or ""
            net.add_edge(str(source), str(target), title=context)

        # Write to temporary file and read back as string
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = os.path.join(tmpdir, "graph_network.html")
            net.write_html(tmp_path)
            with open(tmp_path, "r", encoding="utf-8") as f:
                html_content = f.read()

        return html_content
