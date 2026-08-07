# 0008 — IP scope: all TÜRKPATENT matter types, not patent-only

Status: Proposed

## Context

PatentFlow was scoped to patents. The product name says "Patent", the
table is `patent_files`, the spec folder is `02-matters`, and the original
TODO.md item asked "Confirm if focus is patent only or patent + trademark
+ design later."

Customer evidence has now answered that question. Mert (Yedi Kıta Patent)
sent four example documents on 2026-08-07
([docs/research/2026-08-mert-customer-feedback.md](../research/2026-08-mert-customer-feedback.md)):

| Document | IP type |
|---|---|
| brewleaf noksan evrak | **Trademark** |
| xlink noksan evrak | **Trademark** |
| Oyun Alanı YİDK ret kararı | **Design** |
| Tasarım tescil belgesi | **Design** |

Three of four are trademark or design. Zero are patent. Mert's daily
tebliğ workflow (the product's primary pain point, 3–4 hours/day) covers
all IP types that TÜRKPATENT handles — the ETEBS API returns
`DOSYA_TURU` values of "MARKA", "TASARIM", "PATENT", etc.

The ETEBS integration (spec 019, already implemented) stores `dosya_turu`
in `documents.extracted_data` but has nowhere to put it on the matter —
`patent_files` has no `ip_type` column. The matter matching logic matches
on `application_no` only, which works, but the system cannot distinguish
a trademark matter from a patent matter, and the UI labels everything
"dosya" (file) with no type indicator.

## Decision

**Support all TÜRKPATENT IP matter types (patent, trademark, design,
utility model) from the start.** The product is an IP operations
platform, not a patent-only platform. The name "PatentFlow" stays — it's
a brand, not a scope declaration, and renaming the table/codebase for
a string column is not worth the churn.

Concretely:

1. **Add `ip_type` column to `patent_files`.** A nullable
   `VARCHAR(20)` with values `patent` | `trademark` | `design` |
   `utility_model`. Nullable because existing rows (and CSV-imported
   rows without a type) default to `NULL` = "unspecified." No CHECK
   constraint — the set of IP types is open (TÜRKPATENT may add new
   categories) and enforcing it at the DB level creates a migration
   every time that happens.

2. **Keep the `patent_files` table name.** Renaming to `ip_files` or
   `matters` would touch every query, every route, every test, and every
   frontend type for a cosmetic gain. The table name is an internal
   implementation detail; the user-facing label is already "Dosya"
   (file), not "Patent."

3. **ETEBS ingestion maps `dosya_turu` to `ip_type`.** When
   `pull_etebs_notifications` creates a new `patent_files` row for an
   unmatched tebliğ, it sets `ip_type` from the ETEBS `DOSYA_TURU`
   field. The mapping is: MARKA → trademark, TASARIM → design,
   PATENT → patent, FAYDALI MODEL → utility_model. Unknown values are
   stored as-is (lowercased) — the column is a free string, not an enum.

4. **CSV import gains an optional `ip_type` column.** Spec 015's parser
   already handles optional columns; adding one more is a small change.
   The header matching accepts "ip_type", "IP türü", or "tür" as
   synonyms (same fuzzy matching as existing headers).

5. **UI shows an IP type badge on each matter.** The dashboard file list
   and the file detail page show a small badge (e.g. "Marka", "Tasarım",
   "Patent") next to the application number. Matters with `ip_type =
   NULL` show no badge (not "Bilinmiyor" — that's noise for legacy rows).

6. **No changes to deadlines, documents, or AI drafts.** These are all
   scoped to `file_id` and don't care about the matter's IP type. The
   deadline rule library (spec 023) will eventually have type-specific
   rules (trademark renewal deadlines differ from patent annuities), but
   that's spec 023's concern, not this ADR's.

## Alternatives considered

- **Patent-only, defer trademark/design to V2.** Rejected: the customer
  who triggered this build works primarily with trademarks and designs.
  A patent-only product would not solve his pain and would require a
  second product or a major refactor later.

- **Separate tables per IP type (`trademark_files`, `design_files`).**
  Rejected: 90% of the columns are shared (application_no, title,
  status, applicant, dates, firm_id, client_user_id). Separate tables
  would duplicate the RLS policies, the routes, the frontend types, and
  the CSV import logic for each type. A single table with a type
  discriminator is the standard pattern for this.

- **Rename `patent_files` to `matters` or `ip_files`.** Rejected: the
  table name is internal. The rename would touch ~50 files for zero
  user-facing benefit. The cost is churn + merge conflicts; the benefit
  is aesthetic.

- **Add a CHECK constraint on `ip_type`.** Rejected: TÜRKPATENT's IP
  type set is not closed (they added utility models relatively recently).
  A CHECK constraint means a migration every time a new type appears.
  The free-string column with app-level mapping is more resilient.

## Consequences

**Easier:**
- ETEBS tebliğ ingestion now stores the IP type where it belongs (on the
  matter), not just in document metadata.
- The dashboard can group/filter by IP type — a firm with 200 matters
  can see "show only trademarks" without scanning the whole list.
- Spec 023 (deadline rule library) can have type-specific rules from
  day one (trademark renewal ≠ patent annuity).

**Harder:**
- One migration (add nullable column). Existing rows get `NULL`.
- The CSV import parser and the ETEBS task both need a small change to
  populate the new column.
- The frontend needs a badge component and a filter dropdown. Small but
  not zero.

**Locked in:**
- `patent_files` stays the table name. If someone later insists on
  renaming, it's a large refactor with no functional gain — this ADR is
  the thing to point them at.

## Revisit trigger

A second customer whose practice is patent-only and finds the
trademark/design UI elements confusing — at which point a per-firm
"enabled IP types" setting might be needed. Or: TÜRKPATENT adds a new
IP type that doesn't fit the free-string column's assumptions (none
currently — the column is just a string).
