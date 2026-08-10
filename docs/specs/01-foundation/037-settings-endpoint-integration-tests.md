# 037 — Settings endpoint integration tests

Status: Done

## Problem

The per-firm SMTP and SMS settings endpoints (`PUT/GET/DELETE
/settings/smtp` and `/settings/sms` in `app/routers/settings.py`,
specced in spec 020 / ADR-0015 / ADR-0016) have no integration test
coverage. The only test that touches `FirmSmtpSettings` or
`FirmSmsSettings` is `test_email_isolation.py`, which tests RLS
scoping at the database level — not the endpoint behavior. There are
no tests for: password encryption on save, the 500 error when
`SMTP_ENCRYPTION_KEY` is unset, fallback to env vars when per-firm
settings are absent, or the guarantee that GET never returns
credentials.

## Non-goals

- **No new endpoints or backend changes.** This spec only adds tests
  for existing endpoints.
- **No frontend tests.** Frontend UI testing is spec 036's problem
  statement; this spec is backend-only.
- **No RLS re-testing.** `test_email_isolation.py` already covers
  cross-firm isolation of the settings tables. These tests use a
  single firm (or two firms for the cross-firm endpoint test) but do
  not re-verify RLS at the DB level.
- **No mocked-SMTP-send tests.** The actual email send path is tested
  in `test_email_task.py`. These tests cover the settings CRUD
  endpoints only.

## Interface / contract

### New test file: `tests/integration/test_settings_endpoints.py`

Uses the shared fixtures from `tests/integration/conftest.py`:
`client`, `admin_engine`, `seed_firm`, `auth_headers`.

### Tests to add

**SMTP endpoints:**

1. `test_put_smtp_settings_stores_encrypted_password` — `PUT
   /settings/smtp` with valid fields returns 200
   `{"smtp_configured": true}`. The stored `FirmSmtpSettings` row's
   `smtp_password` column is **not** the plaintext password — it's a
   Fernet token (verify by querying the row via `admin_engine` and
   asserting `row.smtp_password != "test-password"` and
   `row.smtp_password` decrypts to `"test-password"` via
   `encrypt_smtp_password`'s inverse).

2. `test_put_smtp_settings_500_when_encryption_key_unset` — with
   `settings.smtp_encryption_key` monkeypatched to `None`, `PUT
   /settings/smtp` returns 500 with a detail message mentioning the
   encryption key. Restore the setting after the test.

3. `test_get_smtp_settings_returns_only_boolean` — after `PUT`, `GET
   /settings/smtp` returns `{"smtp_configured": true}` and the
   response body contains no `smtp_password`, `smtp_user`, or
   `smtp_host` fields.

4. `test_get_smtp_settings_false_when_not_configured` — fresh firm,
   no PUT yet, `GET /settings/smtp` returns
   `{"smtp_configured": false}`.

5. `test_delete_smtp_settings_reverts_to_unconfigured` — after PUT
   then DELETE, `GET /settings/smtp` returns
   `{"smtp_configured": false}` and the `FirmSmtpSettings` row is
   gone.

6. `test_put_smtp_settings_updates_existing_row` — PUT twice with
   different `smtp_host` values; the row is updated (not duplicated),
   and `GET` still returns `smtp_configured: true`.

7. `test_smtp_settings_endpoints_require_staff` — a client-role user
   gets 403 on `PUT`, `GET`, and `DELETE /settings/smtp`.

**SMS endpoints:**

8. `test_put_sms_settings_stores_credentials` — `PUT /settings/sms`
   returns `{"sms_configured": true}`. The `FirmSmsSettings` row
   exists with the provided `api_key`, `api_hash`, `sender_id`.

9. `test_get_sms_settings_returns_only_boolean` — after PUT, `GET
   /settings/sms` returns `{"sms_configured": true}` with no
   `api_key`, `api_hash`, or `sender_id` in the response body.

10. `test_get_sms_settings_false_when_not_configured` — fresh firm,
    `GET /settings/sms` returns `{"sms_configured": false}`.

11. `test_delete_sms_settings_reverts_to_unconfigured` — PUT then
    DELETE → `GET` returns `{"sms_configured": false}`.

12. `test_put_sms_settings_updates_existing_row` — PUT twice with
    different `sender_id`; row is updated, not duplicated.

13. `test_sms_settings_endpoints_require_staff` — client-role user
    gets 403 on all three SMS endpoints.

**Cross-firm isolation (endpoint level):**

14. `test_firm_a_cannot_see_firm_b_smtp_settings` — seed two firms,
    PUT SMTP as firm A's staff, GET as firm B's staff →
    `smtp_configured: false`. Firm B has no row.

### Test setup notes

- `SMTP_ENCRYPTION_KEY` must be set for tests that exercise the
  happy path. The conftest or the test itself should monkeypatch
  `settings.smtp_encryption_key` to a test Fernet key (generate one
  at import time) and restore it after. Do not rely on the developer's
  `.env` having it set.
- Use `seed_firm` + `auth_headers` from the shared conftest. For
  client-role tests, use `seed_client_user`.
- All assertions check the HTTP response shape and, where encryption
  is involved, the DB row content via `admin_engine`.

## Acceptance criteria

- [ ] `test_settings_endpoints.py` exists and all 14 tests above pass.
- [ ] No test depends on a real SMTP server or real iletiMerkezi API
      — these are endpoint CRUD tests, not send-path tests.
- [ ] The encryption-key-unset test proves the 500 path works without
      requiring the developer to unset their `.env` value manually.
- [ ] The "never returns credentials" tests assert on the response
      body keys, not just the status code.

## Test plan

This spec **is** the test plan. The 14 tests above are the deliverable.

## New dependencies / infra

None. Uses `pytest`, `fastapi.testclient.TestClient`, and
`cryptography.fernet` (already a backend dependency per ADR-0015) for
the encryption assertion.

## Open questions

1. **Should the encryption-key-unset test use a fixture or
   monkeypatch?** Monkeypatch is simpler and function-scoped, matching
   the existing test style. A fixture would be overkill for one test.

2. **Should we test the fallback-to-env-var behavior at the endpoint
   level?** The endpoints don't expose whether the global fallback is
   active — `GET /settings/smtp` returns `smtp_configured: false`
   whether or not the global env var is set. The fallback is tested
   in `test_email_task.py` (per-firm settings vs global). So no
   endpoint-level fallback test is needed here.
