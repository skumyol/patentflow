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
