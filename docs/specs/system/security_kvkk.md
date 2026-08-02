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
