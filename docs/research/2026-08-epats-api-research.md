# EPATS / e-imza / PCT / EPO API research — integration feasibility for PatentFlow

Status: Research
Captured: 2026-08-09
Related: spec 019, ADR-0011, ADR-0012, ADR-0013, FEAT-INT-EPATS-001,
`2026-08-etebs-api-findings.md`, `legal_research_backlog.md`,
`epats_helper.md`

Findings from official TÜRKPATENT, WIPO, EPO, and Turkish e-imza
primary sources on what programmatic integration is technically and
legally possible for a patent management SaaS operating in Turkey.
The ETEBS notification API (receiving side) is already covered in
[`2026-08-etebs-api-findings.md`](2026-08-etebs-api-findings.md); this
note covers the filing side, e-imza constraints, browser-automation
risk, and the international systems (ePCT, EPO).

## Status summary

| Question | Verdict |
|---|---|
| 1. What is EPATS? | Web portal (e-Devlet authenticated). Filing, post-filing, legal, third-party, fee/representative actions. No filing API. |
| 2. Does EPATS expose a public filing API? | **No.** Only the ETEBS notification-retrieval REST API exists (receiving side). No filing/submission/status-query API for third-party software. |
| 3. Can e-imza be done programmatically? | **Partially.** SDKs exist (ESYA, SignaturePro, W.Sign) but the qualified-signature legal model (Law 5070 Art. 4/6) requires a hardware token in the sign holder's exclusive control + PIN entry. Fully unattended automated signing is legally untenable; human-initiated, hardware-present signing is the only safe path. |
| 4. Browser automation of EPATS? | **High risk — do not build.** TÜRKPATENT terms (§11) allow blocking high-volume automated access without notice. Legally consequential actions + captcha + hardware PIN are deliberate automation barriers. No stable contract. |
| 5. Checklist/tracking approach? | **Recommended MVP path.** Prepare document bundles, track deadlines, user manually files in EPATS, uploads receipt. Already scoped in `epats_helper.md`. |
| 6. ePCT API? | M2M REST web services exist but are primarily for IP Offices; applicant uptake is minimal and access is arranged case-by-case. Not a reliable integration path for a SaaS product today. |
| 7. EPO API? | **Yes — two production B2B APIs.** MyEPO API (mailbox/applications) and Online Filing 2.0 API (import/export/submit EP forms). OAuth2, sandbox + production. The strongest API integration available among all systems researched. |

**Bottom line:** Direct API filing into TÜRKPATENT/EPATS is not
possible. The ETEBS receiving API (already built, spec 019) is the
only sanctioned TÜRKPATENT integration. For filing, PatentFlow must
use the prepare-and-hand-off model. The EPO APIs are a genuine
integration opportunity for European-phase work and should be scoped
as a separate feature once Turkish operations are stable.

## 1. What is EPATS?

