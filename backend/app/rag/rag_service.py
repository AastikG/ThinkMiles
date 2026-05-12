"""
RAG query service for ThinkMiles.

Given a natural-language query:
1. Embeds the query.
2. Retrieves top-k docs from both Pinecone namespaces (knowledge + routes).
3. Generates a grounded answer with GPT-4o-mini.
"""

import os
from openai import OpenAI

try:
    from backend.app.rag.embedder import embed_text
    from backend.app.rag.pinecone_client import get_pinecone_index
except ImportError:
    from app.rag.embedder import embed_text
    from app.rag.pinecone_client import get_pinecone_index

_openai_client: OpenAI | None = None


def _get_openai() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        _openai_client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _openai_client


def _retrieve(query_vector: list[float], namespace: str, top_k: int) -> list[dict]:
    index = get_pinecone_index()
    result = index.query(
        vector=query_vector,
        top_k=top_k,
        namespace=namespace,
        include_metadata=True,
    )
    return [
        {
            "score": match.score,
            "text": match.metadata.get("text", ""),
            "metadata": {k: v for k, v in match.metadata.items() if k != "text"},
        }
        for match in result.matches
    ]


def query_rag(query: str, top_k: int = 5) -> dict:
    """
    Main RAG entry point. Returns:
      {
        "answer": str,
        "sources": [{"score": float, "text": str, "metadata": dict}, ...]
      }
    """
    query_vector = embed_text(query)

    knowledge_hits = _retrieve(query_vector, namespace="knowledge", top_k=top_k)
    route_hits = _retrieve(query_vector, namespace="routes", top_k=top_k)

    all_hits = sorted(knowledge_hits + route_hits, key=lambda h: h["score"], reverse=True)[:top_k]

    context_blocks = "\n\n".join(
        f"[Source {i + 1}] {h['text']}" for i, h in enumerate(all_hits)
    )

    system_prompt = (
        "You are ThinkMiles, an expert in airline award travel and credit card points optimization. "
        "Answer the user's question using ONLY the provided context. "
        "Be specific, actionable, and concise. If the context doesn't contain enough information, "
        "say so honestly rather than guessing."
    )

    user_prompt = f"""Context:
{context_blocks}

Question: {query}

Answer:"""

    client = _get_openai()
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
        max_tokens=600,
    )

    answer = response.choices[0].message.content or ""
    return {"answer": answer.strip(), "sources": all_hits}
