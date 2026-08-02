# 0003 — MVP deployment: VPS, not Kubernetes

Status: Accepted

## Context

The original plan moved to EKS + Terraform + ArgoCD at "Production" phase on
a fixed week number, independent of actual scale or team size. Kubernetes
adds real operational overhead (cluster upgrades, networking, RBAC, node
management) that only pays off with either multiple services to orchestrate
or a team with dedicated ops capacity. Neither exists yet.

## Decision

Deploy via **Docker Compose on a single VPS** (or a single ECS Fargate
service if managed hosting is preferred) through MVP and initial production
traffic. One backend container, one Postgres, one worker process.

## Alternatives considered

- EKS/Terraform/ArgoCD now — rejected: solving for a scale and team size we
  don't have. The ops burden of running Kubernetes well is itself a risk
  when nobody is dedicated to carrying it.
- Fully manual deploy (no compose, no scripts) — rejected: even MVP needs a
  repeatable, one-command deploy so a junior isn't improvising steps on a
  live box.

## Consequences

Cheap and fast to operate at current scale. Vertical scaling (bigger VPS) is
the lever until it isn't — horizontal scaling and orchestration are
deliberately not built until needed.

## Revisit trigger

Move toward container orchestration when either: a single instance can no
longer handle load at acceptable latency after scaling vertically as far as
reasonable, or there are enough independently-scaling services (e.g. GPU
inference separated from API) that manual compose management becomes the
bottleneck — not on a calendar date.
