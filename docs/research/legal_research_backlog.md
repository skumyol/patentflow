# Legal / Domain Research Backlog

Research captured 2026-08-06 in
[`2026-08-turkish-patent-operations-research.md`](2026-08-turkish-patent-operations-research.md),
with implementation reference snippets in
[`2026-08-phase3-implementation-reference.py`](2026-08-phase3-implementation-reference.py).
Items marked `[web]` are answered from secondary sources. Items marked
`[audited]` were re-checked against primary sources (EPO national-law
tables, KVKK, TÜRKPATENT, Marksoft docs, WIPO Lex). Items marked
`[2nd-pass]` are from the deeper second audit and supersede earlier
readings where they conflict. **All deadline rules still require
validation with a qualified IP attorney before being encoded in the
Phase 3 deadline rule engine.**

## Patent workflow

- [ ] Confirm Turkish patent application required documents.
- [x] [web] Confirm patent/utility model key stages.
- [x] [audited] Confirm search request deadlines. — 12 months from filing (Art. 96); no reminder issued. A genuine silent statutory deadline.
- [x] [2nd-pass] Confirm examination request deadlines. — 3 months from **notification** of search report (Art. 98), not mere availability; 3 months to respond to OA; up to 3 OAs; grant-condition amendments 2 months.
- [x] [2nd-pass] Confirm annual fee rules. — 3rd year onward (Law 6769); 6-month grace + 25% surcharge on (total − statutory_charge), NOT on the whole total; recovery fee 1.5× payable. Advance payment for multiple years is NOT prohibited. **TÜRKPATENT DOES send annual-fee reminder emails** (since 27 Jan 2023) — do not claim "no reminders exist"; the search-request deadline remains genuinely silent.
- [x] [2nd-pass] Confirm restoration/further-processing rules. — Further processing: 2 months from **notification of the consequence** (Art. 107), NOT from the missed deadline. Re-establishment: 2 months from cause removal / max 1 year, due-care required. **Art. 107 excludes certain categories from further processing**, including annual-fee recovery (Art. 101) — need a `remedy_available` matrix, not a single remedy.
- [x] [2nd-pass] Confirm annual-fee lapse and recovery (Art. 101). — Lapse retroactive to due date; termination notification issued; recovery within 2 months of notification; **restored validity resumes from payment date** (not retroactive); **third-party acquired rights remain protected** during lapse.
- [x] [2nd-pass] Confirm restoration-trigger discrepancy. — Statute says 2 months from **termination notification date** (Art. 101); EPO table says 2 months from **publication of notice of lapse**. Must NOT choose one silently — needs attorney confirmation. `trigger_policy` must remain configurable.
- [x] [web] Confirm PCT national phase Türkiye rules. — 30 months (extendable to 33 with fees); translation within 2 months.
- [x] [audited] Confirm EP validation Türkiye workflow. — **Correction (§1.4.1): conditional 6-month extension exists** if publication fee + surcharge paid within the initial 3-month period; not "no extension" as originally read.
- [ ] Confirm opposition/objection terms relevant to patent matters.
- [x] [2nd-pass] Confirm use requirement / compulsory licensing (Art. 130). — 3 years from grant publication or 4 years from filing, whichever later. **Declaration is NOT a safe harbour** — does not automatically eliminate compulsory-licence exposure. Need risk-flag states, not a binary "filed/not-filed".

## Compliance

