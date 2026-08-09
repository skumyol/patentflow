"""BGE-M3 embedding client via OpenRouter (ADR-0018 / spec 033).

Uses POST /api/v1/embeddings with model baai/bge-m3 (1024 dimensions,
100+ languages including Turkish, 8192 token context). Reuses the
existing OpenRouter API key (ADR-0006).
"""

from __future__ import annotations

import logging

import httpx

from app.core.settings import settings

logger = logging.getLogger(__name__)

_EMBEDDING_ENDPOINT = "/embeddings"


async def embed_text(text: str) -> list[float]:
    """Embed a single text with BGE-M3 via OpenRouter.

    Returns a 1024-dimensional float vector.
    Raises RuntimeError if OPENROUTER_API_KEY is not set.
    Raises httpx.HTTPStatusError on API failure.
    """
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set — embedding generation "
            "cannot proceed until it is."
        )

    async with httpx.AsyncClient(
        base_url=settings.openrouter_base_url, timeout=60.0
    ) as client:
        response = await client.post(
            _EMBEDDING_ENDPOINT,
            headers={
                "Authorization": f"Bearer {settings.openrouter_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.openrouter_embedding_model,
                "input": text,
            },
        )
        response.raise_for_status()
        raw = response.json()

    # OpenRouter embeddings response: {"data": [{"embedding": [...]}], ...}
    return raw["data"][0]["embedding"]


async def embed_batch(texts: list[str]) -> list[list[float]]:
    """Embed multiple texts. Batches to respect API limits.

    Returns a list of 1024-dimensional float vectors, one per input text.
    """
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set — embedding generation "
            "cannot proceed until it is."
        )

    results: list[list[float]] = []
    batch_size = 64  # conservative batch size for BGE-M3

    async with httpx.AsyncClient(
        base_url=settings.openrouter_base_url, timeout=120.0
    ) as client:
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            response = await client.post(
                _EMBEDDING_ENDPOINT,
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.openrouter_embedding_model,
                    "input": batch,
                },
            )
            response.raise_for_status()
            raw = response.json()
            # Sort by index to preserve order
            data = sorted(raw["data"], key=lambda d: d.get("index", 0))
            results.extend([d["embedding"] for d in data])

    return results
