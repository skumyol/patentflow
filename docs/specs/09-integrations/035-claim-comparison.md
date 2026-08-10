# 035 — Claim comparison assistant

Status: Done

## Problem

When responding to a TÜRKPATENT office action citing prior art against a
client's patent application, the attorney must analyse each claim
element against the cited prior-art document to determine novelty and
prepare argument outlines. Today this is done manually — reading the
claim, reading the prior art, building a mental or spreadsheet-based
element-by-element mapping. The firm needs a tool that:
(1) decomposes a patent claim into its constituent elements, (2) finds
corresponding passages in a prior-art document, (3) presents a
structured claim chart with source snippets, confidence levels, and
reasoning, and (4) records the analysis for audit and client reporting.

## Non-goals

- **No final legal conclusion.** Output is research assistance, not a
  legal opinion. A disclaimer is shown (ADR-002).
- **No automated prior-art document retrieval.** The attorney must
  upload the prior-art document (or select one already uploaded to the
  matter). Automated retrieval from EPO OPS or Google Patents is a
  future feature.
- **No equivalent-elements analysis in MVP.** Art. 89 equivalent
  elements (same function/way/result) requires deeper semantic reasoning
  with higher error risk. This is a separate, explicitly flagged,
  higher-confidence-threshold step for a future enhancement.
- **No batch comparison.** One claim against one prior-art document at
  a time. Batch comparison of all claims against multiple documents is
  a future feature.
- **No custom-trained model.** Training a Turkish-specific claim
  decomposition model requires a large labelled Turkish patent corpus
  that does not exist. The LLM-based approach (FiNE-Patents
  architecture) is the recommended path.
- **No claim tree / dependency resolution.** The attorney selects a
  single claim (independent or dependent). Resolving dependent claim
  inheritance chains (union with parent claim limitations) is a future
  enhancement.
- **No client-ready report.** The claim chart is for internal use. A
  client-ready PDF is a future feature.

## Interface / contract

### New table: `claim_comparisons` (tenant-scoped, RLS)

```python
class ClaimComparison(Base):
    __tablename__ = "claim_comparisons"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The claim text being compared (pasted or extracted from a document)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    # The prior-art document used for comparison
    prior_art_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Claim label for display, e.g. "Claim 1" or "İstem 1"
    claim_label: Mapped[str | None] = mapped_column(String(100))
    # "pending" | "completed" | "failed"
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    model_used: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
```

### New table: `claim_comparison_elements` (tenant-scoped, RLS)

One row per claim element in the comparison. This is the structured
claim chart output.

```python
class ClaimComparisonElement(Base):
    __tablename__ = "claim_comparison_elements"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    comparison_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("claim_comparisons.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The decomposed claim element/limitation text (Turkish)
    element_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Sort order from the LLM decomposition
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # "found" | "not_found" | "partial"
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    # "high" (exact disclosure) | "medium" (inferred similarity) | "low" (arguable/implicit)
    confidence: Mapped[str] = mapped_column(String(10), nullable=False)
    # Exact text snippet from the prior art (or null if not_found)
    source_snippet: Mapped[str | None] = mapped_column(Text)
    # LLM's reasoning in Turkish for the verdict
    reasoning: Mapped[str | None] = mapped_column(Text)
    # Potential argument opportunity for the attorney (Turkish)
    argument_opportunity: Mapped[str | None] = mapped_column(Text)
    # Attorney notes (editable after creation)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

### Endpoints

All endpoints are staff-only (role check). All scoped by `firm_id` via RLS.

```
POST   /api/files/{file_id}/claim-comparisons
       → Create a new claim comparison.
       → Request body:
         {
           "claim_text": str,                    # required, min 50 chars
           "claim_label": str | null,            # e.g. "İstem 1"
           "prior_art_document_id": uuid         # required, must belong to file
         }
       → Creates ClaimComparison with status="pending".
       → Enqueues async task.
       → Returns 201 with the comparison object (status="pending").
       → Audit event: action="claim_comparison.create",
         target_type="claim_comparison".