EPATS (Elektronik Patent ve Sistem — "Electronic Patent Application
System") is TÜRKPATENT's official electronic filing and prosecution
portal, launched under the Presidency's Third 100-Day Action Program
to replace the legacy online application system.

**Access:** `https://epats.turkpatent.gov.tr/run/TP/EDEVLET/giris` —
authentication is through the Turkish e-Government gateway
(e-Devlet Kapısı) using either e-imza (qualified electronic
signature via USB token/smart card), mobil imza (mobile signature),
or e-Devlet password (T.C. Kimlik No + password). The e-imza path
requires the desktop "E-Devlet E-İmza Uygulaması" and a physical
smart-card reader — see §3 and the observed login flow in
`2026-08-etebs-api-findings.md` §2.1.

**Capabilities** (from the official EPATS brochure and FAQ):

- **Yeni Başvuru** (New Application) — file new patent, utility
  model, trademark, and design applications.
- **Başvuru Sonrası İşlemler** (Post-Filing Procedures) — responses
  to office actions, search/examination requests, amendments,
  divisional applications, etc.
- **Hukuki İşlemler** (Legal Procedures) — oppositions, appeals,
  revocation/nullity actions.
- **Üçüncü Kişi İşlemleri** (Third-Party Procedures) — third-party
  observations, oppositions.
- **Ücret/Vekillik/Sahip İşlemleri** (Fee/Representative/Owner
  Procedures) — fee payments (credit card or E-Tahakkuk),
  representative appointments/changes, owner management, legal-entity
  authorization.
- **ETEBS** (Elektronik Tebligat Sistemi) — the electronic
  notification/mailbox system, accessible from the EPATS left menu.
  This is the only part with a REST API (see §2 and
  `2026-08-etebs-api-findings.md`).

Sources:
- EPATS login portal: https://epats.turkpatent.gov.tr/run/TP/EDEVLET/giris
- EPATS brochure (Yenilikler): https://webim.turkpatent.gov.tr/file/f6f9a5eb-2f1d-4917-a720-0b9231edbca8?download=
- EPATS FAQ: https://webim.turkpatent.gov.tr/file/f56d2690-513b-4ec3-b2f8-4378423f79d8?download=
- EPATS legal-entity authorization guide: https://webim.turkpatent.gov.tr/file/ea81f422-d566-4ebd-af2b-14bed4bbe7c8?download=
- TÜRKPATENT application guides: https://www.turkpatent.gov.tr/basvuru-kilavuzlari
- EPATS update notice (2022-02-13): https://www.turkpatent.gov.tr/duyurular/epatsta-yapilan-guncellemeler
- turklegal.com summary: https://turklegal.com.tr/en/news/epats-new-patent-application-system-in-turkey/

## 2. Does EPATS expose a public API?

**No — not for filing.** The only documented REST API is the ETEBS
notification-retrieval service, which covers the *receiving* side
(tebligat/notifications), not the *filing* side.

### 2.1 ETEBS REST API (receiving side only)

Two `POST` endpoints, both `?apikey=etebs`:

- `DAILY_NOTIFICATIONS` — lists the day's tebliğ with structured
  metadata (evrak no, dosya no, dosya türü, tebliğ tarihi, etc.).
- `DOWNLOAD_DOCUMENT` — downloads a specific tebliğ's PDF(s) as
  base64. One download per evrak (error `005` if repeated).

Token: 24-hour GUID obtained from the ETEBS user interface (human
generates it after logging in). Full analysis in
`2026-08-etebs-api-findings.md`.

Source: ETEBS Entegrasyon Teknik Doküman Klavuzu (Versiyon 1):
https://webim.turkpatent.gov.tr/file/bd7f7bcb-c6e8-475e-b2b2-c5ada6774566?download=

### 2.2 No filing-side API

No TÜRKPATENT document describes a REST/SOAP API for submitting
patent applications, post-filing responses, or querying application
status programmatically. The filing workflow is entirely browser-based
through EPATS, authenticated via e-Devlet. The `legal_research_backlog.md`
already records this (§"Official system", `[2nd-pass]`): "No public
filing-side API found; filing remains e-Devlet/EPATS human-authenticated."

A third-party MCP server (`markapatent-mcp` on GitHub) exists for
*searching* the TÜRKPATENT public database (trademarks/patents/designs),
but this is an unofficial scraper of the search portal, not a filing
API, and is not sanctioned by TÜRKPATENT.

Sources:
- ETEBS technical doc: https://webim.turkpatent.gov.tr/file/bd7f7bcb-c6e8-475e-b2b2-c5ada6774566?download=
- markapatent-mcp (unofficial): https://github.com/andrianagnostic63/markapatent-mcp
- PatentYazar (a Turkish AI patent drafting tool) explicitly states:
  "EPATS'e doğrudan yükleme yapıyor musunuz? Hayır." — they generate
  DOCX/PDF and the user manually files in EPATS. This is a deliberate
  decision: "EPATS üzerinde işlem yapma yetkisi vekilde kalmalı,
  otomatik bir robotta değil." https://patentyazar.com/

## 3. e-imza (electronic signature) — can it be automated?

### 3.1 Legal framework: Law No. 5070

Turkish electronic signatures are governed by **Law No. 5070**
(Elektronik İmza Kanunu, in force since 23 July 2004). A "secure
electronic signature" (güvenli elektronik imza) has the same legal
effect as a handwritten signature (Art. 5) and is defined (Art. 4) as:

> a) **Münhasıran imza sahibine bağlı olan** — exclusively linked to
> the sign holder,
> b) **Sadece imza sahibinin tasarrufunda bulunan güvenli elektronik
> imza oluşturma aracı ile oluşturulan** — created with a secure
> signature creation device that is **only in the sign holder's
> control**,
> c) Nitelikli elektronik sertifikaya dayanarak imza sahibinin
> kimliğinin tespitini sağlayan — based on a qualified certificate
> that identifies the sign holder,
> d) İmzalanmış elektronik veride sonradan değişiklik yapılıp
> yapılmadığının tespitini sağlayan — detects any subsequent
> modification of signed data.

