# 003 — OCR pipeline (Qwen3.5-9B via OpenRouter)

Status: Approved

## Problem

Turn an uploaded document's bytes into OCR text via the model chosen in
[ADR-0001](../adr/0001-ocr-vlm-model-selection.md).

## Non-goals

- Fallback encoders (MonkeyOCR/Paddle) — single implementation only, per
  ADR-0001's explicit decision not to build the fallback chain speculatively.
- Self-hosted vLLM serving — gated behind ADR-0003's revisit trigger.

## Interface / contract

```python
class VisionEncoder(ABC):
    async def encode(self, image_bytes: bytes) -> dict:
        """Returns {'text': str, 'raw': dict} at minimum."""

class Qwen35Encoder(VisionEncoder):
    """Calls OpenRouter's chat completions endpoint with an image content
    block. Reads OPENROUTER_API_KEY from settings."""
```

- No `warm_start`/eager init — the bug flagged in plan review (calling an
  async method un-awaited from `__init__`) doesn't get a chance to exist
  because there's nothing to warm; first real request pays the cold start.
- `process_document_ocr(document_id: UUID, firm_id: UUID)` Procrastinate task
  (`queue="ocr_high"`, `retry_count=3`). **`firm_id` is required, not
  optional:** the task runs in a worker process with no HTTP request/JWT to
  derive `app.firm_id` from, so RLS ([ADR-0004](../adr/0004-tenant-isolation-row-level-security.md))
  would silently deny every query otherwise. The route that enqueues this
  task already has `firm_id` from the authenticated caller — pass it
  through explicitly. First action in the task body:
  `db.execute(text("SET LOCAL app.firm_id = :fid"), {"fid": str(firm_id)})`
  on the worker's own session, before any other query. Then: loads the
  `documents` row, `Storage.get(storage_key)`, `encoder.encode(...)`,
  updates `ocr_text` + `processed_status='processed'`. On any exception: set
  `processed_status='failed'`, store the error message, re-raise so
  Procrastinate's retry policy applies.
- Missing `OPENROUTER_API_KEY`: `Qwen35Encoder` raises a clear
  `ConfigurationError` at call time (not at import/startup) — local dev
  without a key fails one document's processing with a readable message
  instead of crashing the worker process.

## Acceptance criteria

- [x] Successful call updates `ocr_text` and flips status to `processed`
- [x] API failure (bad key, timeout, non-2xx) flips status to `failed` with
      a stored error message; worker keeps running
- [x] Missing API key produces the `ConfigurationError` message, not a stack
      trace with no context
- [x] Retries happen per the `@app.task` retry config, not ad-hoc

## Test plan

`tests/unit/test_vision_encoder.py`: request payload shape assertion,
response parsing, missing-key path — HTTP layer mocked (no real network
call in tests). `tests/unit/test_ocr_task.py`: success and failure paths
against a mocked encoder, asserting the `documents` row ends in the right
state either way.

## New dependencies / infra

`httpx` for the OpenRouter call (already a FastAPI-adjacent dependency,
used directly here — no new infra).

## Open questions

Real accuracy validation against Turkish patent documents needs actual
sample files (the plan's "Mert'ten örnek veri toplama" step) — this spec
covers the pipeline mechanics; accuracy measurement is a separate, later
pass once real documents exist.
