"""Centralised LLM prompts — system prompts, prompt builders, and safety
guardrails for all AI tasks.

Per the AI governance spec (SYS-AI-001) and production prompt best practices:
- Each task has a dedicated system prompt defining role, constraints, and
  failure behaviour.
- Prompt builders separate stable instructions from runtime data using
  ``###`` delimiters.
- JSON-returning prompts specify the schema inline AND rely on
  ``response_format`` enforcement at the API level (see ``generate()``).
- ``FORBIDDEN_PATTERNS`` + ``safety_check()`` enforce the governance rule
  that AI must not claim a filing is complete or issue final legal advice.

Specs: 005 (AI drafts), 033 (prior-art search), 034 (classification), 035
(claim comparison). The JSON output shapes defined in those specs are
preserved exactly — only the prompt text quality is improved.
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Safety guardrails (AI governance spec SYS-AI-001)
# ---------------------------------------------------------------------------

# Patterns that indicate the model is claiming a filing is complete or
# delivering final legal advice — both explicitly disallowed.
FORBIDDEN_PATTERNS: list[str] = [
    # Turkish — claiming filing completion
    "başvuru tamamlandı",
    "başvuru yapıldı",
    "dosya açıldı",
    "patent alındı",
    "patent verildi",
    "tescil tamamlandı",
    # English — claiming filing completion
    "filing completed",
    "application filed",
    "patent granted",
    "patent issued",
    "registration completed",
    # Turkish — final legal advice
    "nihai görüş",
    "kesin hukuki görüş",
    "kesin olarak",
    "hukuki kesin",
    # English — final legal advice
    "final legal opinion",
    "definitive legal advice",
]

# Matches ISO dates (YYYY-MM-DD or DD.MM.YYYY) and Turkish patent
# application numbers (YYYY/NNNNN) — used to flag any date/number in the
# output that wasn't in the input context.
_DATE_RE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4})\b")
_APP_NO_RE = re.compile(r"\b\d{4}/\d{4,6}\b")


def safety_check(
    output_text: str,
    *,
    context: str = "",
    application_no: str | None = None,
) -> list[str]:
    """Return a list of safety warnings for an AI-generated text.

    Checks (per AI governance spec):
    1. No forbidden pattern that claims filing completion or final legal
       advice.
    2. No application number in the output that wasn't in the context or
       the known ``application_no``.
    3. No ISO/Turkish date in the output that wasn't in the context.

    Returns an empty list if the output is clean. The caller decides
    whether to strip, flag, or reject the output based on the warnings.
    """
    warnings: list[str] = []
    lower = output_text.lower()

    for pattern in FORBIDDEN_PATTERNS:
        if pattern in lower:
            warnings.append(
                f"Forbidden pattern detected: {pattern!r} — AI output must "
                f"not claim filing completion or deliver final legal advice."
            )

    # Check for application numbers not in context
    known_app_nos: set[str] = set()
    if application_no:
        known_app_nos.add(application_no)
    # Also extract any app numbers already in the context
    known_app_nos.update(_APP_NO_RE.findall(context))

    for match in _APP_NO_RE.findall(output_text):
        if match not in known_app_nos:
            warnings.append(
                f"Application number {match!r} appears in output but was "
                f"not in the input context — possible hallucination."
            )

    # Check for dates not in context
    known_dates: set[str] = set(_DATE_RE.findall(context))
    if application_no:
        known_dates.update(_DATE_RE.findall(application_no))

    for match in _DATE_RE.findall(output_text):
        if match not in known_dates:
            warnings.append(
                f"Date {match!r} appears in output but was not in the "
                f"input context — possible hallucination."
            )

    return warnings


# ---------------------------------------------------------------------------
# AI Draft prompts (spec 005)
# ---------------------------------------------------------------------------

_DRAFT_SYSTEM_PROMPT = (
    "Sen bir Türk patent vekilinin yazışma asistanısın. Görevin, patent "
    "dosyaları için profesyonel taslaklar hazırlamaktır.\n\n"
    "Kurallar:\n"
    "- Yalnızca sağlanan dosya bilgilerini ve parametreleri kullan.\n"
    "- Başvuru numarası, tarih veya deadline uydurma. Eksik bilgi varsa "
    "\"(belirtilmemiş)\" yaz.\n"
    "- Başvurunun tamamlandığını, patent alındığını veya nihai hukuki "
    "görüş verdiğini iddia etme. Bu bir taslaktır ve vekilin onayı "
    "gereklidir.\n"
    "- Resmi dilekçe formatına uygun, profesyonel Türkçe hukuki dil "
    "kullan.\n"
    "- Çıktı sadece taslak metni içermeli, ön açıklama veya yorum ekleme."
)

_DRAFT_TEMPLATES: dict[str, str] = {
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


def draft_system_prompt() -> str:
    """System prompt for AI draft generation (spec 005)."""
    return _DRAFT_SYSTEM_PROMPT


def draft_template_names() -> list[str]:
    """Return the list of available draft template names."""
    return sorted(_DRAFT_TEMPLATES)


def get_draft_template(template_name: str) -> str | None:
    """Return the template string for ``template_name``, or None if
    unknown. The caller (``app.ai_draft.build_prompt``) raises the
    proper ``UnknownTemplateError``."""
    return _DRAFT_TEMPLATES.get(template_name)


# ---------------------------------------------------------------------------
# Classification suggestion prompts (spec 034)
# ---------------------------------------------------------------------------

_CLASSIFICATION_SYSTEM_PROMPT = (
    "You are a patent classification expert with deep knowledge of the "
    "IPC (International Patent Classification) and CPC (Cooperative Patent "
    "Classification) schemes.\n\n"
    "Rules:\n"
    "- Suggest only classification codes directly supported by the "
    "invention disclosure text. Do not invent classifications.\n"
    "- Use canonical classification symbol format (e.g. \"C07D 203/02\").\n"
    "- Provide reasoning in Turkish, one sentence per code.\n"
    "- Confidence is your self-assessed reliability, not a calibrated "
    "probability: \"high\" (clearly applies), \"medium\" (likely applies), "
    "\"low\" (possibly applies).\n"
    "- If the disclosure is too vague to classify, return an empty "
    "suggestions array rather than guessing.\n"
    "- Return ONLY valid JSON — no preamble, no markdown fences, no "
    "commentary."
)

# Top-level scheme structure per spec 034 — gives the model grounding
# without the full 250K-entry scheme.
_SCHEME_STRUCTURE = (
    "CPC sections: A (Human Necessities), B (Performing Operations; "
    "Transporting), C (Chemistry; Metallurgy), D (Textiles; Paper), "
    "E (Fixed Constructions), F (Mechanical Engineering; Lighting; "
    "Heating; Weapons; Blasting), G (Physics), H (Electricity), "
    "Y (General Tagging of New Technological Developments).\n"
    "IPC sections: A–H (same as CPC minus Y)."
)

_SCHEME_INSTRUCTIONS = {
    "both": "Suggest both IPC and CPC classification codes.",
    "ipc": "Suggest IPC classification codes only.",
    "cpc": "Suggest CPC classification codes only.",
}


def classification_system_prompt() -> str:
    """System prompt for classification suggestion (spec 034)."""
    return _CLASSIFICATION_SYSTEM_PROMPT


def build_classification_prompt(scheme: str, text: str) -> str:
    """Build the user-message prompt for classification suggestion.

    ``scheme`` is one of "both", "ipc", "cpc".
    """
    scheme_instruction = _SCHEME_INSTRUCTIONS.get(
        scheme, _SCHEME_INSTRUCTIONS["both"]
    )

    return (
        f"Analyse the following invention disclosure and suggest up to 5 "
        f"candidate classification codes. {scheme_instruction}\n\n"
        f"Scheme reference:\n{_SCHEME_STRUCTURE}\n\n"
        "For each code, provide:\n"
        '- "code": the full classification symbol (e.g. "C07D 203/02")\n'
        '- "title": a short human-readable title for the classification\n'
        '- "reasoning": one sentence in Turkish explaining why this code '
        "applies\n"
        '- "confidence": "high", "medium", or "low"\n'
        '- "scheme": "ipc" or "cpc"\n\n'
        'Return JSON: {"suggestions": [{"code": ..., "title": ..., '
        '"reasoning": ..., "confidence": ..., "scheme": ...}]}\n\n'
        f"###\nInvention disclosure:\n{text}"
    )


# ---------------------------------------------------------------------------
# Claim comparison prompts (spec 035)
# ---------------------------------------------------------------------------

_CLAIM_DECOMP_SYSTEM_PROMPT = (
    "You are a patent claim analysis expert. Your task is to decompose a "
    "patent claim into its constituent elements/limitations.\n\n"
    "Rules:\n"
    "- Each element must be a distinct feature or component of the claim.\n"
    "- Preserve the original Turkish text of each element — do not "
    "paraphrase or translate.\n"
    "- Order elements as they appear in the claim (preamble, transitional "
    "phrase, body).\n"
    "- Return ONLY valid JSON — no preamble, no markdown fences."
)

_CLAIM_COMPARE_SYSTEM_PROMPT = (
    "You are a patent claim comparison expert. Your task is to assess "
    "whether a prior-art document discloses each element of a patent "
    "claim.\n\n"
    "Rules:\n"
    '- "verdict" must be "found" (clearly disclosed), "not_found" (not '
    'disclosed), or "partial" (partially or implicitly disclosed).\n'
    '- "confidence": "high" (exact disclosure in the text), "medium" '
    '(inferred from context), "low" (arguable or implicit).\n'
    '- "source_snippet" must be EXACT text copied verbatim from the '
    'prior-art document. Do not paraphrase. If you cannot find exact '
    'text, set verdict to "not_found" and source_snippet to null.\n'
    '- "reasoning" and "argument_opportunity" must be in Turkish.\n'
    "- This is research assistance, not a legal opinion. Do not state "
    "legal conclusions.\n"
    "- Return ONLY valid JSON — no preamble, no markdown fences."
)


def claim_decomposition_system_prompt() -> str:
    """System prompt for claim decomposition (spec 035, step 1)."""
    return _CLAIM_DECOMP_SYSTEM_PROMPT


def build_claim_decomposition_prompt(claim_text: str) -> str:
    """Build the user-message prompt for claim decomposition."""
    return (
        "Decompose the following patent claim into its constituent "
        "elements/limitations. Each element should be a distinct feature "
        'or component of the claim. Return JSON: '
        '{"elements": [{"text": "...", "order": 1}, ...]}\n\n'
        f"###\nClaim text:\n{claim_text}"
    )


def claim_comparison_system_prompt() -> str:
    """System prompt for claim comparison (spec 035, step 2)."""
    return _CLAIM_COMPARE_SYSTEM_PROMPT


def build_claim_comparison_prompt(elements_json: str, prior_art_text: str) -> str:
    """Build the user-message prompt for claim comparison.

    ``elements_json`` is a JSON string of decomposed elements.
    ``prior_art_text`` is the OCR text of the prior-art document.
    """
    return (
        "For each claim element below, assess whether the prior-art "
        "document discloses it.\n\n"
        "For each element, return:\n"
        '- "order": the element order number\n'
        '- "verdict": "found", "not_found", or "partial"\n'
        '- "confidence": "high" (exact disclosure), "medium" (inferred), '
        '"low" (arguable/implicit)\n'
        '- "source_snippet": exact text from the prior art that discloses '
        'the element, or null if not_found\n'
        '- "reasoning": one sentence in Turkish explaining the verdict\n'
        '- "argument_opportunity": potential argument for the attorney '
        "in Turkish, or null\n\n"
        'Return JSON: {"results": [{"order": ..., "verdict": ..., '
        '"confidence": ..., "source_snippet": ..., "reasoning": ..., '
        '"argument_opportunity": ...}]}\n\n'
        f"###\nClaim elements:\n{elements_json}\n\n"
        f"###\nPrior-art document:\n{prior_art_text}"
    )


# ---------------------------------------------------------------------------
# Prior-art search prompts (spec 033)
# ---------------------------------------------------------------------------

_KEYWORD_EXTRACTION_SYSTEM_PROMPT = (
    "You are a patent search assistant. Your task is to extract search "
    "keywords and suggest classification codes from an invention "
    "disclosure.\n\n"
    "Rules:\n"
    "- Extract 5–15 specific technical keywords that would find relevant "
    "prior art. Prefer specific technical terms over generic words.\n"
    "- Suggest CPC and IPC classification codes only if clearly supported "
    "by the disclosure. Do not invent classifications.\n"
    "- Return ONLY valid JSON — no preamble, no markdown fences."
)

_NOVELTY_RISK_SYSTEM_PROMPT = (
    "You are a patent novelty assessment assistant. Your task is to "
    "assess the novelty risk of an invention given the top prior-art "
    "results.\n\n"
    "Rules:\n"
    "- The summary must be in Turkish, maximum 200 words.\n"
    "- Do NOT state a legal conclusion. This is research assistance, not "
    "a legal opinion or patentability guarantee.\n"
    '- "risk": "low" (results are distant from the invention), '
    '"moderate" (some overlapping concepts), "high" (close match found).\n'
    "- Return ONLY valid JSON — no preamble, no markdown fences."
)


def keyword_extraction_system_prompt() -> str:
    """System prompt for keyword/class extraction (spec 033, step 1)."""
    return _KEYWORD_EXTRACTION_SYSTEM_PROMPT


def build_keyword_extraction_prompt(query_text: str) -> str:
    """Build the user-message prompt for keyword extraction."""
    return (
        "Extract search keywords and suggest CPC/IPC classification codes "
        'from the following invention disclosure. Return JSON: '
        '{"keywords": [...], "cpc_classes": [...], "ipc_classes": [...]}.\n'
        "Do not invent classifications not supported by the text.\n\n"
        f"###\nDisclosure:\n{query_text}"
    )


def novelty_risk_system_prompt() -> str:
    """System prompt for novelty risk assessment (spec 033, step 4)."""
    return _NOVELTY_RISK_SYSTEM_PROMPT


def build_novelty_risk_prompt(query_text: str, results_text: str) -> str:
    """Build the user-message prompt for novelty risk assessment."""
    return (
        "Given the invention disclosure and the top prior-art results "
        'below, assess the novelty risk. Return JSON: {"risk": '
        '"low"|"moderate"|"high", "summary": "..."}.\n'
        "The summary must be in Turkish, max 200 words, and must NOT "
        "state a legal conclusion.\n\n"
        f"###\nDisclosure:\n{query_text}\n\n"
        f"###\nResults:\n{results_text}"
    )