Art. 6 requires the signature creation device to ensure:
- Key pairs are unique (no second copy exists).
- **Private keys cannot be exported from the device in any form**
  (üzerinde kayıtlı olan elektronik imza oluşturma verilerinin araç
  dışına hiçbir biçimde çıkarılamaması).
- Third parties cannot obtain or use the private keys; forgery
  prevention.
- **The sign holder can view the data to be signed before signing**
  (imzalanacak verinin imza sahibi dışında değiştirilememesi ve bu
  verinin imza sahibi tarafından imzanın oluşturulmasından önce
  görülebilmesi).

**Implication for automation:** The private key must remain on a
hardware token (USB token or smart card). It cannot be extracted to a
server. The sign holder must have exclusive control and must be able
to view the data before signing. This makes **fully unattended,
server-side automated signing legally untenable** — the law requires
the sign holder's exclusive control and pre-signing review.

Sources:
- Law 5070 full text (TBMM): https://www5.tbmm.gov.tr/kanunlar/k5070.html
- Law 5070 (Adalet Bakanlığı): https://mgm.adalet.gov.tr/Resimler/SayfaDokuman/171020190930395070%20say%C4%B1l%C4%B1%20ELEKTRON%C4%B0K%20%C4%B0MZA%20KANUNU.pdf
- Law 5070 (TÜBİTAK BİLGEM): https://kamusm.bilgem.tubitak.gov.tr/dosyalar/mevzuat/kanunlar/kanun.pdf
- TBB Dergisi analysis: https://tbbdergisi.barobirlik.org.tr/ViewPDF-2024-2215
- Çukur & Partners summary: https://cukurpartners.com/validity-and-application-areas-of-electronic-signatures-under-turkish-law/

### 3.2 Technical: SDKs exist but require hardware presence

Programmatic signing *is* technically possible via SDKs that wrap
PKCS#11 smart-card/USB-token access:

- **ESYA API** (TÜBİTAK BİLGEM, Kamu SM) — the official Turkish
  government e-signature library. Java-based. Supports CAdES
  (BES/T/C/X/XL/A), XAdES, PAdES per ETSI TS 101 733. Requires a
  valid license. Uses `cardSigner` (smart-card signer) objects — the
  hardware token must be present. Code samples show
  `signature.sign(cardSigner)` where `cardSigner` interfaces with the
  smart-card reader.
- **SignaturePro** (ELPO) — commercial .NET SDK. CAdES/XAdES/PAdES/
  ASiC, PKCS#11, USB token, mobile signature, HSM. ETSI/eIDAS and
  Law 5070 compliant. NuGet packages.
