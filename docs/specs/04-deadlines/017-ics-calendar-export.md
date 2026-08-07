# 017 — .ics calendar export

Status: Done

## Problem

Deadlines live inside PatentFlow, but attorneys also keep a personal /
firm calendar (Google Calendar, Outlook, Apple Calendar). Today there is no
way to get PatentFlow deadlines into those calendars without manual entry.
The integration strategy (specs/system/integration_strategy.md) lists
calendar export as an MVP item; the spec repo's integrations module
specified `GET /deadlines.ics` but it was never built.

## Non-goals

- **No calendar *sync*.** This is a one-way export (PatentFlow → calendar),
  not bidirectional sync. Google/Outlook sync is explicitly out of scope for
  the MVP.
- **No `.eml` / email sending.** Email export is a separate, deliberately
  excluded MVP item.
- **No per-deadline subscription URL.** One feed per firm, not per matter or
  per deadline.
- **No recurring-event expansion.** Each deadline row is one VEVENT; the
  caller's calendar client handles display.

## Interface / contract

### `GET /deadlines.ics`  (staff only) -> `text/calendar`

Returns an iCalendar (RFC 5545) document with one `VEVENT` per open
deadline in the caller's firm. Guarded by `require_staff` — clients do not
get a firm-wide deadline feed. RLS scopes the query (ADR-0004); no
`firm_id` filter in the query body.

```
BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//PatentFlow//Deadlines//TR
CALSCALE:GREGORIAN
BEGIN:VEVENT
UID:deadline-{id}@patentflow
DTSTAMP:20260807T120000Z
DTSTART;VALUE=DATE:20260901
SUMMARY:{deadline_type} — {file.title}
DESCRIPTION:{deadline.description}
END:VEVENT
...
END:VCALENDAR
```

| VEVENT field | Source |
|---|---|
| `UID` | `deadline-{deadline.id}@patentflow` — stable across exports so a calendar client updates rather than duplicates |
| `DTSTART;VALUE=DATE` | `deadline.due_date` (all-day event — deadlines are dates, not times) |
| `DTEND;VALUE=DATE` | `deadline.due_date + 1 day` — explicit end for Outlook compatibility (see Resolved questions) |
| `SUMMARY` | `{deadline_type} — {file.title}` (file title joined from `patent_files`) |
| `DESCRIPTION` | `deadline.description` if present, omitted otherwise |

### Query

Same scope as `GET /deadlines` (spec 009): every deadline in the caller's
firm, but only `status = 'pending'` (open) deadlines — completed/cancelled
deadlines are not exported. No `due_before` / `due_after` filters on the
`.ics` endpoint; the feed is the full open set and the calendar client
handles the view window.

### Response headers

```
Content-Type: text/calendar; charset=utf-8
Content-Disposition: attachment; filename="patentflow-deadlines.ics"
```

### Frontend

- A "Takvime Aktar" (Export to calendar) button on the deadlines list page
  (`/süreler`, spec 009) that triggers a one-time download of
  `/deadlines.ics?token=...`, using the current session's JWT in the query
  param. This is a download-and-import flow, not a live subscription URL —
  the user re-exports when they want fresh data. This sidesteps the
  long-lived-token / revocation problem (see Resolved questions).

## Acceptance criteria

- [ ] `GET /deadlines.ics` returns `text/calendar` with a valid VCALENDAR
      containing one VEVENT per open deadline in the caller's firm.
- [ ] A client user calling the endpoint gets 403.
- [ ] Completed/cancelled deadlines (`status != 'pending'`) are absent from
      the feed.
- [ ] Each VEVENT's `UID` is stable — exporting twice produces the same
      UIDs, so a calendar client updates rather than duplicates.
- [ ] A deadline with no `description` omits the `DESCRIPTION` line rather
      than emitting an empty one.
- [ ] Line folding per RFC 5545 (75-octet limit) is handled for long
      summaries/descriptions.

## Test plan

- `test_ics_export_contains_one_event_per_open_deadline` — create 3
  deadlines (2 pending, 1 completed), assert 2 VEVENTs in the output.
- `test_ics_export_denied_for_client` — client token gets 403.
- `test_ics_uids_are_stable_across_exports` — export twice, assert the UID
  sets are identical.
- `test_ics_export_scoped_to_firm` — deadlines in firm B are absent from
  firm A's feed.

## New dependencies / infra

None. The iCalendar format is plain text; no library is required (and
adding one would need an ADR). A ~30-line generator function in
`app/routers/deadlines.py` or a small `app/ics.py` module suffices.

## Resolved questions

- **Auth for calendar clients.** The original Draft considered a long-lived
  subscription token vs. a per-firm secret. **Decision: neither — use a
  one-time download with the current session JWT.** The "Takvime Aktar"
  button passes the current bearer token as `?token=...`, the endpoint
  validates it the same way `get_current_user` does (including RLS scope
  setup), and the browser downloads the `.ics` file. The user imports it
  into their calendar client manually and re-exports when they want fresh
  data. This avoids building a token-revocation system or adding a column
  to `firms` for an MVP feature. Live subscription URLs (with a long-lived
  secret) are a separate spec when there's a validated need.
- **`DTEND` — yes, include it.** `DTEND;VALUE=DATE` is set to
  `due_date + 1 day` (RFC 5545 all-day events are exclusive-end). Outlook
  requires an explicit `DTEND` for all-day events to display correctly;
  Apple Calendar and Google Calendar default to one-day duration without it,
  so including it is safe everywhere.
