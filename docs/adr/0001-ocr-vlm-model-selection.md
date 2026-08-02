# 0001 — OCR/VLM model selection

Status: Accepted

## Context

We need to extract structured data (application numbers, dates, deadlines,
required actions) from scanned Turkish patent correspondence. Benchmarks
(OCRBench 89.2, OmniDocBench 90.8) favor Qwen3.5-9B among openly-available
models, and it fits on a single GPU for eventual self-hosting.

## Decision

Use **Qwen3.5-9B via OpenRouter as the single provider** for MVP OCR/
extraction. Behind a single `VisionEncoder` interface (one method:
`encode(image_bytes) -> dict`), but with **one implementation**, not a
factory with multiple registered encoders. Fallback providers (MonkeyOCRv2,
PaddleOCR) are not built until the revisit trigger fires.

## Alternatives considered

- Wire all three encoders (Qwen/Monkey/Paddle) behind a factory from day one
  — rejected: this is solving a failure mode (primary model underperforming
  on Turkish patent docs) we have no evidence of yet. Building the fallback
  chain before running the shadow-mode comparison is guessing at the
  solution before measuring the problem.
- Self-host from day one — rejected: no infra to run it on yet, and
  OpenRouter lets us validate accuracy before paying for GPU hosting.

## Consequences

Simple to build and reason about. If Qwen3.5-9B underperforms on real
Turkish patent documents, extraction accuracy suffers until a fallback is
added — mitigated by testing against the ground-truth suite
(`docs/specs/` will define it) before this ships to a real user.

## Revisit trigger

Add a second encoder (behind the same interface, generalized to a small
factory **at that point**, not before) when either:
- the ground-truth accuracy suite shows Qwen3.5-9B below the target
  extraction accuracy on real Turkish patent documents, or
- OpenRouter cost per document materially changes the unit economics
  (self-hosting becomes the trigger for a *deployment* ADR, not this one).
