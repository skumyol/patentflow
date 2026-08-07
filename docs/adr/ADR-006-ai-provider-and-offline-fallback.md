# ADR-006: AI Provider with Per-Workspace Kill Switch and Offline Fallback

Date: 2026-08-02
Status: Accepted

> Imported from the spec repo. The spec repo named Claude as the provider
> directly; patentflow reaches the model through OpenRouter (see
> [ADR-0001](0001-ocr-vlm-model-selection.md)), but the kill-switch and
> fallback principles below are unchanged and govern spec 005
> (`docs/specs/05-ai-drafts/005-ai-drafts.md`).

## Context

`specs/system/security_kvkk.md` requires an answer to whether client data may be processed
by an external LLM, and whether a firm can opt out. That answer differs per firm and is not
knowable at build time. `SYS-NFR-001` additionally requires that an AI failure never blocks
the manual workflow.

## Decision

- The external provider is called through OpenRouter (ADR-0001 reuses the same
  client for OCR and text generation), with a system prompt that forbids
  inventing identifiers, dates, and completion claims.
- `firms.external_ai_allowed` gates it per firm. When false, **no external call is
  made at all** — a local drafter produces a placeholder skeleton instead.
- The local drafter never fabricates values: every substantive field is a bracketed
  placeholder and confidence is always `low`.
- Model output is validated against the prompt contract, safety-checked for ungrounded
  identifiers and finality language, and source-linked before being persisted — always as
  `needs_review` (ADR-002).

## Consequences

Positive:

- A firm on a private deployment can run the whole product with external AI switched off.
- An unparseable or refused model response degrades to a low-confidence draft rather than a
  failed request.
- Every run records provider, model, prompt contract, input documents, and token usage for
  audit and cost reporting.

Negative:

- The local fallback is not useful drafting — it is a structured starting point.
- Switching providers means rewriting the model-call path and re-running the (not yet built)
  evaluation set.

## Alternatives considered

- **A self-hosted open model for every firm.** Deferred: it needs infrastructure the MVP
  cannot justify, and quality on Turkish legal drafting is unmeasured.
- **Failing the request when AI is unavailable.** Rejected — it violates SYS-NFR-001.

## Revisit trigger

A firm requires on-premise deployment with no external API calls at all
(the kill switch already handles this), or the evaluation benchmark set
(see `specs/system/ai_governance.md` "Not built") shows the current
provider is the wrong choice.
