# Turkish Patent Operations Research (2026-08)

Web research captured 2026-08-06 against primary/authoritative sources,
with a deeper second-pass audit against the statute (Law 6769 via WIPO
Lex), EPO national-law tables, KVKK, TÜRKPATENT portal terms, and the
OpenRouter DPA. This is a **research note**, not legal advice — every
deadline rule below must still be validated with a qualified IP attorney
before being encoded in the Phase 3 deadline rule engine (see `TODO.md`
"Research").

Implementation reference snippets (SQL schema, Python rule engine, fee
calculator, integration adapters) are in
[`2026-08-phase3-implementation-reference.py`](2026-08-phase3-implementation-reference.py).

Sources are cited inline. Where a figure or rule appears in two independent
sources, both are listed.

## 1. Turkish patent deadline rules (Phase 3 blocker)

> **Status update (2026-08-09):** the annuity/renewal rules below are
> **statute** (Law 6769 Arts. 101, 104, 105), not attorney judgment.
> The fee/renewal tracking feature is **spec-ready** — what remains for
> attorney sign-off is the edge cases (EP validation conditional
> extension §1.4.1, pre-2017 Decree-Law-551 annuity start, surcharge
> base formula §1.6), not the core annuity deadline rules or the fee
> amounts. The 2026 fee amounts are in §1.2.1 below.

Governing law: **Industrial Property Code, Law No. 6769** (in force
10 January 2017). Applications filed before that date fall under the old
Decree Law No. 551 and have different annuity start rules.

### 1.1 Prosecution deadlines

| Deadline | Period | Trigger | Notes |
|---|---|---|---|
| Search request | 12 months | filing date | Mandatory; **no reminder issued** by TÜRKPATENT (Art. 96). A genuine silent statutory deadline. |
| Examination request | 3 months | **notification** of search report (Art. 98) | If not requested, application deemed withdrawn. Trigger is notification, not mere availability. |
| Response to examination office action | 3 months | **notification** of OA (Art. 98) | Up to **3** examination reports may be issued. Failure to respond → deemed withdrawn. Grant-condition amendments: 2 months where applicable. |
| PCT national phase entry | 30 months | priority date | Late entry up to **33 months** with fees. Further delay requires re-establishment (rare). |
| PCT Turkish translation | 2 months | national phase entry | |
| EP validation in Türkiye | 3 months | publication of decision to grant | **Conditional extension** to 6 months available, but publication fee + surcharge must be paid within the **initial** 3-month period. Turkish translation required. See §1.3 correction. |
| Grace period (novelty) | 12 months | disclosure | For disclosures by inventor / receiving authority / derived from inventor. |

Source: Turklegal, "Patent Prosecution in Türkiye" (Dec 2025, updated Jun 2026) —
<https://turklegal.com.tr/en/insights/patent-prosecution-in-turkiye-process-strategy-and-key-legal-insights/>

### 1.2 Annuities / renewal fees

- **Start:** 3rd year from filing date (Law 6769 applications, i.e. filed
  on/after 10 Jan 2017). For older Decree-Law-551 applications: **2nd year**.
- **Due date:** the day of the month in which the anniversary of filing
  falls (e.g. filed 15 Nov 2017 → 3rd annuity due 15 Nov 2019).
- **Grace period:** 6 months after due date, with a **25% surcharge**.
  **Correction (§1.6):** the 25% applies to `(total − statutory_charge)`,
  not to the entire total. The fee engine must store fee components
  (base, VAT, statutory charge), not just the displayed total. The
  recovery fee is separately listed as **1.5×** the payable fee.
- **Annual-fee reminders (correction, §1.6):** since 27 January 2023,
  TÜRKPATENT **does** send automatic reminder emails one month before
  annual-fee deadlines. These are reminders only and do not constitute
  legal service. PatentFlow's positioning should say "TÜRKPATENT
  reminders are not guaranteed legal notifications and do not replace
  independent docketing" — **not** "TÜRKPATENT provides no annual-fee
  reminders." The search-request deadline (Art. 96) remains a genuine
  silent deadline with no reminder.
- **Advance payment:** the EPO national-law table for Türkiye states
  there is **no prohibition** on paying more than one year at a time. If
  fees later increase, the proprietor pays the difference for the
  relevant year. The rule engine must distinguish statutory due date,
  amount prepaid, the tariff effective in the actual patent year, and any
  later balance from a tariff increase. Do **not** encode
  `advance_payment_allowed = false`. (Correction to earlier
  "no bulk payments" reading — see §1.3.)
- **Lapse:** if not paid by due date + 6-month grace, the patent/application
  ends **as of the due date** (retroactive to the missed anniversary).
- **Lapse notice:** TÜRKPATENT must issue an official lapse notification
  within **1 year** of the lapse date. Termination is then published in the
  Turkish Patent Bulletin.
- **Restoration after lapse:** within **2 months of the lapse notice
  publication date** (per EPO national-law table; the earlier secondary
  source said "lapse notice date" — see §1.3 for the precision needed).
  Pay the "recovery fee" = **1.5×** the unpaid annuity. **No reasoned
  statement required** — a simple request suffices. If not filed in time,
  rights terminate permanently.
- **Term:** 20 years from filing; annuities keep it in force for the term.
- **Divisional applications:** previous years' annuities (counted from
  parent filing date) come due with the divisional filing; can still be
  paid within **2 months** of the divisional submission, else divisional
  deemed withdrawn.
- **Patents of addition:** no annuities required while the main patent is
  alive. If the main patent lapses, the addition converts to an independent
  patent; previous years' annuities then due within **3 months** of the
  conversion notice, **without surcharge**, counted from the addition's own
  filing date.
- **Secret patents:** no annuities while secret; once secrecy is lifted,
  annuities apply.
- **PCT nationalization:** previous years' annuities paid with national
  phase entry, no surcharge. If not paid then, 6-month window with
  surcharge.
- **EP validation in Türkiye:** no previous-years annuities due on
  validation. Annuities run from the EPC Art. 86(2) date; an annuity
  falling due within 3 months of the grant-publication date can be paid
  to TÜRKPATENT within that term without surcharge.
- **Fee increases:** official fees typically revised **01 January** each
  year. The rule engine must not hard-code fee amounts — only rules and
  date arithmetic; amounts come from a fee schedule that is refreshed
  annually.
- **Foreign applicants:** cannot pay annuities directly — must use a
  Turkish Patent Agent. (Relevant to the client-portal "action request"
  flow: a client abroad cannot self-serve a renewal.)
