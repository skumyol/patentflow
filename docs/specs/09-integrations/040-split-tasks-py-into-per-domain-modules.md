# 040 — Split app/tasks.py into per-domain modules

Status: Approved

## Problem

`backend/app/tasks.py` is 1618 lines containing 11 Procrastinate tasks
across 10 unrelated domains (OCR, AI drafts, ETEBS, email, SMS, reminders,
corpus sync, prior art, classification, claim comparison) plus 14
module-level helpers. It has 8 function-level deferred imports — some
dodging circular dependencies (`app.email`/`app.sms` import task objects
back), some hiding heavy optional deps (BigQuery, pgvector, embeddings).
Every new task lands here; the file grows and the import graph gets
fragriler with each addition.

## Non-goals

- **No behavior change.** Every task's queue, name, defer signature, and
  side effects stay identical. This is a pure file-level decomposition.
- **No task logic changes.** No rewriting of task bodies, no refactoring
  of helpers, no renaming of tasks or their string identifiers. The
  Procrastinate task names (the strings passed to `@app.task`) are the
  contract with the deferred-jobs table — they must not change.
- **No autodiscover.** Keep explicit imports in `main.py` to trigger
  registration. Switching to Procrastinate's autodiscover is a separate
  decision (see ADR-0019 alternatives).
- **No new dependencies.** No new libraries, no new services.
- **No test rewriting.** Existing test imports (`from app.tasks import
  process_document_ocr`, `from app.tasks import _simple_keyword_extract`)
  must continue to work via `__init__.py` re-exports.

## Interface / contract

### New file layout

```
backend/app/core/procrastinate.py    # ProcrastinateApp instance + PsycopgConnector
backend/app/tasks/
  __init__.py                         # re-exports app + all task objects + public helpers
  shared.py                           # _get_worker_session, _SET_FIRM_ID
  ocr.py                              # process_document_ocr
  ai_drafts.py                        # generate_ai_draft
  etebs.py                            # fetch_and_persist_etebs, process_etebs_downloads
                                      #   + _etebs_raw_key, _notification_metadata,
                                      #     _find_or_create_file, _ledger_entry,
                                      #     _persist_ledger_from_local_blobs,
                                      #     _fetch_and_persist_one, _process_one_download,
                                      #     _notification_metadata_from_ledger,
                                      #     _generate_client_tebligat_email
  messaging.py                        # send_email_task, send_sms_task
  reminders.py                        # send_deadline_reminders
                                      #   + _get_all_firm_ids, _escalation_already_recorded
  corpus_sync.py                      # sync_patent_corpus
  prior_art.py                        # run_prior_art_search
                                      #   + _simple_keyword_extract, _espacenet_url
  classification.py                   # suggest_classifications
  claim_comparison.py                 # run_claim_comparison
```

`backend/app/tasks.py` (the single file) is deleted.

### `app/core/procrastinate.py`

```python
from procrastinate import App, PsycopgConnector
from app.core.settings import settings

procrastinate_app = App(
    connector=PsycopgConnector(
        conninfo=settings.procrastinate_database_url,
    ),
    worker_defaults={"queues": ["ocr_high", "ai_draft", "email"]},
)
```

This is the same construction currently at `tasks.py` lines 53-58, moved
to break the circular import between task modules and the app instance.

### `app/tasks/__init__.py`

Re-exports so all existing imports continue to work:

```python
from app.core.procrastinate import procrastinate_app
from app.tasks.shared import _get_worker_session
from app.tasks.ocr import process_document_ocr
from app.tasks.ai_drafts import generate_ai_draft
from app.tasks.etebs import fetch_and_persist_etebs, process_etebs_downloads
from app.tasks.messaging import send_email_task, send_sms_task
from app.tasks.reminders import send_deadline_reminders
from app.tasks.corpus_sync import sync_patent_corpus
from app.tasks.prior_art import run_prior_art_search, _simple_keyword_extract, _espacenet_url
from app.tasks.classification import suggest_classifications
from app.tasks.claim_comparison import run_claim_comparison
from app.tasks.etebs import _find_or_create_file  # used by tests/integration/test_ip_type.py
```

Every task module imports `procrastinate_app` from
`app.core.procrastinate`, not from `app.tasks`.

### Deferred-import resolution

