# Frontend UI Architecture

## Suggested stack

- Next.js / React
- TypeScript
- Component library: TBD
- Form handling: TBD
- Data fetching: TBD

## App areas

- Internal app
- Client portal
- Admin/settings

## Navigation

Internal:

- Today’s IP Desk
- Matters
- Deadlines
- Documents
- AI Drafts
- Reports
- Clients
- Admin

## State rules

- Server is source of truth.
- Optimistic updates only for low-risk UI actions.
- Deadline and matter data should confirm save before changing critical state.
- AI generation should stream or show job progress.

## Design principles

- Dense but readable.
- Avoid legacy database feeling.
- Always show next action.
- Important legal states must have text labels, not only colors.