- **No PoA required** for annuity payment.
- **No renewal certificate** is issued by TÜRKPATENT on payment.

### 1.2.1 2026 annuity fee amounts (concrete data)

The 2026 fee tariff was published in the Official Gazette on 31
December 2025 and took effect on 1 January 2026. Fees increased
approximately 20-25% across most categories. The annuity tiers:

| Annuity years | 2026 annual fee (TRY) |
|---|---|
| 1-3 | 270 / year |
| 4-6 | 540 / year |
| 7-9 | 810 / year |
| 10-12 | 1,620 / year |
| 13-15 | 2,160 / year |
| 16-20 | 3,240 / year |

Other 2026 patent fees for reference:

| Fee | 2026 amount (TRY) |
|---|---|
| National patent application (e-Devlet) | 620 |
| Search & examination | 5,180 |
| Patent certificate issuance | 3,800 |
| 20th year annuity (max) | 26,650 |

**Grace-period surcharge:** 6 months after due date, surcharge = 25% ×
`(annual fee − statutory charge)`. The statutory charge component is
excluded from the surcharge base (see §1.6 correction).

**Recovery fee:** 1.5× the payable annual fee, available for 2 months
after the Bulletin publishes the lapse notice.

**Implementation note:** these amounts must live in a versioned fee
schedule table (see §6 architecture), not hardcoded. The tariff changes
annually (and sometimes mid-year — see §6 on the 2025 mid-year
amendment). The rule engine computes dates; the fee schedule supplies
amounts keyed by `effective_from` / `effective_to`.

Source: TÜRKPATENT 2026 tariff announcement —
<https://www.turkpatent.gov.tr/duyurular/2026-yilinda-uygulanacak-ucret-tarifesine-iliskin-teblig-resmi-gazetede-yayimlandi>;
Prokurio analysis of 2026 fee increases —
<https://www.prokurio.com/turkeys-ip-fees-increase-in-2026/>;
Aylar Patent 2026 guide (annuity tier table) —
<https://aylarpatent.com/blog/bir-urune-patent-nasil-alinir-2026-basvurudan-belgeye-eksiksiz-rehber/>

Source: Turklegal, "FAQs on Patent Renewals in Turkey" —
<https://turklegal.com.tr/en/faqs/patents/faqs-patents-renewals-annuities-in-turkey/>

### 1.3 Remedies for missed deadlines

- **Further processing (corrected, §1.6):** available within **2 months
  of notification of the consequence** of failing to meet the deadline
  (Art. 107) — **not** 2 months from the missed deadline itself. Required
  events: `original_deadline`, `deadline_missed_at`,
  `loss_of_rights_decision_date`, `consequence_notification_date`,
  `further_processing_due`.
- **Re-establishment of rights:** must show **due care**; filed within
  **2 months of removal of the cause**, max **1 year from the missed
  deadline** (Art. 107). Strictly applied in practice. **Important
  (§1.6):** Art. 107 **excludes certain categories** from further
  processing, including the annual-fee recovery period under Art. 101.
  The remedy engine needs an explicit `remedy_available` matrix rather
  than assuming every missed date supports the same remedy.

Source: Turklegal, "Patent Prosecution in Türkiye" (Remedies section).

### 1.4 Corrections to the above (EPO national-law audit, 2026-08-06)

A follow-up audit against the EPO's national-law tables for Türkiye
materially corrects three rules above. These supersede the earlier
secondary-source readings where they conflict.

**1.4.1 EP validation — conditional extension exists.** The earlier
"no extension, no re-establishment" reading is wrong. The EPO national-law
table states:

- the normal translation deadline is 3 months from publication of the
  mention of grant;
- a **further 3-month period** is available;
- but the **publication fee and surcharge must be paid within the initial
  3-month period**.

This is not an ordinary extension requested after missing the deadline —
it is a conditional extended filing period that must be financially secured
*before* the original deadline. Rule-engine representation:

```
primary_translation_due = epo_grant_mention_date + 3 months
extended_translation_due  = primary_translation_due + 3 months
extension_available only when:
    publication_fee_paid_at <= primary_translation_due
    AND surcharge_paid_at <= primary_translation_due
```

Do not represent this as a generic "late filing surcharge."

Source: EPO, National Law relating to EPC, IV. Translation requirements
after grant, Türkiye —
<https://www.epo.org/en/legal/national-law/2024/iv/tr.html>

**1.4.2 Advance annuity payment is not prohibited.** The earlier "no
bulk payments" reading is not supported by the EPO national-law table,
which states there is no specific prohibition and payment may be made for
more than one patent year; if fees later increase, the proprietor pays the
difference for the relevant year. The rule engine must therefore
distinguish: the statutory due date, the amount prepaid, the tariff
effective in the actual patent year, and any later balance caused by a
tariff increase. Do **not** encode `advance_payment_allowed = false`.

Source: EPO, National Law relating to EPC, VI.A Payment of renewal fees,
Türkiye — <https://www.epo.org/en/legal/national-law/2024/via/tr.html>

**1.4.3 Restoration trigger needs precise event modelling.** The earlier
"2 months from the lapse notice date" is imprecise. The EPO national-law
table describes the period as 2 months from **publication of the notice of
lapse**. These are potentially different events:

```
lapse_effective_date
lapse_notice_created_date
lapse_notice_served_date
lapse_notice_publication_date   ← controlling trigger (per EPO table)
restoration_request_due
```

Until Turkish counsel confirms the controlling language and operational
practice, the engine should **store all available dates rather than
deriving one from another**.

Source: EPO, National Law relating to EPC, VI.A Payment of renewal fees,
Türkiye — <https://www.epo.org/en/legal/national-law/2024/via/tr.html>

### 1.4.4 Annual-fee lapse and recovery detail (Art. 101, second pass)

The deeper audit against the statute (Law 6769, Art. 101) adds precision:

- Annual fees begin at the **end of the second year** (i.e. the
  third-year fee).
- **Lapse takes effect from the original due date** (retroactive).
- A **termination notification** is issued.
- **Recovery** may occur if the recovery fee is paid within **2 months
  of the termination notification**.
- **Restored validity resumes from the payment date** — recovery is not
  presented as erasing the entire gap for all purposes.
- **Third-party acquired rights remain protected** during the lapse
  period. This is especially important: recovery does not retroactively
  extinguish third-party rights that accrued during the lapse.

The engine needs:

