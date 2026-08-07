# Security and KVKK Considerations

Status: Draft  
Spec ID: SYS-SEC-001

## Security posture

PatentFlow TR handles confidential client, inventor, applicant, legal, and technical invention information. Security must be designed as a core product feature.

## Data classification

| Class | Examples | Controls |
|---|---|---|
| Public | Published patent numbers, public application metadata | Standard access controls |
| Internal | Matter notes, internal task comments | Role-based access |
| Confidential | Client documents, draft petitions, invention descriptions | Matter-level permissions, encryption, audit |
| Highly confidential | Unfiled invention disclosure, sensitive commercial data | Restricted AI processing, stricter sharing controls |

## RBAC

Every user action must check:

- workspace membership;
- role;
- matter access;
- action permission;
- client-portal visibility where relevant.

## AI data protection

AI provider decision must answer:

- Is data stored by provider?
- Can provider train on prompts?
- Can data be processed outside Türkiye/EU?
- Can client opt out of external AI processing?
- Can the system use a private model for highly confidential matters?

## Audit events

Audit must include:

- actor;
- timestamp;
- IP/device if available;
- action;
- target entity;
- old value where appropriate;
- new value where appropriate;
- reason for override where required.

## Deletion / retention

Define retention rules for:

- matters;
- documents;
- AI prompts and responses;
- logs;
- audit events;
- client portal access;
- deleted users.

## Client portal isolation

- External clients cannot access internal notes.
- External clients cannot see AI confidence/risk comments unless explicitly shared.
- Document sharing must be explicit.
- Expired links should stop access.

## Open legal questions

- Does client require on-premise deployment?
- Are external LLM APIs permitted?
- What KVKK consent or data-processing agreement is needed?
- Which records must be retained for legal/audit reasons?

---

## Implementation status (2026-08-02)

### Implemented

- RBAC checked on every request through a single `require(...)` dependency.
- Matter-level permissions (`restricted` + explicit grants).
- Workspace isolation: cross-workspace rows resolve as not-found, never forbidden.
- Client portal isolation enforced at the query level — internal notes, risk level, AI
  confidence, and unapproved drafts never reach a portal template.
- Audit events carry actor, timestamp, IP, action, target, old value, new value, and reason.
- Passwords hashed with scrypt; session cookies signed, `SameSite=Lax`, `Secure` when
  `PATENTFLOW_HTTPS_ONLY` is set.
- Per-workspace AI kill switch: with `external_ai_allowed = false` no outbound model call is
  made at all.
- Secrets are read from the environment; nothing is committed.

### Not implemented — required before production

- **Encryption at rest** for stored documents.
- **Virus scanning** on upload (DOC-OCR-001 specifies it in the pipeline).
- **Retention and deletion policy** for matters, documents, prompts, logs, audit events, and
  deleted users.
- **Expiring client portal links** — the `expires_at` column exists; no flow issues links.
- Rate limiting and brute-force protection on sign-in (failed attempts are audited only).
- CSRF tokens on state-changing forms — currently mitigated only by `SameSite=Lax`.

### Still open (legal, not engineering)

- Does the client require on-premise deployment?
- Are external LLM APIs permitted, and under what data-processing agreement?
- Which records must be retained for legal or audit reasons?
