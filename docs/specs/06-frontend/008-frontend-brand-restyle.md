# 008 — Frontend brand restyle (PatentFlow TR reference design)

Status: Approved

## Problem

The frontend (006/007) is functional but visually unbranded — default
Tailwind slate/blue (`--color-brand: #1d4ed8`, `bg-slate-50`, white cards).
The product's design language already exists in the reference site
(`docs/design/patentflow_tr_reference_website.html`: warm cream background,
deep green accent, gold highlights, dark green panels, serif italic
accents, large radii). The app should look like the same product as that
reference.

## Non-goals

- **No new routes, features, or data flows.** Every screen keeps exactly
  the functionality specified in 006/007 (login, dashboard + new-file form,
  file detail with upload/WebSocket status flips, deadlines, drafts). This
  is a visual and component-structure change only.
- **No landing/marketing page.** The reference HTML's marketing sections
  (hero, problem, flow, personas, CTA, footer) are explicitly out — only
  its *visual language* and its in-app mockup elements (sidebar, stat
  cards, task rows, AI box, doc-upload card) transfer.
- **No screen restructuring toward `prototypes/screen_specs/01–10`** (IP
  Desk cockpit, risk queue, etc.) — those are future specs.
- **No component library or icon library dependency.** Tailwind v4 +
  hand-rolled components, same constraint as 006.
- **No backend changes.** Stat numbers on the dashboard are derived
  client-side from the existing `GET /files` payload.
- **No i18n work** — existing Turkish UI strings stay, new strings are
  Turkish to match.

## Interface / contract

### Design tokens (`frontend/src/index.css`, Tailwind v4 `@theme`)

Replace the blue brand tokens with the reference palette:

| Token | Value | Use |
|---|---|---|
| `--color-cream` | `#f6f1e9` | app background |
| `--color-card` | `#fffaf2` | card surfaces |
| `--color-ink` | `#16221f` | primary text |
| `--color-muted` | `#68736d` | secondary text |
| `--color-line` | `rgba(22,34,31,.12)` | borders |
| `--color-accent` | `#1f5b49` | primary actions, active nav |
| `--color-gold` | `#d5a85f` | highlights, sidebar logo mark |
| `--color-bronze` | `#bc7a3a` | warning-ish accents, tags |
| `--color-danger` | `#a84736` | failed states |
| `--color-ok` | `#2f7a50` | processed/success states |
| `--color-dark` | `#14251f` | sidebar / dark panels |
| `--color-dark-2` | `#172922` | AI/draft boxes |

Radii: cards `rounded-[28px]`, inner rows `rounded-2xl`. Serif accent
font (`Georgia, "Times New Roman", serif`) reserved for italic headline
emphasis, as in the reference. Old `--color-brand` / `--color-brand-dark`
tokens are removed and no `slate`/blue utility classes remain in pages or
components.

### New/changed components (`frontend/src/components/`)

- **`AppShell`** (replaces `AppHeader` usage on authed pages): dark
  (`--color-dark`) left sidebar with gold logo mark + "PatentFlow TR",
  nav items (active item: translucent cream background pill, per reference
  `.side-nav .active`), user block (`firm_name · email`) and logout at the
  bottom. Below `720px` the sidebar collapses to a top bar (reference
  hides `.side` on mobile). `AppHeader` is deleted or reduced to the
  mobile top bar — one header component, not two.
- **`StatCard`**: `ui-label` (uppercase, muted, tracked) + `ui-num`
  (extrabold, tight tracking) on a card surface — reference `.ui-card`.
- **`StatusTag`**: pill tag with `green`/`red`/bronze variants
  (reference `.tag`), replacing the ad-hoc `statusBadge()` in
  `FileDetailPage`.
- **`DeadlineRow`**: row card with title + meta left, `StatusTag` right
  (reference `.deadline-row`).
- **`AIBox`**: dark (`--color-dark-2`) rounded box with gold small-caps
  label and cream body text (reference `.ai-box` / `.draft-card`) — used
  for AI drafts.