```
annuity_due_date
grace_period_end
lapse_effective_date
termination_notification_date
termination_publication_date
recovery_due_date
recovery_paid_at
rights_reactivated_at
third_party_rights_warning
```

Source: WIPO Lex, Law 6769 Art. 101 —
<https://wipolex-res.wipo.int/edocs/lexdocs/laws/tr/tr/tr173tr.html>

### 1.4.5 Restoration-trigger discrepancy (statute vs EPO summary)

The statute (Art. 101) says 2 months from the **termination notification
date**. The EPO national-law table describes 2 months from **publication
of the notice of lapse**. Possible explanations: translation shorthand,
differences between notification and Bulletin publication practice,
EP-specific procedural treatment, an implementation-rule nuance, or an
outdated EPO summary.

PatentFlow must **not choose one silently**. This needs direct Turkish
attorney confirmation and, ideally, written TÜRKPATENT guidance. The
`trigger_policy` must remain configurable (see implementation reference
`RecoveryTrigger` enum).

Sources: WIPO Lex, Law 6769 Art. 101 —
<https://wipolex-res.wipo.int/edocs/lexdocs/laws/tr/tr/tr173tr.html>;
EPO, National Law relating to EPC, VI.A —
<https://www.epo.org/en/legal/national-law/2024/via/tr.html>

### 1.5 Use requirement / compulsory licensing

- Patent must be **used** within **3 years of publication of grant** or
  **4 years of filing**, whichever is later (Art. 130). Where the
  invention has not begun to be used, serious and genuine attempts have
  not been made, or use is insufficient for national-market needs, a
  compulsory licence may be requested.
- **Correction (§1.6):** the earlier wording — "file a non-use
  declaration or submit a licence offer, or risk compulsory licence" —
  made the declaration sound like a **safe harbour**. The statute does
  **not** support that simplification. A declaration may fulfil an
  administrative reporting requirement, and a licence offer may
  demonstrate willingness to license, but **neither should be encoded as
  automatically eliminating compulsory-licence exposure**. Recommended
  states: `use_period_end`, `use_declaration_status`,
  `evidence_of_use_status`, `serious_attempts_status`,
  `market_supply_status`, `licence_offer_status`,
  `compulsory_licence_risk_flag`. The exact declaration procedure must
  still be validated against the implementing regulation and practice.

Source: Turklegal, "Patent Prosecution in Türkiye" (Use Requirement section).

### Implications for the Phase 3 rule engine

- The engine must model **two date bases**: filing date (annuities,
  search, examination) and grant-publication date (EP validation).
- Annuity rules differ by **law regime** (6769 vs old 551) — the matter
  record needs the application date and the governing law to compute the
  correct start year.
- **Restoration after lapse** is deadline-critical (2 months from the
  lapse *notice publication* date, per §1.4.3 — not the lapse date and not
  a generic "notice date"). The engine must track all available lapse
  events and store them rather than deriving one from another.
- **Fee amounts must not be hardcoded.** They change annually on 01 Jan.
  Store a versioned fee schedule; the rule engine computes dates, the
  schedule supplies amounts.
