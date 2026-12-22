# REST API reference

FastAPI serves OpenAPI documentation at `/api/v1/docs` and the schema at `/api/v1/openapi.json` when running. Requests and responses below are based on the current route implementation; this is not an authentication-enabled API.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1` | API root status |
| `GET` | `/api/v1/healthz` | Application health/status |
| `POST` | `/api/v1/papers/upload` | Accept a PDF upload and queue ingestion (`202`) |
| `POST` | `/api/v1/papers/fetch/openalex` | Queue metadata retrieval by query or DOI |
| `POST` | `/api/v1/papers/fetch/arxiv` | Queue metadata retrieval by query or arXiv ID |
| `GET` | `/api/v1/papers` | List papers; supports `source`, `year`, `title`, `limit`, `offset` |
| `GET` | `/api/v1/papers/{paper_id}` | Fetch a paper record |
| `DELETE` | `/api/v1/papers/{paper_id}` | Delete a paper record |
| `POST` | `/api/v1/papers/{paper_id}/analyze` | Run paper analysis |
| `GET` | `/api/v1/papers/{paper_id}/analysis` | Fetch saved analysis |
| `POST` | `/api/v1/search/semantic` | Semantic vector search |
| `POST` | `/api/v1/search/keyword` | Keyword search over selected paper fields |
| `POST` | `/api/v1/search/hybrid` | Combine semantic and keyword search |
| `GET` | `/api/v1/analysis/citations` | Citation graph metrics |
| `GET` | `/api/v1/analysis/citations/graph` | Citation graph HTML |
| `GET` | `/api/v1/analysis/trends` | Publication/topic trends |
| `GET` | `/api/v1/analysis/themes` | Theme discovery (`refit` query parameter) |
| `GET` | `/api/v1/analysis/gaps` | Currently returns hard-coded example gaps |
| `POST` | `/api/v1/reviews/generate` | Queue review generation (`202`) |
| `GET` | `/api/v1/reviews` | List reviews (`skip`, `limit`) |
| `GET` | `/api/v1/reviews/{review_id}` | Fetch a review |
| `DELETE` | `/api/v1/reviews/{review_id}` | Delete a review and its generated exports |
| `GET` | `/api/v1/jobs/{job_id}` | Read Celery task status |
| `GET` | `/api/v1/exports/{review_id}/docx` | Download or generate a DOCX |
| `GET` | `/api/v1/exports/{review_id}/pdf` | Download or generate a PDF |

## Request examples

Upload a PDF:

```bash
curl -X POST http://localhost:8000/api/v1/papers/upload \
  -F "file=@paper.pdf"
```

Request OpenAlex metadata:

```bash
curl -X POST http://localhost:8000/api/v1/papers/fetch/openalex \
  -H "Content-Type: application/json" \
  -d '{"doi":"10.1000/example"}'
```

Semantic search:

```bash
curl -X POST http://localhost:8000/api/v1/search/semantic \
  -H "Content-Type: application/json" \
  -d '{"query":"attention mechanisms","top_k":5}'
```

Generate selected review sections:

```bash
curl -X POST http://localhost:8000/api/v1/reviews/generate \
  -H "Content-Type: application/json" \
  -d '{"query":"attention mechanisms","sections":["introduction","conclusion"]}'
```

`ReviewRequest` also supports `paper_ids`, `max_papers`, and `title`. The API returns a `job_id` and `review_id` for queued generation. Poll the job status and retrieve the review using the corresponding GET endpoints.

## Important implementation notes

- Catalog retrieval currently stores metadata, not full-text PDFs.
- Semantic search requires the embedding model and ChromaDB.
- The current Paper/PDF parsing path does not populate author/reference data, so citation-graph content depends on graph records added by some other path.
- `/api/v1/analysis/gaps` returns fixed examples; it is not a live gap-analysis result.
- `ExtractMetadataUseCase` and `DetectGapsUseCase` are not connected to API/worker routes.
- API health reports application status only and does not verify every dependency.

For exact schemas, use the live OpenAPI document; request/response objects may evolve with the implementation.
