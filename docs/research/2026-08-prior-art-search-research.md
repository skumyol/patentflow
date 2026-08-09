# Prior-art search APIs and semantic-search tooling — research for PatentFlow

Status: Research
Captured: 2026-08-09
Related: `prior_art_search.md` (FEAT-INTEL-001),
`2026-08-epats-api-research.md`, `2026-08-etebs-api-findings.md`,
`legal_research_backlog.md`

Findings from official API documentation, pricing pages, and developer
portals on what patent search / prior-art data sources are available
programmatically in 2026, and what vector-store / embedding tooling
exists for building a semantic prior-art search assistant. The focus is
on coverage of Turkish (TÜRKPATENT), European (EPO/EP), and US patents,
with WIPO/PCT as a secondary concern. This feeds the deferred
FEAT-INTEL-001 prior-art search assistant and the vector-store decision
flagged in `prior_art_search.md`.

## Status summary

| # | Question | Verdict |
|---|---|---|
| 1 | TÜRKPATENT public search API? | **No official/documented API.** The search portal (`search.turkpatent.gov.tr` / `turkpatent.gov.tr/arastirma-yap`) is backed by an internal JSON endpoint (`/api/research`) protected by reCAPTCHA v3. No published REST/SOAP contract; reverse-engineering it is fragile and likely violates ToS. |
| 2 | EPO OPS API? | **Yes — free, REST, OAuth2.** Bibliographic (80+ countries, same as Espacenet/DOCDB), full-text (EP + 28 European authorities + WO + CA), family, INPADOC legal status, citations, images. 4 GB/week free threshold; EUR 2 800/year for unlimited within fair-use. The strongest free option for EP + worldwide coverage. |
| 3 | Google Patents API? | **No official API.** An undocumented XHR endpoint exists but is protected by BotGuard + reCAPTCHA and carries legal risk (Google v. SerpAPI lawsuit, Dec 2025). The sanctioned path is the **BigQuery public dataset** (`patents-public-data.patents.publications`, 166M+ publications, CC BY 4.0, 1 TB/month free). |
| 4 | WIPO PATENTSCOPE API? | **Yes, but primarily for IP Offices.** SOAP web services (since 2008) + REST ePCT web services. PCT applications 1978–present. Paid subscription required for webservice access; not self-serve for a SaaS product. |
| 5 | Lens.org API? | **Yes — REST API, 163M+ patents, 100+ countries.** Trial access (14 days, non-commercial only). Custom/paid plan required for commercial SaaS use. 120+ search fields, family grouping, citation linking to scholarly works. |
| 6 | Other free APIs? | **USPTO Open Data Portal** (replaced PatentsView, Mar 2026; free API key via USPTO.gov + ID.me verification). US-only. PatentsView PatentSearch API is being sunset. No free API covers Turkish patents specifically. |
| 7 | Vector stores / embeddings? | **pgvector** (Postgres, simplest for MVP) and **Qdrant** (production scale, used by &AI for 250B+ tokens). Pre-built patent embeddings exist (PaECTER, patembed, SPECTER2 FAISS index) but are US/EP-focused. Multilingual models: **BGE-M3** (100+ languages, 8192 tokens), **multilingual-e5** (100 languages), **turkish-e5-large** (Turkish-finetuned). No pre-built Turkish patent embedding corpus exists. |
| 8 | Commercial platforms with APIs? | **PatSnap Open Platform** (credit-based, 210M+ patents, 170+ authorities, free 10K-credit starter tier — best for MVP experimentation). **Clarivate Derwent** (enterprise, 65M+ enriched inventions, API approval process). **IFI Claims** (REST, 180M+ records, 100+ countries, subscription with no volume limits). **Questel** (Gateway API, enterprise, Orbit Intelligence 110+ authorities). All require sales contact except PatSnap. |

**Bottom line:** For an MVP prior-art search feature, the realistic
stack is: (1) **EPO OPS** for EP + worldwide bibliographic/family/legal
data (free, well-documented), (2) **USPTO ODP** for US patent data
(free, requires API key), (3) **Google BigQuery public dataset** for
bulk corpus building / embedding generation (free 1 TB/month), and (4)
**pgvector + BGE-M3 or turkish-e5-large** for semantic search. Turkish
patent data has no free API — the TÜRKPATENT search portal's internal
endpoint is the only programmatic path, and it is undocumented and
captcha-protected. PatSnap Open Platform is the most accessible
commercial option if budget allows and TR coverage is needed from a
single provider.