- **No reminder is issued** for the search request — this is exactly the
  kind of silent deadline the product exists to surface (spec 009's
  rationale: "a product whose core value is not missing a TÜRKPATENT
  deadline").
- **Validation gap:** the rules above are from secondary sources
  (Turklegal) plus the EPO national-law audit (§1.4). `TODO.md` still
  requires validation with a qualified IP attorney. Do not encode these
  as authoritative until that sign-off happens.

### Recommended rule-engine rule shape (Phase 3)

Every rule should carry provenance, not just arithmetic:

```
rule_id
legal_regime          # 6769 | decree_551 | pct | ep_validation
effective_from
effective_to
source_authority      # e.g. "Law 6769 Art. X", "EPO NL Türkiye"
source_provision
trigger_event
calculation
exceptions
required_evidence
reviewed_by           # the IP attorney who signed off
reviewed_at
```

Phase 3 should proceed only after attorney validation of: the EP
validation conditional extension (§1.4.1), annuity advance-payment
treatment (§1.4.2), the exact restoration trigger (§1.4.3), old Decree
Law 551 vs Law 6769 records, PCT national-entry and translation event
definitions, non-working-day and official-holiday adjustments, and the
relationship between statutory deadlines and ETEBS service dates.

## 2. KVKK requirements (retention/security blocker)

Governing law: **Law No. 6698 on the Protection of Personal Data (KVKK)**.

### 2.1 Core principles (Art. 4)

Personal data must be:
- processed lawfully and fairly;
- accurate and kept up to date where necessary;
- for specified, explicit, and legitimate purposes;
- relevant, limited, and proportionate to those purposes;
- **stored only for the period laid down by relevant legislation or the
  period required for the processing purpose.**

The storage-limitation principle is explicit: data cannot be retained
indefinitely just because it *might* be useful. Lawfully collected data
must still be deleted/anonymized when the processing purpose ends (Art. 7).

Source: KVKK Art. 4 & Art. 7 —
<https://www.kvkk.gov.tr/Icerik/6649/Personal-Data-Protection-Law>

### 2.2 What this means for a law firm / IP practice

- **Lawyers are NOT exempt from KVKK.** The Personal Data Protection
  Board's VERBİS registration exemption for lawyers removes only the
  *registration* step. KVKK's substantive duties remain:
  - **Data security (Art. 12):** technical + administrative measures against
    unauthorized access, loss, alteration.
  - **Transparency:** inform clients about processing purpose.
  - **Breach notification:** notify the Board within **72 hours** of
    detecting a breach.
  - **Retention and disposal:** delete per a retention policy once purpose
    ends.
- **Dual duty:** KVKK Art. 12 *and* Attorney Act (Avukatlık Kanunu)
  Art. 36 (lifelong confidentiality) both require protecting client data.
  The professional duty does not end when the engagement ends.
- **Retention must be documented** — for legal, contractual, tax,
  professional-liability, disciplinary, limitation, and audit reasons.
  Professional files often *must* be retained for statutory periods; the
  policy is what reconciles KVKK's storage-limitation rule with those
  retention duties.
- **Cross-border transfer (Art. 8–9):** requires explicit consent or an
  adequacy decision or appropriate safeguards. **Directly relevant to
  using an external LLM provider (OpenRouter)** — see §4 below.

Source: Xen Bilişim, "Data Security for Law Firms" —
<https://www.xen.com.tr/en/blog/law-firms-data-security-client-files-kvkk/>;
Advocateturkey, "KVKK Compliance for Law Firms" and "Personal Data
Retention and Deletion Rules Under KVKK" —
<https://advocateturkey.com/2026/04/30/kvkk-compliance-for-law-firms-and-professional-service-providers-in-turkey/>

### Implications for PatentFlow

- The **retention policy is not a nice-to-have** — it's a KVKK Art. 4/7
  obligation. `TODO.md` flags "Define backup/retention policy — pending
  KVKK review" and `system/security_kvkk.md` is Draft. This research
  confirms the policy must exist and be documented before the product
  is customer-facing.
- **Breach notification (72h)** implies the product needs an incident
  path — even if MVP just documents it, the admin section should state
  the obligation.
- **Immutable backup** is recommended practice (3-2-1, one offline copy).
  `backend/var/` is currently not in any backup routine — this is a
  real compliance gap, not just an ops gap.
- **VERBİS registration exemption** applies to lawyers, so the firm is
  not required to register as a data controller. But PatentFlow as a
  *processor* for the firm may still need a DPA with each firm customer.

### 2.3 Resolution (2026-08-06 audit): KVKK + external LLM

**Sending identifiable client data abroad is a cross-border personal-data
transfer. Explicit consent is not automatically required, but a legal
basis plus an appropriate safeguard is.**

The current Article 9 framework (effective 1 June 2024) permits transfers
where (1) an Article 5 or Article 6 processing condition exists, and
(2) there is either an adequacy decision or an appropriate safeguard.
The KVKK Board states no adequate countries have yet been formally
designated. **Standard contracts** are therefore one of the most
practical safeguards for ordinary commercial transfers. Explicit consent
now sits in the exceptional framework for **incidental transfers** when
neither adequacy nor a safeguard is available — not a comfortable basis
for a persistent SaaS workflow sending documents to an LLM repeatedly.

Source: KVKK, "Yurt Dışına Aktarım" —
<https://www.kvkk.gov.tr/Icerik/2053/Yurtdisina-Aktarim>;
KVKK, "Standart Sözleşmeler" —
<https://www.kvkk.gov.tr/Icerik/7929/Standart-Sozlesmeler>

**Why OpenRouter creates a transfer.** OpenRouter states personal data may
be transferred to servers in the US or other countries, and routes
requests to external model providers whose retention/processing practices
vary. OpenRouter does not store prompt/response content by default unless
logging/product-improvement options are enabled, but retains request
metadata. Zero Data Retention can restrict routing to suitable endpoints.
These controls reduce exposure but **do not eliminate the cross-border
transfer** — even EU in-region routing remains outside Türkiye and is an
international transfer for KVKK purposes.

Source: OpenRouter Privacy Policy — <https://openrouter.ai/privacy/>;
OpenRouter Zero Data Retention —
<https://openrouter.ai/docs/guides/features/zdr>;
OpenRouter Provider Logging —
<https://openrouter.ai/docs/guides/privacy/provider-logging/>

**Which KVKK standard contract?** Depends on the legal roles:

- **Scenario A — firm contracts directly with OpenRouter:** firm =
  controller, OpenRouter/model provider = processor → likely
  **Standard Contract 2** (controller → processor).
- **Scenario B — PatentFlow processes for a firm:** firm = controller,
  PatentFlow = processor, OpenRouter/model = subprocessor → likely
  **Standard Contract 3** (processor → processor) between PatentFlow and
  the foreign provider.

PatentFlow may also act as a controller for its own
account/billing/security/admin data, so one company can have different
roles for different data flows. A processing-activity map is required
before selecting the contract.

**Procedural requirement.** The signed standard contract must be notified
to the KVKK Authority within **five business days**. The Authority's
July 2026 announcement stresses proper signatures, authority documents,
Turkish-language execution, and limitations on altering published
clauses.

Source: KVKK, Kamuoyu Duyurusu (July 2026) —
<https://www.kvkk.gov.tr/Icerik/8170/>

**The OpenRouter subprocessor problem.** OpenRouter can route a request
among multiple model providers. For legal documents, unrestricted
routing creates a compliance problem because the firm needs to know who
receives the data, in which country, under which safeguards, whether
another subprocessor is involved, whether data is retained/used for
training, and how the recipient list changes. A dynamic provider pool
should not be used for confidential client documents unless the
contractual structure clearly covers every recipient and onward transfer.

**OpenRouter's public DPA is structurally mismatched (second-pass
finding).** The deeper audit of OpenRouter's public Data Processing
Agreement found five specific problems:

1. **No KVKK coverage.** Its definition of "Data Protection Laws" covers
   EU/EEA, Switzerland, UK, and US — Türkiye and KVKK are not included.
2. **Assumes customer is controller.** The DPA assigns customer =
   controller, OpenRouter = processor. PatentFlow will often be a
   *processor* acting for a law firm, not the primary controller.
3. **EU SCCs, not Turkish standard contracts.** Its international-transfer
   section uses EU SCC Module 2 (controller→processor) for EEA
   transfers. It does not supply a Turkish KVKK processor-to-processor
   standard contract.
4. **Model providers excluded from subprocessor notice.** OpenRouter
   allows 30-day notices of new subprocessors but expressly **excludes
   model providers** from that notice commitment — and model providers
   are exactly the parties receiving the content.
5. **Sensitive data excluded unless separately agreed.** The DPA says no
   sensitive data processing is intended unless explicitly stated.
   Patent documents can contain passport/identity info, inventor contact
   details, signatures, financial info, medical/biometric inventions,
   litigation/criminal-history info, and trade secrets — not all
   special-category, but unrestricted upload makes such processing
   foreseeable.

Source: OpenRouter Data Processing Agreement —
<https://openrouter.ai/data-processing-agreement>

**Conclusion:** OpenRouter's public click-through DPA does not visibly
satisfy the KVKK requirements. PatentFlow should require OpenRouter (or
any external LLM provider) to agree to: correct KVKK role allocation,
the appropriate KVKK standard contract, coverage of all model providers
and onward recipients, recipient countries/regions, prior notice of
model-provider changes, an objection/termination mechanism, limits on
training/retention/secondary use, deletion timeframes, breach-notification
obligations, audit rights, treatment of special-category data, assistance
with data-subject requests, lawful-government-access provisions,
preservation of attorney confidentiality, and signed Turkish
documentation suitable for KVKK notification.

**Minimum acceptable configuration** for any client-document feature:

