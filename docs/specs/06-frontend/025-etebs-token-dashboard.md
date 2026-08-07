# 025 — ETEBS token-paste + tebliğ dashboard

Status: Draft

## Problem

Spec 019 shipped an ETEBS integration, but its UX is a single "Tebliğ çek"
button backed by a global env-var token (`settings.etebs_token`). The
operator cannot paste today's 24h token from the UI, and there is no
overview of what was pulled, what matched, and what needs review. The
customer's actual morning workflow (ADR-0011) is: log into ETEBS → generate
the day's web service token → paste it once → see the day's tebliğ triaged
in one inbox. The current page does not support that.

## Non-goals

- **No e-signature / ETEBS-login automation.** The human logs into EPATS/ETEBS
  and generates the token. PatentFlow never touches the legally significant
  authentication step (spec 019 non-goal, ADR-0011).
- **No automatic/cron pull.** The pull is manual: the operator pastes the
  token and clicks connect. Scheduling is a separate spec (spec 019 open
  question).
- **No token encryption at rest for MVP.** The token is a 24h GUID stored as
  a column on `firms`. Encrypting it is a future hardening step (see open
  questions). It is never returned to the frontend after being set.
- **No full triage/classification UI.** The "Action" and "Status" columns in
  the inbox are best-effort from data already in the DB (document
  `processed_status`, `extracted_data`, linked deadlines). AI-driven
  classification is spec 003/005 territory; this spec only displays what
  those pipelines have produced.
- **No client email or reminder creation from this screen.** Those are
  separate specs (020, 021). This screen links out to the relevant matter /
  document / draft, it does not compose email or create reminders inline.

## Interface / contract

### Per-firm token storage

Add a nullable column to `firms` (no new table — the token is a single
firm-scoped value):

```python
class Firm(Base):
    # ...existing...
    etebs_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    etebs_token_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
```

`etebs_token_set_at` records when the token was pasted, so the UI can show
the 24h expiry countdown. The global `settings.etebs_token` env var remains
as a fallback/seed for the first firm during the pilot; the task reads the
firm's column first, falling back to the env var if the column is NULL
(pilot-compatibility, see open questions).

`firms` is not a tenant-scoped table (it *is* the tenant root), so this
column is not subject to RLS — it is readable/writable only by the firm's
own staff via the endpoints below.

### `POST /etebs/token` (staff only) → 200

Sets the firm's ETEBS token and timestamp.

```python
class ETEBSTokenIn(BaseModel):
    token: str  # the 24h GUID from the ETEBS UI

class ETEBSTokenAck(BaseModel):
    set_at: datetime
    expires_at: datetime  # set_at + 24h
```

The endpoint writes `firms.etebs_token` and `firms.etebs_token_set_at =
now()`, commits, and returns the ack. It does not validate the token against
TÜRKPATENT — validation happens on the first pull (error `002` surfaces as
"token invalid/expired"). No read endpoint returns the token value.

### `GET /etebs/status` (staff only) → 200 (enriched)

Replaces the current two-field response.

```python
class ETEBSStatusOut(BaseModel):
    connected: bool              # token set and not past 24h
    token_set_at: datetime | None
    expires_at: datetime | None  # token_set_at + 24h, None if no token
    last_pull_at: datetime | None
    last_pull_summary: ETEBSPullSummary | None

class ETEBSPullSummary(BaseModel):
    ingested: int
    skipped: int
    failed: int
```

`last_pull_at` and `last_pull_summary` come from the most recent
`fetch_and_persist_etebs` run — recorded in an audit event
(`action = "etebs.pull"`) or a lightweight status row (see open questions).
`connected` is `token_set_at is not None and now() < expires_at`.

### `POST /etebs/pull` (staff only) → 202 (unchanged shape)

Now defers `fetch_and_persist_etebs` (ADR-0012). Reads the firm's token
column (falling back to `settings.etebs_token`). Returns 400 if no token is
set. Response shape unchanged (`ETEBSPullResponse`).

### `GET /etebs/inbox` (staff only) → 200

The tebliğ inbox — one row per ingested tebliğ, joined to its matter.

```python
class ETEBSInboxRow(BaseModel):
    document_id: uuid.UUID
    evrak_no: str
    dosya_no: str
    dosya_turu: str               # "MARKA" | "PATENT" | ...
    belge_aciklamasi: str
    teblig_tarihi: date
    file_id: uuid.UUID | None     # matched matter, None = unmatched
    application_no: str | None    # from the matched matter
    applicant: str | None         # from the matched matter
    processed_status: str         # document.processed_status
    # Best-effort triage fields from extracted_data / linked deadlines:
    action_hint: str | None       # e.g. "Pay fee", "Inform client" — from extraction
    deadline_date: date | None    # nearest linked deadline, if any
    review_state: str             # "needs_review" | "ready" | "urgent"
```

Query: `documents` where `document_type = "tebligat"`, firm-scoped via RLS,
left-joined to `patent_files` on `file_id`, ordered by `teblig_tarihi` desc
then `created_at` desc. `review_state` is derived:
- `urgent` if a linked deadline is overdue or due ≤ 7 days
- `needs_review` if `processed_status` is `pending` or `extracted_data` has
  no `action_hint`
- `ready` otherwise

`action_hint` and `deadline_date` are read from what the OCR/extraction
pipeline (spec 003/004) has written — if extraction hasn't run yet, they are
`None` and `review_state` is `needs_review`. This is intentionally
best-effort: the inbox is a triage view, not a classified verdict.

### Frontend (`ETEBSPage.tsx`, rewrite)

Two states, matching the customer's morning workflow (ADR-0011):

