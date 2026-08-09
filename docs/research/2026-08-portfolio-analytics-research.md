# Patent Portfolio Analytics Research (2026-08)

> **Status:** Research note — not a spec. Findings to inform a future
> portfolio-analytics feature spec for PatentFlow.
> **Captured:** 2026-08-10
> **Related:** [`2026-08-turkish-patent-operations-research.md`](2026-08-turkish-patent-operations-research.md),
> [`2026-08-epats-api-research.md`](2026-08-epats-api-research.md),
> [`2026-08-etebs-api-findings.md`](2026-08-etebs-api-findings.md),
> [`2026-08-mert-customer-feedback.md`](2026-08-mert-customer-feedback.md)

Web research captured 2026-08-10 against primary/authoritative sources
(vendor sites, TÜRKPATENT, WIPO PCT guide, open-source project repos).
Sources are cited inline. This is a **research note**, not a spec or legal
advice — every metric and fee rule below must still be validated with
target users (Turkish IP law firms) before being encoded in a feature spec.

---

## 1. What is patent portfolio analytics?

Patent portfolio analytics is the practice of turning raw IP docket/matter
data into quantitative metrics and visualizations that help IP law firms and
corporate IP departments make decisions about filing strategy, renewal
spend, competitive positioning, and client reporting. It spans two
complementary layers:

1. **Operational analytics** — what is in the portfolio right now, what is
   due, what does it cost, and what is at risk. This is the layer most
   relevant to PatentFlow's law-firm users.
2. **Strategic / competitive analytics** — patent strength scoring,
   technology landscaping, citation analysis, competitor benchmarking,
   whitespace analysis. This layer typically requires external patent
   databases (Derwent, PatSnap, Orbit) and is out of scope for an MVP.

### 1.1 Core metrics (operational layer)

| Metric | Definition | Why it matters |
|---|---|---|
| Portfolio composition by status | Count of matters in each lifecycle state (pending, examined, granted, refused, withdrawn, lapsed) | At-a-glance portfolio health; the most basic dashboard widget |
| Grant rate | Grants ÷ (Grants + Abandonments) for closed cases, by cohort/office | Drafting/prosecution quality proxy |
| Abandonment rate | Abandonments ÷ disposed cases | Identifies domains or counsel with high attrition |
| Time to grant | Median months from filing to grant, distribution P50/P75/P90 | Prosecution efficiency; client expectations |
| Office action intensity | Avg OAs per granted case | Cost-to-grant proxy |
| Cost per patent | Total prosecution + annuity spend ÷ granted assets | Budget benchmarking |
| Remaining term | Years until expiry (filing date + 20 yr, minus today) | Identifies assets nearing end of life |
| Aging analysis | Distribution of pending applications by pendency buckets | Flags stalled applications |
| Renewal cost projection | Forecast annuity spend over N years | Budget planning (see §4) |
| Geographic coverage | Count of jurisdictions per family / per client | Coverage gap analysis |
| Technology area breakdown | Distribution by IPC/CPC class or technology tag | Portfolio balance vs. business strategy |

Sources:
- Clair Insights metrics list — <https://clairvolex.com/products/clair-insights>
- Patent grant rate methodology (closed-case, cohort, P50/P75/P90) — <https://umbrex.com/resources/company-analysis/research-development/patent-grant-rate/>
- Juristat Portfolio Management Dashboard (examiner/class/tech-center tables, allowance rate, avg OAs, pendency) — <https://juristat.com/analytics/portfolio-management>
- Anaqua AQX reporting & analytics (40+ pre-built dashboards, annuity/renewal cost tracking) — <https://www.anaqua.com/aqx-corporate/reporting-analytics/>
- MaxVal Symphony reporting (72 default reports: filing trends, prosecution metrics, annuities, patent family cost, lifetime cost) — <https://www.maxval.com/symphony-for-patents/reporting/>

### 1.2 Strategic metrics (out of MVP scope, noted for context)

