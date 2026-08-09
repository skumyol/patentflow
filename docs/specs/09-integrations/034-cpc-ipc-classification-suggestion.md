# 034 — CPC/IPC classification suggestion

Status: Done

## Problem

When preparing a patent application for filing at TÜRKPATENT, the
attorney must assign IPC and CPC classification codes to the invention.
TÜRKPATENT has classified in **both IPC and CPC** since April 2018.
Today the attorney manually browses the IPC/CPC scheme on the WIPO/EPO
websites, searches for similar patents, and picks codes by hand — a
slow, error-prone process with no record of what was considered or why.
The firm needs a tool that takes an invention disclosure (title +
abstract or full description) and suggests candidate CPC/IPC codes with
reasoning, so the attorney can review and accept/reject them.

## Non-goals

- **No automated classification.** Suggestions are research assistance,
  not final classification. A human must review and accept each code
  before it is saved to the matter (ADR-002).
- **No custom-trained model.** Training a Turkish-specific patent
  classifier (à la KorPatBERT) requires millions of labelled patents,
  significant compute, and ML expertise — not feasible for MVP. The
  LLM-based approach leverages the model's existing CPC/IPC knowledge.
- **No subgroup-level precision guarantee.** The LLM suggests at
  subclass and group level. Subgroup-level precision (~250K labels)
  requires the EPO's internal EP-BERT model, which is not publicly
  available. The attorney can refine manually.
- **No TÜRKPATENT register search integration.** Searching the
  TÜRKPATENT portal by suggested codes is a future feature; the
  `markapatent-mcp` community tool is unofficial and relies on scraping.
- **No CPC/IPC scheme bulk download.** The MVP uses the LLM's built-in
  knowledge of the scheme. Storing the full CPC/IPC scheme locally
  (250K+ entries) for definition display and hierarchy traversal is a
  future enhancement.
- **No WIPO IPCCAT or EPO CPC Text Categoriser integration in MVP.**
  Both are rate-limited web services without SLAs, and neither supports
  Turkish. The LLM suggestion is the primary path; external validation
  is a future enhancement once translation quality is validated.
- **No batch classification.** One matter at a time. Bulk classification
  of a portfolio is a future feature.

## Interface / contract

### New table: `classification_suggestions` (tenant-scoped, RLS)

```python
class ClassificationSuggestion(Base):
    __tablename__ = "classification_suggestions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    # "ipc" or "cpc"
    scheme: Mapped[str] = mapped_column(String(10), nullable=False)
    # Full classification symbol, e.g. "C07D 203/02"
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    # Human-readable title from the LLM, e.g. "Heterocyclic compounds"
    code_title: Mapped[str | None] = mapped_column(Text)
    # LLM's reasoning for why this code applies (Turkish)
    reasoning: Mapped[str | None] = mapped_column(Text)
    # LLM confidence: "high" | "medium" | "low"
    confidence: Mapped[str] = mapped_column(String(10), nullable=False)
    # "pending" | "accepted" | "rejected"
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    # Model used for the suggestion
    model_used: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
```

RLS policy: same pattern as all tenant tables — `firm_id = current_setting('app.firm_id')::uuid`.

### New columns on `patent_files`

```sql
ALTER TABLE patent_files
    ADD COLUMN ipc_classes JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN cpc_classes JSONB NOT NULL DEFAULT '[]'::jsonb;
```

These store the **accepted** classification codes (the final, human-reviewed
set). The `classification_suggestions` table stores the full suggestion +
review history. This separation matches the ADR-002 pattern: AI output is
a suggestion, human approval promotes it to the matter record.

### Endpoints

All endpoints are staff-only (role check, same as other staff endpoints).
All scoped by `firm_id` via RLS.

