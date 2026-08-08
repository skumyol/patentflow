# 0013 — Human-initiated ETEBS entry via e-imza

Status: Proposed (pending attorney confirmation)

> **Legal dependency:** this ADR proposes that PatentFlow performs ETEBS
> entry — a legally significant act that establishes `tebliğ tarihi` — on
> explicit human initiation. Whether third-party-software-initiated ETEBS
> entry satisfies Turkish law's deliberate-receipt requirements is a
> legal question, not a technical one. **This ADR is Proposed, not
> Accepted, until a qualified Turkish IP attorney confirms it.** No code
> implementing this ADR may be written until the status flips to
> Accepted.

## Context

ADR-0011 and spec 019 made "no e-imza automation" an explicit non-goal:
PatentFlow never logs into TÜRKPATENT, never enters ETEBS, and never
generates the web service token. The human authenticates with e-imza,
enters ETEBS themselves (establishing notification dates legally),
generates the 24h token, and pastes it into PatentFlow.

The motivation for revisiting this is UX friction: the operator performs
the same e-imza login + ETEBS entry + token generation + copy-paste
sequence every morning. The user wants PatentFlow to handle the e-imza
flow so the operator doesn't leave the app.

The legal constraint that drove the original non-goal remains: **entering
ETEBS establishes `tebliğ tarihi`** for any document in the mailbox. The
first login after a document is deposited sets its notification date; 10
days of no login makes the 10th day the notification date. If PatentFlow
silently enters ETEBS in the background, it establishes legal notification
dates without the human's knowledge — shifting legal responsibility for
when deadlines begin running.

The question this ADR poses: is there a form of PatentFlow-performed
ETEBS entry that is **legally equivalent to deliberate human receipt**,
not silent automation?

## Decision

**PatentFlow performs e-imza authentication, EPATS login, ETEBS entry,
and token generation — but only when the human explicitly triggers it
with a clear legal warning visible before the act.**

```
PatentFlow UI
  → human clicks "ETEBS'e Gir ve Token Al"
  → PatentFlow shows legal warning:
      "Bu işlem ETEBS'e giriş yapar ve posta kutusundaki tebligatların
       tebliğ tarihini belirler. Devam ediyorsunuz?"
  → human confirms
  → PatentFlow (via local component) performs e-imza signature
  → logs into EPATS
  → enters ETEBS  ← legally significant act, human-initiated
  → generates 24h token
  → token sent to PatentFlow backend
  → UI shows "Bağlı" + countdown
```

This is **not silent background automation.** The legally significant
step (entering ETEBS) happens only because the human clicked a button
and confirmed a warning. The distinction this ADR relies on:

- **Silent automation** (rejected): PatentFlow logs in on a cron, the
  human doesn't know. Unsafe — establishes notification dates invisibly.
- **Human-initiated via third-party software** (this ADR): the human
  deliberately triggers ETEBS entry through PatentFlow's UI, with a
  warning. The act is intentional; the tool is different.

Whether Turkish law treats "human clicks button in third-party software"
as equivalent to "human logs into TÜRKPATENT's own system" for the
purpose of deliberate receipt is the attorney-confirmation question.

### Technical constraint: e-imza hardware is local, PatentFlow is on a VPS

PatentFlow's backend runs on a VPS (ADR-0003). The user's e-imza
hardware (smart card reader / USB token) is on the user's machine. The
VPS cannot access it. Therefore the e-imza signature must happen on the
user's side. Three implementation approaches, to be decided if this ADR
is Accepted:

1. **Local agent** (preferred, aligns with ADR-0010): a small process on
   the user's machine handles e-imza signing (via Akis or equivalent
   middleware), EPATS login, ETEBS entry, and token generation, then
   sends the token to the VPS via outbound HTTPS. The human triggers it
   by clicking the button in PatentFlow's web UI, which sends a command
   to the local agent. Architecture parallels the Marksoft connector
   (ADR-0010). The exact manual sequence this agent would reproduce is
   documented from the customer's own screenshots in
   `docs/research/2026-08-etebs-api-findings.md` §2.1 (e-Devlet OAuth →
   işlem kodu → e-imza desktop app → certificate → PIN → consent).

