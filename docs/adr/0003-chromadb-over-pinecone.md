# ADR 0003: ChromaDB over Pinecone

## Context
Performing semantic similarity search requires storing and querying high-dimensional vector embeddings generated from research text chunks. Using cloud-managed vector databases like Pinecone requires external network connections, introduces authentication overhead, and locks deployment to specific cloud vendors.

## Decision
We selected ChromaDB as the application's vector store because it can be self-hosted and is supported by the existing Python integration. The Python dependency and Compose server image are both configured at version `1.5.9`. Local execution uses Chroma's persistent client; the Compose deployment connects to the Chroma service over HTTP. This decision does not depend on or assert a particular internal storage implementation.

## Consequences
- A self-hosted deployment can operate without a managed vector-database account or its credentials; operators must manage service availability, persistence, and backups.
- The application can use the same vector-store integration with local persistent storage or the configured HTTP service.
- The deployment must provision resources and storage appropriate to its corpus; this decision makes no retrieval-speed or scale benchmark claim.
