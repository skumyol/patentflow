"""AI draft prompt builder + LLM generation.

Per spec 005-ai-drafts.md: three fixed Python string templates
(itiraz, savunma, email). No plugin/registry system — solve for
the templates we actually have, not a variety we don't.
"""

import httpx

from app.core.settings import settings
from app.models import PatentFile


class UnknownTemplateError(ValueError):
    pass


_TEMPLATES: dict[str, str] = {
    "itiraz": (
        "Aşağıdaki patent dosyası için bir itiraz dilekçesi taslağı hazırla.\n"
        "Resmi dilekçe formatına uygun, profesyonel Türkçe hukuki dil kullan.\n\n"
        "Dosya bilgileri:\n"
        "  Başvuru no: {application_no}\n"
        "  Başlık: {title}\n"
        "  Başvuru sahibi: {applicant}\n\n"
        "Ek parametreler: {params}\n\n"
        "Lütfen taslağı hazırla."
    ),
    "savunma": (
        "Aşağıdaki patent dosyası için bir savunma dilekçesi taslağı hazırla.\n"
        "Resmi dilekçe formatına uygun, profesyonel Türkçe hukuki dil kullan.\n\n"
        "Dosya bilgileri:\n"
        "  Başvuru no: {application_no}\n"
        "  Başlık: {title}\n"
        "  Başvuru sahibi: {applicant}\n\n"
        "Ek parametreler: {params}\n\n"
        "Lütfen taslağı hazırla."
    ),
    "email": (
        "Aşağıdaki patent dosyası hakkında müvekkile bir e-posta taslağı hazırla.\n"
        "Profesyonel, net ve anlaşılır bir dil kullan.\n\n"
        "Dosya bilgileri:\n"
        "  Başvuru no: {application_no}\n"
        "  Başlık: {title}\n"
        "  Başvuru sahibi: {applicant}\n\n"
        "Ek parametreler: {params}\n\n"
        "Lütfen e-posta taslağını konu satırı ile birlikte hazırla."
    ),
}


def build_prompt(template_name: str, file: PatentFile, params: dict) -> str:
    """Raises UnknownTemplateError on unknown template_name."""
    template = _TEMPLATES.get(template_name)
    if template is None:
        raise UnknownTemplateError(
            f"Unknown template_name: {template_name!r}. "
            f"Available: {', '.join(sorted(_TEMPLATES))}"
        )
    return template.format(
        application_no=file.application_no,
        title=file.title or "(belirtilmemiş)",
        applicant=file.applicant or "(belirtilmemiş)",
        params=params,
    )


async def generate(prompt: str) -> tuple[str, int]:
    """Returns (output_text, token_usage). Reuses the OpenRouter
    httpx client pattern from the OCR module — same provider,
    text-only call."""
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set — AI draft generation "
            "cannot proceed until it is."
        )

    async with httpx.AsyncClient(
        base_url=settings.openrouter_base_url, timeout=120.0
    ) as client:
        response = await client.post(
            "/chat/completions",
            headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
            json={
                "model": settings.openrouter_text_model,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
            },
        )
        response.raise_for_status()
        raw = response.json()

    text = raw["choices"][0]["message"]["content"]
    usage = raw.get("usage", {}).get("total_tokens", 0)
    return text, usage
