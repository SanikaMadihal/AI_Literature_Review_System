# ADR 0004: Neo4j for Citations

## Context
Research papers can be represented as citation and co-authorship graphs. Multi-hop traversals, such as exploring influence paths or related authors, are naturally expressed in a graph query model; representing these relationships in relational tables can require recursive queries and joins.

## Decision
We chose Neo4j as the graph store for paper and author nodes and their citation and authorship relationships. Cypher provides a graph-oriented way to express traversals used by the application. The choice is based on the data model and query shape, not on measured performance.

## Consequences
- Graph relationships can be queried separately from relational paper records and passed to graph analytics and visualization components.
- Maintaining both PostgreSQL records and Neo4j graph data adds operational overhead and requires keeping the representations consistent.
- Citation analysis depends on citation relationships being available. Current ingestion does not consistently populate paper references, so useful graph results are not guaranteed.
