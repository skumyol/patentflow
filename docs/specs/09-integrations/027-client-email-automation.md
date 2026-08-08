# Spec 027 — Client Email Automation from Tebliğ

Status: Implemented

## Problem

When a tebliğ arrives via ETEBS ingestion (spec 019), the firm needs to
notify the affected client. Currently this is a manual step: the attorney
sees the tebliğ in the inbox, decides to email the client, and writes the
email by hand. This is slow and error-prone — especially for routine
tebliğ like "eksik evrak" (missing document) notifications where the
message is formulaic.

## Solution

After ETEBS Phase 2 (`process_etebs_downloads`) creates a Document from a
tebliğ, the system auto-generates a draft email to the client (if the
matter has a linked `client_user_id`). The email is saved as a queued
Email row with `template_key = "tebligat_client_notify"` and the tebliğ
metadata in the email body.

The email is **not sent automatically** — it stays in `queued` status for
attorney review. The attorney can review, edit, and trigger the send from
the UI. This is the same pattern as AI drafts: generate, review, approve.

### Trigger Point

In `_process_one_download` (Phase 2), after creating the Document and
enqueuing OCR, if the matched `PatentFile` has a `client_user_id`:

1. Look up the client `User` to get their email address.
2. Render the `tebligat_client_notify` template with tebliğ metadata.
3. Create an Email row (status=`queued`) addressed to the client.
4. Record an audit event (`action = "tebligat.email_draft"`).

### Email Template

```
Subject: Yeni tebliğ bildirimi — {application_no}

Body:
Sayın {client_name},

{application_no} numaralı dosyanız için yeni bir tebliğ alınmıştır.

Tebliğ No: {evrak_no}
Tebliğ Tarihi: {teblig_tarihi}
Açıklama: {belge_aciklamasi}

Bu tebliğe ilişkin yapılması gereken işlemler tarafınızca değerlendirilecektir.
Sorularınız için bizimle iletişime geçebilirsiniz.

Saygılarımızla,
{firm_name}
```

### Deduplication

Before creating the email, check whether an email with the same
`evrak_no` and `template_key = "tebligat_client_notify"` already exists
in the `emails` table. If so, skip — this prevents duplicate client
emails on task retries.

### No Client Linked

When the matter has no `client_user_id`, no email is generated. The
tebliğ still appears in the inbox for manual handling. This is the
default case — most matters don't have a client portal user linked.

## Acceptance Criteria

1. When a tebliğ is processed and the matter has a `client_user_id`, a
   queued email is created with `tebligat_client_notify` template.
2. The email contains the tebliğ metadata (evrak_no, teblig_tarihi,
   belge_aciklamasi) and the matter's application_no.
3. No email is created when the matter has no `client_user_id`.
4. No duplicate email is created on task retries (deduplication by
   evrak_no + template_key).
5. An audit event is recorded for each generated email draft.
6. The email is `queued`, not `sent` — the attorney reviews before
   sending.
