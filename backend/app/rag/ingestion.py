"""
One-time ingestion script: embeds all knowledge + route docs and upserts to Pinecone.

Run from project root:
  python -m backend.app.rag.ingestion
or from backend/:
  python -m app.rag.ingestion
"""

import math
import os
import sys
from pathlib import Path

# Allow running from backend/ or project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

# Load .env from project root
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parents[3] / ".env")
except ImportError:
    pass

try:
    from backend.app.rag.embedder import embed_texts
    from backend.app.rag.knowledge_generator import generate_all_documents
    from backend.app.rag.pinecone_client import get_pinecone_index
except ImportError:
    from app.rag.embedder import embed_texts
    from app.rag.knowledge_generator import generate_all_documents
    from app.rag.pinecone_client import get_pinecone_index

BATCH_SIZE = 100  # Pinecone upsert batch size


def _upsert_docs(index, docs: list[dict], namespace: str) -> None:
    """Embed docs in batches and upsert to Pinecone."""
    total = len(docs)
    num_batches = math.ceil(total / BATCH_SIZE)
    print(f"  Upserting {total} docs to namespace='{namespace}' in {num_batches} batches...")

    for batch_idx in range(num_batches):
        batch = docs[batch_idx * BATCH_SIZE : (batch_idx + 1) * BATCH_SIZE]
        texts = [d["text"] for d in batch]
        embeddings = embed_texts(texts)

        vectors = [
            {
                "id": d["id"],
                "values": emb,
                "metadata": {**d["metadata"], "text": d["text"]},
            }
            for d, emb in zip(batch, embeddings)
        ]
        index.upsert(vectors=vectors, namespace=namespace)
        print(f"    Batch {batch_idx + 1}/{num_batches} done ({len(batch)} docs)")


def run_ingestion() -> None:
    print("=== ThinkMiles RAG Ingestion ===\n")

    print("Connecting to Pinecone...")
    index = get_pinecone_index()
    print("  Connected.\n")

    print("Generating documents...")
    knowledge_docs, route_docs = generate_all_documents()
    print(f"\n  Total knowledge docs: {len(knowledge_docs)}")
    print(f"  Total route docs: {len(route_docs)}\n")

    print("Embedding and upserting knowledge docs...")
    _upsert_docs(index, knowledge_docs, namespace="knowledge")

    print("\nEmbedding and upserting route docs...")
    _upsert_docs(index, route_docs, namespace="routes")

    stats = index.describe_index_stats()
    print(f"\n=== Ingestion complete ===")
    print(f"Index stats: {stats}")


if __name__ == "__main__":
    run_ingestion()
