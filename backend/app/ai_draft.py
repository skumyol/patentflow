"""AI draft prompt builder + LLM generation.

Per spec 005-ai-drafts.md: three fixed Python string templates
(itiraz, savunma, email). No plugin/registry system — solve for
the templates we actually have, not a variety we don't.

Prompt text and system prompts are centralised in ``app/prompts.py``.
Safety guardrails (``FORBIDDEN_PATTERNS``, ``safety_check``) enforce
the AI governance spec (SYS-AI-001): no claiming filing completion,
no inventing dates or application numbers.
"""

import httpx

from app.core.settings import settings
from app.models import PatentFile
from app.prompts import (
    FORBIDDEN_PATTERNS,
    draft_system_prompt,
    get_draft_template,
    safety_check,
)


class UnknownTemplateError(ValueError):
    pass


def build_prompt(template_name: str, file: PatentFile, params: dict) -> str:
    """Raises UnknownTemplateError on unknown template_name."""
    template = get_draft_template(template_name)
    if template is None:
        from app.prompts import draft_template_names
        raise UnknownTemplateError(
            f"Unknown template_name: {template_name!r}. "
            f"Available: {', '.join(draft_template_names())}"
        )
    return template.format(
        application_no=file.application_no,
        title=file.title or "(belirtilmemiş)",
        applicant=file.applicant or "(belirtilmemiş)",
        params=params,
    )


async def generate(
    prompt: str,
    *,
    system: str | None = None,
    json_mode: bool = False,
) -> tuple[str, int]:
    """Returns (output_text, token_usage). Reuses the OpenRouter
    httpx client pattern from the OCR module — same provider,
    text-only call.

    Parameters:
        prompt: The user-message content.
        system: Optional system-message content for role/constraints.
            When provided, sent as a separate ``role: "system"`` message
            before the user message — best practice for production prompts.
        json_mode: When True, sets ``response_format`` to
            ``{"type": "json_object"}`` so the provider enforces JSON at
            the token level. The prompt must still contain the word
            "JSON" for OpenAI-compatible providers.
    """
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set — AI draft generation "
            "cannot proceed until it is."
        )

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload: dict = {
        "model": settings.openrouter_text_model,
        "messages": messages,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(
        base_url=settings.openrouter_base_url, timeout=120.0
    ) as client:
        response = await client.post(
            "/chat/completions",
            headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
            json=payload,
        )
        response.raise_for_status()
        raw = response.json()

    text = raw["choices"][0]["message"]["content"]
    usage = raw.get("usage", {}).get("total_tokens", 0)
    return text, usage


__all__ = [
    "FORBIDDEN_PATTERNS",
    "UnknownTemplateError",
    "build_prompt",
    "draft_system_prompt",
    "generate",
    "safety_check",
]