- **W.Sign** (WSOFT) — .NET 8 e-imza library. MIT-licensed core.
  CAdES (BES/T/XL/CoSign), XAdES, PKCS#11, RFC 3161 timestamp.
  Clean-room implementation (no ESYA/JNI dependency). Also offers a
  REST API + Azure Key Vault backend for enterprise multi-language
  consumption.

All of these require the **physical USB token / smart card** to be
present at the workstation where signing occurs. The PIN must be
entered (observed in Mert's screenshots: randomized on-screen keypad,
see `2026-08-etebs-api-findings.md` §2.1). The signature creation
device legally cannot export the private key, so there is no
"server-side key" path for qualified signatures.

**What is possible:** A local agent / desktop component running on the
sign holder's workstation can use these SDKs to initiate signing
programmatically — the software prepares the document, calls the SDK,
and the human enters the PIN on the hardware token. This is the model
proposed in ADR-0013 (local agent, approach 1). The human is present
and in control; the software reduces friction but does not remove the
human from the legally significant step.

**What is not possible:** A cloud SaaS backend signing documents on
behalf of a user without the hardware token present and without the
user reviewing and entering the PIN. This violates Art. 4(a)/(b) and
Art. 6(d) of Law 5070.

Sources:
- ESYA API signature creation: https://yazilim.kamusm.gov.tr/esya-api/doku.php?id=en:esya:ortakimza:imza-api-kullanim
- ESYA CAdES library: https://yazilim.kamusm.gov.tr/esya-api/doku.php?id=en:esya:cades:eimza-cades-kutuphanesi
- ELPO SignaturePro: https://elpo.com.tr/urunler/e-imza/
- WSOFT W.Sign: https://wsoft.tr/urunler/sign

### 3.3 Legal constraints on automated signing — summary

| Requirement (Law 5070) | Automated signing implication |
|---|---|
| Art. 4(a): exclusively linked to sign holder | The signature must be the sign holder's — not a robot's. Software can initiate but the signature is the person's. |
| Art. 4(b): creation device only in sign holder's control | Hardware token must be physically with the sign holder. No server-side key extraction. |
| Art. 6(b): private key cannot leave the device | No cloud HSM path for qualified signatures (unless the HSM is the sign holder's dedicated device — impractical for individual representatives). |
| Art. 6(d): sign holder views data before signing | Software must present the document for review before the PIN step. Blind automated signing violates this. |

**Conclusion:** PatentFlow can build a local-agent signing helper
(ADR-0013 approach 1) that reduces friction, but cannot and must not
attempt fully automated unattended signing. The e-imza step remains
human-initiated, hardware-present, PIN-protected by law.

## 4. Browser automation of EPATS — legal and ToS risks

### 4.1 TÜRKPATENT terms of service

The TÜRKPATENT portal Kullanım Koşulları (Terms of Use) explicitly
address automated access in **Section 11** (Veritabanı ve Araştırma
Hizmetlerinin Kabul Edilebilir Kullanımı — Acceptable Use of Database
and Search Services):

> "Bireysel ya da **otomatik olarak** günlük veri tabanı erişimi ve
> veri indirimi **çok sayıda olan**, başka kullanıcıların hizmet
> alımlarını sınırlayan ya da erişimlerini engelleyen kişiler, firmalar
> veya IP adreslerinin hizmetlere erişimi **herhangi bir bildirime
> gerek duyulmadan engellenebilir**."

Translation: Individuals or entities that perform high-volume
individual or **automated** daily database access and downloads that
limit or block other users' access may have their access **blocked
without any prior notice**.

**Section 2** prohibits commercial redistribution for payment:
"Farklı siteler tarafından ücret mukabilinde ticari amaçla
kullandırılması yasaktır" (use by other sites for commercial purposes
in exchange for payment is prohibited).

**Section 8** (Portal Security): anyone who breaches portal security
faces legal and criminal penalties (bilişim suçları — cybercrimes).

### 4.2 EPATS-specific risks

The ToS above apply to the general portal and database services.
EPATS itself does not publish a separate API ToS because it has no
API. Browser automation of EPATS would involve:

