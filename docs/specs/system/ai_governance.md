# AI Governance

Status: Draft  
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

## Implementation status (2026-08-02)

| Control | Where it lives |
|---|---|
| AI is an assistant, not a decision-maker | Every draft is persisted as `needs_review`; there is no code path that creates an approved draft |
| Allowed AI tasks | The seven contracts in `app/ai.py: CONTRACTS` |
| Do not invent numbers, dates, or deadlines | System prompt, plus `safety_check()` which flags any application number or ISO date not present in the provided context |
| Do not claim a filing was completed | `FORBIDDEN_PATTERNS` in `app/ai.py` (Turkish and English) |
| Do not use documents outside permission scope | The context builder receives only rows already permission-checked for the caller |
| AI output states | `ai_drafts.status`: `needs_review` / `approved` / `rejected`; `client_shared` and export both require `approved` |
| Source linking | `ai_drafts.sources` — documents, matter fields, accepted facts, template — plus `ai_prompt_runs` for provider, model, contract ID, and token usage |
| Confidence handling | Any safety flag forces `confidence = low`; the review screen shows flags, missing information, and a staleness warning |

### Not built

- The evaluation benchmark set (summary, deadline extraction, email, petition, translation,
  hallucination resistance, citation accuracy, Turkish legal tone). Blocked on the
  anonymised corpus requested in `TODO.md`. **Until it exists, no claim about AI output
  quality in this product is measured.**
