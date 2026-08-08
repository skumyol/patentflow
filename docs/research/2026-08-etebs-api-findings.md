# ETEBS Web Service — API findings and design implications

Status: Research
Captured: 2026-08-07
Related: spec 019, ADR-0012, spec 025, ADR-0011

Findings from the official TÜRKPATENT ETEBS Web Servis Teknik Dokümanı and
analysis of how the ETEBS REST API shapes PatentFlow's integration design.
The customer-facing implications are in
[`2026-08-mert-customer-feedback.md`](2026-08-mert-customer-feedback.md);
this note covers the technical/API constraints.

## 1. The ETEBS REST API is an official external-software integration

TÜRKPATENT explicitly documents its REST integration layer as existing so
ETEBS users can integrate notifications into **external software**. This is
not reverse engineering or scraping — it is a sanctioned integration path.

Two endpoints (both `POST`, both `?apikey=etebs`):

- `DAILY_NOTIFICATIONS` — lists the day's tebliğ with structured metadata.
- `DOWNLOAD_DOCUMENT` — downloads a specific tebliğ's PDF(s) as base64.

The notification response gives structured fields PatentFlow can use
directly without OCR for matching:

```
EVRAK_NO  DOSYA_NO  DOSYA_TURU  UYGULAMAYA_KONMA_TARIHI
BELGE_TARIHI  BELGE_ACIKLAMASI  ILGILI_VEKIL
TEBLIG_TARIHI  TEBELLUGEDEN
```

`DOSYA_NO` maps directly to a Marksoft/PatentFlow matter application
number. `DOSYA_TURU` (`MARKA` / `TASARIM` / `PATENT` / ...) maps to
`ip_type` (ADR-0008). This is why spec 019 stores ETEBS metadata at
ingestion time, before OCR — the structured data is available immediately.

## 2. Authentication: do not automate the legally significant step

ETEBS is entered through EPATS. On first use the user accepts the
*Elektronik Tebligat Taahhütnamesi*. Patent/mark representatives then get
the `Vekil Tebligatları` mailbox.

**Entering ETEBS has legal consequences:**
- If a document is in the mailbox, the first subsequent ETEBS login
  establishes its `tebliğ tarihi` (notification date).
- If nobody logs in for 10 days, the 10th day becomes the notification
  date.

Therefore PatentFlow must **never silently log into the legal mailbox in
the background.** The human authenticates with TÜRKPATENT, deliberately
enters ETEBS (establishing notification dates legally), and then generates
the 24h web service token. PatentFlow only receives the temporary token
and retrieves already-received mailbox data.

This is reflected in spec 019's non-goal ("no token automation") and
ADR-0011's workflow ("human authenticates → generates token → PatentFlow
processes"). The authentication design is a legal constraint, not a
technical limitation.

### 2.1 Observed login flow (Mert's screenshots, 2026-08-07)

Mert screen-captured the actual EPATS entry on 2026-08-07 (~20:22) and
confirmed the sequence in chat. Six steps, preserved in
`docs/example_documents/` ("WhatsApp Image 2026-08-07 at 20.22.*"):

1. **e-Devlet Kapısı → Elektronik İmza tab** (image `20.22.07`). The
   EPATS OAuth link redirects to `giris.turkiye.gov.tr` with client_id
   `9ea51873-8e0e-42de-97cb-bd39a097b0e7` and redirect
   `epats.turkpatent.gov.tr/eturkpatent/oauth/check_login/`. User picks
   *Elektronik İmza*, enters T.C. Kimlik No + captcha.
2. **İşlem Kodu displayed** (image `20.22.08`). A 6-digit code (e.g.
   `752332`) is shown in the browser; the page polls while waiting for
   the desktop app.
3. **E-Devlet E-İmza Uygulaması 3.1.2 — card + code** (image
   `20.22.08 (1)`). Desktop app: *Kart Tipi* dropdown ("Tubitak AKIS")
   and the *İşlem Kodu* field where the browser code is typed.
4. **Certificate selection + taahhütname** (image `20.22.08 (2)`). The
   app shows the signing certificate (observed: an E-Tuğra nitelikli
   elektronik sertifika, 3-year validity) next to the e-Devlet
   taahhütname text; user clicks *DEVAM*.
5. **PIN entry** (image `20.22.08 (3)`). Smart-card PIN on a randomized
   on-screen keypad ("Dağınık Tuşlar"), then *İMZALA*.
