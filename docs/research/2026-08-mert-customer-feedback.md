# Customer Feedback — Mert (Yedi Kıta Patent), 2026-08-07

Source: Direct message from Mert following a product meeting.
Example documents in [`docs/example_documents/`](../example_documents/).

## What Mert does today (the pain)

Mert works at **Yedi Kıta Patent Ltd. Şti.** (recipient on all four
example documents: "MURAT DAYANAN (YEDİ KITA PATENT LTD. ŞTİ.)").

His daily tebliğ workflow is:

1. Connect to TÜRKPATENT with **e-imza** (electronic signature).
2. Download the day's tebliğ (official notifications) from the system.
3. Upload each document to **Marksoft**.
4. Send emails to clients about each notification.

For 20–25 tebliğ in a day, this takes **3–4 hours**. He wants the system
to do this automatically.

## What Mert asked for

### Request 1: Automated tebliğ ingestion and distribution

> "Sistemin benim yerime evrakları çekip sisteme yüklemesi ve mail atması
> çok işime gelir bana zaman kazandırır."

He wants: system automatically pulls tebliğ from TÜRKPATENT, stores
them, and emails clients — replacing his manual 3–4 hour daily routine.

### Request 2: Never-miss-a-deadline reminders

> "Sistem bana bunu dikkatli bir şekilde benim asla gözden kaçırmayacağım
> şekilde bana hatırlatırsa iyi olur."

He wants reminders that are impossible to overlook — not just the current
reminder panel. Specifically:

- When sending an email, a **reminder date** is entered into the system.
- When that date arrives, the system should:
  - send a **reminder email to the firm** automatically, and
  - notify him with **sound or an attention-grabbing visual alert**.

## Example documents received

Four PDFs, all from TÜRKPATENT, all e-signed with verification URLs:

| File | Type | Subject | Key data |
|---|---|---|---|
| `OYUN ALANI TASARIM KISMI RET KARARI...pdf` | YİDK decision | Design opposition — partial: design part rejected, bulletin opposition part accepted | Application 2025/003588, bulletin 464 (09.07.2025), decision 2026/T-581 |
| `brewlea tescil kararı.pdf` | Noksan evrak yazısı | Trademark registration fee due | Application 2026/030966, "brewleaf", **7.010,00 TL within 2 months** via EPATS |
| `xlink tescil kararı.pdf` | Noksan evrak yazısı | Trademark registration fee due | Application 2026/044478, "xlink", **7.010,00 TL within 2 months** via EPATS |
| `tasarım tescil belgesi.pdf` | Design registration certificate | Design granted | Application 2025/008580, owner AKCURA ENDÜSTRİYEL KAUÇUK, granted 12/11/2025, certificate issued 31/07/2026 |

### Key observations from the documents

1. **Scope is NOT patent-only.** Three of four documents are trademark or
   design matters. This answers `TODO.md` "Confirm if focus is patent only
   or patent + trademark + design later" — **Mert needs trademark and
   design support, not just patents.**
2. **All documents are e-signed PDFs** with verification URLs at
   `belgedogrulama.turkpatent.gov.tr`. The verification URL contains a
   document-specific UUID.
3. **The "Noksan Evrak" letters contain extractable deadlines and fees:**
   - Deadline: "bildirim tarihinden itibaren 2 ay" (2 months from
     notification date — the letter date, 31.07.2026)
   - Fee: 7.010,00 TL (includes Kurum fee + KDV + harç)
   - Payment channel: EPATS → Dosyalarım → Başvuru Sonrası İşlemler →
     Marka Tescil Ücreti Ödeme Talebi
   - Consequence: "başvuru işlemden kaldırılacaktır" (application will be
     dismissed)
4. **The YİDK decision** is a complex multi-party document with
   applicant, opponent, and their representatives — richer extraction
   target than the noksan evrak letters.
5. **The design certificate** is a grant document, not a deadline-bearing
   letter — but it confirms the matter status should flip to "registered/
   granted."

