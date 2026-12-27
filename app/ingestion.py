# import chromadb
# import os
import io
import uuid
import hashlib
import re
import logging
from typing import Optional
from pypdf import PdfReader
import docx
from dotenv import load_dotenv
from app.services import embedder
from app.postgres_search import index_document_and_chunks
# from fastapi.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)
load_dotenv()

# --- Old ChromaDB Setup (commented out) ---
# # Local Chromadb Setup
# # Persistent Chroma client - saves data to disk in chroma_db/ folder
# # chroma_client = chromadb.PersistentClient(path="./chroma_db")
#
# # Remote Chromadb Setup
# chroma_client = chromadb.CloudClient(
#     api_key=os.getenv("CHROMA_API_KEY"),
#     tenant=os.getenv("CHROMA_TENANT"),
#     database=os.getenv("CHROMA_DATABASE")
# )
#
# COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "ragify_docs")
# collection = chroma_client.get_or_create_collection(
#     name=COLLECTION_NAME,
#     metadata={"hnsw:space": "cosine"}
# )

SECTION_PATTERN = re.compile(r'(\d+\.\d+\s+[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,4})\n')


def detect_sections(text: str) -> list[str]:
    """
    Splits text into sections at detected numbered headers (e.g. "5.3 Optimizer").
    Each returned section includes its own header at the start.
    If no headers are found, returns the whole text as a single section.
    """
    matches = list(SECTION_PATTERN.finditer(text))
    if not matches:
        return [text]

    sections = []
    start = 0
    for match in matches:
        header_start = match.start()
        if header_start > start:
            sections.append(text[start:header_start])
        start = header_start

    sections.append(text[start:])
    return [s for s in sections if s.strip()]


def _chunk_section(text: str, chunk_size: int = 200, overlap: int = 50) -> list[str]:
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    chunks = []
    current_chunk_sentences = []
    current_word_count = 0

    for sentence in sentences:
        sentence_word_count = len(sentence.split())

        if current_word_count + sentence_word_count > chunk_size and current_chunk_sentences:
            chunks.append(" ".join(current_chunk_sentences))

            overlap_sentences = []
            overlap_word_count = 0
            for s in reversed(current_chunk_sentences):
                w = len(s.split())
                if overlap_word_count + w > overlap:
                    break
                overlap_sentences.insert(0, s)
                overlap_word_count += w

            current_chunk_sentences = overlap_sentences
            current_word_count = overlap_word_count

        current_chunk_sentences.append(sentence)
        current_word_count += sentence_word_count

    if current_chunk_sentences:
        chunks.append(" ".join(current_chunk_sentences))

    return chunks


def chunk_text(text: str, chunk_size: int = 200, overlap: int = 50) -> list[str]:
    sections = detect_sections(text)
    all_chunks = []
    for section in sections:
        all_chunks.extend(_chunk_section(section, chunk_size, overlap))
    logger.info(f"Chunking complete: {len(all_chunks)} chunks from {len(sections)} section(s)")
    return all_chunks


def embed_chunks(chunks: list[str]) -> list[list[float]]:
    embeddings = embedder.embed_texts(chunks)
    logger.info(f"Embedded {len(chunks)} chunks")
    return embeddings


# --- Old ChromaDB Upsert Helper (commented out) ---
# def _upsert_chroma_chunks(
#     document_id: str,
#     chunks: list[str],
#     embeddings: list[list[float]],
#     source_filename: str,
#     is_public: bool,
#     user_id: Optional[str],
#     stale_doc_ids: list[str],
# ) -> None:
#     for old_doc_id in stale_doc_ids:
#         collection.delete(where={"document_id": old_doc_id})
#
#     ids = [f"{document_id}:{i}" for i in range(len(chunks))]
#     metadatas = [
#         {
#             "document_id": document_id,
#             "source": source_filename,
#             "chunk_index": i,
#             "char_length": len(chunks[i]),
#             "is_public": is_public,
#             "user_id": user_id or "",
#         }
#         for i in range(len(chunks))
#     ]
#
#     collection.upsert(
#         ids=ids,
#         embeddings=embeddings,
#         documents=chunks,
#         metadatas=metadatas,
#     )
#     logger.info(f"Stored {len(chunks)} chunks in ChromaDB for doc {document_id} ({source_filename})")


async def store_chunks(
    chunks: list[str],
    embeddings: list[list[float]],
    source_filename: str,
    file_hash: str,
    is_public: bool,
    user_id: Optional[str],
) -> str:
    """
    Generates a UUID document_id and atomically persists the parent document +
    child chunks (with tsvector + pgvector embeddings) in PostgreSQL.
    """
    document_id = str(uuid.uuid4())
    ids = [f"{document_id}:{index}" for index in range(len(chunks))]

    stale_doc_ids = await index_document_and_chunks(
        document_id=document_id,
        filename=source_filename,
        file_hash=file_hash,
        chunks=chunks,
        embeddings=embeddings,
        ids=ids,
        is_public=is_public,
        user_id=user_id,
    )
    logger.info(f"Stored {len(chunks)} chunks (with embeddings) in Postgres for doc {document_id} ({source_filename})")

    # --- Old ChromaDB call (commented out) ---
    # await run_in_threadpool(
    #     _upsert_chroma_chunks,
    #     document_id,
    #     chunks,
    #     embeddings,
    #     source_filename,
    #     is_public,
    #     user_id,
    #     stale_doc_ids,
    # )

    return document_id


def parse_file(filename: str, content: bytes) -> str:
    if filename.lower().endswith(".txt"):
        text = content.decode("utf-8")
    elif filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        text = ""
        for page in reader.pages:
            text += (page.extract_text() or "") + "\n"
    elif filename.lower().endswith(".docx"):
        document = docx.Document(io.BytesIO(content))
        text = ""
        for element in document.element.body:
            if element.tag.endswith("}p"):
                para = docx.text.paragraph.Paragraph(element, document)
                if para.text.strip():
                    text += para.text + "\n"
            elif element.tag.endswith("}tbl"):
                table = docx.table.Table(element, document)
                text += "\n[TABLE]\n"
                for row in table.rows:
                    text += " | ".join(cell.text.strip() for cell in row.cells) + "\n"
                text += "[/TABLE]\n"
    else:
        logger.error(f"Unsupported file type attempted: {filename}")
        raise ValueError(f"Unsupported file type: {filename}")

    logger.info(f"Parsed {filename}: {len(text)} characters extracted")
    return text


def get_chunk_id(source_filename: str, chunk_index: int, text: str) -> str:
    content_hash = hashlib.md5(text.encode("utf-8")).hexdigest()[:10]
    return f"{source_filename}#chunk_{chunk_index}_{content_hash}"


def compute_file_hash(content: bytes) -> str:
    """Returns the SHA-256 hex digest of raw uploaded file bytes."""
    return hashlib.sha256(content).hexdigest()