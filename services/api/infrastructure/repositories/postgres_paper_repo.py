from __future__ import annotations
import json
import sqlite3
from typing import Any, List, Optional
from uuid import UUID, uuid4

import asyncpg

from services.api.domain.entities.paper import Paper
from services.api.domain.entities.paper_analysis import PaperAnalysis
from services.api.domain.entities.literature_review import LiteratureReview
from services.api.domain.entities.research_gap import ResearchGap
from services.api.domain.interfaces.i_paper_repository import IPaperRepository
from shared.retry import async_retry


class PostgresPaperRepository(IPaperRepository):
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.pool: Optional[asyncpg.Pool] = None
        self.is_sqlite = "sqlite" in dsn
        self.sqlite_conn: Optional[sqlite3.Connection] = None

    @async_retry(max_attempts=3, base_delay=0.5)
    async def connect(self) -> None:
        if self.is_sqlite:
            if self.sqlite_conn is None:
                # Normalizing SQLAlchemy DSNs for sqlite3 module
                db_path = (
                    self.dsn.replace("sqlite+aiosqlite:///", "")
                    .replace("sqlite:///", "")
                    .replace("sqlite+aiosqlite://", "")
                    .replace("sqlite://", "")
                )
                if not db_path:
                    db_path = ":memory:"
                self.sqlite_conn = sqlite3.connect(db_path, check_same_thread=False)
                self.sqlite_conn.row_factory = sqlite3.Row
                self._create_sqlite_tables()
        else:
            if self.pool is None:
                self.pool = await asyncpg.create_pool(self.dsn, min_size=1, max_size=5)

    def _create_sqlite_tables(self) -> None:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS papers (
                id TEXT PRIMARY KEY,
                source TEXT,
                external_id TEXT,
                title TEXT,
                abstract TEXT,
                year INTEGER,
                venue TEXT,
                doi TEXT UNIQUE,
                url TEXT,
                pdf_path TEXT,
                full_text TEXT,
                language TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS paper_analysis (
                id TEXT PRIMARY KEY,
                paper_id TEXT UNIQUE,
                summary TEXT,
                methodology TEXT,
                datasets_used TEXT,
                key_findings TEXT,
                limitations TEXT,
                future_work TEXT,
                analyzed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                model_used TEXT
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id TEXT PRIMARY KEY,
                title TEXT,
                query TEXT,
                sections TEXT,
                paper_ids TEXT,
                docx_path TEXT,
                pdf_path TEXT,
                status TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS research_gaps (
                id TEXT PRIMARY KEY,
                description TEXT,
                theme_id TEXT,
                evidence TEXT,
                severity TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        self.sqlite_conn.commit()

    async def close(self) -> None:
        if self.is_sqlite:
            if self.sqlite_conn is not None:
                self.sqlite_conn.close()
                self.sqlite_conn = None
        else:
            if self.pool is not None:
                await self.pool.close()
                self.pool = None

    async def save(self, paper: Paper) -> Paper:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_save(paper)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                if paper.doi:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO papers (
                            source, external_id, title, abstract, year, venue,
                            doi, url, pdf_path, full_text, language
                        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                        ON CONFLICT (doi)
                        DO UPDATE SET
                            source = EXCLUDED.source,
                            external_id = EXCLUDED.external_id,
                            title = EXCLUDED.title,
                            abstract = EXCLUDED.abstract,
                            year = EXCLUDED.year,
                            venue = EXCLUDED.venue,
                            url = EXCLUDED.url,
                            pdf_path = EXCLUDED.pdf_path,
                            full_text = EXCLUDED.full_text,
                            language = EXCLUDED.language,
                            updated_at = NOW()
                        RETURNING *;
                        """,
                        paper.source,
                        paper.external_id,
                        paper.title,
                        paper.abstract,
                        paper.year,
                        paper.venue,
                        paper.doi,
                        paper.url,
                        paper.pdf_path,
                        paper.full_text,
                        paper.language,
                    )
                elif paper.id:
                    existing = await conn.fetchrow("SELECT id FROM papers WHERE id = $1", paper.id)
                    if existing:
                        row = await conn.fetchrow(
                            """
                            UPDATE papers SET
                                source=$1, external_id=$2, title=$3, abstract=$4,
                                year=$5, venue=$6, doi=$7, url=$8,
                                pdf_path=$9, full_text=$10, language=$11,
                                updated_at=NOW()
                            WHERE id=$12
                            RETURNING *;
                            """,
                            paper.source,
                            paper.external_id,
                            paper.title,
                            paper.abstract,
                            paper.year,
                            paper.venue,
                            paper.doi,
                            paper.url,
                            paper.pdf_path,
                            paper.full_text,
                            paper.language,
                            paper.id,
                        )
                    else:
                        row = await conn.fetchrow(
                            """
                            INSERT INTO papers (
                                id, source, external_id, title, abstract, year, venue,
                                doi, url, pdf_path, full_text, language
                            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
                            RETURNING *;
                            """,
                            paper.id,
                            paper.source,
                            paper.external_id,
                            paper.title,
                            paper.abstract,
                            paper.year,
                            paper.venue,
                            paper.doi,
                            paper.url,
                            paper.pdf_path,
                            paper.full_text,
                            paper.language,
                        )
                else:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO papers (
                            source, external_id, title, abstract, year, venue,
                            doi, url, pdf_path, full_text, language
                        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                        RETURNING *;
                        """,
                        paper.source,
                        paper.external_id,
                        paper.title,
                        paper.abstract,
                        paper.year,
                        paper.venue,
                        paper.doi,
                        paper.url,
                        paper.pdf_path,
                        paper.full_text,
                        paper.language,
                    )

        return self._record_to_paper(row)

    async def get_by_id(self, paper_id: str) -> Optional[Paper]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_get_by_id(paper_id)
        assert self.pool is not None
        row = await self.pool.fetchrow("SELECT * FROM papers WHERE id = $1", paper_id)
        return self._record_to_paper(row) if row else None

    async def get_by_doi(self, doi: str) -> Optional[Paper]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_get_by_doi(doi)
        assert self.pool is not None
        normalized = doi.strip().lower()
        row = await self.pool.fetchrow("SELECT * FROM papers WHERE doi = $1", normalized)
        return self._record_to_paper(row) if row else None

    async def list_all(self, filters: dict[str, Any] | None = None) -> List[Paper]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_list_all(filters)
        assert self.pool is not None

        filters = filters or {}
        query = ["SELECT * FROM papers"]
        values: List[Any] = []
        clauses: List[str] = []

        if source := filters.get("source"):
            values.append(source)
            clauses.append(f"source = ${len(values)}")
        if year := filters.get("year"):
            values.append(year)
            clauses.append(f"year = ${len(values)}")
        if doi := filters.get("doi"):
            values.append(doi.strip().lower())
            clauses.append(f"doi = ${len(values)}")
        if title := filters.get("title"):
            values.append(f"%{title}%")
            clauses.append(f"title ILIKE ${len(values)}")

        if clauses:
            query.append("WHERE " + " AND ".join(clauses))

        limit = int(filters.get("limit", 50))
        offset = int(filters.get("offset", 0))
        values.append(limit)
        query.append(f"ORDER BY created_at DESC LIMIT ${len(values)}")
        values.append(offset)
        query.append(f"OFFSET ${len(values)}")

        rows = await self.pool.fetch("\n".join(query), *values)
        return [self._record_to_paper(row) for row in rows]

    async def delete(self, paper_id: str) -> None:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_delete(paper_id)
        assert self.pool is not None
        await self.pool.execute("DELETE FROM papers WHERE id = $1", paper_id)

    async def keyword_search(
        self,
        query: str,
        fields: List[str] | None = None,
        limit: int = 20,
    ) -> List[Paper]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_keyword_search(query, fields, limit)
        assert self.pool is not None

        allowed_fields = {"title", "abstract", "full_text"}
        search_fields = [f for f in (fields or ["title", "abstract"]) if f in allowed_fields]
        if not search_fields:
            search_fields = ["title", "abstract"]

        coalesce_parts = " || ' ' || ".join(
            f"coalesce({field}, '')" for field in search_fields
        )
        ts_vector = f"to_tsvector('english', {coalesce_parts})"
        ts_query = "plainto_tsquery('english', $1)"

        sql = f"""
            SELECT *, ts_rank({ts_vector}, {ts_query}) AS rank
            FROM papers
            WHERE {ts_vector} @@ {ts_query}
            ORDER BY rank DESC
            LIMIT $2;
        """

        rows = await self.pool.fetch(sql, query, limit)
        return [self._record_to_paper(row) for row in rows]

    def _record_to_paper(self, record: asyncpg.Record) -> Paper:
        return Paper(
            id=str(record["id"]),
            source=record["source"],
            external_id=record["external_id"],
            title=record["title"],
            abstract=record["abstract"],
            year=record["year"],
            venue=record["venue"],
            doi=record["doi"],
            url=record["url"],
            pdf_path=record["pdf_path"],
            full_text=record["full_text"],
            language=record["language"],
            created_at=record["created_at"],
            updated_at=record["updated_at"],
        )

    async def save_analysis(self, analysis: PaperAnalysis) -> PaperAnalysis:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_save_analysis(analysis)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                # Ensure the paper_analysis table exists
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS paper_analysis (
                        id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        paper_id       UUID NOT NULL UNIQUE REFERENCES papers(id) ON DELETE CASCADE,
                        summary        TEXT,
                        methodology    TEXT[] NOT NULL,
                        datasets_used  TEXT[] NOT NULL,
                        key_findings   TEXT[] NOT NULL,
                        limitations    TEXT[] NOT NULL,
                        future_work    TEXT[] NOT NULL,
                        analyzed_at    TIMESTAMPTZ DEFAULT NOW(),
                        model_used     TEXT NOT NULL
                    );
                    """
                )

                row = await conn.fetchrow(
                    """
                    INSERT INTO paper_analysis (
                        id, paper_id, summary, methodology, datasets_used,
                        key_findings, limitations, future_work, analyzed_at, model_used
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                    ON CONFLICT (paper_id) DO UPDATE SET
                        summary        = EXCLUDED.summary,
                        methodology    = EXCLUDED.methodology,
                        datasets_used  = EXCLUDED.datasets_used,
                        key_findings   = EXCLUDED.key_findings,
                        limitations    = EXCLUDED.limitations,
                        future_work    = EXCLUDED.future_work,
                        analyzed_at    = EXCLUDED.analyzed_at,
                        model_used     = EXCLUDED.model_used
                    RETURNING *;
                    """,
                    analysis.id,
                    analysis.paper_id,
                    analysis.summary,
                    analysis.methodology,
                    analysis.datasets_used,
                    analysis.key_findings,
                    analysis.limitations,
                    analysis.future_work,
                    analysis.analyzed_at,
                    analysis.model_used,
                )
        return self._record_to_analysis(row)

    async def get_analysis(self, paper_id: UUID) -> Optional[PaperAnalysis]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_get_analysis(paper_id)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS paper_analysis (
                    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    paper_id       UUID NOT NULL UNIQUE REFERENCES papers(id) ON DELETE CASCADE,
                    summary        TEXT,
                    methodology    TEXT[] NOT NULL,
                    datasets_used  TEXT[] NOT NULL,
                    key_findings   TEXT[] NOT NULL,
                    limitations    TEXT[] NOT NULL,
                    future_work    TEXT[] NOT NULL,
                    analyzed_at    TIMESTAMPTZ DEFAULT NOW(),
                    model_used     TEXT NOT NULL
                );
                """
            )

        row = await self.pool.fetchrow(
            "SELECT * FROM paper_analysis WHERE paper_id = $1", paper_id
        )
        if row is None:
            return None
        return self._record_to_analysis(row)

    def _record_to_analysis(self, record: asyncpg.Record) -> PaperAnalysis:
        return PaperAnalysis(
            id=record["id"],
            paper_id=record["paper_id"],
            summary=record["summary"],
            methodology=list(record["methodology"]) if record["methodology"] else [],
            datasets_used=list(record["datasets_used"]) if record["datasets_used"] else [],
            key_findings=list(record["key_findings"]) if record["key_findings"] else [],
            limitations=list(record["limitations"]) if record["limitations"] else [],
            future_work=list(record["future_work"]) if record["future_work"] else [],
            analyzed_at=record["analyzed_at"],
            model_used=record["model_used"]
        )

    async def save_review(self, review: LiteratureReview) -> LiteratureReview:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_save_review(review)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    title       TEXT NOT NULL,
                    query       TEXT NOT NULL,
                    sections    JSONB NOT NULL,
                    paper_ids   UUID[] NOT NULL,
                    docx_path   TEXT,
                    pdf_path    TEXT,
                    status      TEXT NOT NULL,
                    created_at  TIMESTAMPTZ DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )

            sections_json = json.dumps(review.sections)
            paper_uuids = [UUID(pid) if isinstance(pid, str) else pid for pid in review.paper_ids]

            if review.id:
                review_uuid = UUID(review.id) if isinstance(review.id, str) else review.id
                row = await conn.fetchrow(
                    """
                    INSERT INTO reviews (
                        id, title, query, sections, paper_ids, docx_path, pdf_path, status, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW())
                    ON CONFLICT (id)
                    DO UPDATE SET
                        title = EXCLUDED.title,
                        query = EXCLUDED.query,
                        sections = EXCLUDED.sections,
                        paper_ids = EXCLUDED.paper_ids,
                        docx_path = EXCLUDED.docx_path,
                        pdf_path = EXCLUDED.pdf_path,
                        status = EXCLUDED.status,
                        updated_at = NOW()
                    RETURNING *
                    """,
                    review_uuid,
                    review.title,
                    review.query,
                    sections_json,
                    paper_uuids,
                    review.docx_path,
                    review.pdf_path,
                    review.status,
                )
            else:
                row = await conn.fetchrow(
                    """
                    INSERT INTO reviews (
                        title, query, sections, paper_ids, docx_path, pdf_path, status
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING *
                    """,
                    review.title,
                    review.query,
                    sections_json,
                    paper_uuids,
                    review.docx_path,
                    review.pdf_path,
                    review.status,
                )

        return self._record_to_review(row)

    async def get_review(self, review_id: UUID) -> Optional[LiteratureReview]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_get_review(review_id)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    title       TEXT NOT NULL,
                    query       TEXT NOT NULL,
                    sections    JSONB NOT NULL,
                    paper_ids   UUID[] NOT NULL,
                    docx_path   TEXT,
                    pdf_path    TEXT,
                    status      TEXT NOT NULL,
                    created_at  TIMESTAMPTZ DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
            row = await conn.fetchrow("SELECT * FROM reviews WHERE id = $1", review_id)

        if row is None:
            return None
        return self._record_to_review(row)

    async def list_reviews(self, skip: int = 0, limit: int = 10) -> list[LiteratureReview]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_list_reviews(skip, limit)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    title       TEXT NOT NULL,
                    query       TEXT NOT NULL,
                    sections    JSONB NOT NULL,
                    paper_ids   UUID[] NOT NULL,
                    docx_path   TEXT,
                    pdf_path    TEXT,
                    status      TEXT NOT NULL,
                    created_at  TIMESTAMPTZ DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
            rows = await conn.fetch(
                "SELECT * FROM reviews ORDER BY created_at DESC OFFSET $1 LIMIT $2",
                skip,
                limit,
            )

        return [self._record_to_review(row) for row in rows]

    async def delete_review(self, review_id: UUID) -> bool:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_delete_review(review_id)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            status = await conn.execute("DELETE FROM reviews WHERE id = $1", review_id)
            return status == "DELETE 1" or (status.startswith("DELETE") and int(status.split()[-1]) > 0)

    async def update_review_status(self, review_id: UUID, status: str) -> None:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_update_review_status(review_id, status)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE reviews SET status = $1, updated_at = NOW() WHERE id = $2",
                status,
                review_id,
            )

    async def get_research_gaps(self, limit: int = 50) -> list[ResearchGap]:
        await self.connect()
        if self.is_sqlite:
            return await self._sqlite_get_research_gaps(limit)
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS research_gaps (
                    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    description  TEXT NOT NULL,
                    theme_id     UUID,
                    evidence     TEXT[] NOT NULL,
                    severity     TEXT NOT NULL,
                    created_at   TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
            rows = await conn.fetch("SELECT * FROM research_gaps LIMIT $1", limit)

        if not rows:
            return [
                ResearchGap(
                    id="gap-001",
                    description="Comparative studies on the efficiency of semantic embeddings (e.g. BGE-M3) against standard hybrid algorithms.",
                    theme_id=None,
                    evidence=["paper_1", "paper_2"],
                    severity="medium",
                    created_at=None
                ),
                ResearchGap(
                    id="gap-002",
                    description="Lack of standardization in graph representation models across multiple isolated databases.",
                    theme_id=None,
                    evidence=["paper_3"],
                    severity="low",
                    created_at=None
                )
            ]

        return [
            ResearchGap(
                id=str(row["id"]),
                description=row["description"],
                theme_id=str(row["theme_id"]) if row["theme_id"] else None,
                evidence=list(row["evidence"]) if row["evidence"] else [],
                severity=row["severity"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def _record_to_review(self, record: asyncpg.Record) -> LiteratureReview:
        sections_data = record["sections"]
        if isinstance(sections_data, str):
            sections = json.loads(sections_data)
        else:
            sections = dict(sections_data)

        return LiteratureReview(
            id=str(record["id"]),
            title=record["title"],
            query=record["query"],
            sections=sections,
            paper_ids=[str(pid) for pid in record["paper_ids"]] if record["paper_ids"] else [],
            docx_path=record["docx_path"],
            pdf_path=record["pdf_path"],
            status=record["status"],
            created_at=record["created_at"],
            updated_at=record["updated_at"],
        )

    # SQLite Helper Methods
    async def _sqlite_save(self, paper: Paper) -> Paper:
        paper_id = paper.id or str(uuid4())
        paper.id = paper_id
        cursor = self.sqlite_conn.cursor()
        if paper.doi:
            cursor.execute("""
                INSERT INTO papers (
                    id, source, external_id, title, abstract, year, venue, doi, url, pdf_path, full_text, language
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (doi) DO UPDATE SET
                    source=excluded.source,
                    external_id=excluded.external_id,
                    title=excluded.title,
                    abstract=excluded.abstract,
                    year=excluded.year,
                    venue=excluded.venue,
                    url=excluded.url,
                    pdf_path=excluded.pdf_path,
                    full_text=excluded.full_text,
                    language=excluded.language,
                    updated_at=CURRENT_TIMESTAMP
            """, (
                paper_id, paper.source, paper.external_id, paper.title, paper.abstract,
                paper.year, paper.venue, paper.doi.strip().lower() if paper.doi else None,
                paper.url, paper.pdf_path, paper.full_text, paper.language
            ))
        else:
            cursor.execute("""
                INSERT INTO papers (
                    id, source, external_id, title, abstract, year, venue, doi, url, pdf_path, full_text, language
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE SET
                    source=excluded.source,
                    external_id=excluded.external_id,
                    title=excluded.title,
                    abstract=excluded.abstract,
                    year=excluded.year,
                    venue=excluded.venue,
                    doi=excluded.doi,
                    url=excluded.url,
                    pdf_path=excluded.pdf_path,
                    full_text=excluded.full_text,
                    language=excluded.language,
                    updated_at=CURRENT_TIMESTAMP
            """, (
                paper_id, paper.source, paper.external_id, paper.title, paper.abstract,
                paper.year, paper.venue, None,
                paper.url, paper.pdf_path, paper.full_text, paper.language
            ))
        self.sqlite_conn.commit()
        return paper

    async def _sqlite_get_by_id(self, paper_id: str) -> Optional[Paper]:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM papers WHERE id = ?", (paper_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._sqlite_row_to_paper(row)

    async def _sqlite_get_by_doi(self, doi: str) -> Optional[Paper]:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM papers WHERE doi = ?", (doi.strip().lower(),))
        row = cursor.fetchone()
        if not row:
            return None
        return self._sqlite_row_to_paper(row)

    async def _sqlite_list_all(self, filters: dict[str, Any] | None = None) -> List[Paper]:
        filters = filters or {}
        query = ["SELECT * FROM papers"]
        values = []
        clauses = []
        if source := filters.get("source"):
            values.append(source)
            clauses.append("source = ?")
        if year := filters.get("year"):
            values.append(year)
            clauses.append("year = ?")
        if doi := filters.get("doi"):
            values.append(doi.strip().lower())
            clauses.append("doi = ?")
        if title := filters.get("title"):
            values.append(f"%{title}%")
            clauses.append("title LIKE ?")
        if clauses:
            query.append("WHERE " + " AND ".join(clauses))
        limit = int(filters.get("limit", 50))
        offset = int(filters.get("offset", 0))
        query.append("ORDER BY created_at DESC LIMIT ? OFFSET ?")
        values.extend([limit, offset])
        cursor = self.sqlite_conn.cursor()
        cursor.execute("\n".join(query), values)
        rows = cursor.fetchall()
        return [self._sqlite_row_to_paper(row) for row in rows]

    async def _sqlite_delete(self, paper_id: str) -> None:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("DELETE FROM papers WHERE id = ?", (paper_id,))
        self.sqlite_conn.commit()

    async def _sqlite_keyword_search(
        self, query: str, fields: List[str] | None = None, limit: int = 20
    ) -> List[Paper]:
        fields = fields or ["title", "abstract"]
        clauses = []
        values = []
        for field in fields:
            clauses.append(f"{field} LIKE ?")
            values.append(f"%{query}%")
        sql = f"SELECT * FROM papers WHERE {' OR '.join(clauses)} LIMIT ?"
        values.append(limit)
        cursor = self.sqlite_conn.cursor()
        cursor.execute(sql, values)
        rows = cursor.fetchall()
        return [self._sqlite_row_to_paper(row) for row in rows]

    def _sqlite_row_to_paper(self, row: sqlite3.Row) -> Paper:
        return Paper(
            id=str(row["id"]),
            source=row["source"],
            external_id=row["external_id"],
            title=row["title"],
            abstract=row["abstract"],
            year=row["year"],
            venue=row["venue"],
            doi=row["doi"],
            url=row["url"],
            pdf_path=row["pdf_path"],
            full_text=row["full_text"],
            language=row["language"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def _sqlite_save_analysis(self, analysis: PaperAnalysis) -> PaperAnalysis:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("""
            INSERT INTO paper_analysis (
                id, paper_id, summary, methodology, datasets_used, key_findings, limitations, future_work, model_used
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(paper_id) DO UPDATE SET
                summary=excluded.summary,
                methodology=excluded.methodology,
                datasets_used=excluded.datasets_used,
                key_findings=excluded.key_findings,
                limitations=excluded.limitations,
                future_work=excluded.future_work,
                model_used=excluded.model_used
        """, (
            str(analysis.id),
            str(analysis.paper_id),
            analysis.summary,
            json.dumps(analysis.methodology or []),
            json.dumps(analysis.datasets_used or []),
            json.dumps(analysis.key_findings or []),
            json.dumps(analysis.limitations or []),
            json.dumps(analysis.future_work or []),
            analysis.model_used
        ))
        self.sqlite_conn.commit()
        return analysis

    async def _sqlite_get_analysis(self, paper_id: UUID) -> Optional[PaperAnalysis]:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM paper_analysis WHERE paper_id = ?", (str(paper_id),))
        row = cursor.fetchone()
        if not row:
            return None
        return PaperAnalysis(
            id=UUID(row["id"]),
            paper_id=UUID(row["paper_id"]),
            summary=row["summary"],
            methodology=json.loads(row["methodology"] or "[]"),
            datasets_used=json.loads(row["datasets_used"] or "[]"),
            key_findings=json.loads(row["key_findings"] or "[]"),
            limitations=json.loads(row["limitations"] or "[]"),
            future_work=json.loads(row["future_work"] or "[]"),
            analyzed_at=row["analyzed_at"],
            model_used=row["model_used"]
        )

    async def _sqlite_save_review(self, review: LiteratureReview) -> LiteratureReview:
        cursor = self.sqlite_conn.cursor()
        review_id = review.id or str(uuid4())
        review.id = review_id
        cursor.execute("""
            INSERT INTO reviews (
                id, title, query, sections, paper_ids, docx_path, pdf_path, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                query=excluded.query,
                sections=excluded.sections,
                paper_ids=excluded.paper_ids,
                docx_path=excluded.docx_path,
                pdf_path=excluded.pdf_path,
                status=excluded.status,
                updated_at=CURRENT_TIMESTAMP
        """, (
            str(review.id),
            review.title,
            review.query,
            json.dumps(review.sections or {}),
            json.dumps(review.paper_ids or []),
            review.docx_path,
            review.pdf_path,
            review.status
        ))
        self.sqlite_conn.commit()
        return review

    async def _sqlite_get_review(self, review_id: UUID) -> Optional[LiteratureReview]:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM reviews WHERE id = ?", (str(review_id),))
        row = cursor.fetchone()
        if not row:
            return None
        return LiteratureReview(
            id=str(row["id"]),
            title=row["title"],
            query=row["query"],
            sections=json.loads(row["sections"] or "{}"),
            paper_ids=json.loads(row["paper_ids"] or "[]"),
            docx_path=row["docx_path"],
            pdf_path=row["pdf_path"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    async def _sqlite_list_reviews(self, skip: int = 0, limit: int = 10) -> list[LiteratureReview]:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM reviews ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, skip))
        rows = cursor.fetchall()
        reviews = []
        for row in rows:
            reviews.append(LiteratureReview(
                id=str(row["id"]),
                title=row["title"],
                query=row["query"],
                sections=json.loads(row["sections"] or "{}"),
                paper_ids=json.loads(row["paper_ids"] or "[]"),
                docx_path=row["docx_path"],
                pdf_path=row["pdf_path"],
                status=row["status"],
                created_at=row["created_at"],
                updated_at=row["updated_at"]
            ))
        return reviews

    async def _sqlite_delete_review(self, review_id: UUID) -> bool:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("DELETE FROM reviews WHERE id = ?", (str(review_id),))
        self.sqlite_conn.commit()
        return cursor.rowcount > 0

    async def _sqlite_update_review_status(self, review_id: UUID, status: str) -> None:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("UPDATE reviews SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (status, str(review_id)))
        self.sqlite_conn.commit()

    async def _sqlite_get_research_gaps(self, limit: int = 50) -> list[ResearchGap]:
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM research_gaps LIMIT ?", (limit,))
        rows = cursor.fetchall()
        if not rows:
            return [
                ResearchGap(
                    id="gap-001",
                    description="Comparative studies on the efficiency of semantic embeddings (e.g. BGE-M3) against standard hybrid algorithms.",
                    theme_id=None,
                    evidence=["paper_1", "paper_2"],
                    severity="medium",
                    created_at=None
                ),
                ResearchGap(
                    id="gap-002",
                    description="Lack of standardization in graph representation models across multiple isolated databases.",
                    theme_id=None,
                    evidence=["paper_3"],
                    severity="low",
                    created_at=None
                )
            ]
        return [
            ResearchGap(
                id=str(row["id"]),
                description=row["description"],
                theme_id=str(row["theme_id"]) if row["theme_id"] else None,
                evidence=json.loads(row["evidence"] or "[]"),
                severity=row["severity"],
                created_at=row["created_at"],
            )
            for row in rows
        ]