- fixed provider allowlist;
- fallback routing disabled;
- Zero Data Retention enforced;
- training-permitted providers disabled;
- OpenRouter input/output logging disabled;
- a DPA and appropriate KVKK standard contract;
- documented subprocessors and processing regions;
- deletion and incident-response commitments;
- technical redaction or pseudonymisation before transmission;
- audit logs recording which provider processed each request;
- a client-facing transparency notice;
- separate treatment for special-category personal data;
- a switch allowing firms to disable external AI entirely.

For particularly confidential inventions, unpublished applications,
trade secrets, or contentious matters, a direct provider contract with a
fixed processing chain — or an appropriately controlled private
deployment — is safer than general OpenRouter routing.

**Product answer.** The question should be rewritten from "do we need
explicit client consent?" to: **for each LLM processing activity, what is
the Article 5/6 processing basis, what are the controller/processor
roles, what cross-border safeguard applies, and which recipients and
subprocessors are covered?** Until Turkish privacy counsel approves
those answers, PatentFlow should not send **unredacted client documents**
to an external LLM in its customer-facing environment. The safest MVP
position is **metadata and locally redacted extracts only**, with
full-document transmission disabled by default.

**Document classification tiers (second-pass):**

- **Green** (allowed): public patent metadata, already-published patent
  documents, locally redacted extracts, synthetic test data.
- **Amber** (conditional): confidential excerpts after pseudonymisation,
  fixed provider, ZDR, appropriate contract, counsel approval.
- **Red** (blocked for MVP): complete unpublished applications, raw
  ETEBS notices, client correspondence, passport/identity documents,
  litigation-sensitive material, health/biometric information,
  unrestricted automatic routing.

Full confidential-document transmission should remain disabled for the
MVP.

## 3. EPATS integration

EPATS = **Elektronik Başvuru Sistemi**, TÜRKPATENT's electronic filing
system. ETEBS = **Elektronik Tebligat Sistemi**, the official
notification (tebligat) subsystem.

### 3.1 What exists

- **ETEBS has a documented REST web service** for receiving official
  notifications. Base URL:
  `https://epats.turkpatent.gov.tr/service/TP/DAILY_NOTIFICATIONS?apikey=etebs`
  (POST).
- **Auth:** token-based. Users obtain a token from the ETEBS UI; the
  token is **valid 24 hours** — a new token must be fetched daily. An
  invalid/expired token returns `IslemSonucKod=002` with
  "Gönderdiğiniz şifre hatalı veya daha önce kullanılmıştır."
