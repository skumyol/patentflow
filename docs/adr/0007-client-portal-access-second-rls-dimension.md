# 0007 — Client portal access as a second RLS dimension

Status: Accepted

## Context

[ADR-0004](0004-tenant-isolation-row-level-security.md) enforces tenant
isolation in Postgres: every tenant-scoped table has a policy restricting
rows to `current_setting('app.firm_id')`. That model has exactly one
dimension — which **firm** you belong to — and everyone inside a firm sees
everything the firm owns.

The client portal (screen spec `09_client_portal_status.md`) introduces a
second kind of user: an applicant who logs in to see the status of *their
own* patents. Two things become true that the current model cannot express:

1. A client must see a **subset of their firm's files**, not all of them.
   Firm scoping alone would show applicant A the applications of applicant
   B — competitors, in the general case. That is the same class of
   confidentiality breach ADR-0004 exists to prevent, one level down.
2. A client must **not** see documents, OCR text, or AI drafts at all. An
   AI-generated objection draft is unreviewed work product; ADR-002 requires
   human review before it reaches anyone, and the client is the last person
   who should read it mid-flight.

The question is where that second dimension is enforced. ADR-0004 already
rejected "every query remembers to filter" as the *sole* mechanism for
dimension one, and none of that reasoning is weaker here.

## Decision

Extend the existing RLS policies with a second session variable,
`app.client_user_id`, set alongside `app.firm_id` in `get_current_user`:

- **Staff session** — `app.client_user_id` unset. Every policy's client
  clause short-circuits to true, so behaviour is byte-for-byte what it is
  today.
- **Client session** — `app.client_user_id` set to the user's id.
  `patent_files` narrows to `client_user_id = app.client_user_id`,
  `deadlines` narrows to deadlines of those files, and `documents`,
  `ai_drafts` and `user_feedback` return **zero rows unconditionally**.

Ownership is a new nullable `patent_files.client_user_id` column; a file
with no client (the normal case today) is simply invisible to every client
session. Role lives in a new `users.role` column (`staff` | `client`) and is
read from the database on every request, not carried in the JWT — an
authorization decision should not be satisfiable by a token minted before
the role changed.

Writes stay out of RLS: mutating routes carry a `require_staff` dependency
and return 403. RLS makes a client's *reads* provably safe; the role check
makes their *writes* impossible and gives a sane status code instead of a
constraint violation.

## Alternatives considered

- **Filter by client in the query layer** (`WHERE client_user_id = ...` in
  each route) — rejected for the same reason ADR-0004 rejected it for
  firm scoping: it is a convention, and the failure mode is a silent
  cross-client disclosure rather than an error.
- **A separate `clients` table with its own auth** — rejected for MVP: a
  second identity system doubles the login/session/password-reset surface
  to express what one nullable column and one role expresses.
- **A join table (`client_file_access`)** for many-clients-per-file —
  rejected as premature. A patent application has one applicant; when
  co-applicants each need a login, this becomes the trigger below.
- **Role in the JWT** — rejected: revoking or downgrading a client would
  not take effect until their token expired (up to 24h by default). The
  request already does one `SELECT` against `users`; reading `role` there
  is free.
- **A dedicated read-only DB role for client sessions** — rejected: it
  would need its own connection pool and grants, and it cannot express
  row-level ownership anyway, which is the actual requirement.

## Consequences

Client scoping fails the same direction as tenant scoping: a missing or
mis-set `app.client_user_id` yields *fewer* rows, never more. The staff path
is unchanged, so the existing tenant-isolation tests keep their meaning.

The cost is that policy expressions are now compound, and the `deadlines`
policy contains a subquery against `patent_files`. At MVP row counts that is
irrelevant; at scale it wants an index on `patent_files.client_user_id`
(added in the same migration) and eventually a rethink.

The `users` table is deliberately **not** narrowed for client sessions: no
route enumerates users, so the exposure is theoretical, and touching that
policy risks the register/login path that ADR-0004's notes show is already
subtle. This is a known gap, listed in spec 010's non-goals.

Every future tenant-scoped table now has two obligations, not one: the
`firm_id` policy, and a decision about what a client session sees. Omitting
the second means clients see it — so the default for anything new must be to
add the `client_user_id IS NULL` guard unless there is a reason not to.

## Revisit trigger

When any of these becomes true:

- a patent file needs more than one client login (co-applicants), which the
  single `client_user_id` column cannot express;
- clients need to see any document type, which turns the blanket `documents`
  denial into a per-row visibility decision;
- a firm exceeds ~50k patent files, where the `deadlines` policy subquery
  starts showing up in query plans.
