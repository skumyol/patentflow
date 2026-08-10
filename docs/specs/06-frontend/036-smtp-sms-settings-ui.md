# 036 — SMTP/SMS per-firm settings UI

Status: Done

## Problem

ADR-0015 and ADR-0016 shipped backend endpoints (`PUT/GET/DELETE
/settings/smtp` and `/settings/sms`) for per-firm SMTP and SMS gateway
credentials, but no frontend calls them. A firm admin cannot configure
their own SMTP or SMS credentials through the app — the only options
today are editing the global `.env` (affects all firms) or curling the
API directly. The `SettingsPage.tsx` has password change, deadline
rules, and fee schedule sections, but no SMTP/SMS section.

## Non-goals

- **No new backend endpoints.** The four endpoints in
  `app/routers/settings.py` already exist and are specced in spec 020.
  This spec only adds the frontend that calls them.
- **No new tables or columns.** `firm_smtp_settings` and
  `firm_sms_settings` already exist (ADR-0015/0016).
- **No test-send / connection-check button.** A "send test email"
  feature is useful but out of scope — it needs a new backend endpoint
  and a test email template. V2.
- **No global SMTP/SMS env-var editor in the UI.** Global fallback
  credentials are operator-level config in `.env`, not firm-admin
  config. This spec only exposes the per-firm overrides.
- **No e2e / Playwright test framework.** The frontend has no e2e
  setup today; introducing one is a separate infra decision (needs an
  ADR). This spec adds component-level interaction tests only if a
  frontend test runner is already present — otherwise manual
  verification against the running app.

## Interface / contract

### Frontend — `SettingsPage.tsx` (extend)

Add two new staff-only sections below the existing `FeeScheduleSection`,
following the same card layout (`rounded-[22px] border border-line
bg-card p-6 shadow-sm`) and Turkish labels as the rest of the page.

#### SMTP section (`SmtpSettingsSection`)

Calls the existing endpoints from `app/routers/settings.py`:

- `GET /settings/smtp` on mount → `SmtpSettingsStatus { smtp_configured: bool }`.
  - If `smtp_configured === true`: show a green "Yapılandırıldı" badge
    and a "SMTP ayarlarını sil" (delete) button → `DELETE /settings/smtp`.
    Show a note: "Silindiğinde genel sunucu ayarlarına dönülür." (falls
    back to global env vars).
  - If `smtp_configured === false`: show the form below.
- `PUT /settings/smtp` with `SmtpSettingsRequest`:

  ```typescript
  interface SmtpSettingsRequest {
    smtp_host: string;
    smtp_port: number;      // default 587
    smtp_user: string;
    smtp_password: string;  // sent once, never re-displayed
    smtp_from: string;
    smtp_reply_to?: string | null;
    smtp_use_tls: boolean;  // default true
  }
  ```

  Form fields (Turkish labels):
  - SMTP sunucu (`smtp_host`) — required, text
  - Port (`smtp_port`) — required, number, default 587
  - Kullanıcı adı (`smtp_user`) — required, text
  - Şifre (`smtp_password`) — required, type="password"
  - Gönderen adresi (`smtp_from`) — required, email
  - Yanıt adresi (`smtp_reply_to`) — optional, email
  - TLS kullan (`smtp_use_tls`) — checkbox, default checked

  Submit button: "SMTP ayarlarını kaydet" → `PUT /settings/smtp`.
  On 500 (missing `SMTP_ENCRYPTION_KEY`): show the error detail from
  the response — it already says the encryption key is unset.
  On success: switch to the "configured" state (green badge + delete).

- `DELETE /settings/smtp` → `SmtpSettingsStatus { smtp_configured: false }`.
  On success: switch back to the form state.

When `smtp_configured === true`, the password field is **not** shown
pre-filled — the backend never returns credentials, only a boolean.
The UI shows "Ayarlara yeniden girmek için silin" (delete to re-enter).

#### SMS section (`SmsSettingsSection`)

Same pattern, calling:

- `GET /settings/sms` → `SmsSettingsStatus { sms_configured: bool }`.
- `PUT /settings/sms` with `SmsSettingsRequest`:

  ```typescript
  interface SmsSettingsRequest {
    api_key: string;
    api_hash: string;
    sender_id: string;
  }
  ```

  Form fields (Turkish labels):
  - API anahtarı (`api_key`) — required, type="password"
  - API hash (`api_hash`) — required, type="password"
  - Gönderici adı (`sender_id`) — required, text (max 11 chars, iletiMerkezi limit)

  Submit: "SMS ayarlarını kaydet" → `PUT /settings/sms`.
  On success: green "Yapılandırıldı" badge + delete button.

- `DELETE /settings/sms` → reverts to form state.

Same "configured" behavior as SMTP: when configured, credentials are
not shown pre-filled, only a delete button to re-enter.

### Visibility

Both sections are staff-only — `isStaff` guard already exists in
`SettingsPage` (line 29: `user?.role !== "client"`). Render them only
when `isStaff` is true, same as `DeadlineRulesSection` and
`FeeScheduleSection`.

### API client

Use the existing `apiClient` from `src/lib/apiClient.ts`. The settings
endpoints return 200/500, not 401 on success — the default `apiClient`
is fine (no need for `postNoRedirect` like the password form).

### Types

Add to `src/types.ts`:

```typescript
export interface SmtpSettingsStatus {
  smtp_configured: boolean;
}
export interface SmsSettingsStatus {
  sms_configured: boolean;
}
```

## Acceptance criteria

- [ ] `SettingsPage.tsx` shows an SMTP section and an SMS section when
      the logged-in user is staff. Both are hidden for clients.
- [ ] `GET /settings/smtp` on mount shows "Yapılandırıldı" (green) when
      `smtp_configured === true`, or the entry form when `false`.
- [ ] `PUT /settings/smtp` with valid fields switches the section to the
      "configured" state. The password field is never pre-filled after
      save.
- [ ] `DELETE /settings/smtp` reverts the section to the entry form.
- [ ] `PUT /settings/smtp` returning 500 (missing encryption key) shows
      the error message from the response body, not a generic error.
- [ ] `GET /settings/sms` / `PUT /settings/sms` / `DELETE /settings/sms`
      behave the same way for the SMS section.
- [ ] Both sections note that deleting reverts to global server config.
- [ ] No credentials (passwords, API keys, hashes) are ever read back
      from the backend and displayed in a form field after being saved.

## Test plan

The frontend has no e2e framework. Verification is:

1. **Backend integration tests** (spec 037) prove the endpoints work.
2. **Manual verification** against the running app:
   - Log in as staff → /settings → see SMTP and SMS sections.
   - Enter SMTP credentials → see "Yapılandırıldı" → refresh → still
     configured.
   - Delete SMTP → see form return.
   - Repeat for SMS.
   - Log in as client → /settings → SMTP/SMS sections not visible.
3. If a frontend test runner is added later, the interaction tests go
   here. Until then, the backend tests + manual checklist is the test
   plan.

## New dependencies / infra

None. Uses existing `apiClient`, existing endpoints, existing types
infrastructure.

## Open questions

1. **Should the SMTP section show the global fallback status?** E.g.
   "Genel sunucu yapılandırılmış" when `smtp_host` is set in env vars
   but no per-firm override exists. This would need a new backend
   endpoint to expose whether the global fallback is set (without
   revealing credentials). Deferred — the current "not configured"
   state is accurate from the per-firm perspective.

2. **Test-send button.** Useful for the admin to verify their SMTP
   settings work before relying on them. Needs a new endpoint
   (`POST /settings/smtp/test`) and a test email template. Separate
   spec if needed.