### Detailed document structure analysis (for extraction template design)

Each document type has a distinct structure that the OCR + extraction
pipeline must parse. Here are the patterns observed:

#### Type 1: Noksan Evrak Yazısı (missing document / fee notice)

**Structure:**
```
T.C. TÜRK PATENT VE MARKA KURUMU
{Daire Başkanlığı}                    ← department (e.g. Markalar Dairesi)
Sayı: E-{number}                      ← internal reference number
Konu: Noksan Evrak Yazısı – {app_no}  ← subject line with application no
{date}                                ← letter date (= notification date)
{Vekil}                               ← recipient (representative)
İlgi: {ref date} tarih ve {ref no}    ← reference to prior petition

{body paragraph with:}
  - application number
  - mark/word ("brewleaf", "xlink")
  - legal basis (SMK madde 22, Yönetmelik madde 12)
  - deadline: "bildirim tarihinden itibaren 2 ay"
  - fee amount: "7.010,00 TL"
  - fee breakdown: Kurum ücreti + KDV + harç
  - consequence: "işlemden kaldırılacaktır"
  - payment instructions: EPATS path

{signer}
Belge Doğrulama: {URL with UUID}
```

**Extractable fields:**
- `application_no` — from Konu line and body
- `mark` — the word mark text
- `deadline_text` — "2 ay içerisinde" → 60 days
- `fee_amount` — "7.010,00 TL"
- `fee_breakdown` — Kurum + KDV + harç
- `payment_channel` — EPATS path
- `consequence` — "işlemden kaldırılacaktır"
- `notification_date` — letter date
- `legal_basis` — SMK articles cited
- `department` — which Dairesi
- `recipient_vekil` — representative name + firm

#### Type 2: YİDK Kararı (Re-examination and Evaluation Board decision)

**Structure:**
```
T.C. TÜRK PATENT VE MARKA KURUMU
Yeniden İnceleme ve Değerlendirme Dairesi Başkanlığı
Sayı: E-{number}
Konu: Karar -> {party} ({app_no})
{date}

{Vekil}                               ← recipient
İlgi: {ref date} tarihli ve {ref no}

Metadata block:
  YİDK Karar Sayısı: {decision_no}
  Tescil Numarası: {registration_no}
  Başvuru Tarihi: {filing_date}
  Bülten Numarası: {bulletin_no}
  Bülten Tarihi: {bulletin_date}

Parties block:
  Başvuru Sahibi: {applicant}
  Vekili: {applicant_representative} (address)
  İtiraz Sahibi: {opponent}
  Vekili: {opponent_representative}
  İtiraz Tarihi: {opposition_date}
  İtiraz Sayısı: {opposition_no}

KONU: {legal basis citation}
GÖRÜŞ VE DÜŞÜNCELER: {reasoning paragraph with legal citations}
KARAR: {decision text}
Not: {bulletin publication date}

{appeal rights notice: "kararın bildirim tarihinden itibaren iki ay
içinde yetkili mahkemede dava açılabilir"}

{Board members with signatures}
```

**Extractable fields:**
- `application_no` / `registration_no`
- `decision_no` (YİDK Karar Sayısı)
- `bulletin_no`, `bulletin_date`
- `applicant` + `applicant_representative`
- `opponent` + `opponent_representative`
- `opposition_date`, `opposition_no`
- `decision_type` — "kabul" (accepted) / "red" (rejected)
- `decision_text` — the KARAR paragraph
- `appeal_deadline` — "iki ay içinde dava açılabilir" → 60 days from
  notification
- `bulletin_publication_date` — when the decision will be published
- `legal_basis` — SMK articles cited

