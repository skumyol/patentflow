# 004 — Extraction parsing + deadline creation

Status: Approved

## Problem

Turn raw `ocr_text` into structured fields (application number, dates,
deadline, required action) and create a `deadlines` row when applicable.

## Non-goals

- LLM-assisted extraction validation ("küçük LLM doğrulama" in the original
  plan) — regex/rule-based only for MVP. Adding an LLM verification pass is
  an evidence-gated addition once regex-only accuracy is measured against
  real documents, not built speculatively now.
- Any UI for correcting extraction — that's a frontend-workflows concern if
  it turns out to be needed, not this spec.

## Interface / contract

```python
@dataclass
class ExtractedData:
    application_no: str | None
    dates: list[date]
    deadline_days: int | None
    action: str | None
    missing_docs: list[str]

def extract(ocr_text: str) -> ExtractedData: ...

def create_deadline_from_extraction(file_id: UUID, parsed: ExtractedData) -> Deadline | None:
    """Returns None (no deadline row) if parsed.deadline_days is None."""
```

- `documents.extracted_data` stores `asdict(parsed)` as JSONB, alongside a
  new `extracted_data_version SMALLINT` column (starts at `1`) — flagged in
  the plan review specifically so a future change to `ExtractedData`'s shape
  doesn't silently corrupt how old rows are read.

## Acceptance criteria

- [x] A fixture set of realistic OCR text samples produces the expected
      `application_no`/dates/`deadline_days` (ground-truth regression suite —
      this is the automated accuracy check the plan critique flagged as
      missing; it starts small and grows, it doesn't wait for "later")
- [x] Absent fields don't crash extraction — `ExtractedData` fields are
      `None`/empty, not an exception
- [x] A deadline row is created only when `deadline_days` is present
- [x] `extracted_data_version` is stamped on every write

## Test plan

`tests/unit/test_extraction.py` — table-driven: one fixture string in,
expected `ExtractedData` out, per case. `tests/unit/test_deadlines.py`:
deadline created / not created based on `parsed.deadline_days`.

## New dependencies / infra

None — stdlib `re`.

## Open questions

Real fixture text needs to come from actual Turkish patent correspondence
samples once available (Mert's sample files) — until then, fixtures are
hand-written approximations of the documented formats and should be
replaced/expanded once real samples exist. Flag this explicitly rather than
treating the hand-written fixtures as ground truth forever.
