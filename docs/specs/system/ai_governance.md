# AI Governance

Status: Living document  
Spec ID: SYS-AI-001

## AI role

AI is an assistant, not a decision-maker.

## Allowed AI tasks

- Summarize uploaded documents.
- Extract candidate facts and deadlines.
- Draft client emails.
- Draft petition outlines.
- Improve language style.
- Translate patent/legal content.
- Compare claim text with prior-art text provided by the user.
- Generate checklists from matter context.

## Disallowed AI behavior

- Create final legal advice without review.
- Claim that a filing has been completed.
- Invent official application numbers.
- Invent deadlines.
- Use confidential documents outside permission scope.
- Send client communications automatically without approval.
- Overwrite matter data without user confirmation.

## AI output states

- Draft
- Needs review
- Approved
- Rejected
- Exported

## Source linking

Every AI output should show:

- documents used;
- matter fields used;
- user instruction;
- template used;
- generated timestamp;
- model/provider;
- confidence;
- missing information.

## Confidence handling

| Confidence | Behavior |
|---|---|
| High | Still requires review |
| Medium | Requires review and shows missing/uncertain items |
| Low | Cannot create final output; suggests manual verification |

## Evaluation

Maintain benchmark examples for:

- official letter summary;
- deadline extraction;
- client email drafting;
- petition drafting;
- translation quality;
- hallucination resistance;
- source citation accuracy;
- Turkish legal tone.

---

## Implementation status (2026-08-10)

| Control | Where it lives |
|---|---|
| AI is an assistant, not a decision-maker | Every draft is persisted as `needs_review`; no code path creates an approved draft automatically. Prior-art results and classification suggestions are `pending` until human review. |
| Allowed AI tasks | Draft contracts in `app/ai_draft.py`; prior-art search + novelty risk (spec 033); classification suggestion (spec 034) |
| Do not invent numbers, dates, or deadlines | System prompt + `safety_check()` flags any application number or ISO date not in context |
| Do not claim a filing was completed | `FORBIDDEN_PATTERNS` in `app/ai_draft.py` (Turkish and English) |
| Do not use documents outside permission scope | Context builder receives only RLS-scoped rows for the caller's firm |
| AI output states | `ai_drafts.status`: `needs_review` / `approved` / `rejected`; classification suggestions: `pending` / `accepted` / `rejected` |
| Source linking | `ai_drafts.sources` — documents, matter fields, template; prior-art results link to source patents |
| Confidence handling | Classification suggestions carry LLM verbalized confidence (high/medium/low) with a UI tooltip explaining it is not calibrated |

### Not built

- The evaluation benchmark set (summary, deadline extraction, email, petition, translation,
  hallucination resistance, citation accuracy, Turkish legal tone). Blocked on the
  anonymised corpus requested in `TODO.md`. **Until it exists, no claim about AI output
  quality in this product is measured.**