**Deadline implication:** the appeal deadline ("bildirim tarihinden
itibaren iki ay") is a critical deadline that must be extracted and
docketed.

#### Type 3: Tescil Belgesi (registration certificate)

**Structure:**
```
{decorative header with security pattern}
T.C. TÜRK PATENT VE MARKA KURUMU
{Tescil Belgesi / Registration Certificate}

No: {registration_no}
{Tasarım Sahibi / Patent Sahibi}: {owner name}

{grant text: "6769 sayılı SMK kapsamında {date} tarihinden itibaren
{duration} süreyle korunmak üzere tescil edilmiş"}

TASARIM SİCİLİ / PATENT SİCİLİ
BAŞVURU BİLGİLERİ:
  Başvuru Numarası: {app_no}
  Tescil Numarası: {registration_no}
  Başvuru Çeşidi: {type} (e.g. "Çoklu")
  Bülten Numarası: {bulletin_no}
  Başvuru Tarihi: {filing_date}
  Tescil Tarihi: {registration_date}
  Tasarım Sayısı: {count}
  Bülten Tarihi: {bulletin_date}

BAŞVURU SAHİBİ:
  Ad Soyad / Unvan: {owner}
  Tabiyeti: {nationality}
  Adres: {address}

TASARIMLAR / PATENT:
  Ürün Adı: {product name}
  Durumu: Red / Tescilli
  Lokarno Sınıfı: {Locarno class}

TASARIMCI: {designer name}
VEKİL: {representative}
```

**Extractable fields:**
- `registration_no`
- `application_no`
- `owner` (name, nationality, address)
- `designer`
- `representative`
- `filing_date`, `registration_date`
- `bulletin_no`, `bulletin_date`
- `protection_duration` — "5 yıl"
- `product_name`
- `locarno_class` (for designs)
- `design_count`
- `application_type` — "Çoklu" etc.

**No deadline** — but the matter status should flip to "registered" and
the protection expiry date should be calculated
(`registration_date + 5 years`).

### Implications for the extraction pipeline

The current extraction (`app/extraction.py`) uses generic regex patterns
that look for dates, "X ay içinde", and action keywords. The real
documents show that:

1. **Document type classification is needed first.** The extraction
   logic should branch on document type (noksan evrak vs. YİDK kararı vs.
   tescil belgesi) before applying type-specific parsers. The ETEBS
   `BELGE_ACIKLAMASI` field and `DOSYA_TURU` field provide hints, but
   the document content itself is the reliable classifier.

2. **Structured metadata blocks** (YİDK's key-value pairs, the
   certificate's "BAŞVURU BİLGİLERİ" section) are more reliably parsed
   than free-text paragraphs. The extraction should look for these
   block patterns first.

3. **Multiple deadlines** can exist in one document. The YİDK decision
   has an appeal deadline ("iki ay içinde dava açılabilir"). The noksan
   evrak has a payment deadline. The extraction must handle multiple
   deadline candidates per document.

4. **Party extraction** (applicant, opponent, representatives) is needed
   for the YİDK decision type. This is richer than the current
   `ExtractedData` dataclass supports.

5. **Fee extraction** (amount, breakdown, payment channel) is needed
   for noksan evrak letters. The current extraction does not capture
   fees at all.

6. **Status transitions** — a tescil belgesi should trigger a matter
   status change to "registered", and calculate the protection expiry
   date. This is not just extraction; it's a workflow action.

## Analysis: what's buildable, blocked, or needs a spec

### Request 1 — Automated tebliğ pipeline

| Step | Status | Blocker |
|---|---|---|
| Pull tebliğ from TÜRKPATENT (ETEBS) | **Done** — ETEBS REST API confirmed (technical doc received 2026-08-07), client implemented (`app/etebs.py`), ingestion task built (`pull_etebs_notifications`), frontend UI ready (`ETEBSPage.tsx`). Spec 019. | Token management is manual (24h validity, env var for MVP). Per-firm token storage and cron scheduling are future work. |
| Store in PatentFlow | **Done** — tebliğ PDFs stored as `documents` rows, ETEBS metadata in `extracted_data`, OCR enqueued automatically. | None. |
| Upload to Marksoft | **Blocked** — no public API for writing to Marksoft (research §4.3). Marksoft is a desktop/host-IP product. | Need direct Marksoft contact for private API or file-sync arrangement. |
| Email clients | **Needs spec** — email sending was a deliberate non-goal (spec 010: "no mail infrastructure exists"). | Needs a new spec for outbound email, including KVKK review of email content. |

**What's built:** the ETEBS pull → PatentFlow store → OCR → extraction
→ deadline candidate pipeline (spec 019). This eliminates the download +
upload + data-entry portion of the 3–4 hour daily routine.
Marksoft upload and client email are separate, blocked workstreams.

**What's still blocked:** Marksoft write-back (no API) and client email
(no mail infrastructure, KVKK review needed).

### Request 2 — Aggressive deadline reminders

| Component | Status | Blocker |
|---|---|---|
| Reminder dates on deadlines | **Spec exists** — spec 013 (manual deadlines) stores `due_date` and `status`. | None for storage; reminder *delivery* needs email infra. |
| Email reminders to firm | **Needs spec** — no mail infrastructure. | New spec for email infra (spec 020) + reminder engine (spec 021). |
| Sound/visual in-app alerts | **Done** — spec 022 implemented: nav badge, sound alert, dashboard banner, pulsing dot on Geciken section. | None — built and shipping. |
| Reminder date entered during email composition | **Needs spec** — ties to the email feature that doesn't exist yet. | Depends on email spec (020). |

**What we can build now:** an in-app reminder engine that surfaces
approaching deadlines with visual urgency escalation (color, badge count,
dashboard prominence). This does not need email infrastructure.

**What we cannot build now:** email reminders (no mail infrastructure)
and the "reminder date entered during email composition" flow (depends on
email).

## Implications for the product roadmap

1. **Scope expansion: trademark + design.** Mert's documents are
   predominantly trademark and design, not patent. The product name is
   "PatentFlow" but the customer need is broader IP operations. This
   affects the data model (`patent_files` table name, `deadline_type`
   enum values, extraction templates) and should be an ADR-level
   decision, not a quiet scope creep.

2. **ETEBS integration is done.** It directly eliminates his 3–4 hour
   daily pain. The ETEBS API was confirmed (technical doc received
   2026-08-07), client implemented, ingestion pipeline built, frontend
   UI ready. Spec 019 is shipping.

3. **Email infrastructure can no longer be deferred.** Both requests
   depend on outbound email. Spec 010 called it a non-goal; Mert's
   workflow makes it a must-have. This needs an ADR (email provider
   choice, KVKK review of email content, bounce/complaint handling).

4. **In-app urgency alerts are done.** Mert's "never miss a deadline"
   requirement is the product's core value prop. Spec 022 is implemented:
   nav badge, sound alert, dashboard banner, pulsing dot. The remaining
   gap is email reminders (blocked on email infra).

5. **Marksoft write-back is blocked but not urgent.** If PatentFlow
   stores the tebliğ and extracts the deadlines, Mert can still manually
   upload to Marksoft — but now from a clean, organized PatentFlow view
   instead of raw ETEBS. The 3–4 hour pain is mostly in the download +
   data-entry, not the Marksoft upload itself.

6. **Extraction pipeline needs type-specific parsers.** The 4 example
   documents reveal 3 distinct document types (noksan evrak, YİDK
   kararı, tescil belgesi) with different structures, metadata blocks,
   and extractable fields. The current generic regex extraction needs to
   be upgraded to classify by type first, then apply type-specific
   parsing. See "Detailed document structure analysis" above.

## Recommended next specs (in priority order)

1. ~~**022 — In-app deadline urgency alerts**~~ — **Done.**
2. ~~**019 — ETEBS tebliğ auto-ingest**~~ — **Done.**
3. ~~**017 — .ics calendar export**~~ — **Done.**
4. **ADR-0008 — Scope: patent-only vs all IP types** (decision needed):
   Mert's documents are trademark + design. The data model, extraction
   templates, and product naming need a conscious decision, not a quiet
   expansion.