1. **Circumventing the e-Devlet authentication flow** — the captcha,
   the e-imza hardware PIN, and the OAuth consent are deliberate
   automation barriers. Automating around them is circumventing an
   access control, which engages Turkish cybercrime law (TCK
   Art. 243/244 — unlawful access to a data processing system).
2. **No stable contract** — EPATS forms, field names, and flow can
   change without notice (the 2022-02-13 update notice shows this
   happens). A Selenium script is not a supported integration; it's
   reverse-engineering a UI with no stability guarantee.
3. **Legally consequential actions** — filing a patent application,
   responding to an office action, or paying a fee are acts with
   legal effect. An automated submission that fails silently or
   submits wrong data creates legal liability with no recourse.
4. **Terms violation** — even if the automated access is low-volume,
   it falls under §11's "otomatik olarak" clause. TÜRKPATENT can
   block the IP/account without notice, disrupting the firm's entire
   practice.

The `legal_research_backlog.md` already records (§"Official system",
`[2nd-pass]`): "Do not build browser automation — legally
consequential actions, no stable contract." and "Scraping is NOT
merely a technical decision — needs legal review, TÜRKPATENT
clarification, preferably written permission/licensed interface."

### 4.3 What other tools do

PatentYazar (a Turkish AI patent drafting tool) explicitly does NOT
automate EPATS filing: "EPATS'e doğrudan yükleme yapıyor musunuz?
Hayır. ... EPATS üzerinde işlem yapma yetkisi vekilde kalmalı,
otomatik bir robotta değil." They generate DOCX/PDF in EPATS format
and the user manually uploads.

Sources:
- TÜRKPATENT Kullanım Koşulları: https://www.turkpatent.gov.tr/kullanim-kosullari
- PatentYazar: https://patentyazar.com/

## 5. Alternative: checklist/tracking approach (recommended)

Since direct API filing is not possible and browser automation is
legally risky, the safe and viable approach is **preparation +
tracking + manual filing + receipt reconciliation**. This is already
scoped in [`epats_helper.md`](epats_helper.md) (FEAT-INT-EPATS-001):

1. **Matter requires EPATS action** — PatentFlow creates a filing
   checklist with required documents for the action type (new
   application, OA response, search request, etc.).
2. **User prepares/exports documents** — PatentFlow generates the
   document bundle (DOCX/PDF in EPATS-compliant format: A4, TNR 12pt,
   1.5 line spacing, line numbers, separate files for
   description/claims/abstract/drawings).
3. **User manually completes action in EPATS** — the user logs in
   with e-imza, uploads the documents, and completes the filing.
4. **User records confirmation and uploads receipt** — PatentFlow
   stores the EPATS evrak number, filing date, and receipt PDF.
5. **System updates matter timeline** — the filing event is recorded
   with the receipt as evidence.

**Key design principles:**
- PatentFlow labels EPATS actions as **preparation/tracking, not
  filing**. The user must confirm manual filing.
- Uploading the receipt creates a matter timeline event — this is the
  reconciliation step that closes the loop.
- The ETEBS notification API (spec 019, already built) handles the
  *receiving* side — when TÜRKPATENT sends a tebliğ, PatentFlow
  retrieves it automatically (with the human-generated daily token).
  The filing side remains manual; the notification side is automated.

This split — automated receiving, manual filing — is the correct
architecture given the legal constraints. It matches what
PatentYazar does and what the `legal_research_backlog.md`
recommends: "Safe scope: prepare package, validate, hand off to
EPATS, reconcile receipt afterward."

## 6. PCT / ePCT — does WIPO offer an API?

### 6.1 ePCT M2M web services exist

WIPO's ePCT system has machine-to-machine (M2M) RESTful web services,
developed since 2017. Technical characteristics:

- **RESTful** web services. Formats: XML, JSON, PDF streamed, ZIP of
  TIFF images.