```
POST   /api/files/{file_id}/classification/suggest
       → Triggers async LLM suggestion task.
       → Request body:
         {
           "scheme": "both" | "ipc" | "cpc",   // default: "both"
           "text_source": "file" | "document" | "override",  // default: "file"
           "text_override": str | null,        // required if text_source="override"
           "keep_rejected": bool               // default: true
         }
       → text_source="file": uses file.title + file.abstract (title only
         if no abstract).
       → text_source="document": uses OCR'd text of most recent uploaded
         description document (same OCR pipeline as spec 003).
       → text_source="override": uses text_override string.
       → scheme="both": single LLM call returning both IPC and CPC
         suggestions (variable stacking, see Resolved decisions #1).
       → keep_rejected=false: deletes previously rejected suggestions for
         this file before creating new ones. Accepted suggestions are
         never deleted.
       → Returns 202 with { "task_id": str }.
       → Creates ClassificationSuggestion rows with status="pending".
       → Audit event: action="classification.suggest",
         target_type="classification_suggestion".

GET    /api/files/{file_id}/classification/suggestions
       → Returns all suggestions for the file, newest first.
       → Query param: ?status=pending|accepted|rejected (optional filter).
       → Returns: [{ id, scheme, code, code_title, reasoning, confidence,
                     status, model_used, created_at, reviewed_at }]

PATCH  /api/classification-suggestions/{id}
       → Accept or reject a suggestion.
       → Request body: { "status": "accepted" | "rejected" }
       → On accept: adds the code to patent_files.ipc_classes or
         cpc_classes (deduplicated).
       → On reject: does not modify patent_files.
       → Sets reviewed_at = now(), reviewed_by = current user.
       → Audit event: action="classification.review",
         target_type="classification_suggestion".

GET    /api/files/{file_id}/classification
       → Returns the accepted codes stored on the matter:
         { "ipc_classes": [...], "cpc_classes": [...] }
```

### Async task: `suggest_classifications`

Procrastinate task, same pattern as `run_prior_art_search`:

```python
@suggest_classifications.task(name="suggest_classifications", queueing_lock="...")
async def suggest_classifications(
    file_id: str, firm_id: str, scheme: str, text: str, keep_rejected: bool
):
    """Calls the LLM to suggest CPC/IPC codes for the given text.

    1. If keep_rejected=False, delete previously rejected suggestions
       for this file.
    2. Build a prompt with the invention text + scheme context (IPC,
       CPC, or both).
    3. Call OpenRouter (settings.openrouter_text_model).
    4. Parse the LLM response into structured suggestions.
    5. Normalise each code to canonical format (see Resolved decisions #2).
    6. Insert ClassificationSuggestion rows with status="pending".
    """
```

### LLM prompt structure

The prompt instructs the LLM to:
1. Analyse the invention disclosure.
2. Identify the technical field and sub-field.
3. Suggest up to 5 candidate codes for the requested scheme (IPC or CPC).
4. For each code: provide the full symbol, a human-readable title, a
   one-sentence reasoning in Turkish, and a confidence level (high/medium/low).
5. Return as JSON.

The prompt includes the top-level scheme structure (9 CPC sections A–H + Y,
8 IPC sections A–H) as context, but does not include the full 250K-entry
scheme — the LLM's training knowledge fills the gap.

Response format (enforced via JSON schema or structured output):

```json
{
  "suggestions": [
    {
      "code": "C07D 203/02",
      "title": "Heterocyclic compounds containing nitrogen",
      "reasoning": "Buluş, azot içeren heterosiklik bileşikler...",
      "confidence": "high"
    }
  ]
}
```

### Frontend

New section on `FileDetailPage`: "Sınıflandırma" (Classification).

