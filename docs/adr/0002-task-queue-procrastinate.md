# 0002 — Task queue: Procrastinate

Status: Accepted

## Context

OCR processing and AI draft generation are async jobs that need retries,
scheduling (daily deadline reminders), and visibility. We already run
Postgres; adding Redis/Celery purely for a task queue is an extra moving
part with no evidence we need its throughput yet.

## Decision

Use **Procrastinate** (Postgres `LISTEN`/`NOTIFY`-backed task queue) for all
async jobs in MVP: OCR processing, AI draft generation, batch import, and
the daily deadline-reminder cron.

## Alternatives considered

- Celery + Redis — rejected for MVP: extra infrastructure (broker + result
  backend) to operate and monitor, for a job volume this stage doesn't have.
- No queue, synchronous processing in the request — rejected: OCR/LLM calls
  are slow enough (seconds) that they don't belong in a request/response
  cycle.

## Consequences

One less service to run and monitor at MVP scale. Throughput ceiling is
Postgres's, which is fine at hundreds-of-jobs/day volume but will need
attention past a few thousand jobs/day.

## Revisit trigger

Migrate to a Redis-backed queue when job volume or latency data shows
Postgres `LISTEN`/`NOTIFY` becoming the bottleneck — concretely: queue lag
consistently exceeding a few seconds under normal (non-incident) load, or
job volume exceeding roughly 10k/day. Not "when we go to production" — the
number, when observed.
