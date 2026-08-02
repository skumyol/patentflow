# Screen Spec: 03 Patent Matter Cockpit

Status: Draft

## Purpose

Single matter control center with status, dates, deadlines, documents, AI summary, and tasks.

## Primary users

- Patent Operations Specialist
- Patent Attorney / Agent

## Key components

- Header / navigation
- Main content area
- Context panel where relevant
- Empty state
- Loading state
- Error state
- Permission-denied state

## Data displayed

TBD.

## User actions

TBD.

## Acceptance criteria

- Given a permitted user, when the screen loads, then required data is visible.
- Given missing data, when the screen loads, then empty state guides the next action.
- Given an error, when loading fails, then the user sees a safe retry message.