- **Methods include:** `Get Daily Notifications` (list of the day's
  tebligat in the user's mailbox) and document download.
- **EPO data transfer:** since May 2020 there's a web service between
  TÜRKPATENT and the EPO for EP fascicle/claim entry — bibliographic data
  is auto-filled in EPATS when the EP publication number is supplied.

Source: TÜRKPATENT ETEBS Entegrasyon Teknik Doküman Kılavuzu (PDF) —
<https://webim.turkpatent.gov.tr/file/bd7f7bcb-c6e8-475e-b2b2-c5ada6774566>;
Herdem, "Automatic Data Transfer Feature in European Patent Transactions
Launched in EPATS" —
<https://herdemlaw.com/en-us/explore/automatic-data-transfer-feature-in-european-patent-transactions-launched-in-turkish-electronic-application-system-epats/>

### 3.2 Constraints / unknowns

- The ETEBS doc describes **receiving tebligat**, not filing new
  applications. Filing-side API coverage is not confirmed from these
  sources.
- EPATS login is via **e-Devlet** (Turkish government gateway) with T.C.
  Kimlik No + e-Devlet password, or for legal entities a "Tüzel Kişi
  Yetkilisi" authorization flow. This is a **human-in-the-loop identity**
  model — not a clean machine-to-machine API key. Automation would need
  to either wrap a human session or use whatever service-account path
  exists (not documented in the sources found).
- Token refresh is **daily** and tied to a human ETEBS account. Any
  integration must store credentials securely and handle daily refresh.
- **No public rate limits / SLA** found in these sources.

### 3.2 Resolution (2026-08-06 audit): no public filing-side API

A follow-up audit confirms: **no publicly documented machine-to-machine
filing API for EPATS could be verified.** TÜRKPATENT's public material
consistently directs users to enter EPATS through e-Devlet and complete
filing interactively. This is evidence of absence from public
documentation, not proof that no private/partner interface exists.

The two surfaces are distinct:
- **EPATS:** human-authenticated electronic filing and case transactions.
- **ETEBS:** documented retrieval of official notifications.

Internal TÜRKPATENT integrations with other government/international
systems exist (e.g. EPATS verifies education info via a YÖK web service
and professional activity via a GİB web service), but an internal
institutional integration does not imply a public service-account API
for commercial software.

### 3.3 ETEBS — confirmed (technical document received 2026-08-07)

**Update:** The official ETEBS Web Servis Teknik Dokümanı (Version 1)
was received directly from the customer on 2026-08-07. The API is now
**confirmed and implemented** (spec 019, `app/etebs.py`).

The document specifies two REST endpoints:

1. **Get Daily Notifications** — `POST /service/TP/DAILY_NOTIFICATIONS?apikey=etebs`
   with `{"TOKEN": "..."}` body. Returns a list of tebliğ in the user's
   mailbox with: `EVRAK_NO`, `DOSYA_NO`, `DOSYA_TURU`, dates
   (`UYGULAMAYA_KONMA_TARIHI`, `BELGE_TARIHI`, `TEBLIG_TARIHI`),
   `BELGE_ACIKLAMASI`, `ILGILI_VEKIL`, `TEBELLUGEDEN`.

2. **Get Download Document** — `POST /service/TP/DOWNLOAD_DOCUMENT?apikey=etebs`
   with `{"TOKEN": "...", "DOCUMENT_NO": "..."}` body. Returns base64-
   encoded PDF parts (üst yazı + ekler) for a specific evrak.

Token: obtained manually from the ETEBS UI, valid 24 hours. Each call
requires the token. Error codes 001–006 are documented and mapped to
exceptions in the client.

**Still open** (not blocking implementation, but needed for production):
- whether tokens are user-specific or organisation-specific
- whether tokens can be refreshed automatically (e-Devlet automation)
- mailbox pagination and historical retrieval
- document integrity hashes
- request limits
- permitted commercial use (portal terms still apply — see §3.2)
- sandbox credentials
- service maintenance and versioning policy

**Important date-model implication:** an ETEBS document carries several
distinct dates — `BELGE_TARIHI` (document creation), `UYGULAMAYA_KONMA_TARIHI`
(mailbox deposit), `TEBLIG_TARIHI` (service date). PatentFlow stores all
three in `documents.extracted_data` and must **never assume that the API
retrieval time is the legally operative service date.**

### Implications for PatentFlow

- **Realistic Phase 5 scope:** pull daily tebligat via ETEBS web service
  and create matters/deadlines from them automatically — this is the
  highest-value, lowest-risk integration (read-only, mirrors the current
  "upload a letter" flow but without the upload).
- **Filing via EPATS is out of scope** until TÜRKPATENT gives written
  confirmation of an authorised integration route. Do not commit to
  submitting applications, filing responses, paying official fees,
  signing documents, submitting translations, or completing legal acts
  in EPATS. PatentFlow should describe itself as an **operations and
  deadline platform connected to official information**, not an electronic
  filing portal.
- **Do not build browser automation for EPATS** (second-pass finding).
  EPATS filing involves legally consequential actions, identity,
  representation, document submission, and fee payment. Browser
  automation would introduce: session-change breakage, UI text mistaken
  for filing receipts, partial uploads appearing successful, e-Devlet
  identity being personal not organisational, automated signing
  exceeding user authority, and no stable API contract or SLA. Safe
  near-term scope: prepare a filing package, validate fields, generate
  translations/forms for human review, display a checklist, hand off to
  EPATS, let the user upload the receipt afterward, reconcile receipt
  with intended filing.
- **TÜRKPATENT portal terms constrain commercial reuse and high-volume
  automated access** (second-pass finding). TÜRKPATENT states its portal
  information is supplied free for informational use and prohibits other
  sites from commercially making it available for payment. Its database
  terms say services are not intended as a wholesale-download source and
  that high-volume individual or automated access may be blocked without
  notice. This means scraping is **not merely a technical decision** —
  permission/licensing needs review. Even the fee-table ingestion route
  (§6) should receive legal and agency approval before being treated as a
  commercial production feed. The proposed use needs: (1) Turkish legal
  review of the portal terms, (2) clarification from TÜRKPATENT, (3)
  preferably written permission, an approved data feed, or a licensed
  interface.
- The daily-token model means the integration needs a credential store
  and a scheduled refresh job — architecturally compatible with the
  existing Procrastinate worker, but a new secret to manage.

### Questions to send TÜRKPATENT

The enquiry should specifically ask whether they provide:

- a machine-to-machine EPATS interface for registered patent firms;
- organisation or service accounts independent of a personal e-Devlet
  session;
- API-based document submission;
- electronic-signature or seal requirements;
- a sandbox or test environment;
- technical specifications, rate limits and support arrangements;
- legal acknowledgement or filing-receipt responses;
- permission for commercial docketing systems to integrate.

## 4. Marksoft integration

Marksoft is a Turkish IP management software (marka/patent/tasarım) with
an integrated accounting module, online + offline modes, and ~30 years
in market.

### 4.1 What exists

- **Marksoft has a public REST API** at `https://api.marksoft.com.tr/`,
  documented at <https://api.marksoft.com.tr/>.
- **Auth:** APIKEY, issued per-customer on request (free). Not
  self-serve — you contact Marksoft to get a key.
- **Scope of the public API:** the **Araştırma (research) module** —
  trademark search by name, holder, agent, gazette, class, etc. Returns
  application no, filing/registration dates, holder, agent, status,
  protection date.
- Example endpoint: `POST https://api.marksoft.com.tr/v1/research.php`
  with a JSON body (`apikey`, `type`, `query`, `columns`, `limit`,
  `next`, `order`, `desc`).

Source: Marksoft API Dokümantasyonu — <https://api.marksoft.com.tr/>

### 4.2 Correction: patent search/detail API exists (2026-08-06 audit)

The earlier reading that the public API is "trademark-research only"
was **wrong**. A follow-up audit of Marksoft's API documentation shows
the public API expressly includes **patent** operations, not just
trademark:

- `patent-search` — bibliographic and status fields
- `patent-detail` — owners, agents, inventors, priority details, and a
  list of recorded procedural actions

Returned fields include patent application and registration numbers;
national, PCT and EPC identifiers; filing and registration dates;
applicant, inventor and agent information; IPC classifications;
publication information; patent status; and recorded procedural events.

### 4.3 What the public API does NOT document

It is still an **Araştırma** (research) API. There is no documented
public operation for:

- creating or updating a Marksoft matter;
- retrieving a firm's private docket;
- retrieving calculated internal deadlines;
- reading client instructions;
- synchronising responsible attorneys;
- reading invoices or accounting records;
- writing payments or renewal instructions;
- accessing private documents;
- receiving webhooks;
- marking tasks complete.

So the corrected answer is: **Marksoft provides a public patent search
and patent-detail API, but not a documented practice-management or
docket-synchronisation API.**

### 4.4 Recommended integration strategy

**Stage 1 — Public-record enrichment.** Use the public API to:
resolve an application number, import bibliographic data, verify
applicant/representative/inventor records, retrieve current public
status, retrieve recorded procedural events, and detect discrepancies
between PatentFlow and public records. This considerably improves CSV
imports because PatentFlow would not need every public field to be in
the source spreadsheet.

**Stage 2 — Marksoft portfolio migration.** Continue using CSV or
another agreed export for: the firm's own matter IDs, clients, internal
statuses, calculated deadlines, assigned staff, billing references,
internal notes.

**Stage 3 — Private API, only if available.** Ask Marksoft whether it
offers enterprise endpoints for private matter records, deadlines and
reminders, documents, accounting, incremental changes, webhook
notifications, stable record identifiers, deletion/correction operations.

### Implications for PatentFlow

- **Phase 5 Marksoft connector** should start with the **public patent
  search/detail API** for bibliographic enrichment — it is more capable
  than originally assumed and works for patents, not just trademarks.
- **Patent matter/docket sync is still not available via public API.**
  Keep the ADR-003 CSV-import approach as the integration path for
  private docket data; revisit only if Marksoft offers private API
  access to the firm customer.
- `TODO.md` item "Confirm if focus is patent only or patent + trademark
  + design later" is now **less blocking** for the Marksoft connector —
  the public API covers patents regardless of that decision.
- **Patent matter sync** is **not available via public API**. Keep the
  ADR-003 CSV-import approach as the integration path; revisit only if
  Marksoft offers private API access to the firm customer.
- `TODO.md` item "Confirm if focus is patent only or patent + trademark
  + design later" is now **less blocking** for the Marksoft connector —
  the public API covers patents regardless of that decision.

## 4.5 Recommended Phase 5 integration order

Based on the resolved findings, the realistic integration order is:

1. **TÜRKPATENT fee-table ingestion** (§6) — structured HTML, stable fee
   codes, versioned pipeline with human approval before activation.
2. **Marksoft public patent enrichment** (§4.4 Stage 1) — bibliographic
   data, status, procedural events via the public patent search/detail
   API.
3. **Marksoft CSV portfolio import** (§4.4 Stage 2) — private docket data
   via export, since no public API exposes it.
4. **ETEBS notification retrieval** (§3) — daily tebligat pull, the
   highest-value read-only integration.
5. **Private Marksoft sync** (§4.4 Stage 3) — only if commercially
   available from Marksoft.
6. **EPATS filing integration** — only if formally authorised by
   TÜRKPATENT in writing (§3.2).

## 4.6 External AI as a compliance-gated subsystem

Treat the LLM feature as a compliance-gated subsystem, not a toggle:

```
External AI status:
- disabled
- metadata only
- redacted content allowed
- full content allowed

Required approvals before advancing a tier:
- role mapping completed
- Article 5/6 basis documented
- KVKK transfer safeguard executed (standard contract + 5-day notification)
- provider allowlist approved
- subprocessor list approved
- retention controls verified (Zero Data Retention, logging disabled)
- client notice approved
```

The safest MVP position is **metadata and locally redacted extracts
only**, with full-document transmission disabled by default. See §2.3
for the full minimum-acceptable configuration.

## 5. Open questions — status after 2026-08-06 audit

Four questions were originally open. The audit resolved three and
clarified the fourth; remaining work is legal sign-off, not research.

- [x] **Filing-side EPATS API:** no publicly documented m2m filing API
  found; public filing remains e-Devlet/EPATS based. A private/partner
  interface cannot be ruled out — see §3.2 and the questions-to-send list.
  Confidence: medium–high.
- [x] **Marksoft patent-module API:** a public patent search/detail API
  exists (more capable than originally assumed), but no public
  practice-management/docket API. See §4.2–4.4. Confidence: high.
- [x] **KVKK + external LLM:** it is a cross-border transfer; explicit
  consent is not automatically required — systematic use should rely on
  an Article 5/6 basis plus an appropriate safeguard such as a KVKK
  standard contract. See §2.3. Confidence: high on framework, medium on
  exact deployment.
- [x] **Official fee schedule source:** no documented official
  JSON/CSV API, but TÜRKPATENT publishes structured HTML tables with
  stable fee codes suitable for automated ingestion, checked against the
  annual Official Gazette tariff. See §6. Confidence: high.

### Remaining open (legal sign-off, not research)

- [ ] Turkish IP counsel validation of **edge-case** deadline rules
  before encoding in the fee/renewal rule engine — specifically:
  - EP validation conditional extension (§1.4.1)
  - annuity advance-payment treatment (§1.4.2)
  - exact restoration trigger (§1.4.3)
  - pre-2017 Decree-Law-551 annuity start (2nd year vs 3rd year)
  - surcharge base formula: 25% × `(total − statutory_charge)` (§1.6)

  **Not blocked:** the core annuity deadline rules (start year, due
  date formula, 6-month grace, 1.5× recovery fee) and the 2026 fee
  amounts (§1.2.1) are statute and published tariff — these are
  spec-ready now.

- [ ] Turkish privacy counsel approval of the LLM processing-activity
  map, controller/processor roles, and cross-border safeguard before
  sending unredacted client documents to an external LLM.
- [ ] Direct TÜRKPATENT contact on the questions-to-send list (§3.2).
- [x] Direct Marksoft contact on private/enterprise API availability
  (§4.4 Stage 3) — **partially resolved 2026-08-09:** Marksoft has a
  public read-only Research API (`api.marksoft.com.tr`) for
  TÜRKPATENT register search. Write-back endpoints still not exposed.
  See `docs/research/marksoft_bridge.md` for the full finding.

## 6. Official fee schedule (resolved 2026-08-06)

No documented TÜRKPATENT JSON, XML or CSV fee API was found. However, the
official website publishes fee information in **structured HTML tables**
with stable fee codes, descriptions, tax components, and total amounts.
For example, the patent table uses codes such as `01.01.01` (patent
application fee), `01.01.23` (third-year annual fee), `01.01.24`
(fourth-year annual fee), and subsequent annual-fee codes. The pages are
structured sufficiently for controlled automated extraction.

The legally authoritative annual tariff is published through the
Official Gazette. TÜRKPATENT states the 2026 tariff was published in the
fifth supplemental edition of the Official Gazette dated 31 December
2025 and took effect on 1 January 2026.

**"Updated every 1 January" is too narrow (second-pass finding).**
TÜRKPATENT also published a mid-year amendment to the 2025 tariff. That
amendment concerned trademarks, but it demonstrates the broader tariff
can change during the year. The correct system assumption is: **fee
schedules are normally annual but may be amended during the year.** The
effective date must be part of the record; do not assume every schedule
changes only on 1 January.

Source: TÜRKPATENT, 2025 tariff mid-year amendment —
<https://www.turkpatent.gov.tr/duyurular/turk-patent-ve-marka-kurumunca-2025-yilinda-uygulanacak-ucret-tarifesine-iliskin-tebligde-degisiklik-yapilmasina-dair-teblig-yayimlandi>

**Late-fee formula is component-based (second-pass finding).** The late
annual-fee amount is not simply `total × 1.25`. TÜRKPATENT expresses it
as `annual fee + 25% × (annual fee − statutory charge)`. The statutory
charge component is excluded from the 25% calculation. The
force-majeure formula similarly applies 50% to the amount after removing
the statutory charge. The annual-fee recovery amount is separately
listed as 1.5× the payable fee. The engine must therefore **store fee
components (base, VAT, statutory charge), not just the displayed total**,
and apply surcharges to the correct base.

Source: TÜRKPATENT, Patent İşlem Ücretleri —
<https://www.turkpatent.gov.tr/patent-islem-ucretleri>;
TÜRKPATENT, 2026 Ücret Tarifesi duyurusu —
<https://www.turkpatent.gov.tr/duyurular/2026-yilinda-uygulanacak-ucret-tarifesine-iliskin-teblig-resmi-gazetede-yayimlandi>

### Recommended fee-schedule architecture

Do not treat this as manual-entry-only. Build a versioned ingestion
pipeline:

1. Fetch the official TÜRKPATENT patent-fee page.
2. Parse each row by **fee code** — not by translated description.
3. Normalise decimal separators and tax components.
4. Save the complete source snapshot.
5. Calculate a hash for auditability.
6. Compare with the active schedule.
7. Produce a human-readable change report.
8. Require authorised approval before activating new amounts.
9. Check the tariff against the corresponding Official Gazette
   publication.
10. Retain every historical version — the fee payable may depend on the
    date of the transaction.

Recommended data structure:

```
fee_code
jurisdiction
procedure_type
description_tr
description_en
base_amount
vat_amount
statutory_charge
total_amount
calculation_formula       # e.g. "total + rate × (total − statutory_charge)"
currency
effective_from
effective_to
source_url
source_publication_date
source_snapshot_hash
retrieved_at
review_status
approved_by
approved_at
```

The system should fetch periodically, but a changed scrape must **never
automatically change a client-facing payable amount without review**.
Because of TÜRKPATENT's commercial-reuse and high-volume-access terms
(§3.2), even this low-volume ingestion route should receive legal and
agency approval before being treated as a commercial production feed.

## Sources

1. Turklegal — "Patent Prosecution in Türkiye: A Practical Overview"
   <https://turklegal.com.tr/en/insights/patent-prosecution-in-turkiye-process-strategy-and-key-legal-insights/>
2. Turklegal — "FAQs on Patent Renewals in Turkey"
   <https://turklegal.com.tr/en/faqs/patents/faqs-patents-renewals-annuities-in-turkey/>
3. KVKK — Law No. 6698 (English)
   <https://www.kvkk.gov.tr/Icerik/6649/Personal-Data-Protection-Law>
4. Advocateturkey — "KVKK Compliance for Law Firms"
   <https://advocateturkey.com/2026/04/30/kvkk-compliance-for-law-firms-and-professional-service-providers-in-turkey/>
5. Advocateturkey — "Personal Data Retention and Deletion Rules Under KVKK"
   <https://advocateturkey.com/2026/04/30/personal-data-retention-and-deletion-rules-under-kvkk/>
6. Xen Bilişim — "Data Security for Law Firms: Protecting Client Files Under KVKK"
   <https://www.xen.com.tr/en/blog/law-firms-data-security-client-files-kvkk/>
7. TÜRKPATENT — ETEBS Entegrasyon Teknik Doküman Kılavuzu (PDF)
   <https://webim.turkpatent.gov.tr/file/bd7f7bcb-c6e8-475e-b2b2-c5ada6774566>
8. Herdem — "Automatic Data Transfer Feature in European Patent
   Transactions Launched in EPATS"
   <https://herdemlaw.com/en-us/explore/automatic-data-transfer-feature-in-european-patent-transactions-launched-in-turkish-electronic-application-system-epats/>
9. Marksoft — API Dokümantasyonu <https://api.marksoft.com.tr/>
10. Marksoft — Modüller <https://www.marksoft.com.tr/modullerimiz.html>
11. WIPO PCT Applicant's Guide — Türkiye
    <https://pctlegal.wipo.int/eGuide/view-doc.xhtml?doc-code=TR&doc-lang=EN>
12. ICLG — Patents Laws and Regulations Report 2026 Turkey
    <https://iclg.com/practice-areas/patents-laws-and-regulations/turkey/>
13. EPO — National Law relating to EPC, IV. Translation requirements after
    grant, Türkiye <https://www.epo.org/en/legal/national-law/2024/iv/tr.html>
14. EPO — National Law relating to EPC, VI.A Payment of renewal fees,
    Türkiye <https://www.epo.org/en/legal/national-law/2024/via/tr.html>
15. KVKK — Yurt Dışına Aktarım
    <https://www.kvkk.gov.tr/Icerik/2053/Yurtdisina-Aktarim>
16. KVKK — Standart Sözleşmeler
    <https://www.kvkk.gov.tr/Icerik/7929/Standart-Sozlesmeler>
17. KVKK — Kamuoyu Duyurusu (Standart Sözleşmeler, July 2026)
    <https://www.kvkk.gov.tr/Icerik/8170/>
18. OpenRouter — Privacy Policy <https://openrouter.ai/privacy/>
19. OpenRouter — Zero Data Retention
    <https://openrouter.ai/docs/guides/features/zdr>
20. OpenRouter — Provider Logging / Data Retention Policies
    <https://openrouter.ai/docs/guides/privacy/provider-logging/>
21. TÜRKPATENT — Patent İşlem Ücretleri
    <https://www.turkpatent.gov.tr/patent-islem-ucretleri>
22. TÜRKPATENT — 2026 Ücret Tarifesi duyurusu
    <https://www.turkpatent.gov.tr/duyurular/2026-yilinda-uygulanacak-ucret-tarifesine-iliskin-teblig-resmi-gazetede-yayimlandi>
23. WIPO Lex — Law No. 6769 (Sınai Mülkiyet Kanunu), full text
    <https://wipolex-res.wipo.int/edocs/lexdocs/laws/tr/tr/tr173tr.html>
24. TÜRKPATENT — Kullanım Koşulları (portal terms)
    <https://www.turkpatent.gov.tr/kullanim-kosullari>
25. TÜRKPATENT — Patent yıllık ücreti otomatik bildirimler (Jan 2023)
    <https://www.turkpatent.gov.tr/tr/haberler/patent-yillik-ucreti-odeme-islemlerine-iliskin-otomatik-bildirimler-baslatildi>
26. TÜRKPATENT — 2025 Ücret Tarifesi mid-year amendment
    <https://www.turkpatent.gov.tr/duyurular/turk-patent-ve-marka-kurumunca-2025-yilinda-uygulanacak-ucret-tarifesine-iliskin-tebligde-degisiklik-yapilmasina-dair-teblig-yayimlandi>
27. OpenRouter — Data Processing Agreement
    <https://openrouter.ai/data-processing-agreement>
28. OpenRouter — Provider Routing / selection
    <https://openrouter.ai/docs/guides/routing/provider-selection>
29. OpenRouter — Data Collection controls
    <https://openrouter.ai/docs/guides/privacy/data-collection>
30. TÜRKPATENT — EPATS İşlem Videoları
    <https://www.turkpatent.gov.tr/epats-islem-videolari>
31. WIPO PCT Applicant's Guide — Türkiye (valid from 10 Apr 2026)
    <https://pctlegal.wipo.int/eGuide/view-doc.xhtml?doc-code=TR&doc-lang=EN>