GET    /api/files/{file_id}/claim-comparisons
       → List comparisons for the file, newest first.
       → Returns: [{ id, claim_label, status, created_at, completed_at,
                     element_count }]

GET    /api/claim-comparisons/{comparison_id}
       → Returns the comparison with all elements (the full claim chart).
       → Returns: { id, file_id, claim_text, claim_label, prior_art_document_id,
                    status, error_message, model_used, created_at, completed_at,
                    elements: [{ id, element_text, sort_order, verdict,
                                 confidence, source_snippet, reasoning,
                                 argument_opportunity, notes }] }

PATCH  /api/claim-comparison-elements/{element_id}
       → Update attorney notes on an element.
       → Request body: { "notes": str | null }
       → Audit event: action="claim_comparison.element.notes",
         target_type="claim_comparison_element".
```

### Async task: `run_claim_comparison`

Procrastinate task, same pattern as `run_prior_art_search`:

```python
@procrastinate_app.task(queue="ai_draft", retry=2)
def run_claim_comparison(comparison_id: str, firm_id: str) -> None:
    """Run claim comparison in the background (spec 035).

    Architecture: FiNE-Patents workflow (decompose → retrieve → reason)

    1. Load the comparison record and the prior-art document OCR text.
    2. Step 1 — Decompose: Call LLM to decompose the claim into elements.
    3. Step 2 — Retrieve: For each element, find candidate passages in
       the prior-art text (simple paragraph-level chunking + keyword
       matching for MVP; semantic search is a future enhancement).
    4. Step 3 — Reason: For each element + candidate passage, call LLM
       to assess disclosure (entailment judgement) with confidence,
       source snippet, reasoning, and argument opportunity.
    5. Step 4 — Aggregate: Create ClaimComparisonElement rows.
    6. Set status="completed". On failure: status="failed" with error.
    """
