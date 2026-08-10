# 039 — FileDetailPage decomposition

Status: Approved

## Problem

`FileDetailPage.tsx` is 2033 lines in a single component with 45 `useState`
calls. One function renders six independent feature sections (Belgeler,
Süreler, EPATS işlemleri, Sınıflandırma, Öneriler, Taslaklar) plus the file
header. Any change to one section requires reasoning about 45 pieces of state
that mostly belong to other sections. There is zero test coverage.

## Non-goals

- **No behavior change.** Every API call, WebSocket reaction, error message,
  and UI element must render identically before and after. This is a pure
  structural decomposition.
- **No new features.** No new endpoints, no new UI elements, no toast system,
  no react-query migration. The inline-error pattern stays.
- **No routing changes.** `FileDetailPage` stays the route target for
  `/files/:id`.
- **No shared component extraction.** `DeadlineRow`, `DocUploadCard`,
  `AIBox`, etc. stay where they are — only the page-level sections and their
  state are decomposed.
- **No client portal changes.** The client portal has its own file view; this
  spec touches only the staff `FileDetailPage`.

## Interface / contract

### File structure

```
frontend/src/pages/file-detail/
  FileDetailContext.ts        # context + provider + useFileDetail hook
  FileDetailPage.tsx          # parent: header, provider, section composition
  useFileData.ts              # owns: file, loading, clients, assignError
  DocumentsSection.tsx        # Belgeler
  useDocuments.ts
  DeadlinesSection.tsx        # Süreler (includes Annuities)
  useDeadlines.ts
  EpatsSection.tsx            # EPATS işlemleri
  useEpats.ts
  ClassificationSection.tsx   # Sınıflandırma
  useClassification.ts
  PriorArtSection.tsx         # Öneriler — prior-art search
  usePriorArt.ts
  ClaimComparisonSection.tsx  # Öneriler — claim comparison
  useClaimComparison.ts
  DraftsSection.tsx           # Taslaklar
  useDrafts.ts
```

The old `frontend/src/pages/FileDetailPage.tsx` is deleted. Its route import
in the router config changes to `file-detail/FileDetailPage`.

### Shared context

```typescript
// FileDetailContext.ts
interface FileDetailContextValue {
  fileId: string;
  file: FileDetail | null;
  loading: boolean;
  refreshFile: () => Promise<void>;
  // WebSocket-driven document status patch (called by the parent's
  // WebSocket subscriber, consumed by DocumentsSection).
  patchDocumentStatus: (documentId: string, status: string) => void;
}
```

`clients` and `assignError` stay in the parent's `useFileData` hook — only
the header reads them. They are NOT in the context because no section uses
them.

### Parent responsibilities (`FileDetailPage.tsx`)

The parent owns:
- `useParams` → `fileId`
- `useFileData(fileId)` → `file`, `loading`, `clients`, `assignError`,
  `refreshFile`, `patchDocumentStatus`
- WebSocket subscription (`subscribeWebSocket`) — routes
  `document_processed` to `patchDocumentStatus` + `refreshFile`, routes
  `draft_ready` to a callback passed from `useDrafts`
- The file header (client assignment dropdown, file metadata)
- `<FileDetailContext.Provider>` wrapping the six section components

### Per-section hook contracts

Each hook takes `fileId: string` (or reads it from context) and returns the
state + handlers its section needs. The state currently in `FileDetailPage`
is distributed as follows:

| Hook | Owns (current useState variables) |
|------|-----------------------------------|
| `useFileData` | `file`, `loading`, `clients`, `assignError` |
| `useDocuments` | `uploading`, `uploadError` |
| `useDeadlines` | `showDeadlineForm`, `deadlineForm`, `deadlineError`, `editingDeadlineId`, `editForm`, `annuities`, `annuityError`, `payingYear`, `payForm` |
| `useEpats` | `checklists`, `checklistError`, `showChecklistForm`, `newChecklist`, `filingChecklistId`, `fileForm` |
| `useClassification` | `classification`, `suggestions`, `classificationError`, `showClassForm`, `classLoading`, `classForm` |
| `usePriorArt` | `priorArtSearches`, `priorArtError`, `showPriorArtForm`, `priorArtQuery`, `submittingPriorArt` |
| `useClaimComparison` | `claimComparisons`, `showClaimForm`, `claimText`, `claimLabel`, `priorArtDocId`, `submittingClaim`, `claimError` |
| `useDrafts` | `drafts`, `draftError`, `pendingTemplate`, `editingDraftId`, `editText` |

