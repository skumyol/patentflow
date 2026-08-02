import base64
from abc import ABC, abstractmethod

import httpx

from app.core.settings import settings


class ConfigurationError(RuntimeError):
    """Raised at call time (not import time) when required config is
    missing -- lets the app start and the worker run without a key, and
    fails just the one document being processed with a readable message."""


class VisionEncoder(ABC):
    @abstractmethod
    async def encode(self, image_bytes: bytes) -> dict:
        """Returns at minimum {'text': str, 'raw': dict}."""


class Qwen35Encoder(VisionEncoder):
    """Single implementation per docs/adr/0001-ocr-vlm-model-selection.md --
    no factory, no fallback chain, until real accuracy data says we need one."""

    async def encode(self, image_bytes: bytes) -> dict:
        if not settings.openrouter_api_key:
            raise ConfigurationError(
                "OPENROUTER_API_KEY is not set -- this document can't be "
                "processed until it is. See docs/architecture/versions.md."
            )

        b64 = base64.b64encode(image_bytes).decode()
        async with httpx.AsyncClient(base_url=settings.openrouter_base_url, timeout=60.0) as client:
            response = await client.post(
                "/chat/completions",
                headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
                json={
                    "model": settings.openrouter_vision_model,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                                },
                                {
                                    "type": "text",
                                    "text": (
                                        "Extract all text from this Turkish patent "
                                        "office document verbatim, preserving line "
                                        "breaks."
                                    ),
                                },
                            ],
                        }
                    ],
                },
            )
            response.raise_for_status()
            raw = response.json()

        text = raw["choices"][0]["message"]["content"]
        return {"text": text, "raw": raw}

    def encode_sync(self, image_bytes: bytes) -> dict:
        """Sync wrapper for use in Procrastinate tasks (which are sync).
        Runs the async encode() in a fresh event loop."""
        import asyncio

        return asyncio.run(self.encode(image_bytes))
