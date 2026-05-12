"""
Pinecone client singleton for ThinkMiles RAG.
Creates the index on first use if it doesn't exist.
"""

import os
import time

from pinecone import Pinecone, ServerlessSpec

INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "thinkmiles")
DIMENSION = 1536  # text-embedding-3-small


def get_pinecone_index():
    api_key = os.environ["PINECONE_API_KEY"]
    pc = Pinecone(api_key=api_key)

    existing = [idx.name for idx in pc.list_indexes()]
    if INDEX_NAME not in existing:
        pc.create_index(
            name=INDEX_NAME,
            dimension=DIMENSION,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )
        # Wait for index to be ready
        while not pc.describe_index(INDEX_NAME).status["ready"]:
            time.sleep(1)

    return pc.Index(INDEX_NAME)