| Current deferred import | New location | Resolution |
|------------------------|--------------|------------|
| `from app.email import send_email` (in `send_deadline_reminders`) | `reminders.py` | **Hoist to module-level.** `app.email` imports `send_email_task` from `app.tasks.messaging`, not from `app.tasks.reminders` — no cycle. |
| `from app.sms import send_sms` (in `send_deadline_reminders`) | `reminders.py` | **Hoist to module-level.** Same reasoning. |
| `from app.email_templates import render_template` | `reminders.py` | **Hoist to module-level.** No cycle. |
| `from app.reminders import (...)` | `reminders.py` | **Hoist to module-level.** `app.reminders` no longer imports from `app.tasks` (it didn't in the first place — the defer was defensive). |
| `from app.bigquery import PatentBigQueryClient` | `corpus_sync.py` | **Hoist to module-level.** Isolates BigQuery import to this module only. |
| `from app.embeddings import embed_batch` | `corpus_sync.py` | **Hoist to module-level.** Isolates embeddings import. |
| `import asyncio`, `import json` (in 4 tasks) | respective modules | **Hoist to module-level.** Light stdlib deps. |
| `import re`, `from collections import Counter` (in `_simple_keyword_extract`) | `prior_art.py` | **Hoist to module-level.** Light stdlib deps. |
| `import asyncio` (in `generate_ai_draft`, line 146) | `ai_drafts.py` | **Delete.** Already imported at module level (current line 10) — the deferred import is redundant. |

### `app/main.py` change

Current (line 40): `from app.tasks import procrastinate_app`
New:
```python
from app.core.procrastinate import procrastinate_app
import app.tasks  # noqa: F401 — triggers @app.task registration in all submodules
```

The `noqa` is necessary because the import has no symbol usage — its
purpose is side-effect (decorator registration).

### Router imports — unchanged

All router imports (`from app.tasks import process_document_ocr`, etc.)
continue to work via `__init__.py` re-exports. No router files change.

### Test imports — unchanged

All test imports continue to work via `__init__.py` re-exports:
- `from app.tasks import procrastinate_app` ✓
- `from app.tasks import process_document_ocr` ✓
- `from app.tasks import _simple_keyword_extract, _espacenet_url` ✓
- `from app.tasks import _find_or_create_file` ✓
- `from app.tasks import send_deadline_reminders, send_email_task, send_sms_task` ✓

### No DB schema changes

No tables, no migrations, no RLS changes. The Procrastinate deferred-jobs
table is untouched — task names (the string identifiers) are preserved
exactly.

## Acceptance criteria

- [ ] `backend/app/tasks.py` (the single file) no longer exists.
- [ ] `backend/app/core/procrastinate.py` exists and contains the
      `ProcrastinateApp` instance.
- [ ] `backend/app/tasks/` package exists with the 11 modules listed
      above.
- [ ] `from app.tasks import <any current import>` works unchanged for
      every import in `app/routers/`, `app/email.py`, `app/sms.py`, and
      all test files. Verified by the test plan.
- [ ] No function-level `from app.* import` statements remain in any
      task module (all hoisted to module-level). The one exception is
      `import app.tasks` inside task functions — this is a deliberate
      pattern for test-patch compatibility: tests patch shared utilities
      at `app.tasks.X` (e.g. `patch("app.tasks.generate", ...)`), and
      task modules access them via `app.tasks.X` at call time so the
      patch takes effect. This pattern replaces the old deferred imports
      that dodged circular dependencies. Verified by:
      `grep -n "^    from app\." backend/app/tasks/*.py` returning empty
      (no function-level `from app.* import`; `import app.tasks` is
      allowed).
- [ ] Procrastinate task names (the string passed to `@app.task`) are
      byte-identical to the current ones. Verified by
      `tests/unit/test_task_registration.py` passing unchanged.
- [ ] `uv run pytest` — all existing tests pass with zero modifications
      to test files.
- [ ] `uv run ruff check backend/app/tasks/` passes (pre-existing BLE001
      broad-except warnings moved from `tasks.py` to their new modules
      are not new debt).
- [ ] No single task module exceeds 600 lines. `etebs.py` (2 tasks + 7
      co-located helpers) is the largest at ~560 lines; the co-location
      per the interface section is more important than a tighter line
      limit for this one module.

## Test plan

**No new tests.** This is a pure structural refactor with no behavior
change. The existing test suite is the guard:

1. **`tests/unit/test_task_registration.py`** — validates that all 11
   tasks are registered with the correct names. This is the primary
   guard: if the split breaks registration or changes a task name, this
   test fails. Must pass unchanged.

2. **Full existing suite** — `uv run pytest` (489 tests as of last
   commit). Every test that imports from `app.tasks` (12 test files
   identified) must pass without modification. If any test import breaks,
   the `__init__.py` re-export is incomplete.

3. **Import-graph smoke check** — after the split, run:
   ```
   uv run python -c "import app.tasks; import app.email; import app.sms; \
   import app.routers.files; import app.routers.drafts; \
   import app.routers.etebs; import app.routers.classification; \
   import app.routers.prior_art; import app.routers.claim_comparison; \
   print('no circular imports')"
   ```
   This must print `no circular imports` without raising. If a circular
   import was introduced, this fails at import time.

The test plan deliberately adds no new tests because the refactor changes
no behavior — the existing 489-test suite is the regression guard.

## New dependencies / infra

None. See [ADR-0019](../adr/0019-split-tasks-py-into-per-domain-modules.md)
for the module-boundary decision.

## Open questions

1. **`_find_or_create_file` export.** This ETEBS helper is imported by
   `tests/integration/test_ip_type.py` (not just by ETEBS tests). It's
   re-exported from `__init__.py` per the contract above. Should it be
   made public (drop the underscore) since it has a cross-module caller?
   **Proposed: no** — it's still an internal helper, the underscore is a
   convention not a hard boundary, and renaming it is a separate
   refactor. Confirm during implementation.

2. **`shared.py` scope.** Currently only `_get_worker_session` and the
   `SET LOCAL app.firm_id` SQL constant are shared across all tasks. If
   future tasks need shared utilities (e.g. a common retry decorator),
   they land here. **Proposed: keep it minimal** — only move things here
   that are already shared by 2+ task modules. Don't speculatively
   extract. Confirm during implementation.
