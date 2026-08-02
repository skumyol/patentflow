# ADR-001: Start with a Modular Monolith

Date: 2026-07-18  
Status: Proposed

## Context

The MVP has tightly coupled workflows around matters, documents, deadlines, AI drafts, reviews, and audit logs. Splitting into microservices would increase coordination and DevOps overhead too early.

## Decision

Build a modular monolith with clear internal service boundaries.

## Consequences

Positive:

- Faster MVP build.
- Easier transaction handling.
- Simpler local development.
- Easier audit consistency.

Negative:

- Requires discipline around module boundaries.
- May need extraction later if workloads grow.

## Alternatives considered

- Microservices from day one.
- Serverless-only architecture.