```

### LLM prompt structure

**Decomposition prompt:**
- Input: claim text (Turkish)
- Instruction: decompose into ordered elements/limitations
- Output: JSON `{ "elements": [{ "text": "...", "order": 1 }, ...] }`

**Comparison prompt (per element):**
- Input: claim element text + candidate prior-art passages
- Instruction: assess whether the prior art discloses this element
- Output: JSON `{ "verdict": "found"|"not_found"|"partial", "confidence": "high"|"medium"|"low", "source_snippet": "...", "reasoning": "...", "argument_opportunity": "..." }`
- Constraint: source_snippet must be exact text from the prior art, or null if verdict="not_found"
- Constraint: if no support found, verdict="not_found" — do not invent

### Frontend

New page: `ClaimComparisonPage` at `/app/files/:fileId/claim-comparison/:comparisonId`.

- Shows the claim text, prior-art document name, and status.
- While pending: loading spinner with "Analiz yapılıyor..." message.
- When completed: renders the claim chart as a table:
  - Columns: # | İstem elemanı | Durum | Güven | Önceki sanat metni | Gerekçe | Argüman fırsatı | Notlar
  - Verdict badges: "bulundu" (green) / "kısmi" (bronze) / "bulunamadı" (red)
  - Confidence badges: "yüksek" (green) / "orta" (bronze) / "düşük" (red)
  - Source snippet in a monospace blockquote
  - Notes field: editable text area (auto-saves on blur via PATCH)
- Disclaimer at top: "Bu analiz araştırma amaçlıdır, hukuki görüş
  değildir. Sonuçlar avukat tarafından incelenmelidir."

Entry point: a "İstem karşılaştırma" section on FileDetailPage with:
- List of existing comparisons (click to navigate to the detail page)
- "Yeni karşılaştırma" button → inline form:
  - Claim text textarea (required, min 50 chars)
  - Claim label input (optional, e.g. "İstem 1")
  - Prior-art document dropdown (documents uploaded to this file)
  - "Karşılaştır" button → POST, navigate to detail page on 201

## Acceptance criteria

- [ ] `POST /api/files/{file_id}/claim-comparisons` with valid claim
      text and prior-art document creates a comparison with
      status="pending" and returns 201.
- [ ] The async task decomposes the claim, compares each element
      against the prior-art text, and creates
      `ClaimComparisonElement` rows with verdict, confidence,
      source_snippet, reasoning, and argument_opportunity.
- [ ] `GET /api/claim-comparisons/{id}` returns the comparison with
      all elements sorted by sort_order.
- [ ] `GET /api/files/{file_id}/claim-comparisons` lists comparisons
      for the file, filtered by RLS to the user's firm.
- [ ] `PATCH /api/claim-comparison-elements/{id}` updates the notes
      field and creates an audit event.
- [ ] When the LLM finds no support for an element, verdict="not_found"
      and source_snippet is null — no hallucinated text.
- [ ] Source snippets are exact text from the prior-art document (not
      paraphrased). The task verifies this by checking that the snippet
      is a substring of the prior-art text before storing.
- [ ] If `OPENROUTER_API_KEY` is not set, the POST endpoint returns 503.
- [ ] A client-role user calling any endpoint gets 403.
- [ ] RLS isolation: firm A cannot see firm B's comparisons.
- [ ] Audit events are created on comparison creation and notes update.
- [ ] Frontend renders the claim chart table with verdict/confidence
      badges, source snippets, and editable notes.
- [ ] Malformed LLM response does not crash the task; failed
      decompositions set status="failed" with error_message.

## Test plan

Integration tests (`tests/integration/test_claim_comparison.py`):

1. `test_create_comparison_returns_pending` — POST with valid data,
   verify 201 + status="pending" + task deferred.
2. `test_create_503_without_api_key` — no key, verify 503.
3. `test_create_422_for_short_claim` — claim_text < 50 chars, verify 422.
4. `test_create_404_for_nonexistent_document` — invalid document_id,
   verify 404.
5. `test_list_comparisons` — create comparisons, GET list, verify
   sorted by created_at desc.
6. `test_get_comparison_with_elements` — call task directly with mocked
   LLM, verify elements created with correct fields.
7. `test_element_source_snippet_verified` — mocked LLM returns a
   snippet that is not in the prior-art text, verify it is set to null
   (verification step strips hallucinated snippets).
8. `test_element_not_found_no_snippet` — mocked LLM returns
   verdict="not_found", verify source_snippet is null.
9. `test_patch_notes` — PATCH notes on an element, verify updated +
   audit event created.
10. `test_rls_isolation` — firm A cannot see firm B's comparisons.
11. `test_client_role_forbidden` — client user gets 403.
12. `test_audit_event_on_create` — verify claim_comparison.create audit.
13. `test_malformed_llm_response_sets_failed` — mocked LLM returns
    invalid JSON, verify status="failed" with error_message.

## New dependencies / infra

None. Uses existing infrastructure:
- **OpenRouter** (already configured) — same provider as AI Draft
  Studio, prior-art search, and classification suggestion.
- **Procrastinate** (already configured) — same async task pattern.
- **Postgres + RLS** — two new tenant-scoped tables, same RLS policy.
- **Alembic migration** — two new tables.

No new ADR required — this feature uses only existing, approved
infrastructure choices.

## Resolved design decisions

1. **Chunking strategy.** → **Paragraph-level for MVP.** Split the
   prior-art text on double newlines, score each paragraph by keyword
   overlap with the claim element, pass top-3 paragraphs to the LLM.
   Semantic chunking is a future enhancement once pgvector is available
   for arbitrary documents.

2. **LLM call count.** → **Single batched call for MVP.** Pass all
   decomposed elements + the full prior-art text in one prompt, ask the
   LLM to return a JSON array of verdicts. This reduces cost (1
   decomposition call + 1 comparison call = 2 total). Fall back to
   per-element calls if the prior art exceeds ~4000 words or the single
   call fails.

3. **Claim text source.** → **Manual paste for MVP.** The attorney
   copy-pastes the claim text from their document. Extraction from
   uploaded documents requires a claim-section parser, which is a
   separate future feature.