**Not connected** (`connected === false`):
- Heading "E-Tebligat"
- A card: "Bugünün ETEBS Web Servis Token'i" + a paste input + "Bağlan"
  button → `POST /etebs/token`.
- Helper text: "Token, ETEBS arayüzünden e-imza ile alınır ve 24 saat
  geçerlidir." (Does not describe the exact ETEBS menu — see open questions.)
- If a token exists but is expired: a yellow notice "Token süresi doldu.
  Yeni token alıp tekrar bağlayın."

**Connected** (`connected === true`):
- Status line: "Bağlı · Token Xs Yd içinde sona eriyor" (live countdown,
  client-side from `expires_at`).
- A pull button: "Bugünün tebligatlarını çek" → `POST /etebs/pull`.
- Summary card (after a pull): ingested / skipped / failed counts from
  `last_pull_summary`.
- The inbox table (`GET /etebs/inbox`), columns:

  | Belge | Dosya | Müvekkil | Aksiyon | Son tarih | Durum |
  |---|---|---|---|---|---|

  `Durum` renders as a colored tag: `needs_review` (amber), `ready` (green),
  `urgent` (red). Each row links to the matter (`/files/:id`) if matched, or
  to the document if unmatched.

- The inbox auto-refreshes (poll `GET /etebs/inbox` every 10s for 2 minutes
  after a pull, then stops) so the operator sees documents appear as the
  background task processes them. No WebSocket for this screen in MVP — the
  existing document.processed WebSocket (spec 007) already fires; polling is
  simpler and sufficient for 20–25 rows.

Design tokens follow spec 009's compact pass (`rounded-[22px]`, `p-4`,
`text-2xl` stats). No new color tokens — reuse the existing
amber/green/red/`danger` classes.

## Acceptance criteria

- [ ] `POST /etebs/token` sets `firms.etebs_token` + `etebs_token_set_at`,
      returns `set_at` and `expires_at` (set_at + 24h), and never returns the
      token value in any response.
- [ ] `GET /etebs/status` returns `connected: true` only when a token is set
      and `now() < expires_at`; returns `connected: false` (with
      `token_set_at` populated) when expired.
- [ ] `POST /etebs/pull` reads the firm's token column (falling back to the
      env var when the column is NULL) and returns 400 when no token is set.
- [ ] `GET /etebs/inbox` returns only the caller's firm's tebliğ documents
      (RLS, not an app-level filter), each with matched-matter context or
      `file_id: null` for unmatched.
- [ ] `review_state` is `urgent` when a linked deadline is overdue or ≤ 7
      days; `needs_review` when `processed_status` is pending or no
      `action_hint`; `ready` otherwise.
- [ ] The not-connected state shows the paste input and "Bağlan"; the
      connected state shows the countdown, pull button, summary, and inbox
      table.
- [ ] A user from firm A calling `GET /etebs/inbox` sees zero of firm B's
      tebliğ (RLS).
- [ ] `POST /etebs/token` is denied for client-role users (403); same for
      `/etebs/pull`, `/etebs/status`, `/etebs/inbox`.

## Test plan

- `tests/integration/test_etebs.py` (extend):
  - `POST /etebs/token` sets the column, returns ack, 403 for clients.
  - `GET /etebs/status` connected/expired/not-set states.
  - `GET /etebs/inbox` two firms → firm A sees only its rows (RLS);
    `review_state` derivation for urgent/needs_review/ready.
  - `POST /etebs/pull` reads the firm column, falls back to env var when
    NULL, 400 when neither is set.
- `tests/unit/test_etebs_task.py` (extend per ADR-0012): the task reads the
  firm's token column, falling back to `settings.etebs_token`.
- Frontend: `tsc --noEmit` + `pnpm build` clean. No component-test framework
  for MVP (per spec 006); the countdown and tag rendering are simple enough
  that manual verification against the dev server suffices.

## New dependencies / infra

None. No new tables (the token is a column on `firms`); one migration adds
`etebs_token` + `etebs_token_set_at`. The `etebs_downloads` ledger table is
justified by ADR-0012, not this spec. No ADR needed for a nullable column on
an existing table.

## Open questions

1. **Where exactly is the "web servis şifresi" generated in ETEBS?** The
   official documentation confirms the token is obtained from the ETEBS UI
   and is a 24h GUID, but does not show the exact button/menu. **This
   requires the customer to screen-share ETEBS.** The helper text in the
   not-connected state deliberately does not describe the menu path until
   this is confirmed. The paste-token UX works regardless of the answer —
   it only affects the helper copy.
2. **Token encryption at rest.** The token is a 24h GUID stored in plain
   text on `firms.etebs_token`. For MVP on a single-firm VPS this is
   acceptable (the DB is not multi-tenant at the infra level — RLS is the
   tenant boundary). Revisit when a second firm is onboarded or when a
   security review requires it. Not a blocker for this spec.
3. **Env-var fallback lifetime.** The `settings.etebs_token` fallback exists
   so the pilot firm isn't forced to use the UI on day one. Once per-firm
   token entry is confirmed working, the fallback should be removed to avoid
   two sources of truth. Revisit trigger: after the first successful
   customer pull via the UI.
4. **`last_pull_at` / `last_pull_summary` source.** Either read from the
   latest `etebs.pull` audit event or add a lightweight `etebs_pull_status`
   row. Audit-event read is simpler (no new table) but slightly more fragile
   to query. Decide during implementation; both are internal to the status
   endpoint and don't change the frontend contract.
5. **Inbox row count / pagination.** At MVP volume (20–25 tebliğ/day, a few
   hundred rows retained) no pagination is needed. Revisit when a firm
   exceeds ~500 ingested tebliğ — same trigger as spec 009.
