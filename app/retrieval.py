# from app.ingestion import collection
# import time
# import httpx
import logging
from typing import Optional
from fastapi.concurrency import run_in_threadpool
from app.postgres_search import keyword_search, vector_search, get_chunks_by_ids
from app.services import embedder, reranker

logger = logging.getLogger(__name__)


# --- Old ChromaDB Filter & Vector Search (commented out) ---
# def _build_chroma_where(is_public: bool, user_id: Optional[str]) -> dict:
#     """Builds the strict tenant isolation filter for ChromaDB queries."""
#     if is_public:
#         return {"is_public": True}
#     return {
#         "$and": [
#             {"is_public": False},
#             {"user_id": user_id},
#         ]
#     }
#
#
# def _vector_search_sync(
#     question: str,
#     where_filter: dict,
#     candidate_k: int,
#     similarity_threshold: float,
# ) -> tuple[dict, list[str]]:
#     """Synchronous ChromaDB vector search helper executed in a worker thread."""
#     question_embedding = [embedder.embed_query(question)]
#
#     results = None
#     for attempt in range(3):
#         try:
#             results = collection.query(
#                 query_embeddings=question_embedding,
#                 n_results=candidate_k,
#                 where=where_filter,
#             )
#             break
#         except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadTimeout):
#             if attempt == 2:
#                 raise
#             time.sleep(0.5 * (attempt + 1))
#
#     documents = results["documents"][0] if results["documents"] else []
#     distances = results["distances"][0] if results["distances"] else []
#     metadatas = results["metadatas"][0] if results["metadatas"] else []
#     vector_ids = results["ids"][0] if results["ids"] else []
#
#     chunk_lookup = {}
#     filtered_vector_ids = []
#     for chunk_id, doc, dist, meta in zip(vector_ids, documents, distances, metadatas):
#         similarity = 1.0 - dist
#         chunk_lookup[chunk_id] = {"text": doc, "metadata": meta}
#         if similarity >= similarity_threshold:
#             filtered_vector_ids.append(chunk_id)
#
#     return chunk_lookup, filtered_vector_ids


async def retrieve_relevant_chunks(
    question: str,
    is_public: bool,
    user_id: Optional[str],
    top_k: int = 5,
    candidate_k: int = 20,
    similarity_threshold: float = 0.2,
    rerank_threshold: float = -2.5,
):
    """
    Tenant-isolated hybrid retrieval pipeline (unified Neon PostgreSQL):
    1. Scoped Vector search (pgvector) - top candidate_k, cosine pre-filtered.
    2. Scoped Keyword search (Postgres full-text) - top candidate_k.
    3. Merge both ranked lists via Reciprocal Rank Fusion.
    4. Re-rank the fused candidates with cross-encoder / Gemini listwise reranker.
    5. Return top_k.
    """
    logger.info(f"Retrieving for question: '{question}' (is_public={is_public}, user_id={user_id})")

    # --- Old ChromaDB Stage 1 (commented out) ---
    # where_filter = _build_chroma_where(is_public=is_public, user_id=user_id)
    # chunk_lookup, filtered_vector_ids = await run_in_threadpool(
    #     _vector_search_sync,
    #     question,
    #     where_filter,
    #     candidate_k,
    #     similarity_threshold,
    # )

    # Stage 1: Scoped Vector Search (pgvector)
    query_embedding = await run_in_threadpool(embedder.embed_query, question)
    chunk_lookup, filtered_vector_ids = await vector_search(
        query_embedding=query_embedding,
        is_public=is_public,
        user_id=user_id,
        top_k=candidate_k,
        similarity_threshold=similarity_threshold,
    )
    logger.info(f"Vector search: {len(filtered_vector_ids)}/{candidate_k} passed threshold")

    # Stage 2: Scoped Keyword Search (Postgres tsvector)
    keyword_ids = await keyword_search(
        question=question,
        is_public=is_public,
        user_id=user_id,
        top_k=candidate_k,
    )

    missing_ids = [cid for cid in keyword_ids if cid not in chunk_lookup]
    if missing_ids:
        # --- Old ChromaDB fetch (commented out) ---
        # fetched = await run_in_threadpool(
        #     collection.get,
        #     ids=missing_ids,
        #     include=["documents", "metadatas"],
        # )
        # for cid, doc, meta in zip(fetched["ids"], fetched["documents"], fetched["metadatas"]):
        #     chunk_lookup[cid] = {"text": doc, "metadata": meta}
        chunk_lookup.update(await get_chunks_by_ids(missing_ids))

    logger.info(f"Keyword search: {len(keyword_ids)} results")

    # Stage 3: Merge rankings via RRF
    fused_ids = reciprocal_rank_fusion(filtered_vector_ids, keyword_ids)
    if not fused_ids:
        return []

    logger.info(f"Fused candidates: {len(fused_ids)}")

    # Stage 4: Re-rank
    candidates = [chunk_lookup[cid] for cid in fused_ids if cid in chunk_lookup]
    reranked = await run_in_threadpool(reranker.rerank, question, candidates, top_k)
    final_results = [
        item for item in reranked
        if item.get("score", 0.0) >= rerank_threshold
    ]

    logger.info(f"Returning {len(final_results)}/{len(reranked)} above rerank_threshold={rerank_threshold}")
    return final_results


def reciprocal_rank_fusion(vector_ids: list[str], keyword_ids: list[str], k: int = 60) -> list[str]:
    scores = {}
    for rank, chunk_id in enumerate(vector_ids):
        scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (k + rank + 1)
    for rank, chunk_id in enumerate(keyword_ids):
        scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (k + rank + 1)
    fused = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [chunk_id for chunk_id, score in fused]