- **Authentication:** strong authentication methods per ePCT portal;
  centralized Single Sign-On using **OAuth2 and OpenID Connect**.
- **Demo endpoint:** `https://pctwsdemo.wipo.int/api/office/1.0/`
- **Capabilities:** bibliographic data retrieval, document
  download/upload, private file inspection (pre-publication), PCT
  form rendering from XML, Rule 92bis change requests, actions on
  PCT applications. "Can offer all services that are provided by the
  current portal and more."
- **Architecture:** "ePCT is API driven, based on Annex F and ST.36
  XML structures. Based on the same architecture as web portal
  interface. Implementation exposes micro services implemented
  internally. Role based access to services."

### 6.2 But access for applicants is limited

The M2M services were designed **primarily for IP Offices** (RO, ISA,
IPEA, DO roles). The pilot project (2017) started with "one IP Office
and one large Patent Applicant." WIPO's own documents describe the
challenge:

> "To get Machine2Machine effective in the Applicant-Office sector,
> we need to persuade suppliers of patent systems to implement the
> services in a standardized way."

The PCT Working Group documents (PCT/WG/14, PCT/WG/15, PCT/WG/17)
consistently describe M2M as being used by "a small number of IP
Offices and applicants" with uptake being slow. The services are
described as "likely to change" and not yet "a system for long term
support." As of the 2024 webinar (ePCT 4.13), the focus remains on
the web portal for applicants — new features are portal-based (access
rights confirmation, signature requirements, business continuity).