6. **Success + OAuth consent** (images `20.22.08 (4)`/`(5)`). App:
   "e-imza işlemini başarıyla tamamladınız". Browser: e-Devlet consent
   page listing the data shared with *Türk Patent ve Marka Kurumu*
   (kimlik no, ad soyad, etc.); *Onayla* completes the OAuth redirect
   into EPATS.
7. **EPATS landing page** (image `20.22.08 (6)`). The post-login
   *Vekillik Sayfam* dashboard: fraud-warning banner, *Yeni Başvuru*,
   *Dosyalarım (Vekil)* matter search, and the left-menu entry
   **Elektronik Tebligat Sistemi (ETEBS)** — the click that enters the
   legal mailbox and establishes `tebliğ tarihi` (see §2).

Why this matters: any future human-initiated e-imza entry (ADR-0013,
Proposed) must reproduce exactly this sequence from a local component —
the e-imza hardware and PIN pad are physical/local by design, which is
why ADR-0013 rules out a VPS-side implementation and prefers a local
agent (approach 1). The screenshots also confirm there is no
username/password path to script around: the captcha + hardware PIN pad
are deliberate automation barriers, reinforcing that token acquisition
stays human-initiated.

## 3. The token is a 24h GUID obtained from the ETEBS UI

The official documentation says the token is obtained from the ETEBS user
interface, is a GUID, and is valid for 24 hours. A fresh one must be
obtained each day.

**Unconfirmed:** the exact button/menu in ETEBS where "web servis şifresi"
is generated. The official documentation does not show this screen. This
is captured as open question #1 in spec 025 and must be confirmed by
screen-sharing with the customer (see §5 below). The paste-token UX works
regardless of the answer — it only affects the helper copy.

## 4. The one-download restriction (error 005) — the critical API trap

The technical document states that a `DOWNLOAD_DOCUMENT` request can be
made **only once** per evrak, and defines error code `005` as
`Daha Önce İndirilmiş Evrak` (previously downloaded document).

This makes a naive retryable HTTP job **dangerous**:

```
call DOWNLOAD_DOCUMENT
  → TÜRKPATENT returns document (marks it downloaded)
  → network/db error before PatentFlow saves it
  → worker automatically retries
  → 005 Already downloaded
  → document potentially lost to PatentFlow
```

The original spec 019 implementation had exactly this vulnerability: a
single `pull_etebs_notifications` task with `retry=2` and one end-of-task
`commit()`. A crash after download but before commit would lose the
document on retry.

**Mitigating fact:** a document "lost to PatentFlow" is **not legally
lost** — the human already received it in ETEBS (they logged in and
generated the token). They can recover it manually from the ETEBS UI. The
legal copy is never at risk by design (§2).

**Fix:** ADR-0012 adopts a persist-raw-then-parse pattern — Phase 1
writes raw PDF bytes to storage + a ledger row before any parsing
(non-retryable, at-most-once per evrak); Phase 2 processes from storage
(retryable, never calls the download endpoint). See ADR-0012 for the full
decision.

**Still open:** the exact semantics of `005` must be confirmed against a
live ETEBS account before production. If re-download is allowed within the
24h token window, the storage-check guard can be simplified. This requires
the customer to screen-share (see §5).

## 5. Two questions for the next customer session

Both require screen-sharing ETEBS with the customer:

1. **Token generation screen.** "ETEBS'e girdikten sonra web servis
   şifresi/token oluşturduğunuz bir ekran görüyor musunuz? Bize bir ekran
   görüntüsü gösterebilir misiniz?"
   - Determines the helper copy in spec 025's not-connected state.
   - Does not block the paste-token UX itself.

2. **Existing Marksoft/ETEBS integration.** "Marksoft'ta Döküman Çelebi /
   ETEBS entegrasyonu şu anda mevcut mu? Mevcutsa neden kullanmıyorsunuz
   veya hangi adım manuel kalıyor?"
   - Determines whether PatentFlow needs to build the ETEBS retrieval
     itself (spec 019, already built) or whether the higher-value gap is
     downstream (ETEBS → Marksoft → client communication → reminder
     orchestration).
   - If Marksoft already pulls ETEBS, PatentFlow's value shifts toward the
     triage/classification/email/reminder layer rather than raw retrieval.

## 6. Implication for the roadmap

ETEBS integration was originally placed in Phase 5 ("Advanced
Integrations"). ADR-0011 reframes integration as core product, not a
future phase — the customer's largest measured time loss (3–4 hours/day)
is directly addressed by the ETEBS pipeline, which is already built (spec
019, Done). The ROADMAP should reflect ADR-0011's reframing rather than
leaving ETEBS under "Phase 5."