- Shows accepted IPC and CPC codes as tags/badges in two rows.
- "Öneri al" (Get suggestions) button opens a small inline form:
  - **Metin kaynağı** dropdown: "Dosya başlığı + özet" (default) /
    "Yüklenen belge" / "Manuel metin" (see UI-surfaced options #4).
    If "Manuel metin" selected, a text area appears.
  - **"Reddedilen önerileri koru"** checkbox (default checked)
    (see UI-surfaced options #5).
  - **"Öner"** button → triggers POST suggest with scheme="both".
- Suggestion list: each suggestion shows:
  - Code (normalised, canonical format) + title
  - Reasoning (Turkish)
  - Confidence badge: "yüksek" (green) / "orta" (bronze) / "düşük" (red)
    with tooltip: "Bu güven skoru LLM'nin kendi değerlendirmesidir,
    kalibre edilmiş bir olasılık değildir."
  - "Kabul" (accept) / "Reddet" (reject) buttons
- Accepted suggestions move to the accepted tags section above.
- Rejected suggestions are crossed out but remain visible for audit
  (unless keep_rejected was unchecked).
- Loading state while the async task runs (polls until suggestions appear).

No separate page — this is a section within the existing FileDetailPage,
same pattern as the EPATS işlemleri section (spec 031).

## Acceptance criteria

- [ ] `POST /api/files/{file_id}/classification/suggest` with
      `scheme="both"` creates a procrastinate task and returns 202.
      The task makes a single LLM call producing both IPC and CPC
      suggestions.
- [ ] `text_source="file"` uses `file.title + file.abstract`; if no
      abstract, uses title only.
- [ ] `text_source="document"` uses the OCR'd text of the most recent
      uploaded description document.
- [ ] `text_source="override"` uses the `text_override` string.
- [ ] `keep_rejected=false` deletes previously rejected suggestions
      before creating new ones; accepted suggestions are never deleted.
- [ ] All LLM-returned codes are normalised to canonical format
      (e.g. `c07d-203/02` → `C07D 203/02`) before storage.
- [ ] The task calls the LLM, parses the response, and creates
      `ClassificationSuggestion` rows with `status="pending"`.
- [ ] `GET /api/files/{file_id}/classification/suggestions` returns
      all suggestions for the file, filtered by RLS to the user's firm.
- [ ] `PATCH /api/classification-suggestions/{id}` with
      `status="accepted"` adds the code to `patent_files.ipc_classes`
      (or `cpc_classes`), deduplicated, and sets `reviewed_at`/`reviewed_by`.
- [ ] `PATCH /api/classification-suggestions/{id}` with
      `status="rejected"` does not modify `patent_files` but sets
      `reviewed_at`/`reviewed_by`.
- [ ] An audit event is created on suggestion and on review.
- [ ] A client-role user calling any endpoint gets 403.
- [ ] A staff user from firm A cannot see suggestions for firm B's files
      (RLS isolation test).
- [ ] If `OPENROUTER_API_KEY` is not set, the suggest endpoint returns
      503 with a clear error message (same pattern as AI Draft Studio).
- [ ] Frontend FileDetailPage shows the classification section with
      accepted codes, suggestion list, and accept/reject buttons.
- [ ] The LLM response is parsed defensively — malformed JSON or missing
      fields do not crash the task; bad suggestions are skipped with a
      warning log.

## Test plan

Integration tests (`tests/integration/test_classification.py`):

1. `test_suggest_creates_pending_suggestions` — POST with mocked LLM
   response, verify 202 + task deferred + suggestions created after
   task runs.
2. `test_suggest_503_without_api_key` — no key set, verify 503.
3. `test_list_suggestions_filtered_by_status` — create suggestions,
   GET with and without ?status filter.
4. `test_accept_adds_code_to_patent_file` — PATCH accept, verify
   `patent_files.ipc_classes` updated.
5. `test_reject_does_not_modify_patent_file` — PATCH reject, verify
   `patent_files` unchanged.
6. `test_accept_deduplicates_codes` — accept same code twice, verify
   single entry in `ipc_classes`.
7. `test_rls_isolation` — firm A cannot see firm B's suggestions.
8. `test_client_role_forbidden` — client user gets 403 on all endpoints.
9. `test_audit_event_on_suggest` — verify `classification.suggest` audit
   event created.
10. `test_audit_event_on_review` — verify `classification.review` audit
    event created on both accept and reject.
11. `test_malformed_llm_response_skipped` — mocked LLM returns invalid
    JSON, task completes without crashing, no suggestions created.
12. `test_code_normalisation` — mocked LLM returns codes in non-canonical
    formats ("c07d-203/02", "C07D203/02", "c07d 203 / 02"), verify all
    stored as "C07D 203/02".
13. `test_keep_rejected_false_deletes_old_rejections` — create
    suggestions, reject some, re-suggest with keep_rejected=false,
    verify old rejections deleted but accepted ones remain.
14. `test_scheme_both_returns_ipc_and_cpc` — single call with
    scheme="both" creates suggestions for both schemes.

## New dependencies / infra

None. Uses existing infrastructure:
- **OpenRouter** (already configured, `settings.openrouter_text_model`)
  — same provider as AI Draft Studio (spec 005) and prior-art search
  (spec 033).
- **Procrastinate** (already configured) — same async task pattern as
  `run_prior_art_search`.
- **Postgres + RLS** — new tenant-scoped table, same RLS policy as all
  other tenant tables.
- **Alembic migration** — new table + two new columns on `patent_files`.

No new ADR required — this feature uses only existing, approved
infrastructure choices.

## Resolved design decisions

The following were open questions during drafting, resolved via online
research and product decisions:

1. **One call or two?** → **Single call with `scheme="both"`.**
   Research on LLM multi-label classification (arXiv:2604.03684) shows
   that "variable stacking" — requesting multiple classification
   dimensions in a single prompt — maintains accuracy within 2pp of
   single-variable baselines when stacking up to 10 dimensions. IPC +
   CPC in one call is 2 dimensions, well within the safe range, and
   halves the LLM cost. The endpoint defaults to `scheme="both"`; the
   frontend can optionally pass `scheme="ipc"` or `scheme="cpc"` for
   targeted re-suggestion.

2. **Code format normalisation.** → **Yes, normalise to the official
   CPC/IPC canonical format.** Per the EPO Guide to the CPC and WIPO
   IPC search documentation, the canonical format is:
   `Section + Class + Subclass + space + Group + / + Subgroup`
   e.g. `C07D 203/02`. The WIPO search accepts `A61M16`, `A61M 16`,
   and `A61M-16/00` as equivalent, but the canonical form has a space
   between subclass and group, no space around the slash, and uppercase
   letters. The backend normalises all LLM output to this format before
   storing:
   - Uppercase all letters
   - Insert a space between subclass (letter) and group (digits) if
     missing
   - Remove spaces around the slash
   - Remove hyphens (replace `C07D-203/02` → `C07D 203/02`)

3. **Confidence calibration.** → **Use LLM verbalized confidence for
   MVP, displayed as a rough guide — not a precise metric.** Research
   shows verbalized confidence has high Expected Calibration Error
   (~0.377) compared to logit-based or consistency-based methods.
   However, consistency-based calibration (multiple sampled
   generations) is too expensive for MVP — it multiplies LLM cost 3-5x.
   The UI must display confidence as an indicative label ("yüksek /
   orta / düşük") with a tooltip explaining it is the LLM's
   self-assessment, not a calibrated probability. Future enhancement:
   logit-based calibration if OpenRouter exposes logprobs, or
   consistency-based calibration for high-stakes filings.

## UI-surfaced options (attorney decides at runtime)

These two decisions are not hardcoded — the attorney chooses in the UI
each time they request suggestions:

4. **Text source.** When the attorney clicks "Öneri al", the UI shows a
   dropdown to select the input text:
   - **"Dosya başlığı + özet"** (default) — uses `file.title` +
     `file.abstract`. If no abstract, falls back to title only with a
     warning: "Özet yok — sadece başlık kullanıldı, sonuçlar daha az
     doğru olabilir."
   - **"Yüklenen belge"** — uses the OCR'd text of the most recently
     uploaded description/specification document (same OCR pipeline as
     spec 003).
   - **"Manuel metin"** — opens a text area for the attorney to paste
     or edit the disclosure text manually. This is the `text_override`
     field in the API.
   The selected text source is passed to the API as
   `text_source: "file" | "document" | "override"` (with
   `text_override` when source is "override").

5. **Re-suggestion behaviour.** When the attorney clicks "Öneri al" and
   there are already rejected suggestions, the UI shows a checkbox:
   - **"Reddedilen önerileri koru"** (default, checked) — old rejected
     suggestions remain for audit; new pending suggestions are added
     alongside them.
   - Unchecked — old rejected suggestions are deleted (only rejected;
     accepted ones always remain); new pending suggestions replace
     them.
   The API accepts `keep_rejected: bool = true` to control this.
   Accepted suggestions are never affected by re-suggestion.