**For PatentFlow:** ePCT M2M is not a reliable integration path today.
Access is arranged case-by-case with WIPO, the API is not stable, and
it is primarily for Offices. The ePCT web portal remains the
applicant interface. PatentFlow should treat PCT filing the same as
EPATS filing: prepare-and-hand-off, with the user manually filing via
ePCT. PCT status tracking can use the public PATENTSCOPE data (subject
to WIPO's terms — see §6.3).

### 6.3 WIPO API Catalog and DAS

WIPO maintains an **API Catalog for Intellectual Property**
(https://www.wipo.int/en/web/standards/ip-api-catalog/index) listing
APIs from IP institutions worldwide. WIPO also has the **DAS (Digital
Access Service)** API for priority document exchange between offices —
this uses OAuth2 with registered client IDs and private keys (sample
Java project on WIPO Wiki). DAS is office-to-office, not
applicant-facing.

Sources:
- PCT Web Services (CWS/5): https://www.wipo.int/edocs/mdocs/cws/en/cws_5/cws_5_item_18_pct.pdf
- ePCT architecture (2018): https://www.wipo.int/edocs/mdocs/globalinfra/en/wipo_ip_itai_ge_18/wipo_ip_itai_ge_18_p11.pdf
- PCT/WG/14 M2M services: https://www.wipo.int/edocs/mdocs/pct/en/pct_wg_14/pct_wg_14_14.pdf
- PCT/WG/15: https://www.wipo.int/edocs/mdocs/pct/en/pct_wg_15/pct_wg_15_15.pdf
- PCT/WG/17: https://www.wipo.int/edocs/mdocs/pct/en/pct_wg_17/pct_wg_17_20.pdf
- ePCT new users: https://pct.wipo.int/ePCT/about-newusers.xhtml
- ePCT external landing: https://pct.wipo.int/ePCTExternal/pages/landing.xhtml
- ePCT 2024 webinar: https://www.wipo.int/edocs/mdocs/pct/en/wipo_webinar_pct_2024_10/wipo_webinar_pct_2024_10_1.pdf
- WIPO API Catalog: https://www.wipo.int/en/web/standards/ip-api-catalog/index
- DAS sample Java project (WIPO Wiki): https://confluence.wipo.int/confluence/pages/viewpage.action?pageId=1695581429
- WIPO API Day 2023: https://www.wipo.int/edocs/mdocs/cws/en/wipo_webinar_standards_api_2023_1/wipoapiday2023_day2_meredith.pdf

## 7. EPO MyEPO / Online Filing 2.0 — APIs available

The EPO is the only system researched that offers **production-ready
B2B APIs** for third-party IP management software. Two APIs are
available:

### 7.1 MyEPO API (mailbox and application data)

For retrieving and updating Mailbox content and application
information. Capabilities:

- Retrieve lists of Mailbox communications (handled, unhandled) and
  folder lists.
- Download Mailbox communications (documents and data).
- Move Mailbox communications into folders and mark as handled.
- Retrieve due fees for an application.
- Retrieve due dates for an application and term descriptions.
- Retrieve all applications, portfolios, and applications for a given
  portfolio.
- Retrieve bibliographic data.
- Retrieve the schedule of fees.
- Update user references.

**Environments:** sandbox (dummy data) for testing, production for
live use. Aligned with WIPO Standard ST.90.

### 7.2 Online Filing 2.0 API (EP form submission)

For importing, exporting, submitting, getting status, and deleting
all EP forms in Online Filing 2.0. Capabilities:

- **Import** EP packages into folders (validation log returned with
  critical errors and warnings).
- **Export** packages for review in external IP management software.
- **Submit** packages (requires "Send" rights on the B2B user).
- **Get status** of submissions.
- **Delete** submissions.
- PCT form import is **not yet covered** (pending ePCT API
  availability).

**Signing workflow:** The API supports importing a pre-signed package
— the signature is applied to the XML file externally, and OLF2.0
validates it on import. If valid, the package appears as "Ready to
Send." This means the signing happens in the IP management system (or
local agent), and the API handles the submission — a clean separation
that could work with a local e-imza agent.

### 7.3 Authentication and access

- **OAuth 2.0** with client credentials (client_id and secret).
- A **B2B account** is created by EPO support
  (`support@epo.org`) — the organization administrator adds the B2B
  user as a member and grants rights (Draft for import, Send for
  submission, "Access to Online Filing 2.0" for production).
- Swagger documentation at
  `https://api.apps.epo.org/documentation/swagger-ui/index.html`
  (base URL: `api.apps.epo.org/latest/olf20/prod`).

### 7.4 Implication for PatentFlow

The EPO APIs are a genuine integration opportunity — but only for
European-phase work (EP direct filings, Euro-PCT entry, EP
prosecution). This is a **separate feature** from Turkish patent
operations and should be scoped after the Turkish MVP is stable. The
OLF2.0 API's pre-signed-package model is architecturally compatible
with a local e-imza agent (ADR-0013): the agent signs locally, the
backend submits via API. However, EP filings use a different
signature model (XAdES/CAdES per EPO specs, not necessarily Turkish
e-imza), so the signing integration would differ from the EPATS path.

Sources:
- EPO APIs overview: https://www.epo.org/en/service-support/faq/myepo-services/apis-exchanging-information-your-it-systems/what-apis-are
- MyEPO feature guide (PDF): https://link.epo.org/web/understand-our-services/exchange-data-with-us-using-an-api/en-myepo-feature-guide-apis-for-exchanging-information-with-ip-management-systems.pdf
- OLF2.0 B2B API FAQ: https://www.epo.org/en/service-support/faq/myepo-services/online-filing-20/importing-submissions-business-business-b2b-0
- OLF2.0 review and sign FAQ: https://www.epo.org/en/service-support/faq/myepo-services/apis-exchanging-information-your-it-systems/how-can-i-review-and
- EPO MyEPO services: https://www.epo.org/en/applying/myepo-services/interact
- OLF2.0 Swagger: https://api.apps.epo.org/documentation/swagger-ui/index.html?urls.primaryName=latest-olf20-prod

## Recommendation for PatentFlow

### Phase 1 (MVP — Turkish operations): Prepare + track + manual file

- Implement the `epats_helper.md` scope (FEAT-INT-EPATS-001): filing
  checklists, document bundle generation in EPATS format, deadline
  tracking, manual filing confirmation, receipt upload.
- The ETEBS notification API (spec 019, already built) handles the
  receiving side — this is the only sanctioned TÜRKPATENT integration.
- **Do not build** browser automation of EPATS. The legal risk (TCK
  243/244, ToS §11, no stable contract) outweighs any efficiency gain.
- **Do not build** automated e-imza signing. The local-agent signing
  helper (ADR-0013) can reduce friction but must remain
  human-initiated, hardware-present, PIN-protected.

### Phase 2 (Post-MVP — reduce filing friction): Local e-imza agent

- Build the ADR-0013 local agent (approach 1): a desktop component
  on the representative's workstation that uses an e-imza SDK (ESYA,
  W.Sign, or SignaturePro) to prepare the signed package and
  pre-fill EPATS upload forms. The human still reviews, enters PIN,
  and clicks submit in EPATS.
