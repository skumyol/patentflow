# 0019 — Split tasks.py into per-domain modules

Status: Accepted

## Context

`backend/app/tasks.py` is 1618 lines containing 11 Procrastinate tasks
spanning 10 unrelated domains (OCR, AI drafts, ETEBS, email, SMS,
reminders, corpus sync, prior art, classification, claim comparison) plus
14 module-level helper functions. It has 8 function-level deferred imports
— some dodging circular dependencies (`app.email`, `app.sms` import task
objects back), some hiding heavy optional deps (BigQuery, pgvector,
embeddings), some just redundant (`import asyncio` already at module top).

Every new task added to the system lands in this file. The circular-import
dodges make the import graph fragile: adding a new task that calls
`app.email` requires another deferred import, and the pattern is invisible
to anyone who doesn't already know the history.

The Procrastinate `App` instance lives in this file (lines 53-58). Routers
import task objects from `app.tasks` to defer them (`from app.tasks import
process_document_ocr`). Tests import both task objects and helpers.

## Decision

Split `app/tasks.py` into a `app/tasks/` package with one module per
domain. Move the `ProcrastinateApp` instance to `app/core/procrastinate.py`
so every task module imports the app without circular dependencies. The
package `__init__.py` re-exports all task objects and the app instance so
existing imports (`from app.tasks import process_document_ocr`) continue
to work unchanged.

Module layout:

```
backend/app/core/procrastinate.py   # ProcrastinateApp instance + connector
backend/app/tasks/
  __init__.py                        # re-exports: app, all task objects, all public helpers
  shared.py                          # _get_worker_session, _SET_FIRM_ID
  ocr.py                             # process_document_ocr
  ai_drafts.py                       # generate_ai_draft
  etebs.py                           # fetch_and_persist_etebs, process_etebs_downloads
                                     #   + 7 ETEBS helpers (co-located)
  messaging.py                       # send_email_task, send_sms_task
  reminders.py                       # send_deadline_reminders
                                     #   + _get_all_firm_ids, _escalation_already_recorded
  corpus_sync.py                     # sync_patent_corpus
  prior_art.py                       # run_prior_art_search
                                     #   + _simple_keyword_extract, _espacenet_url
  classification.py                  # suggest_classifications
  claim_comparison.py                # run_claim_comparison
```

Deferred imports are hoisted to module-level where the split eliminates
the circular dependency (e.g. `reminders.py` can import `app.email` at
module level because `email.py` imports the task object from
`app.tasks.messaging`, not from `app.tasks.reminders`). Heavy optional
deps (BigQuery, embeddings in `corpus_sync.py`) stay module-level in
their own module — they no longer slow-load for unrelated tasks.

## Alternatives considered

- **Keep monolith, just add `# --- domain: X ---` section comments.**
  Rejected: doesn't fix the import graph, doesn't reduce the file size
  reasoner load, doesn't stop the deferred-import pattern from spreading.

- **Split into a package but keep `ProcrastinateApp` in `__init__.py`.**
  Rejected: `__init__.py` importing all task modules to re-export them,
  while task modules import the app from `__init__.py`, is a circular
  import. Moving the app to `app/core/procrastinate.py` breaks the cycle
  cleanly.

- **Autodiscover task modules via `procrastinate_app` with `import_paths`.**
  Rejected: Procrastinate's autodiscover is designed for this, but the
  repo currently uses explicit imports in `main.py` and tests. Switching
  to autodiscover is a separate decision that can be made later without
  changing the module layout.

## Consequences

**Easier:**
- Adding a new task only touches one small module + `__init__.py`.
- Circular-import dodges shrink: `reminders.py` imports `app.email` and
  `app.sms` at module level (no defer needed) because the cycle was
  `tasks.py` ↔ `email.py`, and `email.py` now imports from
  `app.tasks.messaging`, not the whole monolith.
- Heavy optional deps (BigQuery, embeddings) are isolated to
  `corpus_sync.py` — importing `app.tasks.ocr` no longer transitively
  imports BigQuery client code.
- Test imports unchanged: `from app.tasks import process_document_ocr`
  still works via `__init__.py` re-export.

**Harder:**
- One more directory in `app/`. Navigation requires knowing which domain
  a task belongs to (mitigated by `__init__.py` re-export).
- `app/main.py` must import `app.tasks` (the package) to trigger
  registration of all task modules. Currently it imports
  `procrastinate_app` from `app.tasks`; after the split it imports from
  `app.core.procrastinate` and must also `import app.tasks` to ensure all
  submodules are loaded and their `@app.task` decorators run.

**Locks in:**
- The `app/core/procrastinate.py` location for the app instance. Moving
  it again would touch every task module's import line.

## Revisit trigger

When a second Procrastinate app instance is needed (e.g. separate
connector for a different queue strategy, or per-tenant worker pools),
the `app/core/procrastinate.py` single-instance assumption breaks and
this ADR needs revisiting.