## API comparison table

| API | Coverage | Cost | Rate limits | API type | Auth | TR patents? |
|---|---|---|---|---|---|---|
| **EPO OPS** | 80+ countries biblio (DOCDB); full-text for EP, WO, CA + 27 European authorities; INPADOC legal status (50+ authorities); family; citations | Free up to 4 GB/week; EUR 2 800/year above | ~10 searches/min/IP; 1 req/sec for family; 1 Mbit/s bulk robot | REST (XML/JSON) | OAuth2 (consumer key + secret) | Yes — bibliographic only (DOCDB covers TR); no TR full-text |
| **Google BigQuery patents** | 166M+ publications, 17+ countries full-text (US claims/description), worldwide biblio, English translations of titles/abstracts | Free 1 TB/month queries; then BigQuery pricing | BigQuery quotas | SQL (BigQuery) | GCP service account | Yes — bibliographic (TR in country_code); no TR full-text |
| **Google Patents XHR** (unofficial) | 120M+ publications, 100+ patent offices | Free (no key) | Undocumented; BotGuard blocks automated access | REST (JSON, undocumented) | None | Yes |
| **WIPO PATENTSCOPE** | PCT applications 1978–present; bibliographic, documents, IASR | Paid subscription (webservice access); price on request | Undocumented | SOAP (legacy) + REST (ePCT) | Username/password (office-issued) | No (PCT only) |
| **Lens.org** | 163M+ patent records, 100+ countries, 70.9M families; scholarly citation linkage | Trial: 14 days, non-commercial. Custom: paid, price on request | Undocumented (plan-based) | REST (JSON) | API token | Yes |
| **USPTO ODP** | US patents (grants 1976+, applications 2001+); PTAB, office actions, assignments, bulk data | Free | Undocumented (key-based) | REST (JSON) | API key (X-API-Key header) | No |
| **PatSnap Open Platform** | 210M+ patents, 170+ authorities; 216M+ scientific papers; life sciences data | Free starter (10K credits, 90 days); Pro from $100; Enterprise custom | Starter: basic; Pro: 60 QPM; Enterprise: 120+ QPM | REST (JSON) + MCP servers | API key | Yes |
| **Clarivate Derwent** | 65M+ enriched inventions (DWPI), citations (DPCI), GENESEQ, full text, PDFs | Enterprise (price on request); free trial available | Undocumented | REST (XML/JSON) | API key (approval process) | Yes |
| **IFI Claims** | 180M+ records, 100+ countries; DOCDB biblio + INPADOC legal status + national full-text; normalized assignees; expiry dates | Subscription (no volume limits); free trial | No volume limits (subscription) | REST (XML/Solr) | API key / credentials | Yes — bibliographic (DOCDB covers TR) |
| **Questel Gateway** | 110+ patent authorities; full-text of 72; legal status, citations | Enterprise (price on request) | Undocumented | REST | API key (sales-issued) | Yes |
| **TÜRKPATENT search** (unofficial) | Turkish patents, trademarks, designs only | Free (no key) | Undocumented; reCAPTCHA v3 enforced | REST (JSON, undocumented) | reCAPTCHA v3 token | Yes (TR only) |

## 1. TÜRKPATENT search API

TÜRKPATENT does **not** offer a publicly documented search API. The
official search portal at `https://search.turkpatent.gov.tr` (and the
newer `https://www.turkpatent.gov.tr/arastirma-yap`) is a web
application that provides trademark, patent, and industrial design
search across TÜRKPATENT's own database.

### What the portal offers (UI)