- This reduces friction without violating Law 5070's exclusive-control
  and pre-signing-review requirements.

### Phase 3 (European operations): EPO API integration

- Scope a separate feature for EPO Online Filing 2.0 API and MyEPO
  API integration. This is the strongest API available and enables
  automated EP filing, mailbox retrieval, and status tracking.
- The OLF2.0 pre-signed-package model is compatible with a local
  signing agent.
- Requires EPO B2B account, OAuth2 client credentials, and sandbox
  testing before production.

### PCT: manual for now

- PCT filing via ePCT remains manual (prepare-and-hand-off, same as
  EPATS). ePCT M2M is not mature enough for SaaS integration.
- PCT status can be tracked via public PATENTSCOPE data (subject to
  WIPO terms — no automated queries, no bulk downloading, no
  scraping per WIPO ToS §2.1).

## Open questions

1. **TÜRKPATENT written permission for fee/bibliographic data
   ingestion.** The `legal_research_backlog.md` flags that even
   fee-table ingestion needs agency approval before commercial
   production use. This requires direct TÜRKPATENT contact — see
   `legal_research_backlog.md` §"Remaining open".

2. **ETEBS API current spec version.** The ETEBS technical doc could
   not be independently re-fetched and verified as current. Treat as
   provisional until TÜRKPATENT confirms — see `legal_research_backlog.md`
   §"Official system" `[2nd-pass]` ETEBS provisional status.

3. **EPATS document format validation.** PatentYazar claims EPATS
   format compliance (A4, TNR 12pt, 1.5 spacing, line numbers,
   separate files). PatentFlow should validate the exact format
   requirements against the official EPATS brochure and test with a
   real filing before relying on generated bundles.

4. **EPO API signature model for Turkish representatives.** Does an
   EP filing by a Turkish representative require Turkish e-imza, or
   does the EPO accept any qualified signature per ETSI 101 456?
   This determines whether the local e-imza agent (Phase 2) can be
   reused for EPO filings (Phase 3) or a separate signing path is
   needed.

5. **ePCT M2M applicant access — current status.** Is there a formal
   application process for a private applicant/representative to get
   M2M credentials, or is it still case-by-case? The WIPO documents
   suggest the latter but this should be confirmed by contacting
   WIPO directly if PCT integration becomes a priority.

6. **Local agent SDK choice (ADR-0013).** ESYA (Java, official,
   license required) vs W.Sign (.NET 8, MIT-licensed, clean-room)
   vs SignaturePro (.NET, commercial). The choice depends on
   PatentFlow's technology stack and whether the Java JNI bridge
   (ESYA) is acceptable. This needs an ADR before implementation.

7. **Mobil imza as an alternative to USB-token e-imza.** The EPATS
   login supports mobil imza (mobile signature via GSM operator).
   Could a mobil imza flow be more automatable than USB-token e-imza?
   This is not researched here — the Law 5070 requirements (exclusive
   control, pre-signing review) likely still apply, but the technical
   integration path differs. Needs investigation if mobil imza
   becomes relevant.
