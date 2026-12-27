import os
import re
from typing import Optional
from dotenv import load_dotenv
from app.db.database import get_db_pool

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def _to_pgvector(vec: list[float]) -> str:
    """Formats a float list as a pgvector literal string: '[0.1,0.2,...]'."""
    return "[" + ",".join(str(x) for x in vec) + "]"


def build_or_query(question: str) -> str:
    """
    Converts a natural-language question into an OR-joined tsquery string,
    so a chunk matching ANY significant word is returned, not just chunks
    matching ALL words.
    """
    words = re.findall(r"\w+", question.lower())
    stopwords = {
        "what", "is", "are", "was", "were", "the", "a", "an", "used",
        "to", "in", "of", "for", "how", "many", "does", "do", "on",
        "which", "and", "or",
    }
    keywords = [w for w in words if w not in stopwords]
    if not keywords:
        return question  # fallback: don't break if everything got filtered out
    return " | ".join(keywords)


async def check_duplicate_document(
    file_hash: str,
    is_public: bool,
    user_id: Optional[str],
) -> Optional[dict]:
    """
    Checks if a document with the exact SHA-256 file_hash already exists
    within the caller's ownership scope.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if is_public:
            row = await conn.fetchrow(
                """
                SELECT id AS document_id, filename, chunk_count
                FROM documents
                WHERE is_public = TRUE AND file_hash = $1
                LIMIT 1
                """,
                file_hash,
            )
        else:
            row = await conn.fetchrow(
                """
                SELECT id AS document_id, filename, chunk_count
                FROM documents
                WHERE is_public = FALSE AND user_id = $1 AND file_hash = $2
                LIMIT 1
                """,
                user_id,
                file_hash,
            )
        return dict(row) if row else None


# --- Old index_document_and_chunks (without embeddings, commented out) ---
# async def index_document_and_chunks(
#     document_id: str,
#     filename: str,
#     file_hash: str,
#     chunks: list[str],
#     ids: list[str],
#     is_public: bool,
#     user_id: Optional[str],
# ) -> list[str]:
#     ...
#     await conn.executemany(
#         """
#         INSERT INTO chunks (id, document_id, chunk_index, text, source, is_public, user_id)
#         VALUES ($1, $2, $3, $4, $5, $6, $7)
#         """,
#         [
#             (cid, document_id, idx, text, filename, is_public, user_id)
#             for idx, (cid, text) in enumerate(zip(ids, chunks))
#         ],
#     )


async def index_document_and_chunks(
    document_id: str,
    filename: str,
    file_hash: str,
    chunks: list[str],
    embeddings: list[list[float]],
    ids: list[str],
    is_public: bool,
    user_id: Optional[str],
) -> list[str]:
    """
    Atomically replaces any prior version of the same filename within the same
    ownership scope, inserts the new parent `documents` record, and bulk-inserts
    all child `chunks` with ownership flags and pgvector embeddings.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            if is_public:
                old_rows = await conn.fetch(
                    """
                    DELETE FROM documents
                    WHERE is_public = TRUE AND filename = $1
                    RETURNING id
                    """,
                    filename,
                )
            else:
                old_rows = await conn.fetch(
                    """
                    DELETE FROM documents
                    WHERE is_public = FALSE AND user_id = $1 AND filename = $2
                    RETURNING id
                    """,
                    user_id,
                    filename,
                )

            stale_doc_ids = [r["id"] for r in old_rows]

            await conn.execute(
                """
                INSERT INTO documents (id, filename, file_hash, is_public, user_id, chunk_count)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                document_id,
                filename,
                file_hash,
                is_public,
                user_id,
                len(chunks),
            )

            await conn.executemany(
                """
                INSERT INTO chunks (id, document_id, chunk_index, text, source, is_public, user_id, embedding)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8::vector)
                """,
                [
                    (cid, document_id, idx, text, filename, is_public, user_id, _to_pgvector(emb))
                    for idx, (cid, text, emb) in enumerate(zip(ids, chunks, embeddings))
                ],
            )

            return stale_doc_ids


async def vector_search(
    query_embedding: list[float],
    is_public: bool,
    user_id: Optional[str],
    top_k: int = 20,
    similarity_threshold: float = 0.3,
) -> tuple[dict, list[str]]:
    """
    Scoped semantic search using pgvector cosine distance (<=>).
    Returns (chunk_lookup, filtered_vector_ids).
    """
    vec_str = _to_pgvector(query_embedding)
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if is_public:
            rows = await conn.fetch(
                """
                SELECT id, document_id, source, chunk_index, text, is_public, user_id,
                       1 - (embedding <=> $1::vector) AS similarity
                FROM chunks
                WHERE is_public = TRUE AND embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $2
                """,
                vec_str,
                top_k,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT id, document_id, source, chunk_index, text, is_public, user_id,
                       1 - (embedding <=> $1::vector) AS similarity
                FROM chunks
                WHERE is_public = FALSE AND user_id = $2 AND embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $3
                """,
                vec_str,
                user_id,
                top_k,
            )

    chunk_lookup = {}
    filtered_vector_ids = []
    for r in rows:
        cid = r["id"]
        chunk_lookup[cid] = {
            "text": r["text"],
            "metadata": {
                "document_id": r["document_id"],
                "source": r["source"],
                "chunk_index": r["chunk_index"],
                "char_length": len(r["text"]),
                "is_public": r["is_public"],
                "user_id": r["user_id"] or "",
            },
        }
        if r["similarity"] >= similarity_threshold:
            filtered_vector_ids.append(cid)

    return chunk_lookup, filtered_vector_ids


async def keyword_search(
    question: str,
    is_public: bool,
    user_id: Optional[str],
    top_k: int = 20,
) -> list[str]:
    """
    Scoped full-text search using Postgres tsvector/tsquery ranking.
    Only searches chunks belonging to the caller's ownership scope.
    """
    query_string = build_or_query(question)
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if is_public:
            rows = await conn.fetch(
                """
                SELECT id, ts_rank(search_vector, query) AS rank
                FROM chunks, to_tsquery('english', $1) query
                WHERE is_public = TRUE
                  AND search_vector @@ query
                ORDER BY rank DESC
                LIMIT $2
                """,
                query_string,
                top_k,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT id, ts_rank(search_vector, query) AS rank
                FROM chunks, to_tsquery('english', $1) query
                WHERE is_public = FALSE
                  AND user_id = $2
                  AND search_vector @@ query
                ORDER BY rank DESC
                LIMIT $3
                """,
                query_string,
                user_id,
                top_k,
            )

        return [row["id"] for row in rows]


async def get_chunks_by_ids(ids: list[str]) -> dict:
    """Fetches chunk text and metadata from Postgres for keyword-only hits."""
    if not ids:
        return {}
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, document_id, source, chunk_index, text, is_public, user_id
            FROM chunks
            WHERE id = ANY($1::text[])
            """,
            ids,
        )
    return {
        r["id"]: {
            "text": r["text"],
            "metadata": {
                "document_id": r["document_id"],
                "source": r["source"],
                "chunk_index": r["chunk_index"],
                "char_length": len(r["text"]),
                "is_public": r["is_public"],
                "user_id": r["user_id"] or "",
            },
        }
        for r in rows
    }