- [x] [web] KVKK data-processing basis. — Art. 4/5; explicit consent default, with exceptions.
- [x] [audited] Cross-border data transfer rules. — Art. 9 framework (eff. 1 Jun 2024): Art. 5/6 basis + adequacy decision OR appropriate safeguard (standard contract). No adequate countries designated yet; standard contracts are the practical safeguard. Explicit consent is for incidental transfers only, not a basis for persistent SaaS workflows. Signed standard contract must be notified to KVKK within 5 business days.
- [x] [2nd-pass] External LLM provider requirements. — OpenRouter = cross-border transfer even with EU routing. **OpenRouter's public DPA is structurally mismatched**: (1) no KVKK coverage, (2) assumes customer=controller not processor, (3) uses EU SCCs not Turkish standard contracts, (4) model providers excluded from subprocessor notice, (5) sensitive data excluded unless separately agreed. Need bespoke KVKK contract, not click-through DPA. MVP position: metadata + locally redacted extracts only. Green/amber/red document classification tiers defined in §2.3.
- [x] [web] Document retention. — Art. 4 storage limitation + Art. 7 deletion when purpose ends; must reconcile with statutory retention duties.
- [ ] Client consent and DPA needs. — PatentFlow as processor likely needs a DPA with each firm; VERBİS registration exempt for lawyers but not the processor. Role mapping (controller vs processor) depends on the data flow — see §2.3 Scenario A/B.
- [ ] Audit-log retention. — Not yet addressed; tied to retention policy.

## Official system

- [x] [2nd-pass] EPATS capabilities. — ETEBS has a REST web service for receiving tebligat; token valid 24h, daily refresh. **No public filing-side API found** (§3.2); filing remains e-Devlet/EPATS human-authenticated. **Do not build browser automation** (§3.2) — legally consequential actions, no stable contract. Safe scope: prepare package, validate, hand off to EPATS, reconcile receipt afterward.
- [x] [2nd-pass] TÜRKPATENT portal terms. — Portal info is free for informational use; prohibits commercial redistribution for payment; high-volume automated access may be blocked without notice. Scraping is NOT merely a technical decision — needs legal review, TÜRKPATENT clarification, preferably written permission/licensed interface. Even fee-table ingestion needs agency approval before commercial production use.
- [x] [2nd-pass] ETEBS provisional status. — ETEBS REST service is plausible but the official technical PDF could not be independently re-fetched. Treat as **provisional** until TÜRKPATENT confirms current spec version, methods, auth lifecycle, token refresh, org vs user tokens, pagination, integrity hashes, rate limits, sandbox, error codes. Never assume API retrieval time = legally operative service date.
- [ ] Public application status data.
- [x] [audited] API availability. — ETEBS tebligat API exists; **Marksoft public API includes patent search/detail (§4.2 correction), not just trademark**; no public practice-management/docket API.
- [x] [audited] Automation restrictions. — EPATS auth is e-Devlet human login; no confirmed m2m filing path. ETEBS token model is daily-refresh, human-account-tied.
- [x] [2nd-pass] Official fee update source. — No JSON/CSV API, but TÜRKPATENT publishes structured HTML tables with stable fee codes. **Mid-year amendments are possible** (2025 trademark tariff was amended mid-year) — do not assume only 01 Jan changes. Late-fee formula is component-based: `total + rate × (total − statutory_charge)`, NOT `total × 1.25`. Build versioned ingestion with human approval; store fee components not just totals.

## Product risk

- [ ] Disclaimers and legal review.
- [ ] AI output warnings.
- [ ] Professional responsibility constraints.

## Remaining open (legal sign-off, not research)

- [ ] Turkish IP counsel validation of all deadline rules before Phase 3 encoding — especially EP validation conditional extension (§1.4.1), annuity advance-payment (§1.4.2), restoration trigger discrepancy (§1.4.5), further-processing trigger (notification of consequence, not missed deadline), use-requirement declaration (not a safe harbour), remedy_available matrix (Art. 107 exclusions).
- [ ] Turkish privacy counsel approval of the LLM processing-activity map, controller/processor roles, cross-border safeguard, and OpenRouter bespoke contract (public DPA is mismatched) before sending unredacted client documents.
- [ ] Direct TÜRKPATENT contact on: the questions-to-send list (§3.2), ETEBS current technical spec (§3.3), portal-terms commercial-reuse permission for fee/bibliographic ingestion.
- [ ] Direct Marksoft contact on private/enterprise API availability (§4.4 Stage 3).
- [ ] Direct OpenRouter contact on bespoke KVKK standard contract (public DPA insufficient).
