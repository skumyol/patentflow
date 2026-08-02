# Screen Spec: 01 Dashboard Today Ip Desk

Status: Draft

## Purpose

Today’s IP Desk dashboard showing urgent deadlines, risk queue, awaiting client, awaiting office, and AI drafts in review.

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
