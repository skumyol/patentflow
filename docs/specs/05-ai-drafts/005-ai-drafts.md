# 005 — AI draft generation

Status: Approved

## Problem

Generate an AI-drafted response (itiraz/savunma/e-posta) for a patent file,
so a firm has a starting point instead of writing from scratch.

## Non-goals

- RAG/pgvector retrieval over prior decisions — Phase 2, and pointless
  before there's an actual corpus of "emsal kararlar" to retrieve against.
  MVP drafts use the file's own extracted data + a fixed prompt template
  only.
- A generic templating engine — three or four fixed Python string templates
  (one per `template_name`) is enough; building a plugin/registry system for
  templates is solving for a variety of templates we don't have yet.

## Interface / contract

```python
def build_prompt(template_name: str, file: PatentFile, params: dict) -> str:
    """Raises ValueError on unknown template_name."""

async def generate(prompt: str) -> tuple[str, int]:
    """Returns (output_text, token_usage). Reuses the OpenRouter httpx
    client from the OCR module — same provider, text-only call."""

@app.task(queue="ai_draft")
async def generate_ai_draft(file_id: UUID, firm_id: UUID, template_name: str, params: dict): ...
```

Same reasoning as [003-ocr-pipeline.md](003-ocr-pipeline.md): this runs in a
worker process with no request/JWT, so `firm_id` is passed explicitly by the
enqueuing route and the task sets `SET LOCAL app.firm_id` itself before any
query, or RLS denies everything silently.

- Persists one row to `ai_drafts` (`status='pending'` awaiting human
  review). **Feedback lives only in the `user_feedback` table** — the
  `ai_drafts.user_feedback` column from the original schema sketch is
  dropped; it duplicated `user_feedback` and would drift out of sync with
  it (called out in the plan review).

## Acceptance criteria

- [x] Draft created and linked to the right `file_id`, `template_name`
      stored, `token_usage` recorded
- [x] Unknown `template_name` fails clearly before any LLM call is made,
      not partway through
- [x] No `ai_drafts.user_feedback` column exists — feedback is only ever
      written to `user_feedback`

## Test plan

`tests/unit/test_prompt_builder.py`: fixed inputs → expected prompt text per
template, unknown template raises. `tests/unit/test_ai_draft_task.py`:
mocked LLM call, asserts persistence shape.

## New dependencies / infra

None — reuses the OpenRouter client added in 003-ocr-pipeline.md.

## Open questions

None currently.
