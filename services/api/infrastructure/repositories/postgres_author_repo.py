from __future__ import annotations
from typing import Any, List, Optional

import asyncpg

from services.api.domain.entities.author import Author
from services.api.domain.interfaces.i_author_repository import IAuthorRepository


class PostgresAuthorRepository(IAuthorRepository):
    """Concrete author repository backed by PostgreSQL via asyncpg.

    Expects the following tables to exist (created via migration):

    .. code-block:: sql

        CREATE TABLE IF NOT EXISTS authors (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name        TEXT NOT NULL,
            affiliation TEXT,
            email       TEXT,
            orcid       TEXT UNIQUE,
            created_at  TIMESTAMPTZ DEFAULT NOW(),
            updated_at  TIMESTAMPTZ DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS paper_authors (
            paper_id    UUID REFERENCES papers(id)  ON DELETE CASCADE,
            author_id   UUID REFERENCES authors(id) ON DELETE CASCADE,
            PRIMARY KEY (paper_id, author_id)
        );
    """

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self) -> None:
        if self.pool is None:
            self.pool = await asyncpg.create_pool(self.dsn, min_size=1, max_size=5)

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    async def save(self, author: Author) -> Author:
        await self.connect()
        assert self.pool is not None

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                if author.orcid:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO authors (name, affiliation, email, orcid)
                        VALUES ($1, $2, $3, $4)
                        ON CONFLICT (orcid)
                        DO UPDATE SET
                            name        = EXCLUDED.name,
                            affiliation = EXCLUDED.affiliation,
                            email       = EXCLUDED.email,
                            updated_at  = NOW()
                        RETURNING *;
                        """,
                        author.name,
                        author.affiliation,
                        author.email,
                        author.orcid,
                    )
                elif author.id:
                    existing = await conn.fetchrow(
                        "SELECT id FROM authors WHERE id = $1", author.id,
                    )
                    if existing:
                        row = await conn.fetchrow(
                            """
                            UPDATE authors SET
                                name=$1, affiliation=$2, email=$3, orcid=$4,
                                updated_at=NOW()
                            WHERE id=$5
                            RETURNING *;
                            """,
                            author.name,
                            author.affiliation,
                            author.email,
                            author.orcid,
                            author.id,
                        )
                    else:
                        row = await conn.fetchrow(
                            """
                            INSERT INTO authors (id, name, affiliation, email, orcid)
                            VALUES ($1, $2, $3, $4, $5)
                            RETURNING *;
                            """,
                            author.id,
                            author.name,
                            author.affiliation,
                            author.email,
                            author.orcid,
                        )
                else:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO authors (name, affiliation, email, orcid)
                        VALUES ($1, $2, $3, $4)
                        RETURNING *;
                        """,
                        author.name,
                        author.affiliation,
                        author.email,
                        author.orcid,
                    )

                # Link to papers if paper_ids were provided
                if author.paper_ids:
                    author_id = str(row["id"])
                    for paper_id in author.paper_ids:
                        await conn.execute(
                            """
                            INSERT INTO paper_authors (paper_id, author_id)
                            VALUES ($1, $2)
                            ON CONFLICT DO NOTHING;
                            """,
                            paper_id,
                            author_id,
                        )

        return self._record_to_author(row)

    async def get_by_id(self, author_id: str) -> Optional[Author]:
        await self.connect()
        assert self.pool is not None
        row = await self.pool.fetchrow("SELECT * FROM authors WHERE id = $1", author_id)
        if row is None:
            return None
        author = self._record_to_author(row)
        author.paper_ids = await self._fetch_paper_ids(author_id)
        return author

    async def get_by_name(self, name: str) -> Optional[Author]:
        await self.connect()
        assert self.pool is not None
        row = await self.pool.fetchrow(
            "SELECT * FROM authors WHERE LOWER(name) = LOWER($1)", name,
        )
        if row is None:
            return None
        author = self._record_to_author(row)
        author.paper_ids = await self._fetch_paper_ids(str(row["id"]))
        return author

    async def list_by_paper_id(self, paper_id: str) -> List[Author]:
        await self.connect()
        assert self.pool is not None
        rows = await self.pool.fetch(
            """
            SELECT a.* FROM authors a
            JOIN paper_authors pa ON pa.author_id = a.id
            WHERE pa.paper_id = $1
            ORDER BY a.name;
            """,
            paper_id,
        )
        authors: List[Author] = []
        for row in rows:
            author = self._record_to_author(row)
            author.paper_ids = await self._fetch_paper_ids(str(row["id"]))
            authors.append(author)
        return authors

    async def delete(self, author_id: str) -> None:
        await self.connect()
        assert self.pool is not None
        await self.pool.execute("DELETE FROM authors WHERE id = $1", author_id)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _fetch_paper_ids(self, author_id: str) -> List[str]:
        assert self.pool is not None
        rows = await self.pool.fetch(
            "SELECT paper_id FROM paper_authors WHERE author_id = $1", author_id,
        )
        return [str(row["paper_id"]) for row in rows]

    def _record_to_author(self, record: asyncpg.Record) -> Author:
        return Author(
            id=str(record["id"]),
            name=record["name"],
            affiliation=record["affiliation"],
            email=record["email"],
            orcid=record["orcid"],
            created_at=record["created_at"],
            updated_at=record["updated_at"],
        )
