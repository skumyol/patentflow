# EPATS / TÜRKPATENT Helper

Status: Research
Feature ID: FEAT-INT-EPATS-001

> Ported from the archived spec repo (`specs/modules/08_integrations/epats_helper.md`).
> Blocked on legal approval — nothing beyond checklist preparation may be
> built without it. This is a research item, not a build spec.

## Goal

Help users prepare and track official EPATS-related actions without claiming official filing capability in MVP.

## MVP scope

- Filing checklist
- Required document packet checklist
- Deadline and action reminders
- Export prepared document bundle
- Record manual confirmation after user completes action in EPATS

## Out of scope for MVP

- Automatic login
- Automatic submission
- Scraping without permission
- Browser automation
- Claiming official status update unless verified

## User flow

1. Matter requires EPATS action.
2. System creates checklist.
3. User prepares/export documents.
4. User manually completes action in EPATS.
5. User records confirmation and uploads receipt.
6. System updates matter timeline.

## Later possibility

Official API or approved integration, if available.

## Acceptance criteria

- System labels EPATS actions as preparation/tracking, not filing.
- User must confirm manual filing.
- Uploading receipt creates matter timeline event.
