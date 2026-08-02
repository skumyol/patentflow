# Screen Spec: 07 Draft Review

Status: Draft

## Purpose

AI draft review screen with sources, missing info, risk flags, edit, approve, reject, export.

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