From the official patent page
(https://www.turkpatent.gov.tr/patent-ve-faydali-model):

- Search TÜRKPATENT's registered patents and utility models
- File tracking (dosya takibi)
- Links to EPO (Espacenet), WIPO (PATENTSCOPE), and USPTO search sites
  for international searches

Search fields observed for patents: title, abstract (Turkish), invention
owner, application owner, application number, EPC application number,
PCT application number, IPC class, CPC class, priority number, attorney,
bulletin date range.

### The internal endpoint (undocumented)

The search portal is backed by an internal JSON API at:

```
POST https://www.turkpatent.gov.tr/api/research
Content-Type: application/json
```

The request body includes a `type` field (`trademark`, `patent`,
`design`, `trademark-file`, `patent-file`, etc.), a `params` object,
pagination (`next`, `limit`), and a `token` field containing a
**reCAPTCHA v3** token (site key
`6LcsCTYhAAAAAJBX4xh-BMzLJfwxfhri7KJPAxn3`, action `research_form`).
The server validates the reCAPTCHA score and returns
`INVALID_CREDENTIALS` (HTTP 500) if the score is too low.

This was reverse-engineered by the `markapatent-mcp` project
(https://github.com/saidsurucu/markapatent-mcp), which uses a
third-party captcha-solving service (CapSolver) to obtain reCAPTCHA
tokens and then calls the internal API. A remote MCP endpoint is
published at `https://markapatent-mcp.fastmcp.app/mcp`.

### Assessment for PatentFlow

- **No official API contract.** The endpoint is undocumented and can
  change without notice.
- **reCAPTCHA v3 is a deliberate automation barrier.** Using a
  captcha-solving service to access it is fragile, costly per-request,
  and likely violates TÜRKPATENT's terms of use (the same terms that
  allow blocking automated access — see the EPATS research note §4 on
  browser-automation risk).
- **Not suitable as a production data source for a SaaS product.**
  Reliability and legal risk are too high.
- **For MVP:** Do not integrate. Turkish patent search should be a
  manual step (user searches on the TÜRKPATENT portal, pastes results)
  or sourced via EPO OPS (which includes TR bibliographic data via
  DOCDB) / a commercial provider (PatSnap, IFI Claims).

Sources:
- TÜRKPATENT search portal: https://search.turkpatent.gov.tr
- TÜRKPATENT research page: https://www.turkpatent.gov.tr/arastirma-yap
- TÜRKPATENT patent page: https://www.turkpatent.gov.tr/patent-ve-faydali-model
- markapatent-mcp (reverse-engineered API): https://github.com/saidsurucu/markapatent-mcp
- markapatent-mcp core.py (endpoint details): https://raw.githubusercontent.com/saidsurucu/markapatent-mcp/main/core.py

## 2. EPO Open Patent Services (OPS)

The EPO's OPS is a RESTful web service providing access to the EPO's
raw patent data — the same data behind Espacenet and the European
Patent Register. It is the most comprehensive free patent data API
available.

### What it covers

From the official OPS page
(https://www.epo.org/en/searching-for-patents/data/web-services/ops)
and coverage FAQ
(https://www.epo.org/en/service-support/faq/searching-patents/open-patent-services/coverage):

- **Bibliographic data** — same coverage as Espacenet/DOCDB: 80+
  countries. This includes Turkish patents (TR is in DOCDB).
- **Full-text** — descriptions and claims for documents published by
  the following authorities (per the EPO FAQ at
  https://www.epo.org/en/service-support/faq/searching-patents/open-patent-services/coverage/what-coverage-full-text):
  **EP, WO, AT, BE, BG, CA, CH, CY, CZ, DK, EE, ES, FR, GB, GR, HR,
  IE, IT, LT, LU, MC, MD, ME, NO, PL, PT, RO, RS, SE, SK**.
  Notably, **TR, US, JP, CN, KR full-text is NOT available via OPS**.
  US full-text must be sourced from USPTO ODP or BigQuery.
- **Family data** — simple family (same priorities) and extended family
  (shared priority, directly or indirectly).
- **Legal status** — INPADOC worldwide legal event data (50+ patent
  authorities).
- **Citations** — retrievable via the Published Data service using CQL
  queries.
- **Images** — inquiry and retrieval (TIFF format).
- **CPC classifications** — schema, statistics, mapping.
- **EPO Register** — biblio, events, procedural steps, unitary patent.

### Authentication

OAuth2 with consumer key + consumer secret. Register at the EPO
Developer Portal (https://developers.epo.org/user/register), create an
app under "My Apps", and obtain credentials. Tokens expire every 20
minutes (refresh as needed). The `patent-dev/epo-ops` Go client
(https://github.com/patent-dev/epo-ops) documents the flow and handles
automatic token refresh.

### Rate limits and pricing

From the fair use charter
(https://www.epo.org/en/service-support/faq/searching-patents/open-patent-services/general-information/are-there-any)
and terms
(https://www.epo.org/en/service-support/ordering/terms-and-conditions/ops-terms-and-conditions):

| User type | Volume | Cost |
|---|---|---|
| Non-paying (registered) | Up to 4 GB/week | Free |
| Paying | Above 4 GB/week | EUR 2 800/year |

- **Rate limits:** ~10 searches per minute per IP address; 1 request
  per second for family-related actions; bulk robot traffic capped at
  1 Mbit/second. Limits may vary by operational circumstances.
- **Dynamic fair use monitoring:** HTTP headers in each response
  provide feedback on usage. Disruptive users can be blocked.
- **Week definition:** Monday 00:00 GMT to Sunday 24:00 GMT.

### API endpoints (v3.2)

Base URL: `https://ops.epo.org/3.2/rest-services`

Key services:
- `published-data/search` — CQL search across published data
- `published-data/publication/{epodoc}/{number}/biblio` — bibliographic
  data by publication number
- `published-data/publication/{epodoc}/{number}/fulltext` — full-text
  (claims, description)
- `family/publication/{docdb}/{number}/biblio` — family with biblio
- `legal-status/{epodoc}/{number}` — INPADOC legal status
- `published-data/images/{epodoc}/{number}` — image retrieval

Full reference: OPS v3.2 documentation v1.3.20
(https://link.epo.org/web/searching-for-patents/data/en-ops-v3.2-documentation-version-1.3.20.pdf),
OpenAPI spec (YAML) available from the OPS page.

### Assessment for PatentFlow

- **Primary data source for EP + worldwide bibliographic data.** Free
  tier (4 GB/week) is sufficient for interactive prior-art search at
  MVP scale.
- **Turkish coverage:** TR bibliographic data is in DOCDB, so OPS
  returns TR patent bibliographic records. Full-text for TR is not
  available via OPS.
- **Use the `python-epo-ops-client` library** (or equivalent) for
  OAuth2 token management and retry logic.
- **MVP-ready.** Register for free credentials, implement search +
  biblio + family retrieval.

Sources:
- OPS main page: https://www.epo.org/en/searching-for-patents/data/web-services/ops
- OPS coverage FAQ: https://www.epo.org/en/service-support/faq/searching-patents/open-patent-services/coverage
- OPS full-text authorities list: https://www.epo.org/en/service-support/faq/searching-patents/open-patent-services/coverage/what-coverage-full-text
- Fair use / restrictions: https://www.epo.org/en/service-support/faq/searching-patents/open-patent-services/general-information/are-there-any
- OPS terms and conditions: https://www.epo.org/en/service-support/ordering/terms-and-conditions/ops-terms-and-conditions
- EPO Developer Portal: https://developers.epo.org/
- EPO Developer Portal registration: https://developers.epo.org/user/register
- OPS v3.2 reference guide (PDF): https://link.epo.org/web/searching-for-patents/data/en-ops-v3.2-documentation-version-1.3.20.pdf
- Go client library (documents auth flow): https://github.com/patent-dev/epo-ops

## 3. Google Patents API

### No official API

Google does **not** offer an official public API for Google Patents.
The Google APIs Terms of Service
(https://developers.google/terms) Section 4a prohibits reverse
engineering, circumventing limits, and creating API Clients that
replicate the APIs for third-party use. There is no Google Patents
entry in the Google API directory.

### The unofficial XHR endpoint

The Google Patents website (`patents.google.com`) is a JavaScript
application backed by an undocumented XHR endpoint:

```
GET https://patents.google.com/xhr/query?url={url-encoded-query-string}
```

The `url` parameter is a URL-encoded query string using the same syntax
as the search box: `q=(solid+state+battery)&sort=new`, with operators
like `assignee=Nintendo`, `country=US`, `before=`, `after=`. The
response is JSON with `results.cluster[0].result[]`, each entry
carrying publication number, title, snippet, assignee, inventor, and
dates.

**Coverage:** 120M+ patent publications from 100+ patent offices,
including Turkey (TR country code is supported). Full-text indexing for
US, EP, JP, CN, KR, WO, DE, GB, CA, FR, ES, BE, DK, FI, LU, NL, AT, AU,
BR, CH, TW, and others.

### Why not to use it

From Scraperly's June 2026 analysis
(https://scraperly.com/scrape/patents-google):

- Google Patents uses **BotGuard** (Google's proprietary bot-detection,
  harder than Cloudflare/DataDome), silent **reCAPTCHA v3**, and
  aggressive IP rate limiting. Datacenter IPs are blocked near-
  instantly.
- The **December 2025 Google v. SerpAPI federal lawsuit** introduced
  DMCA Section 1201 exposure for circumventing BotGuard — making this
  not just a ToS issue but a potential statutory damages risk.
- Server-side date filters return empty results through the XHR
  endpoint (a known bug); `sort=new` is not actually sorted; the index
  lags reality by ~2 months.

### The sanctioned alternative: BigQuery public dataset

Google publishes the patent corpus as a public BigQuery dataset:

```
patents-public-data.patents.publications
```

- **166M+ publications** from 17+ countries with full-text (US claims +
  description), worldwide bibliographic data
- **English machine translations** of all titles and abstracts (via
  Google Translate) in the companion `google_patents_research.publications`
  table
- **Licensed CC BY 4.0** (provided by IFI CLAIMS Patent Services + Google)
- **Free tier:** 1 TB/month of queries (sufficient for corpus
  exploration and embedding generation)
- **Access:** SQL via BigQuery; requires a Google Cloud project (free
  to create), no billing required for the free tier

This is the legally safe, stable path for bulk patent data access. It
is ideal for building a patent corpus to embed into a vector store.

### Assessment for PatentFlow

- **Do not use the XHR endpoint** in production — legal and technical
  risk.
- **Use BigQuery for corpus building:** query
  `patents-public-data.patents.publications` to extract patent text for
  embedding into a vector store. The 1 TB/month free tier covers
  substantial extraction.
- **For real-time search:** use EPO OPS or USPTO ODP instead.
- **Turkish coverage:** TR bibliographic records are in the dataset
  (country_code = 'TR'), but full-text is US-only.

Sources:
- Google Patents coverage: https://support.google.com/faqs/answer/7049585
- Google Patents search syntax: https://support.google.com/faqs/answer/7049475
- Google Patents privacy/security (abuse detection): https://support.google.com/faqs/answer/6391039
- Google APIs ToS: https://developers.google/terms
- XHR endpoint analysis: https://dev.to/jdpg23/tracking-new-patent-filings-without-an-api-key-google-patents-has-a-hidden-xhr-endpoint-4ec7
- Scraperly analysis (BotGuard, lawsuit): https://scraperly.com/scrape/patents-google
- BigQuery public dataset: https://github.com/google/patents-public-data
- BigQuery dataset docs: https://github.com/google/patents-public-data/blob/master/tables/dataset_Google%20Patents%20Public%20Datasets.md
- Google Cloud blog (dataset launch): https://cloud.google.com/blog/topics/public-datasets/google-patents-public-datasets-connecting-public-paid-and-private-patent-data
- BigQuery setup guide: https://github.com/LeonardHope/Google-Patents-Natural-Language-API-Search/blob/main/bigquery-patents-setup-guide.md
- Supported country codes: https://serpapi.com/google-patents-country-codes

## 4. WIPO PATENTSCOPE

WIPO offers web services for PATENTSCOPE, but they are primarily
designed for IP Offices and private subscribers, not self-serve SaaS
integration.

### PATENTSCOPE Web Services (SOAP, since 2008)

From the WIPO documentation
(https://www.wipo.int/edocs/mdocs/pct/en/wipo_pct_mow_12/wipo_pct_mow_12_ref_pctpatentscope.pdf)
and
(https://www.wipo.int/edocs/mdocs/cws/en/cws_5/cws_5_item_18_pct.pdf):

- **Protocol:** SOAP/WSDL (legacy), with a REST upgrade in progress
- **Endpoint:** `http://www.wipo.int/patentscope-webservice/servicesPatentScope`
- **Data format:** ST.36 XML, ZIP of TIFF images
- **Coverage:** Published PCT international applications (1978–present)
  — bibliographic data, publicly available documents, IASR (International
  Application Status Report)
- **Methods:** `getAvailableDocuments`, `getDocumentContent`,
  `getDocumentOcrContent`, `getDocumentTableOfContents`,
  `getDocumentContentPage`, `getIASR`

### ePCT Web Services (REST)

From the same WIPO documentation:

- **Protocol:** RESTful
- **Formats:** XML, JSON, PDF streamed, ZIP of TIFF
- **Security:** Strong authentication (as per ePCT portal)
- **DEMO endpoint:** `https://pctwsdemo.wipo.int/api/office/1.0/`
- **Primarily for IP Offices** — applicant uptake is minimal; access
  arranged case-by-case

### Pricing

From the WIPO PATENTSCOPE data products page
(https://www.wipo.int/en/web/patentscope/data/subscribe-pct-data-products-services):

- PCT-Bibliographic (with optional webservice limited access)
- PCT-Text non-derivative (with optional webservice limited access)
- Webservice Full Price access
- Webservice limited access

All are paid subscriptions with full/discounted pricing tiers. No
public free tier for the webservice.

### Assessment for PatentFlow

- **Not a reliable integration path for a SaaS product today.** Access
  is office-oriented, requires a subscription and manual arrangement,
  and the SOAP interface is legacy.
- **PCT coverage only** — no national phase entry data beyond what's in
  the PCT bibliographic record. For national phase entries, use EPO OPS
  (which includes national phase bibliographic data via DOCDB).
- **For MVP:** Skip. PCT bibliographic data is available via EPO OPS
  (WO documents). If PCT-specific document retrieval is needed later,
  evaluate the webservice subscription.

Sources:
- PATENTSCOPE web services (methods): https://www.wipo.int/edocs/mdocs/pct/en/wipo_pct_mow_12/wipo_pct_mow_12_ref_pctpatentscope.pdf
- PCT web services (status): https://www.wipo.int/edocs/mdocs/cws/en/cws_5/cws_5_item_18_pct.pdf
- WIPO API day 2023: https://www.wipo.int/edocs/mdocs/cws/en/wipo_webinar_standards_api_2023_1/wipoapiday2023_day2_meredith.pdf
- PATENTSCOPE data products: https://www.wipo.int/en/web/patentscope/data/subscribe-pct-data-products-services
- PATENTSCOPE content: https://www.wipo.int/en/web/patentscope/db/content

## 5. Lens.org

The Lens is a patent + scholarly search platform with a REST API,
operating as a public-good initiative by Cambia (Australian non-profit).

### API overview

From the Lens API documentation (https://docs.api.lens.org/) and
knowledge base
(https://support.lens.org/knowledge-base/lens-patent-and-scholar-api/):

- **Protocol:** REST (JSON), versioned API
- **Coverage:** 163M+ patent documents from 100+ countries, 70.9M
  patent families, 16M applicants; 285M+ scholarly works with citation
  linkage to patents (4.4M works cited in patents, 2.4B document
  linkages)
- **Search fields:** 120+ searchable fields (scaled up from 45),
  including bibliographic, classification (IPC, CPC, USPC, ECLA),
  citations (patent + non-patent literature), legal status, family
  grouping (simple + extended), applicants, inventors, dates
- **Features:** Boolean search, stemming toggle, regex queries,
  pagination (scroll API), field inclusion/exclusion, sorting,
  `group_by` / `expand_by` family queries, `min_score` relevance
  filtering
- **Scholarly API:** Separate API for scholarly works, with unstemmed
  field search

### Access plans

From the Lens API Terms of Use
(https://about.lens.org/lens-api-terms-of-use/):

| Plan | Cost | Use case |
|---|---|---|
| Trial | Free | 14-day access, non-commercial only, evaluation |
| Custom (Member) | Paid (price on request) | Commercial use, continued access, automated downloads, integration |

- **Trial access** requires a Lens account and approval (provide email,
  affiliation, use case). Valid for 14 days. No commercial permissions.
- **Custom access** is a paid subscription for commercial use. Pricing
  is customized per use case. Individuals are encouraged to go through
  their institutional librarian.
- **Commercial use** is broadly defined: any use resulting in a
  business or corporate outcome (R&D, data services, consultancy,
  investment decisions, government activities).

### Assessment for PatentFlow

- **Strong API** with rich search fields and the unique patent-to-
  scholarly citation linkage (useful for non-patent literature prior
  art).
- **Trial is evaluation-only** (14 days, non-commercial). For
  production SaaS use, a Custom subscription is required — pricing is
  not public.
- **For MVP:** Use the 14-day trial to evaluate API quality and
  coverage. Budget for a Custom subscription if Lens becomes a core
  data source. Not free for production commercial use.

Sources:
- Lens API knowledge base: https://support.lens.org/knowledge-base/lens-patent-and-scholar-api/
- Lens API documentation: https://docs.api.lens.org/
- Lens patent request schema: https://docs.api.lens.org/request-patent.html
- Lens APIs overview: https://about.lens.org/lens-apis/
- Lens API Terms of Use: https://about.lens.org/lens-api-terms-of-use/
- Lens brochure (coverage stats): https://about.lens.org/wp-content/uploads/2025/05/20250415-brochure-general.pdf
- Lens MetaRecord: https://about.lens.org/the-lens-metarecord/

## 6. Other free APIs

### USPTO Open Data Portal (ODP)

The USPTO Open Data Portal
(https://data.uspto.gov) is the successor to PatentsView. As of March
2026, PatentsView migrated to the ODP.

From the transition guide
(https://www.patentsview.org/release-notes) and USPTO announcement
(https://www.uspto.gov/subscription-center/2026/patentsview-migrating-uspto-open-data-portal-march-20):

- **Coverage:** US patents (grants from 1976+, applications from
  2001+); PTAB decisions; office actions; assignments; bulk datasets
- **API:** REST (JSON). Patent Application API (13 endpoints: search,
  metadata, continuity, assignment, adjustment, attorney, foreign
  priority, transactions, documents). Office Action APIs (8 endpoints).
  Bulk data API.
- **Auth:** Free API key (X-API-Key header). Requires a USPTO.gov
  account linked to a validated ID.me identity (identity verification
  required before key issuance). Starting June 18, 2026, ODP access
  requires sign-in with a valid USPTO.gov account.
- **Cost:** Free
- **Rate limits:** Undocumented (key-based)
- **PatentsView PatentSearch API status:** Temporarily interrupted
  during migration. Previously-issued API keys are not compatible with
  ODP APIs. No estimate for when full search API functions will be
  reintroduced on ODP.

### Query syntax (ODP)

From the ODP query spec
(https://data.uspto.gov/documents/documents/ODP-API-Query-Spec.pdf):

```
POST /api/v1/patent/applications/search
{
  "q": "applicationMetaData.applicationTypeLabelName:Design",
  "pagination": { "offset": "0", "limit": "25" }
}
```

Supports free-form search, simple query string DSL (AND, OR, NOT,
wildcards, phrase search), field-specific filters, range filters,
facets, and pagination.

### Assessment for PatentFlow

- **US-only coverage** — not useful for Turkish or EP patents directly,
  but essential for US prior-art search (the largest patent corpus).
- **Free and well-documented.** The ID.me identity verification step is
  a one-time friction point.
- **PatentsView API is in flux** — the search API is temporarily
  unavailable during the ODP migration. Monitor for reintroduction.
- **For MVP:** Register for an ODP API key now (identity verification
  takes time). Use the Patent Application API for US patent search.

Sources:
- USPTO ODP: https://data.uspto.gov
- ODP API key management: https://data.uspto.gov/apikey
- PatentsView transition guide: https://www.patentsview.org/release-notes
- USPTO announcement: https://www.uspto.gov/subscription-center/2026/patentsview-migrating-uspto-open-data-portal-march-20
- ODP query spec (PDF): https://data.uspto.gov/documents/documents/ODP-API-Query-Spec.pdf
- ODP client library (documents endpoints): https://github.com/patent-dev/uspto-odp

### Other notable free/low-cost options

- **EPO Linked Open EP Data** — SPARQL endpoint for EP patent data
  (https://www.epo.org/en/searching-for-patents/data/linked-open-ep-data).
  Useful for structured EP patent queries; not a search API per se.
- **EPO Bulk Data Sets** — weekly bulk downloads of DOCDB, INPADOC,
  full-text (https://www.epo.org/en/searching-for-patents/data/bulk-data-sets).
  Free; suitable for building a local corpus.
- **Espacenet** — free web search (no API), but OPS provides the same
  data programmatically.

## 7. Vector store / semantic search approaches

### Vector databases

Two options are commonly used for patent semantic search, with a clear
MVP-vs-production split:

**pgvector (Postgres extension)** — https://github.com/pgvector/pgvector

- Open-source vector similarity search for Postgres
- Supports exact and approximate (HNSW, IVFFlat) nearest neighbor search
- L2 distance, inner product, cosine distance, L1 distance, Hamming,
  Jaccard
- Single-precision, half-precision, binary, and sparse vectors
- **Best for MVP:** PatentFlow already uses Postgres (per ADR-0004
  tenant isolation). Adding pgvector avoids a new infrastructure
  component. HNSW indexing provides sub-second search at moderate scale
  (millions of vectors).
- Used by `priorart-pal`
  (https://github.com/michaelvkerrigan/priorart-pal) — a RAG prior-art
  search assistant using pgvector + Voyage embeddings + Cohere rerank.

**Qdrant** — https://github.com/qdrant/qdrant

- High-performance vector database with filtering, faceted search
- Dense, sparse, and multivector (ColBERT) search
- Reciprocal Rank Fusion (RRF) and Distribution-Based Score Fusion
  (DBSF) for hybrid search
- **Best for production scale:** Used by &AI
  (https://qdrant.tech/blog/case-study-and-ai/) for patent invalidation
  search across 250B+ tokens / hundreds of millions of patent
  documents. Scalar quantization for speed with maintained accuracy.
- Cloud-native, managed option available (Qdrant Cloud).

**Recommendation:** Start with **pgvector** for MVP (no new infra,
sufficient for tens of thousands of patents per tenant). Migrate to
**Qdrant** if/when corpus exceeds ~10M vectors or hybrid search
(dense + sparse) becomes needed.

### Pre-built patent embeddings

Several pre-built patent embedding models and datasets exist, though
all are US/EP-focused:

| Model / Dataset | Base | Dimensions | Coverage | Source |
|---|---|---|---|---|
| **PaECTER** | BERT for Patents | 1024 | Patent similarity (citation-informed) | https://huggingface.co/mpi-inno-comp/paecter |
| **patembed** (large/base/small/mini/nano) | Custom | 128–1024 | Patent text (problem-solution-effect structure) | https://huggingface.co/datalyes |
| **SPECTER2 + FAISS index** | SPECTER2 | 768 | USPTO patents (pre-built FAISS index) | https://huggingface.co/ErzhuoShao/USPTO-Specter2-faiss |
| **Qwen3-4B Patent Embeddings** | Qwen3-embedding-4B | — | Large-scale patent text (Chinese-focused) | https://huggingface.co/datasets/TMSDMAP/patent_embedding |
| **BERT for Patents** (Google) | BERT | 768 | US patent claims | Google (via HuggingFace) |

**No pre-built Turkish patent embedding corpus exists.** Turkish
patent text would need to be embedded from scratch using a multilingual
model (see below) on data sourced from EPO OPS (TR bibliographic) or
the TÜRKPATENT portal (manual extraction).

### Multilingual embedding models (Turkish + English)

| Model | Languages | Dimensions | Max tokens | Notes |
|---|---|---|---|---|
| **BGE-M3** | 100+ languages (incl. Turkish) | 1024 | 8192 | Dense + sparse + multi-vector; SOTA multilingual. https://huggingface.co/BAAI/bge-m3 |
| **multilingual-e5-large** | 100 languages (incl. Turkish) | 1024 | 512 | Strong multilingual retrieval. https://huggingface.co/intfloat/multilingual-e5-large |
| **multilingual-e5-large-instruct** | 100 languages | 1024 | 512 | Instruction-tuned variant. |
| **turkish-e5-large** | Turkish (finetuned from mE5-large-instruct) | 1024 | 512 | Best for Turkish-specific retrieval. https://huggingface.co/ytu-ce-cosmos/turkish-e5-large |
| **bge-m3-tur-16384** | Turkish (trimmed BGE-M3) | 1024 | 8192 | 42% smaller, Turkish-optimized. https://huggingface.co/alphaedge-ai/bge-m3-tur-16384 |

**Recommendation for Turkish + English patent search:**

- **BGE-M3** is the best general-purpose choice: 100+ languages
  including Turkish, 8192 token context (patent claims can be long),