- **PatentStrength / PatentSight index** — proprietary composite scores
  combining 30+ predictive variables (forward citations, family size,
  geographic spread, etc.). Derwent PatentStrength
  (<https://clarivate.com/intellectual-property/derwent/patent-analytics/>),
  LexisNexis PatentSight
  (<https://www.lexisnexisip.com/solutions/patent-analytics-software/>).
- **Claim coverage ratio** — % of portfolio reading on current/planned
  products. Requires claim-to-product mapping, not available from docket
  data alone. Tradespace
  (<https://tradespace.io/insights/patent-portfolio-management-a-complete-guide/>).
- **Citation network analysis** — forward/backward citation graphs for
  valuation and licensing target identification.

---

## 2. Commercial tools

### 2.1 Comparison table

| Tool | Vendor | Target | Key analytics features | API | Pricing |
|---|---|---|---|---|---|
| **AQX (Corporate + Law Firm)** | Anaqua | Corporate + law firm | 40+ pre-built dashboards, IP financial management, cost forecasting (Global IP Estimator), AcclaimIP analytics integration, AI patent classifier | Yes — "AQX standard APIs" via Connectivity (40+ system connectors) | Enterprise (contact sales; not public) |
| **Derwent Patent Analytics** (ex-Innography) | Clarivate | Corporate + IP strategists | PatentStrength score (30 variables), AI tech-area classifier, competitive benchmarking, portfolio landscaping | Yes — data feeds & APIs for enterprise | Enterprise (contact sales) |
| **IPfolio** | Clarivate (Salesforce platform) | Corporate IP teams | Flexible dashboards, world map, patent/trademark families, inventor portal | Yes — Enterprise tier ($1,995/user/mo) includes "API for IT Integration" | IP Guru $195/mo, IP Team $585/mo, Enterprise $1,995/user/mo (billed annually); AppExchange lists starting at $20,000/yr |
| **Orbit Intelligence** | Questel | IP professionals, strategists | 40+ predefined charts, Sophia AI assistant, grant/examiner statistics, competitive landscaping, patent strength metrics | Yes — Questel Gateway API (REST, JSON, filing/renewal/fee management) | Subscription tiers: Essential / Advanced / Premium (contact sales) |
| **PatSnap Analytics** | PatSnap | R&D + IP teams | AI-powered search, patent mapping (bubble/heatmap/citation/timeline), workspace collaboration, risk monitoring | Yes — PatSnap Open Platform (REST APIs, usage-based pricing) | Standard / Advanced plans (contact sales); Open Platform self-serve usage-based |
| **DIAMS iQ** | Dennemeyer | Law firms + corporate | Live dashboards (KPIs, costs, status, competition), Excel export, read-only client portal, smart inbox | Yes (integrations) | Enterprise (contact sales) |
| **Symphony** | MaxVal | Corporate + law firms | 72 default reports, drag-and-drop dashboards, patent family/lifetime cost projection, Excel export, scheduled email subscriptions | Yes | Enterprise (contact sales) |
| **PatentRenewal.com** | PatentRenewal.com | Corporate IP | Renewal-focused: 10-year cost forecast, monthly/yearly cost category breakdown, smart filters, budget export | Yes (integration) | Per-asset renewal pricing (claims ≥30% savings vs. traditional) |
| **Prokurio** | Prokurio | Corporate IP / finance | Visual cost forecasting, scenario planning, custom fee schedules, multi-currency, fiscal-year alignment | Yes (imports from any IPMS) | Enterprise (contact sales) |
| **Clair Insights** | Clairvolex | Corporate + law firm | Renewal decision support, status/performance/cost metrics, abandonment analytics, outside-counsel performance | Yes | Enterprise (contact sales) |
| **Juristat** | Juristat | US law firms (USPTO-focused) | Business development dashboard, portfolio management (examiner/class/tech-center), allowance/abandonment metrics | Yes | Subscription (contact sales) |

Sources:
- Anaqua AQX portfolio management — <https://www.anaqua.com/aqx-corporate/ip-portfolio-management/>
- Anaqua AQX reporting & analytics — <https://www.anaqua.com/aqx-corporate/reporting-analytics/>
- Anaqua IP financial management (forecasting, Global IP Estimator) — <https://www.anaqua.com/aqx-corporate/ip-financial-management/>
- Clarivate Derwent Patent Analytics — <https://clarivate.com/intellectual-property/derwent/patent-analytics/>
- Clarivate IPfolio — <https://clarivate.com/intellectual-property/ip-management-software/ipfolio/>
- IPfolio pricing (Salesforce AppExchange) — <https://appexchange.salesforce.com/appxListingDetail?listingId=a0N300000059dzREAQ>
- IPfolio pricing (CrowdReviews) — <https://www.crowdreviews.com/ipfolio/pricing>
- Clarivate Forecast (AI cost forecasting) — <https://clarivate.com/intellectual-property/ip-management-software/forecast/>
- Questel Orbit Intelligence — <https://www.questel.com/patent/ip-intelligence-software/orbit-intelligence/>
- Questel Gateway API — <https://www.questel.com/patent/questel-gateway-api/>
- Questel Orbit subscription levels (PDF) — <https://podpiska.rcsi.science/storage/materials/Questel/Questel_Orbit_Intelligence_Levels.pdf>
- PatSnap Analytics — <https://www.patsnap.com/products/analytics/>
- PatSnap Open Platform — <https://open.patsnap.com/solutions/ip>
- Dennemeyer DIAMS iQ — <https://www.dennemeyer.com/ip-software/diams/>
- Dennemeyer DIAMS for law firms — <https://go.dennemeyer.com/software/law-firms/diams>
- MaxVal Symphony reporting — <https://www.maxval.com/symphony-for-patents/reporting/>
- MaxVal Symphony law firm analytics — <https://www.maxval.com/symphony-law-firm/patent-management/analytics/>
- PatentRenewal.com budget forecast hub — <https://www.patentrenewal.com/product/budget-forecast-hub>
- Prokurio financial planning — <https://www.prokurio.com/financial-planning-and-analysis-for-ip-owners/>
- Clair Insights — <https://clairvolex.com/products/clair-insights>
- Juristat portfolio management — <https://juristat.com/analytics/portfolio-management>
- Juristat business development — <https://www.juristat.com/analytics/business-development-dashboard>

### 2.2 Observations

- **Pricing is almost never public** for the enterprise IPMS platforms
  (Anaqua, Clarivate, Questel, Dennemeyer, MaxVal). IPfolio is the
  exception, with published per-seat pricing starting at $195/mo and an
  Enterprise tier at $1,995/user/mo that includes API access.
- **API availability is common** among the enterprise tools but typically
  gated to the highest subscription tier. Questel's Gateway API and
  PatSnap's Open Platform are the most explicitly documented REST APIs.
- **The market splits into two camps:** (a) full IPMS with embedded
  analytics (Anaqua, IPfolio, DIAMS, Symphony) and (b) standalone analytics
  / intelligence platforms that sit on top of global patent databases
  (Derwent, Orbit, PatSnap). PatentFlow is in camp (a) but currently lacks
  the analytics layer.
- **Renewal/annuity cost forecasting is a distinct product category**
  (PatentRenewal.com, Prokurio, Clarivate Forecast, Anaqua Global IP
  Estimator). This validates it as a high-value, standalone-sellable
  feature.

---

## 3. Open-source / free approaches

### 3.1 Open-source patent analytics toolkits

| Project | Language | What it does | Source |
|---|---|---|---|
| **Patent2Net (P2N v3)** | Python | Collects patent data from EPO OPS API, performs statistical analysis, generates visualizations (charts, network graphs, maps). Aimed at academics / small firms / developing countries. | <https://github.com/Patent2net/P2N-v3>, <https://docs.ip-tools.org/patent2net/> |
| **patentr** | R | Imports patent CSV/Excel from Sumobrain, Lens.org, Google Patents; cleans/deduplicates; exploratory plots (histogram, tile, facet); Shiny UI; exports PDF/PPTX. | <https://github.com/kamilien1/patentr/> |
| **patentsview (rOpenSci)** | R | R client to the USPTO PatentsView API. `search_pv()` returns disambiguated USPTO data. | <https://github.com/ropensci/patentsview/> |
| **IP Tools (ip-tools.org)** | Python + R | Suite of open-source modules: EPO OPS client (Python + R), USPTO PatFT client (`pypatent`), USPTO Open Data API client, PatentsView R client. | <https://ip-tools.org/> |

### 3.2 What can be built from patent data + standard BI tools

With PatentFlow's existing matter data exported to a standard BI tool
(Metabase, Superset, Grafana, or even Excel pivot tables), a firm can
produce:

- **Portfolio composition** — bar/pie chart of matters by status.
- **Filing trend** — line chart of filings per year.
- **Aging buckets** — histogram of pending application pendency.
- **Annuity calendar** — table/Gantt of upcoming renewal due dates.
- **Cost summary** — sum of annuity payments by year, by client.

The limitation: these require manual export and refresh, and they cannot
do real-time drill-down or per-client self-service. This is exactly the
gap a built-in analytics module in PatentFlow would close.

Sources:
- Patent2Net — <https://docs.ip-tools.org/patent2net/>
- patentr — <https://github.com/kamilien1/patentr/>
- patentsview — <https://github.com/ropensci/patentsview/>
- IP Tools — <https://ip-tools.org/>

---

## 4. Renewal / annuity cost forecasting (Turkish context)

### 4.1 The Turkish annuity regime (Law 6769)

- **Term:** 20 years from filing date.
- **Annuity start:** 3rd year from filing (Law 6769 applications, filed
  on/after 10 Jan 2017). Pre-2017 Decree-Law-551 applications: 2nd year.
- **Due date:** anniversary of filing date (month + day).
- **Grace period:** 6 months after due date, with a **25% surcharge** on
  `(total − statutory_charge)`. Recovery fee is **1.5×** the payable fee.
- **Fee escalation:** fees increase annually; TÜRKPATENT publishes new
  tariff in the Official Gazette each January. Official fees are also
  tiered — they rise progressively from year 3 to year 20.

### 4.2 2026 official fee schedule (TÜRKPATENT, TRY)

| Year | Official fee (TRY) | All-in (USD, via ip-river) |
|---|---|---|
| 3rd | 3,800 | 158 |
| 4th | 4,280 | 167 |
| 5th | 5,720 | 203 |
| 6th | 7,040 | 234 |
| 7th | 7,730 | 255 |
| 8th | 8,530 | 279 |
| 9th | 9,220 | 295 |
| 10th | 10,000 | 313 |
| 11th | 11,230 | 346 |
| 12th | 12,910 | 385 |
| 13th | 14,750 | 435 |
| 14th | 16,580 | 480 |
| 15th | 18,940 | 535 |
| 16th | ~21,000 | 580 |
| 17th–20th | rising to 26,650 (yr 20) | up to 720 |

Sources:
- TÜRKPATENT patent fees — <https://www.turkpatent.gov.tr/en/patent-islem-ucretleri>
- WIPO PCT Applicant's Guide Türkiye (Annex TR.I fees) — <https://pctlegal.wipo.int/eGuide/view-doc.xhtml?doc-code=TR&doc-lang=EN>
- ip-river fee schedule (all-in USD quotes) — <https://www.ip-river.com/post/patent-renewals-annuities-in-turkey-faqs-and-fee-schedule>
- Turklegal renewals FAQ — <https://turklegal.com.tr/en/faqs/patents/faqs-patents-renewals-annuities-in-turkey/>
- PatentFlow internal: [`2026-08-turkish-patent-operations-research.md`](2026-08-turkish-patent-operations-research.md) §1.2

### 4.3 How firms project future annuity costs

A portfolio-level annuity cost forecast requires:

1. **Per-matter inputs:** filing date, current legal status, annuity year
   already paid, jurisdiction (TR vs. EP validation vs. PCT national
   phase).
2. **Fee schedule:** the tiered official fee table (years 3–20), plus the
   firm's service fee markup, bank charges, and VAT.
3. **Assumptions:** fee inflation rate (TÜRKPATENT raises fees annually;
   historical ~20–30%/yr given TRY depreciation), survival/abandonment
   rate (what % of portfolio will be pruned before reaching year N),
   currency assumption (TRY vs. billing currency).
4. **Output:** a year-by-year projected annuity cost for the portfolio
   (and per client), typically 5–10 years forward, with a "what-if"
   scenario for pruning decisions.

Commercial tools that do this: Clarivate Forecast (AI-powered),
Anaqua Global IP Estimator, PatentRenewal.com (10-year forecast),
Prokurio (scenario planning). All treat this as a **high-value,
standalone-sellable** capability.

### 4.4 Is this high-value for Turkish IP law firms?

**Yes — likely the single highest-value analytics feature for PatentFlow's
target market.** Rationale:

- Turkish annuities escalate steeply (year 3: 3,800 TRY → year 20:
  26,650 TRY, a 7× increase). A 100-patent portfolio's year-15–20
  annuity burden is dramatically higher than its year-3–5 burden.
- TRY depreciation makes multi-year forecasting essential for clients
  billing in EUR/USD — firms need to model currency risk.
- Law firms must send clients annual annuity budget estimates; doing this
  manually in Excel across hundreds of matters is a known pain point
  (confirmed by the existence of dedicated tools like PatentRenewal.com
  and Prokurio).
- PatentFlow already has the core inputs (filing dates, annuity payment
  history, matter status) — the forecast is a computation layer on top
  of existing data, not a new data-acquisition effort.

Sources:
- Clarivate Forecast — <https://clarivate.com/intellectual-property/ip-management-software/forecast/>
- Anaqua IP financial management — <https://www.anaqua.com/aqx-corporate/ip-financial-management/>
- PatentRenewal.com budget forecast — <https://www.patentrenewal.com/product/budget-forecast-hub>
- Prokurio financial planning — <https://www.prokurio.com/financial-planning-and-analysis-for-ip-owners/>

---

## 5. Portfolio health metrics

"Health" metrics that make sense for a patent portfolio, grouped by theme:

### 5.1 Coverage & composition

| Metric | Formula | Interpretation |
|---|---|---|
| % patents in force | Granted & annuities current ÷ total portfolio | Core health indicator |
| % approaching renewal | Matters with annuity due within 90 days ÷ total | Operational risk flag |
| Geographic spread | Count of distinct jurisdictions per family | Coverage breadth |
| Technology diversity | Count of distinct IPC/CPC classes | Portfolio balance |
| Portfolio age distribution | Histogram of remaining term (years) | Identifies aging clusters |

### 5.2 Prosecution efficiency

| Metric | Formula | Interpretation |
|---|---|---|
| Grant rate (closed-case) | Grants ÷ (Grants + Abandonments) | Drafting/prosecution quality |
| Abandonment rate | Abandonments ÷ disposed cases | Attrition / quality signal |
| Time to grant | Median months filing→grant | Efficiency |
| OA intensity | Avg office actions per granted case | Cost-to-grant proxy |

### 5.3 Cost efficiency

| Metric | Formula | Interpretation |
|---|---|---|
| Cost per active patent | Total spend ÷ in-force count | Benchmark |
| Cost per grant | Prosecution spend ÷ grants | Filing strategy efficiency |
| Annuity burden ratio | Annual annuity spend ÷ total IP spend | Maintenance cost trend |

### 5.4 Risk

| Metric | Formula | Interpretation |
|---|---|---|
| % in grace period | Matters in 6-month grace ÷ total | Urgent action needed |
| Lapsed/expired count | Matters past term or unpaid annuity | Value leakage |
| Overdue actions | Deadlines past due ÷ total deadlines | Operational health |

Sources:
- Clair Insights (status, performance, cost metrics, abandonment rate, cost of prosecuting/maintaining) — <https://clairvolex.com/products/clair-insights>
- Tradespace portfolio management (coverage ratio, % disclosures→filings, pruning candidates) — <https://tradespace.io/insights/patent-portfolio-management-a-complete-guide/>
- Juristat (disposed volume, allowance rate, avg OAs, pendency, outcome mix) — <https://juristat.com/analytics/portfolio-management>
- Patent grant rate guide (closed-case, cohort, time-to-grant, OA intensity) — <https://umbrex.com/resources/company-analysis/research-development/patent-grant-rate/>

---

## 6. Client reporting

### 6.1 Do IP law firms need portfolio reports for clients?

**Yes — this is a universal pain point.** Every commercial IPMS targeting
law firms emphasizes client reporting as a core feature:

- **Dennemeyer DIAMS** offers a "read-only client portal" with live
  portfolio status, plus "professional correspondence templates, mass
  mailings & on-click invoice generator" — explicitly positioning the
  portal as reflecting "the professionalism of the law firm as a service
  provider."
- **Advancii** sells white-label reports: "Export professional reports
  with resilience scores, strategy scenarios, and your commentary — your
  brand, our technology." Annual portfolio reviews with interactive
  dashboards and year-over-year comparisons.
- **MaxVal Symphony** offers 72 default reports that can be "delivered to
  your inbox as a subscription on a specific day and time, or exported to
  Excel."
- **Anaqua AQX** provides "40+ pre-built dashboards" with the ability to
  "easily share vital intelligence."

### 6.2 Formats

| Format | Use case | Prevalence |
|---|---|---|
| **PDF dashboard/report** | Formal client deliverable, annual review, board presentation | Very common; white-label branding expected |
| **Excel export** | Client wants raw data for their own analysis | Universal; every tool offers this |
| **Interactive web dashboard (client portal)** | Real-time self-service, read-only | Growing; DIAMS, Advancii, IPfolio all offer this |
| **Scheduled email subscription** | Recurring status updates without manual effort | Common (Symphony, Anaqua) |

### 6.3 Assessment for PatentFlow

For Turkish IP law firms, the most immediately valuable client reporting
format is likely **PDF dashboards with the firm's branding** (for formal
annual/biannual client reviews) plus **Excel export** (for clients who
want raw data). A full read-only client portal is a larger build and can
be a Phase 2 differentiator.

Sources:
- Dennemeyer DIAMS iQ — <https://www.dennemeyer.com/ip-software/diams/>
- Dennemeyer DIAMS for law firms (client portal, read-only status, mass mailings) — <https://go.dennemeyer.com/software/law-firms/diams>
- Advancii portfolio management (white-label reports, annual reviews) — <https://advancii.com/use-cases/ip-attorneys/portfolio-management>
- MaxVal Symphony reporting (72 reports, scheduled subscriptions, Excel export) — <https://www.maxval.com/symphony-for-patents/reporting/>
- Anaqua AQX reporting & analytics — <https://www.anaqua.com/aqx-corporate/reporting-analytics/>

---

## 7. Turkish market specifics

### 7.1 TÜRKPATENT status tracking

- **EPATS** (Elektronik Patent Sistem) is TÜRKPATENT's electronic filing
  and case-management system. It includes "DOSYALARIM" (My Files) for
  research, status viewing, exporting search results, and performing
  actions. Email/SMS notifications are sent after operations complete.
- PatentFlow already has EPATS API research documented in
  [`2026-08-epats-api-research.md`](2026-08-epats-api-research.md).
- **Automatic Patent Tracking System** is also available via e-Devlet
  (turkiye.gov.tr) — <https://www.turkiye.gov.tr/turk-patent-otomatik-patent-takip-sistemi-8826>
- For portfolio analytics, the key need is **syncing legal status from
  EPATS** into PatentFlow's matter records so that the analytics layer
  has accurate, current status (pending / examined / granted / refused /
  withdrawn / lapsed). Without this, portfolio composition charts are
  only as good as the last manual status update.

### 7.2 ETEBS integration

- **ETEBS** (Elektronik Tebligat Sistem) is TÜRKPATENT's electronic
  notification system. It has a REST API (documented in
  [`2026-08-etebs-api-findings.md`](2026-08-etebs-api-findings.md))
  that returns daily notifications — these are the official
  communications (office actions, grant decisions, refusal decisions)
  that drive status changes.
- For analytics, ETEBS integration matters because **status change
  timestamps** feed the prosecution-efficiency metrics (time to grant,
  OA intensity, time to first action). Without ETEBS, these metrics
  require manual entry of notification dates.

### 7.3 Annuity tracking across the 20-year term

- The 20-year term with tiered annuities (years 3–20) creates a
  long-tail cost curve that is steeper than most jurisdictions (7×
  increase from year 3 to year 20).
- Turkish firms managing portfolios for domestic clients need to project
  this curve in **TRY** (for the official fee) and often in **EUR/USD**
  (for client billing), requiring currency assumption modeling.
- Firms managing EP validations in Türkiye need to track the EP grant →
  TR validation → TR annuity transition (different annuity start rules
  for pre/post-2017 filings).
- **No commercial tool we surveyed is Turkey-specific.** The global
  tools (Anaqua, Clarivate, Questel) cover Turkey as one jurisdiction
  among 170+, but none have native TÜRKPATENT/EPATS/ETEBS integration
  or Turkish-language UI. This is PatentFlow's competitive moat.

Sources:
- TÜRKPATENT EPATS — <https://epats.turkpatent.gov.tr/run/TP/EDEVLET/giris>
- TÜRKPATENT patent & utility model (research & file tracking) — <https://www.turkpatent.gov.tr/patent-ve-faydali-model>
- ETEBS integration technical document — <https://webim.turkpatent.gov.tr/file/bd7f7bcb-c6e8-475e-b2b2-c5ada6774566?download=>
- e-Devlet automatic patent tracking — <https://www.turkiye.gov.tr/turk-patent-otomatik-patent-takip-sistemi-8826>
- PatentFlow internal: [`2026-08-epats-api-research.md`](2026-08-epats-api-research.md), [`2026-08-etebs-api-findings.md`](2026-08-etebs-api-findings.md)

---

## 8. Data sources — what PatentFlow has vs. what's missing

### 8.1 What PatentFlow currently has (per task brief)

- Matters (with filing dates)
- Deadlines
- Annuity payments
- Documents
- Audit trail

### 8.2 What's needed for portfolio analytics

| Data element | Needed for | In PatentFlow? | Gap |
|---|---|---|---|
| Filing date | Aging, remaining term, annuity year calc | **Yes** | — |
| Legal status (current) | Composition by status, % in force | **Partial** (matter status field exists, but may not be synced from EPATS) | Sync from EPATS API |
| Grant date | Time to grant, remaining term (from grant) | **Likely missing** | Add field; populate from EPATS/ETEBS |
| Abandonment/withdrawal date | Abandonment rate, disposed-case calc | **Likely missing** | Add field; populate from EPATS/ETEBS |
| Annuity payment history | Cost per patent, annuity burden, forecast actuals | **Yes** | — |
| Annuity year paid (current) | Forecast next-due year | **Derivable** from payment history | Computed field |
| Jurisdiction / country | Geographic coverage | **Likely yes** (matter type field) | Confirm field structure |
| IPC/CPC classification | Technology area breakdown | **Likely missing** | Add field; populate from EPATS or EPO OPS |
| Client/entity linkage | Per-client reporting | **Yes** (firm_id + client relationship) | — |
| Official fee schedule (current) | Cost forecast | **Partial** (fee engine from Phase 3) | Ensure fee table is queryable for forecast |
| Fee inflation assumption | Multi-year forecast | **No** | Config parameter (manual input) |
| Currency rates | TRY→EUR/USD forecast | **No** | Daily rate feed or manual input |
| Examiner / art unit | Prosecution analytics (OA intensity, allowance rate) | **Likely missing** | Low priority for Turkish context (TÜRKPATENT examiner data less accessible than USPTO) |
| Forward/backward citations | Patent strength, strategic analytics | **No** | Out of MVP scope; requires EPO OPS or Derwent |
| Claim text | Coverage ratio, strategic analytics | **No** | Out of MVP scope |

### 8.3 Summary

**PatentFlow can build a meaningful operational analytics layer with its
existing data plus three additions:**

1. **Legal status sync from EPATS** (already researched — see EPATS API
   findings doc).
2. **Grant date and abandonment date fields** (populated from EPATS/ETEBS
   notifications).
3. **IPC/CPC classification field** (populated from EPATS or EPO OPS API).

Strategic analytics (patent strength, citation analysis, competitive
landscaping) require external patent databases and are out of MVP scope.

---

## 9. Visualization approaches

### 9.1 Standard chart types for patent portfolio analytics

| Chart type | Use case | Data needed |
|---|---|---|
| **Bar chart (horizontal/vertical)** | Portfolio composition by status, by jurisdiction, by technology area | Status, country, IPC |
| **Pie / donut chart** | Composition share (e.g., % granted vs. pending vs. lapsed) | Status |
| **Line chart** | Filing trends over time, grant rate by cohort, cost trend over years | Filing date, grant date, cost |
| **Stacked bar** | Composition over time (e.g., status mix per filing year) | Filing date + status |
| **Heatmap** | Geographic coverage (country × year, or country × technology) | Country, filing date, IPC |
| **Geographic / choropleth map** | Portfolio spread across jurisdictions | Country |
| **Gantt chart** | Portfolio timeline — filing → pendency → grant → expiry per matter | Filing date, grant date, expiry date |
| **Histogram** | Aging analysis (pendency distribution), remaining-term distribution | Filing date, grant date |
| **Bubble chart** | Technology landscaping (assignee × technology × volume) | Assignee, IPC — strategic, out of MVP |
| **Treemap** | Technology area hierarchy (IPC subclass → group) | IPC |
| **Citation network graph** | Forward/backward citation relationships | Citations — strategic, out of MVP |

### 9.2 Recommended chart library for PatentFlow frontend

PatentFlow's frontend is React. Standard choices for these chart types:

- **Recharts** or **Nivo** — bar, pie, line, stacked bar, heatmap
  (Nivo has excellent heatmap support).
- **React-Leaflet** or **react-simple-maps** — choropleth geographic
  coverage map.
- **Frappe Gantt** or **DHTMLX Gantt** — Gantt chart for portfolio
  timeline (if this visualization is prioritized).

Sources:
- PatSnap patent mapping guide (bubble, heatmap, citation network, timeline) — <https://www.patsnap.com/resources/blog/articles/patent-mapping-guide-2025-2/>
- EPO/Questel analysis training (chart types: bar, pie, bubble, heatmap, treemap, concept wheel, geographical map) — <https://patenty.bg.agh.edu.pl/prezentacje/ANALYSIS%20training%20Krakow_2017.pdf>
- Gevers patent landscaping (top assignees vs. legal status, timeline, geographical coverage) — <https://gevers.eu/blog/patent-landscaping-a-full-picture-of-patents/>
- Triangle IP family tree (Gantt chart view for portfolio lifecycle) — <https://help.triangleip.com/knowledge-base/how-to-understand-patent-families-using-the-tip-tools-family-tree/>
- AcclaimIP charting types (20 chart types) — <https://help.acclaimip.com/m/acclaimip_help/l/1977194-charting-types-explained>

---

## 10. Recommendation for PatentFlow

### 10.1 What to build first (Phase 1 — operational analytics MVP)

Based on the research, the highest-value, lowest-effort features for
Turkish IP law firms are:

1. **Portfolio composition dashboard** (bar/pie by status, by client,
   by jurisdiction). Uses existing matter data. Effort: low. Value:
   immediate visibility for firm internal use and client reports.

2. **Annuity cost forecast** (5–10 year projection per client, with
   fee-inflation and currency assumptions). Uses existing filing dates
   + annuity payment history + Phase 3 fee engine. Effort: medium
   (computation + assumption UI). Value: **highest** — this is the
   standalone-sellable feature that competitors charge premium for.

3. **Renewal calendar / upcoming deadlines view** (table + timeline of
   next 12 months of annuity due dates, grouped by client). Uses
   existing deadline data. Effort: low. Value: high (operational).

4. **Aging analysis** (histogram of pending applications by pendency
   bucket). Uses existing filing dates + status. Effort: low. Value:
   medium.

5. **Client report export** (PDF with firm branding, containing the
   above charts + a cost forecast table). Effort: medium (PDF
   generation). Value: high — directly addresses the client-reporting
   pain point.

### 10.2 What to build second (Phase 2 — data enrichment + interactivity)

6. **EPATS status sync** — automated legal status updates to feed
   accurate composition and grant/abandonment metrics. Depends on EPATS
   API integration (already researched).

7. **Grant rate / abandonment rate / time-to-grant metrics** — requires
   grant dates and abandonment dates (from EPATS/ETEBS sync).

8. **Geographic coverage map** (choropleth) — requires confirming
   jurisdiction field structure on matters; useful for firms managing
   EP validations + TR national filings.

9. **Interactive client portal** (read-only web dashboard per client) —
   larger build; differentiator vs. competitors who charge enterprise
   pricing for this.

### 10.3 What NOT to build (out of scope for now)

- Patent strength scoring (requires citation data + proprietary models).
- Competitive landscaping / whitespace analysis (requires global patent
  database access — Derwent/PatSnap/Orbit).
- Claim-to-product coverage mapping (requires claim text + product
  taxonomy).
- AI-powered patent classification / summarization (requires LLM
  infrastructure + full-text patent data).

### 10.4 Competitive positioning

PatentFlow's moat in the Turkish market is **native TÜRKPATENT/EPATS/ETEBS
integration + Turkish-language UI + local annuity fee engine + KVKK
compliance**. No global competitor offers this. The analytics layer should
lean into this moat: a Turkish annuity cost forecast that accounts for
TRY fee inflation, the 25% grace-period surcharge formula, and the
pre/post-2017 annuity start rules is something no global tool does
out-of-the-box.

---

## 11. Open questions

1. **Fee inflation modeling:** How do Turkish firms currently model
   TÜRKPATENT fee increases in their multi-year forecasts? Do they use a
   flat % assumption, or do they track historical Official Gazette
   tariff changes? Need to ask target users (see
   [`2026-08-mert-customer-feedback.md`](2026-08-mert-customer-feedback.md)).

2. **Currency assumptions:** Do PatentFlow's target firms bill clients in
   TRY, EUR, or USD for annuities? This determines whether the forecast
   needs a live FX rate feed or a manual rate input.

3. **Client reporting cadence:** Do Turkish IP law firms send portfolio
   reports annually, biannually, or quarterly? Is there a standard
   format/template they currently use (even if manual)?

4. **IPC/CPC data availability:** Does EPATS API return IPC/CPC
   classification data for filed/granted patents? If not, is EPO OPS the
   right fallback for enriching PatentFlow matters with classification
   data?

5. **Examiner data:** Does TÜRKPATENT/EPATS expose examiner identity and
   office action history? This determines whether prosecution-efficiency
   metrics (OA intensity, allowance rate by examiner) are feasible for
   the Turkish context, or whether those metrics are USPTO-specific.

6. **Pruning/abandonment decision support:** Do Turkish firms want a
   "pruning recommendation" feature (flag patents with no commercial
   relevance for abandonment to save annuity costs)? This is offered by
   Clair Insights and Tradespace but requires business-context data
   (product mapping) that PatentFlow doesn't have.

7. **Multi-jurisdiction scope:** Do PatentFlow's target firms manage
   only Turkish patents, or also EP validations in Türkiye, or full
   international portfolios? This determines whether the geographic
   coverage map and cost forecast need to handle non-TR jurisdictions
   (with different annuity regimes).

8. **Pricing model for analytics module:** Should portfolio analytics be
   included in the core PatentFlow subscription, or sold as a premium
   add-on module (matching how Anaqua/Clarivate gate analytics to higher
   tiers)?

9. **White-label branding depth:** For client PDF reports, how much
   customization do firms need — just logo + firm name, or full color
   scheme / template control?

10. **Real-time vs. batch:** Should the analytics dashboard be real-time
    (computed on every page load) or batch-computed (nightly refresh)?
    This affects backend architecture (materialized views vs. live
    queries).