- **`DocUploadCard`**: dashed accent-border dropzone-style card
  (reference `.doc-card`) wrapping the existing hidden `<input
  type="file">` upload mechanism.

### Page restyles (same JSX logic, new markup/classes)

- **`LoginPage`**: centered card on cream background with the brand mark,
  accent primary button.
- **`DashboardPage`**: inside `AppShell`; stat cards row (total files,
  and counts derived client-side from the files list, e.g. by status);
  new-file form on a card; file list as rows with title, application
  no/status meta, and an accent-outline "Aç / Belge yükle" action.
- **`FileDetailPage`**: inside `AppShell`; file meta card, `DocUploadCard`
  for upload, documents list with `StatusTag`, deadlines as
  `DeadlineRow`s, drafts as `AIBox`es with the existing copy button.

No changes to `apiClient`, `ws`, `AuthContext`, routes, or `types.ts`.

## Acceptance criteria

- [x] `index.css` defines the token table above; `--color-brand` is gone
      and `grep` finds no `slate-`/`bg-brand` classes in `src/`
- [x] Authed pages render inside `AppShell` with the dark sidebar; at
      ≤720px viewport the sidebar collapses to a top bar
- [x] Dashboard shows `StatCard`s computed from the existing `GET /files`
      response (no new endpoint)
- [x] Drafts render as dark `AIBox` cards; upload uses `DocUploadCard`;
      document statuses use `StatusTag`
- [x] All 006/007 acceptance criteria still hold unchanged: auth redirect,
      401 handling, live `pending → processed/failed` flip over WebSocket,
      deadlines appearing, draft pending → ready flow
- [x] `pnpm build` and `tsc --noEmit` pass clean; `biome check` passes

## Test plan

- Same bar as 006/007 (no frontend test runner exists yet): `pnpm build`,
  `tsc --noEmit`, `biome check` in CI/local.
- Manual re-verification checklist of the 007 WebSocket flows against
  `run_dev.sh` (upload status flip, draft ready), since no automation
  covers them — recorded in the PR description.
- Visual side-by-side check of the three pages against
  `docs/design/patentflow_tr_reference_website.html` tokens (screenshots in
  PR).

## New dependencies / infra

None.

## Amendments after implementation

Two deviations from the interface above, recorded rather than left silent
(CLAUDE.md rule 3). Both came out of the first pass over real data.

1. **`StatusTag` has a fourth variant, `neutral`** (muted grey), and the
   status → label/variant mapping moved out of the component into
   `frontend/src/lib/status.ts`. Three variants could not express deadline
   urgency: `green` reads as "resolved", so a deadline 100 days out had to
   borrow either "done" or "urgent" colouring, and every deadline rendering
   identically is the one thing a deadline tracker must not do. `neutral` is
   also the honest fallback for an unrecognised enum value, which previously
   rendered as `bronze` — i.e. as if it were urgent. The split into `lib/`
   exists so the date arithmetic is testable without a browser: it has no
   JSX, so `node --test` runs it directly (`pnpm test`), no test-framework
   dependency added.

2. **`types.ts` changed**, which this spec listed as out of scope. The
   changes are contract corrections, not redesign: `FileRecord.title` and
   `DocumentRecord.original_filename` are nullable on the backend
   (`PatentFileOut`, `DocumentOut`) but were typed non-null, and
   `DocumentRecord.processing_error` — which the API has returned since spec
   003 — was missing entirely, so the UI showed a failed OCR with no reason
   while the backend held one. The file claims to "mirror the backend REST
   contract exactly"; it did not.

## Open questions

1. Sidebar nav beyond "Dosyalar" (dashboard)? The reference mockup shows
   multiple nav items, but only one route exists today — spec assumes a
   single real nav item plus disabled-looking placeholders are **not**
   added (non-goal: no fake UI).
2. Exact stat cards for the dashboard (proposal: Toplam dosya, İşlenen
   belge, Bekleyen) — final set confirmed at implementation time from what
   `GET /files` actually returns.