2. **Browser extension**: a browser extension interfaces with the local
   e-imza middleware via native messaging, performs the EPATS/ETEBS flow
   programmatically, and sends the token to the PatentFlow backend.
   More fragile (depends on EPATS's login flow staying stable).

3. **PatentFlow frontend mediates**: the frontend opens EPATS in a
   controlled browser context and captures the resulting session/token.
   Least feasible — EPATS is cross-origin and controls its own login
   flow; capturing a session from a cross-origin page is not reliably
   possible.

The choice between these is an implementation detail, not part of this
ADR's decision. The decision is the legal stance: human-initiated
ETEBS entry via PatentFlow is acceptable *if* the attorney confirms.

### Relationship to existing ADRs

If Accepted, this ADR **supersedes**:
- ADR-0011's point 1 ("ETEBS auto-ingest is core") — the ingest is still
  core, but the token acquisition method changes.
- Spec 019's non-goal "No token automation" — replaced with "no *silent*
  token automation; human-initiated token acquisition is allowed."
- Spec 025's paste-token UX — the paste input becomes a fallback; the
  primary flow becomes the "ETEBS'e Gir ve Token Al" button.

If Rejected (attorney says no), ADR-0011 and spec 019/025 stand as-is.

## Alternatives considered

- **Silent background e-imza automation (cron).** Rejected: establishes
  `tebliğ tarihi` without human knowledge. This is the original reason
  for the "no e-imza automation" non-goal and remains unsafe regardless
  of attorney input.

- **Keep the current paste-token design (ADR-0011 / spec 025).** Not
  rejected — this is the fallback if the attorney does not confirm. The
  friction is one e-imza login + one copy-paste per day. The legal
  safety is certain. This ADR exists because the user judges that
  friction worth removing, but the current design is the safe default.

- **Reduce friction without e-imza (browser helper that captures the
  token from ETEBS UI).** Rejected as the primary proposal: it doesn't
  address the user's request (PatentFlow handling the auth flow). It
  remains a valid fallback and could be pursued independently of this
  ADR's legal question.

## Consequences

**If Accepted (attorney confirms):**

Easier:
- The operator's morning workflow is fully inside PatentFlow — no
  context switch to TÜRKPATENT's EPATS/ETEBS UI.
- Token acquisition is one click + one confirmation, not a multi-step
  external login + copy-paste.
- The token never touches the human's clipboard or a text field — less
  exposure surface.

Harder:
- A local component (agent or extension) must be installed on the
  user's machine — distribution and maintenance burden, same as
  ADR-0010's Marksoft connector.
- e-imza middleware integration (Akis or equivalent) is non-trivial.
  Turkish e-imza uses XAdES signatures via native middleware; Python
  integration may require a Java bridge or native FFI. This is the
  largest technical risk in this ADR.
- PatentFlow becomes responsible for a legally significant act. Even
  with human initiation, the audit trail must prove the human clicked
  and confirmed — not just that the system entered ETEBS.

Locked in:
- The human-initiated pattern. If Accepted, silent automation remains
  permanently rejected; this ADR does not open the door to cron-based
  ETEBS entry.

**If Rejected (attorney says no):**

No change to ADR-0011, spec 019, or spec 025. The paste-token UX
(spec 025) remains the design. This ADR is recorded as Rejected with
the attorney's reasoning, so the question is not re-asked without new
information.

## Revisit trigger

- **Attorney confirmation or rejection** is the immediate trigger — this
  ADR cannot move to Accepted or Rejected without it.
- If Accepted and later TÜRKPATENT changes the ETEBS entry mechanism
  (e.g. adds a deliberate "receive" button separate from login) → the
  legal basis may change and this ADR should be re-examined.
- If a second customer firm's attorney gives a different opinion → the
  decision may need to be per-firm rather than global.