`useDrafts` exposes a `reloadDrafts` function consumed by the parent's
WebSocket handler on `draft_ready` events.

### Öneriler split

The current "Öneriler" section bundles prior-art search and claim comparison.
They share no state. This spec splits them into `PriorArtSection` and
`ClaimComparisonSection`, each with its own hook. The rendered UI is
unchanged — the two sections render in the same position, in the same order.

### No DB schema changes

This spec touches frontend files only. No tables, no RLS, no migrations.

## Acceptance criteria

- [ ] `FileDetailPage.tsx` (the parent) is under 250 lines.
- [ ] No single section component exceeds 400 lines.
- [ ] No single hook exceeds 200 lines.
- [ ] The parent has zero `useState` calls — all state lives in
      `useFileData` or the per-section hooks.
- [ ] `grep -c useState frontend/src/pages/file-detail/*.tsx` returns 0 for
      every `.tsx` file (state lives in hooks, not components).
- [ ] All six sections render identically: same elements, same API calls,
      same error messages, same WebSocket behavior. Verified by the test
      plan below.
- [ ] `frontend/src/pages/FileDetailPage.tsx` (old path) no longer exists.
- [ ] The route `/files/:id` still renders the page (router import updated).
- [ ] `pnpm build` passes with zero new warnings.
- [ ] `pnpm lint` passes.

## Test plan

There is currently no test coverage for this page. This spec adds a
smoke test that locks the decomposition against regressions:

- **`frontend/src/pages/file-detail/FileDetailPage.test.tsx`** — renders
  the page with a mocked `apiClient` (file, documents, deadlines, drafts,
  etc. all stubbed) and asserts:
  1. All six section headings render (Belgeler, Süreler, EPATS işlemleri,
     Sınıflandırma, Öneriler / prior-art + claim comparison, Taslaklar).
  2. The file header renders the file's application number.
  3. A `document_processed` WebSocket message updates the document status
     in the Belgeler section without a full reload.
  4. A `draft_ready` WebSocket message reloads the drafts list.

  This test must pass against the OLD monolith (before decomposition) and
  the NEW decomposed version. Implementation order: write the test against
  the old file first, confirm it passes, then decompose and confirm it
  still passes. This is the guard against behavior drift.

The test uses `vi.mock` for `apiClient` and `subscribeWebSocket`. No real
network or WebSocket connections. The test file is the only new test —
per-section unit tests are out of scope (non-goal: no new features, and
the hooks are thin wrappers around fetch calls that are already covered by
backend integration tests).

## New dependencies / infra

None. Uses existing React, react-router, Tailwind, and the custom
`apiClient`. No new libraries.

## Open questions

1. **`priorArtDocId` ownership.** This state variable is set in the
   prior-art section's document selector and read by claim comparison
   (to choose which document's claims to compare). It is the one piece of
   cross-section state between the two Öneriler subsections. Options:
   (a) lift it to the parent and pass as a prop to both, (b) put it in
   the context, (c) have `useClaimComparison` accept it as a parameter
   from `PriorArtSection`. **Proposed: (a)** — lift to parent, pass as
   prop. It's the only cross-section dependency and doesn't justify a
   context field. Confirm during implementation.

2. **WebSocket handler location.** The current WebSocket effect (lines
   279-302) touches `file`, `loadFile`, `loadDrafts`, and
   `pendingTemplate`. After decomposition, `loadDrafts` and
   `pendingTemplate` live in `useDrafts`. The parent's WebSocket effect
   needs a `reloadDrafts` callback from `useDrafts` and a
   `clearPendingTemplate` callback. **Proposed:** `useDrafts` returns
   `{ reloadDrafts, clearPendingTemplate }` and the parent wires them
   into the WebSocket handler. Confirm the callback names during
   implementation.
