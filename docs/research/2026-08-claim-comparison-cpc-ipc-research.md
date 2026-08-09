# Claim Comparison & CPC/IPC Classification Suggestion — Research

Status: Research
Captured: 2026-08-09
Related: FEAT-INTEL-001, FEAT-INTEL-002, `claim_comparison.md`,
`prior_art_search.md`, `legal_research_backlog.md`,
`2026-08-turkish-patent-operations-research.md`

Findings from primary and authoritative sources on two patent
intelligence features scoped for Phase 6 (patent intelligence module):
**Feature A** — a claim comparison assistant that compares patent
claims against cited prior-art documents element-by-element; and
**Feature B** — a CPC/IPC classification suggestion tool for invention
disclosures or patent applications. Both are deferred to Phase 6 per
`claim_comparison.md` and `prior_art_search.md`; this note establishes
what exists, what is feasible, and what needs custom work before any
feature spec is written.

This is a **research note**, not legal advice. Every AI constraint
listed in `claim_comparison.md` (must show source snippets, must
separate exact disclosure from inferred similarity, must flag
low-confidence comparisons, must not state legal conclusion as final)
remains a hard requirement for any implementation.

---

## Part I — Claim Comparison Assistant

### Status summary

| Question | Verdict |
|---|---|
| 1. Existing tools | ClaimMaster (Word add-in, LLM-assisted charting), Anaqua/AcclaimIP (Evidence of Use analysis), Clarivate Derwent (analytics + services), Patsnap (claim parsing + SEP claim charts). No purpose-built open-source claim charting tool with an API. Several experimental GitHub repos exist (proofs of concept). |
| 2. NLP approaches | Three lines of research: (a) sentence-embedding similarity (Sentence-BERT / Sentence Transformer trained on EPO search reports), (b) NLI / textual entailment (PatentEdits — entailment between cited and draft claims predicts novelty), (c) LLM-based decomposition workflows (FiNE-Patents — decompose claims into features, retrieve passages, reason per-feature). LLM workflows outperform embedding baselines on passage retrieval and novel-feature identification. |
| 3. Claim structure | Three parts: preamble, transitional phrase (comprising / consisting of / consisting essentially of), body (limitations). Dependent claims reference a parent and add limitations. Multiple dependent claims reference several claims in the alternative. Each claim is a single sentence. Automated parsing is hard because of long complex sentences, antecedent basis chains, and patent-specific syntax that general NLP models handle poorly. |
| 4. Turkish-specific | Turkish claims follow the same structure (preamble / transition / body) under Law 6769 Art. 89–92. Claims must be in Turkish, supported by the description (Art. 92), and cannot exceed the description scope. Single-sentence convention applies. Equivalent elements doctrine (Art. 89) adds a semantic dimension beyond literal text matching. No Turkish-language NLP benchmark or model for claim parsing exists. |
| 5. LLM suitability | Modern LLMs (GPT-4o, Claude 3, Llama) can decompose claims into elements and produce reasonable feature-mapping tables with source citations. Failure modes: missing elements, hallucinated implicit disclosure, weak citation precision (cited text not actually relevant), and inability to reason about equivalent elements. Output must be structured as a table with per-element verdict, cited text, confidence, and reasoning — never a final legal conclusion. |

### 1. Existing tools

#### 1.1 ClaimMaster (commercial, Word add-in)

ClaimMaster is a widely used Microsoft Word add-in for patent
prosecution. It parses claims from open Word documents and generates
claim charts with claim text / limitations in the left column and
user-defined columns on the right.

Key capabilities:
- **Claim chart generation** — parses claims into limitations,
  generates multi-column charts, optionally identifies part numbers
  (e.g. "image processing system (118, 218)") and highlights parsed
  claim terms in bold.
- **LLM-assisted charting** — ClaimMaster can send each claim as
  `[INPUT]` to a configured LLM (OpenAI, Anthropic, etc.) for
  summarising, analysis, or comparison to prior art. The user can
  attach prior-art documents for comparison. Output is a Word document
  with the claim in the left column and LLM analysis in the right.
- **Claim comparison** — diff between claims within the same document,
  between files, or between patents.
- **Claim trees** — graphical / textual / matrix visualisations of
  claim dependencies.

No public API. ClaimMaster is a desktop Word add-in; all operations
are initiated from the Word ribbon. The LLM integration is
prompt-based and user-configured, not a hosted service.

Sources:
- ClaimMaster claim charts: https://www.patentclaimmaster.com/help/Claimcharts.html
- LLM-assisted charting: https://www.patentclaimmaster.com/help/GeneratingclaimchartswithLLMs.html
- Feature list: https://www.patentclaimmaster.com/CMFeatures.html
- Automation overview: https://www.patentclaimmaster.com/automation.html

#### 1.2 Anaqua / AcclaimIP (commercial, hosted)

Anaqua's AQX platform integrates AcclaimIP patent analytics with
patent management. Relevant features:
- **Evidence of Use (EOU) analysis** — "a textual and graphical
  comparison between the claims of a patent and a product" to
  determine overlap. This is a service delivered by IP experts using
  proprietary tools, not a self-service automated feature.
- **AI Patent Summaries** — LLM-generated summaries with saveable
  prompts for faster patent review.
- **AI Classifier** — a hosted LLM that maps patents to a company's
  proprietary classification system (not CPC/IPC, but a custom
  taxonomy).

No public API for claim charting specifically. AcclaimIP searches
150M+ patent documents from 100+ countries.

Sources:
- Anaqua patent analytics: https://www.anaqua.com/analytics/patent-analytics/
- Anaqua AI Classifier: https://www.anaqua.com/aqx-corporate/patent-management/
- Anaqua search services: https://www.anaqua.com/services/patent-search-services/

#### 1.3 Clarivate Derwent (commercial, hosted + API)

Clarivate offers Derwent Patent Analytics (formerly Innography) and
Derwent Patent Data APIs. Relevant features:
- **PatentStrength** — proprietary scoring (30 variables) for
  portfolio benchmarking.
- **AI Classifier** — NLP-based categorisation of patents by topic.
- **Evidence of Use analysis** (as a service) — "Identify and document
  how potentially infringing products or services are implementing
  your patents with claim element level evidence."
- **SEP claim charts** — claim charts describing how patents align to
  standards (5G, WiFi, HEVC).

Clarivate offers a **public API** (IP Data API on the Clarivate
Developer Portal) for search, analytics, and document retrieval
covering patents, trademarks, designs, and case law. There is a
Python client library on GitHub. However, the API provides
bibliographic and full-text data retrieval — it does not expose
automated claim charting or element-level comparison as an endpoint.

Sources:
- Clarivate Developer Portal: https://developer.clarivate.com/apis/ipdata-api
- Derwent Patent Data APIs: https://clarivate.com/intellectual-property/derwent/patent-data-apis/
- Derwent analytics services (EOU): https://clarivate.com/intellectual-property/derwent/patent-analytics-services/
- Python client: https://github.com/clarivate/ipdata-api-py-client

#### 1.4 Patsnap (commercial, hosted + API)

Patsnap offers AI-powered IP analysis including claim parsing. Their
documentation describes a multi-stage parsing pipeline:
1. **Segmentation** — split claim into preamble, transition, body.
2. **Limitation extraction** — identify individual elements (marked by
   "wherein", "such that", semicolons in method claims).
3. **Entity recognition** — label technical entities (components,
   materials, processes, parameters) with domain-trained NER.
4. **Relationship mapping** — functional / structural relationships
   within a limitation.
5. **Dependency resolution** — merge parent and child claim limitation
   sets for dependent claims.

Patsnap also offers "Telecom SEP Claim Chart" as a use case and has an
Open Platform / Developer Center with API access. The claim parsing
pipeline is described in marketing/blog content, not as a documented
API endpoint.

Sources:
- Patsnap claim parsing: https://www.patsnap.com/resources/blog/articles/how-patent-claim-parsing-works-ai-ip-analysis/
- Patsnap Open Platform: https://www.patsnap.com/open-platform
- Patsnap Developer Center: https://www.patsnap.com/developer-center

#### 1.5 Open-source / experimental tools

Several GitHub repositories address claim charting or comparison, all
experimental:

- **`mjtiv/patent-claim-mapper`** — AI-assisted pipeline for
  claim-to-description correspondence analysis. Decomposes independent
  claims into elements, evaluates element-level correspondence using an
  LLM, aggregates into a summary report. Explicitly a proof of concept,
  not production. (https://github.com/mjtiv/patent-claim-mapper)
- **`mhurhangee/patrick`** — Open-source desktop app (TypeScript,
  Tauri, Apache-2.0) for patent prosecution. AI agent drafts and
  redlines `.docx` files as native Word tracked changes. Includes
  claim chart builder: "claim-limitations × prior-art table with a
  per-cell verdict, citations, and reasoning." Retrieves prior art
  full text. BYOK model, local-first. (https://github.com/mhurhangee/patrick)
- **`jedilawyer23/patent-family-analyzer`** — React app powered by
  Claude AI. Fetches patent data from USPTO, finds family members,
  extracts independent claims, and compares claims between two patents
  with an AI-powered element matrix. (https://github.com/jedilawyer23/patent-family-analyzer-)
- **`smythmyke/patent-search-mcp-server`** — MCP server with a
  `claim_chart` tool that decomposes each independent claim into
  elements and maps each to examiner-cited prior art from cached
  Office Action analyses. (https://github.com/smythmyke/patent-search-mcp-server)

**Bottom line:** No production-grade open-source claim charting tool
with a stable API exists. The commercial tools (ClaimMaster, Anaqua,
Clarivate, Patsnap) offer claim charting as a feature within larger
platforms, not as a standalone API. The most relevant open-source
reference is `patrick` (claim chart builder with per-cell verdicts),
but it is a desktop app, not a service.

### 2. NLP / LLM approaches

Three distinct lines of research are relevant to automated claim
comparison:

#### 2.1 Sentence-embedding similarity

The EPO trained and evaluated **Sentence Transformer** models on EPO
Search Reports as ground-truth data for matching patent claims against
prior patent applications (Risch et al., 2021). The approach treats a
claim as a query and retrieves documents containing all aspects of
that claim.

Blume et al. (2024) tested two new LLM-based approaches for matching
patent claims against natural language text and found both
"substantially better performance than previously published values."
The key insight: patent claim language is fundamentally different
from the language used in specifications or non-patent text, making
generic embeddings insufficient. Domain-specific training is the
primary differentiator.

Sources:
- Blume et al. (2024): https://arxiv.org/abs/2407.10351
- Risch et al. (2021) — referenced within the above paper

#### 2.2 Natural language inference / textual entailment

**PatentEdits** (Lee et al., 2024) frames patent novelty as textual
entailment. The dataset contains 105K examples of successful claim
revisions that overcome novelty objections. Key findings:
- Evaluating **textual entailment between cited references and draft
  claim sentences** is especially effective in predicting which claims
  are novel vs. need editing.
- Classification improves by including cited references and focusing on
  entailment between cited and draft claims.
- They provide a procedure for adapting semantic retrievers for the
  patent domain using triplet loss (LLM-aligned cited sentence as
  positive, draft sentence as anchor, final sentence as negative).

This is directly relevant to claim comparison: the task of determining
whether a prior-art passage "discloses" a claim element is
fundamentally an entailment judgement (does the prior art entail the
element?), not a similarity judgement.

Source: https://arxiv.org/html/2411.13477v1

#### 2.3 LLM-based decomposition workflows

**FiNE-Patents** (Knappich et al., 2026, SIGIR 2026) introduces a
fine-grained novelty examination dataset with 3,658 first patent
claims annotated with feature-level prior art references from European
Search Opinion (ESOP) documents. Key findings:
- LLM-based workflows that **decompose claims into features, analyse
  each feature against prior art, and derive a claim-level novelty
  prediction** outperform embedding-based baselines on passage
  retrieval and novel-feature identification.
- Unlike trained classifiers, **LLMs are robust against spurious
  correlations** present in claim-level novelty classification.
- The evaluation paradigm should be a joint retrieval and reasoning
  task at the feature level, not binary claim-level classification.

**Ikoma & Mitamura (2025)** evaluated LLMs (GPT-4o, Llama 2/3) on
novelty assessment using a dataset derived from real USPTO Non-Final
Rejection documents. Findings:
- Classification models (Longformer, Llama with classification head)
  show limited ability to assess novelty.
- **Generative models (GPT-4o, Llama) make predictions with reasonable
  accuracy** and their explanations are "accurate enough to understand
  the relationship between the target patent and prior art."
- The task design uses "Claim-Cited Texts (C-T) input": the claim text
  and the cited paragraphs from prior art are both provided.

Sources:
- FiNE-Patents: https://arxiv.org/abs/2605.02392
- Ikoma & Mitamura: https://arxiv.org/html/2502.06316

#### 2.4 ChatGPT / Gemini on European search reports

A study from Munich University of Applied Sciences & PAUSTIAN &
PARTNERS evaluated ChatGPT and Google Gemini on patent prior art
search using European search reports. Findings:
- **Optimised prompting enables ChatGPT and Gemini to excel in passage
  retrieval, surpassing state-of-the-art embeddings** even without
  fine-tuning.
- Models still face challenges in retrieving examiners' cited
  paragraphs that may diminish novelty — i.e., recall on the hardest
  cases is not perfect.
- The study also explored LLMs for patent classification at various
  hierarchical levels.

Source: https://ceur-ws.org/Vol-3697/paper2.pdf

#### 2.5 Practical LLM evaluation (IP Chimp)

A practitioner evaluation of GPT-4-Turbo and Claude 3 on a novelty
mapping task (claim vs. prior art, output as a markdown feature
mapping table with paragraph citations) revealed specific failure
modes:
- **Missing elements** — one claim element ("A hair care appliance")
  was dropped from the feature list entirely.
- **Hallucinated implicit disclosure** — GPT-4-Turbo said a feature
  was "not explicitly disclosed" but then guessed it was "implicitly
  disclosed," without robust reasoning about what stands in for the
  claimed element.
- **Citation precision** — Claude 3 cited text that was from the
  document but "doesn't seem entirely relevant to the claim feature."
- **Arguable mappings** — several features were mapped with room for
  argument but without the detailed reasoning an attorney would need.

Source: https://ipchimp.co.uk/2024/03/15/can-long-context-large-language-models-do-your-job/

#### 2.6 Published benchmarks

| Dataset | Size | Task | Source |
|---|---|---|---|
| PatentEdits | 105K patents (2007–2014) | Edit prediction (Kept/Edited/Deleted) via entailment | https://arxiv.org/html/2411.13477v1 |
| FiNE-Patents | 3,658 first claims | Feature-level prior art retrieval + novelty reasoning | https://arxiv.org/abs/2605.02392 |
| Ikoma & Mitamura | Real USPTO examination cases | Binary novelty assessment (Claim-Cited Texts) | https://arxiv.org/html/2502.06316 |
| JAPAS | 2,000+ instances (Japanese) | Support relation extraction (claim span → supporting description) | http://www.lrec-conf.org/proceedings/lrec2026/pdf/2026.lrec2026-1.330.pdf |
| USPTO-3M (PatentBERT) | 3M US patents | CPC subclass classification | https://arxiv.org/pdf/1906.02124 |
| EPO Search Reports (Risch et al.) | EPO search reports | Claim-to-prior-art matching | Referenced in Blume et al. |

No benchmark exists for Turkish-language patent claims.

### 3. Patent claim structure

#### 3.1 Anatomy of a claim

A patent claim has three structural parts (USPTO, EPO):

1. **Preamble** — the introductory phrase establishing context (e.g.
   "An apparatus for processing images..."). The preamble may or may
   not limit the claim scope.
2. **Transitional phrase** — establishes whether the claim is open,
   closed, or partially open:
   - **"Comprising" / "including" / "containing"** — open; the claim
     covers the recited elements but does not exclude additional
     unrecited elements.
   - **"Consisting of"** — closed; the claim covers only the recited
     elements, nothing more.
   - **"Consisting essentially of"** — partially open; allows
     additional elements that do not materially affect the invention.
3. **Body** — recites the limitations (structure and/or acts) that
   define the invention, in clear, full, concise terms.

Each claim is drafted as a **single sentence** (USPTO rule; EPO
convention; Turkish convention under Law 6769).

Sources:
- 35 USC 112: https://uscode.house.gov/view.xhtml?edition=prelim&num=0&req=granuleid%3AUSC-prelim-title35-section112
- USPTO claim drafting: https://www.uspto.gov/sites/default/files/documents/February%20Info%20Chat%20-%20Claim%20Drafting.pdf
- EPO Guidelines F-IV 4.2: https://www.epo.org/en/legal/guide-epc/2024/ga_c4_2_6.html

#### 3.2 Independent, dependent, and multiple dependent claims

- **Independent claim** — standalone; contains all essential features
  of the invention. An application must have at least one independent
  claim.
- **Dependent claim** — references a previous claim and adds a further
  limitation. It incorporates by reference all limitations of the
  claim to which it refers. Must contain, if possible at the beginning,
  a reference to the other claim, then state additional features.
- **Multiple dependent claim** (US practice) — references, in the
  alternative, more than one claim. A multiple dependent claim cannot
  serve as a basis for another multiple dependent claim. (EPO does not
  permit multiple dependent claims in the same way.)

The EPO also prescribes a **two-part form** (prior-art portion +
characterising portion) for independent claims where appropriate: the
prior-art portion designates the subject matter and technical features
known from the prior art; the characterising portion states the
features for which protection is sought.

Sources:
- 35 USC 112(c), (d), (e): https://uscode.house.gov/view.xhtml?edition=prelim&num=0&req=granuleid%3AUSC-prelim-title35-section112
- EPO Guidelines F-IV 4.2.018–4.2.023: https://www.epo.org/en/legal/guide-epc/2024/ga_c4_2_6.html
- Tegernsee common practice on claims drafting: https://link.epo.org/web/common_practice_claims_drafting_and_structure_en.pdf

#### 3.3 What makes automated parsing hard

From the NLP literature and Patsnap's pipeline description:

1. **Long, complex single sentences** — a claim is one sentence that
   may be hundreds of words long, a concatenation of many descriptive
   elements. Standard sentence segmentation fails (there is only one
   sentence). Standard dependency parsers struggle with long-distance
   dependencies.
2. **Patent-specific syntax** — transitional phrases, "wherein"
   clauses, antecedent basis ("said", "the", "a/an" referencing
   previously introduced elements), means-plus-function language.
3. **Antecedent basis chains** — "the image processing system" refers
   back to "an image processing system" introduced earlier in the
   claim or in a parent claim. Resolving these references requires
   tracking the full claim hierarchy.
4. **Dependent claim inheritance** — a dependent claim's full feature
   set is the union of its own limitations and all limitations of its
   parent claim(s). Naive text processing does not resolve this
   inheritance.
5. **Domain-specific vocabulary** — patent "legalese" diverges
   significantly from standard technical writing. General-purpose NLP
   models misidentify claim boundaries, misclassify functional
   language, and fail to resolve antecedent basis.
6. **Multiple dependent claims** — "according to claims 1 or 3"
   creates alternative inheritance paths that must be resolved
   separately.

Six claim syntax peculiarities that increase parsing difficulty are
highlighted in the two-level parser literature (long-distance
dependencies, nested relative clauses, coordination, etc.).

Sources:
- Patent claim decomposition: https://dl.acm.org/doi/10.1145/1651343.1651351
- Two-level parser for patent claims: https://dl.acm.org/doi/10.1016/j.aei.2015.01.013
- Patsnap claim parsing: https://www.patsnap.com/resources/blog/articles/how-patent-claim-parsing-works-ai-ip-analysis/

### 4. Turkish patent claims

#### 4.1 Legal framework (Law 6769)

Under the Turkish Industrial Property Code (Law No. 6769, in force
10 January 2017):

- **Protection scope is defined by claims** (Art. 89/1): "The scope of
  protection arising from a patent shall be determined by the claims."
  Claims are interpreted using the description and drawings.
- **Support requirement** (Art. 92): the invention must be disclosed
  clearly enough for a person skilled in the art to implement it, and
  claims must be supported by the description. A claim with no
  corresponding support in the description is defective for lack of
  support.
- **Claims cannot exceed the description** — a feature not mentioned in
  the description cannot be introduced in a claim. Claims cannot be
  broadened after the filing date (Art. 138/1-c: exceeding the
  original scope is a nullity ground).
- **Language** — the patent application (description, claims, abstract)
  must be in Turkish. For PCT national phase entry and EP validation,
  Turkish translations of the claims are required.
- **Single-sentence convention** — each claim is a single, possibly
  very complex, sentence. This is a well-known fact in patent
  literature and applies to Turkish claims as well.
- **Equivalent elements** (Art. 89) — in infringement assessment,
  equivalent elements are considered: an element that performs the
  same function in the same way to achieve the same result may
  constitute infringement even if not literally identical. This adds a
  semantic dimension beyond literal text matching.

Sources:
- TÜRKPATENT application guide (Turkish): https://webim.turkpatent.gov.tr/file/1a55cebb-f4b7-4712-aa80-1503426e86d2?download=
- Zeki Demirci on claims (Art. 89, 92, 138): https://zekidemirci.av.tr/sorular/patent-istemi-nedir-nasil-yazilir
- Leo Patent on Art. 90–92 compliance: https://www.leopatent.com/en/services/patent-application/
- Translation of patent documents (English–Turkish): https://doi.org/10.37599/ceviri.5847

#### 4.2 Turkish-specific challenges for automated parsing

1. **No Turkish-language NLP benchmark for claims** — all published
   datasets (PatentEdits, FiNE-Patents, JAPAS, USPTO-3M) are in
   English (or Japanese for JAPAS). No Turkish equivalent exists.
2. **Turkish agglutinative morphology** — Turkish is highly
   agglutinative, with complex suffix chains that encode case, person,
   tense, etc. This affects tokenisation and entity recognition in
   ways that English-centric models do not handle.
3. **Claim drafting conventions** — Turkish claims follow the same
   structural conventions (preamble / transition / body, single
   sentence, dependent claims with reference to parent), but the
   transitional phrases are in Turkish ("içeren" for "comprising",
   "ibaret olan" for "consisting of"). LLMs can handle these if
   prompted correctly, but no fine-tuned Turkish patent model exists.
4. **Equivalent elements doctrine** — Art. 89's equivalent elements
   rule means that a claim comparison tool should flag not only exact
   matches but also potential functional equivalents, which requires
   deeper semantic reasoning than literal matching.
5. **Translation quality** — for PCT national phase and EP validation
   cases, the Turkish claims are translations of the original
   English/German/French claims. Translation artefacts (awkward
   phrasing, calques) may confuse models trained on natively drafted
   Turkish claims.

### 5. LLM suitability for claim element extraction and comparison

#### 5.1 What works

Based on the published research and practitioner evaluations:

- **Claim decomposition** — modern LLMs (GPT-4o, Claude 3, Llama 3)
  can reliably decompose an independent claim into its constituent
  elements/limitations when given the claim text and a clear prompt.
  The FiNE-Patents workflow (decompose → retrieve → reason) is the
  state of the art.
- **Feature-level passage retrieval** — LLM-based workflows
  outperform embedding-based baselines on identifying specific
  passages in prior art that disclose individual claim features.
- **Novelty prediction with explanation** — generative models produce
  predictions with "reasonable accuracy" and explanations that are
  "accurate enough to understand the relationship between the target
  patent and prior art" (Ikoma & Mitamura).
- **Robustness to spurious correlations** — unlike trained
  classifiers, zero-shot LLMs do not rely on shortcuts (e.g. technical
  field heuristics) and achieve similar performance on adversarial
  test sets (FiNE-Patents).

#### 5.2 Failure modes

- **Missing elements** — LLMs may drop claim elements from the
  decomposition, especially short or context-dependent elements (IP
  Chimp evaluation).
- **Hallucinated implicit disclosure** — LLMs may state a feature is
  "implicitly disclosed" in the prior art without robust reasoning
  about what specific structure or step corresponds to the claimed
  element.
- **Citation precision** — LLMs may cite text that is from the correct
  document but not actually relevant to the claim feature being
  compared. The passage is "from the document" but does not support
  the mapping.
- **Arguable mappings without reasoning** — features may be mapped
  with "room for argument" but without the detailed reasoning an
  attorney needs to assess the mapping.
- **Overconfidence** — LLMs may present mappings as definitive when
  they are arguable. The system must enforce confidence levels and
  separate exact disclosure from inferred similarity (per
  `claim_comparison.md` AI constraints).
- **Long documents** — prior art documents can be very long
  (thousands of words). Context window limits may require chunking,
  which can cause the model to miss relevant passages in chunks it did
  not examine.

#### 5.3 Output structure

Based on `claim_comparison.md` acceptance criteria and the research,
the output should be a structured table:

| Claim element | Prior-art reference | Similarity | Source snippet | Notes | Argument opportunity | Confidence |
|---|---|---|---|---|---|---|

With the following constraints (from `claim_comparison.md`):
- Must show source snippets (exact text from the prior art).
- Must separate exact disclosure from inferred similarity.
- Must flag low-confidence comparisons.
- Must not state legal conclusion as final.
- Given no support in prior art, system marks "not found" rather than
  inventing.

The FiNE-Patents workflow structure (decompose → retrieve → reason per
feature → aggregate) is the recommended architecture.

### Recommendation for PatentFlow — Claim Comparison

**Feasibility: Moderate.** The core task (decompose a claim into
elements, find corresponding passages in prior art, present in a
structured table) is feasible with modern LLMs. The research
literature confirms that LLM-based decomposition workflows
outperform embedding baselines. However, production quality requires
careful prompt engineering, source-citation enforcement, and
confidence calibration.

**Recommended approach:**

1. **LLM-based decomposition + retrieval workflow** (FiNE-Patents
   architecture):
   - Step 1: Decompose the claim into elements/limitations using an
     LLM with a structured prompt.
   - Step 2: For each element, retrieve candidate passages from the
     prior-art document (semantic search over chunked prior art).
   - Step 3: For each candidate passage, use an LLM to assess whether
     the passage discloses the element (entailment judgement), with
     explicit confidence level and source citation.
   - Step 4: Aggregate into a structured claim chart table.

2. **Turkish-language support:**
   - Use a multilingual LLM (GPT-4o, Claude 3) with Turkish prompts.
   - No Turkish-specific fine-tuning is available; rely on the LLM's
     multilingual capabilities.
   - Validate with Turkish patent attorneys on real TÜRKPATENT office
     action examples.
   - Flag equivalent-elements analysis (Art. 89) as a separate,
     optional, higher-confidence-threshold step.

3. **Guardrails (non-negotiable, per `claim_comparison.md`):**
   - Every comparison cell must include a source snippet (exact text
     from the prior art) or "not found."
   - Confidence levels: high (exact disclosure), medium (inferred
     similarity), low (arguable / implicit).
   - No final legal conclusions — output is "research assistance,"
     not a legal opinion.
   - Human review gate (ADR-002) applies.

4. **What needs custom work:**
   - Turkish-language prompt engineering and validation.
   - Chunking strategy for long prior-art documents.
   - Source-citation enforcement (ensuring cited text is actually from
     the document and relevant — the IP Chimp failure mode).
   - Confidence calibration methodology.
   - Integration with PatentFlow's document management (claim text and
     prior art must already be in the system).

5. **What can be reused:**
   - The FiNE-Patents workflow architecture (decompose → retrieve →
     reason) is the blueprint.
   - `patrick`'s claim chart builder (per-cell verdict, citations,
     reasoning) is a UI/UX reference.
   - PatentEdits' entailment-based approach for the per-element
     comparison step.

6. **Prerequisites (from `prior_art_search.md`):**
   - The prior-art document text must be available in PatentFlow
     (either uploaded or retrieved via a licensed data source).
   - The vector-store decision deferred in the architecture spec must
     be resolved (for the retrieval step).
   - Human-review gate (ADR-002) must be in place.

---

## Part II — CPC/IPC Classification Suggestion

### Status summary

| Question | Verdict |
|---|---|
| 6. CPC and IPC systems | CPC: ~250,000 classification entries, 9 sections (A–H + Y), jointly managed by EPO and USPTO, monthly revisions. IPC: ~75,000 subdivisions, 8 sections (A–H), managed by WIPO, annual revision (new version every January 1). CPC is a more detailed refinement of the IPC. |
| 7. Official classification APIs | **Yes.** WIPO IPCCAT (IPC prediction, web service, cross-lingual in 10 languages). EPO CPC Text Categoriser (CPC prediction, web UI, English/French/German). EPO OPS (CPC retrieval/search/mapping, REST API, free). IP Australia Classification Prediction API (CPC prediction, OAuth2, test environment only — not in production). |
| 8. Auto-classification approaches | Patent offices use hierarchical multi-label text classification (BERT / RoBERTa fine-tuned on patent corpora). EPO uses EP-BERT (trained from scratch on patent text), upgrading to EP-RoBERTa. Google trained BERT on 100M+ patent publications. Open-source models exist: PatentBERT (CPC subclass, 656 labels), KorPatBERT (Korean patents), several Hugging Face models. |
| 9. Turkish-specific | TÜRKPATENT classifies in **both IPC and CPC** since April 2018. Documents are published with IPC codes; CPC is used internally for search and sent to EPO via XML. No TÜRKPATENT classification API exists. The TÜRKPATENT search portal supports IPC and CPC class search. A community MCP server wraps the search portal. |
| 10. Existing tools | Google Patents auto-suggests CPC codes via machine classification of the search query (BERT-based). EPO CPC Text Categoriser is the most accessible public tool. WIPO IPCCAT is the most accessible IPC tool. Open-source implementations: PatentBERT, ai-patent-cpc-code-classifier, several Hugging Face models. |

### 6. CPC and IPC systems

#### 6.1 Cooperative Patent Classification (CPC)

The CPC is an extension of the IPC, jointly managed by the EPO and
USPTO. It entered into force on 1 January 2013.

**Structure:**
- **9 sections** (A–H + Y):
  - A: Human necessities
  - B: Performing operations; transporting
  - C: Chemistry; metallurgy
  - D: Textiles; paper
  - E: Fixed constructions
  - F: Mechanical engineering; lighting; heating; weapons; blasting
  - G: Physics
  - H: Electricity
  - Y: General tagging of new technological developments / cross-
    sectional technologies
- **Classes** — section letter + 2-digit number (e.g. C07)
- **Subclasses** — class + capital letter (e.g. C07D). ~647 subclasses.
- **Main groups** — subclass + 1–3 digit number + /00 (e.g. C07D 203/00)
- **Subgroups** — main group with /00 replaced by up to 6 digits
  (e.g. C07D 203/02). Hierarchy determined by dot count (indentation
  level), not numbering.

**Three parts of the CPC scheme:**
1. **Main trunk** (sections A–H) — ~160K symbols, used for invention
   or additional information.
2. **2000 series** (indexing codes) — ~82K symbols, used for
   additional information only (further breakdown and orthogonal
   indexing).
3. **Y section** — ~7K symbols, for tagging emerging cross-sectional
   technologies.

**Total:** approximately **250,000 classification entries** (260K per
EPO's 2024 status report).

**Revisions:** CPC is revised monthly. Revision projects are managed
by the CPC Working Group. The CPC scheme and definitions are
published at cooperativepatentclassification.org.

Sources:
- EPO CPC overview: https://www.epo.org/en/searching-for-patents/helpful-resources/first-time-here/classification/cpc
- Guide to the CPC: https://link.epo.org/cpc/Guide+to+the+CPC.pdf
- USPTO MPEP §905: https://www.uspto.gov/web/offices/pac/mpep/s905.html
- CPC Essentials: https://link.epo.org/cpc/CPC_Essentials_I_PartB.pdf
- CPC status report (260K symbols): https://link.epo.org/cpc/13th_CPC_Annual_meeting/CPC_update
- IP Australia CPC structure: https://manuals.ipaustralia.gov.au/patent/4.2.1.2.1-structure-of-the-cpc-and-2000-series

#### 6.2 International Patent Classification (IPC)

The IPC is established by the Strasbourg Agreement (1971) and
administered by WIPO.

**Structure:**
- **8 sections** (A–H) — same as CPC sections A–H (no Y section).
- **Classes** — section + 2-digit number.
- **Subclasses** — class + capital letter.
- **Main groups** — subclass + 1–3 digit number + /00.
- **Subgroups** — main group with /00 replaced by at least 2 digits.
  Hierarchy determined by dot count.

**Total:** approximately **75,000 subdivisions** (74,000+ classification
codes per WIPO Patent Analytics Handbook; ~70,000 per TÜRKPATENT
metadata page).

**Revisions:** A new version of the IPC enters into force each year
on **January 1** (e.g. IPC-2026.01). Between 1968 and 2006, the IPC
was revised roughly every 5 years (new edition). Since the 1999
reform, revisions are annual. The IPC master files are freely
available for download from WIPO.

Sources:
- WIPO IPC: https://www.wipo.int/en/web/classification-ipc
- WIPO IPC FAQ: https://www.wipo.int/en/web/classification-ipc/faq
- WIPO IPC Statistics: https://www.wipo.int/en/web/classification-ipc/general/statistics
- Guide to the IPC (2026): https://www.wipo.int/edocs/pubdocs/en/wipo-guide-ipc-2026-en-guide-to-the-international-patent-classification-2026.pdf
- WIPO Patent Analytics Handbook (74K codes): https://wipo-analytics.github.io/handbook/classification.html
- TÜRKPATENT metadata (70K subclasses): https://www.turkpatent.gov.tr/meta-veri-istatistik
- IPC-2026.01 announcement: https://www.wipo.int/en/web/classification-ipc/w/news/2025/new-version-of-the-ipc-2026.01

#### 6.3 Relationship between CPC and IPC

CPC is in most cases a refinement of the current IPC, with more
subdivisions and more text additions. CPC follows IPC classification
rules and practices except as noted in the CPC scheme and definitions.
CPC symbols in the main trunk are compliant with the IPC standard
format. The CPC has many more subgroups than the IPC (~250K vs.
~75K).

### 7. Official classification APIs

#### 7.1 WIPO IPCCAT (IPC prediction — web service)

WIPO's IPCCAT (IPC Computer-Assisted Categorization) is an AI-based
IPC classification tool that predicts IPC symbols from input text.

**Access:**
- **Web service** (HTTP-based API): `https://ipcpub.wipo.int/api/v1/search/ipccat`
- Also available through the IPCPUB user interface at
  https://ipcpub.wipo.int/

**Capabilities:**
- Predicts IPC symbols at Class, Subclass, Main Group, or Subgroup
  level.
- Confidence score provided for each prediction.
- **Cross-lingual**: supports Arabic, German, English, Spanish,
  French, Japanese, Korean, Portuguese, Russian, Chinese (via WIPO
  Translate automatic translation).
- **Caution**: "this service does not support many queries in a short
  period of time, please use it sparingly." Rate-limited.

**Limitations:**
- No documented rate limits or SLA.
- Not designed for high-volume automated use.
- No authentication/API key mechanism documented.
- Turkish is **not** among the supported cross-lingual languages.

Sources:
- WIPO AI classification: https://www.wipo.int/en/web/ai-tools-services/classification-assistant
- IPCCAT web service documentation: https://www.wipo.int/ipc/itos4ipc/ITSupport_and_download_area/Documentation/IPC_Internet_URL_Web_Services_specification/IPC_Internet_Publication_URLs_and_Services_V10.0.pdf
- IPCCAT-neural cross-lingual: https://www.wipo.int/en/web/classification-ipc/w/news/2019/news_0006
- IPCPUB: https://ipcpub.wipo.int/

#### 7.2 EPO CPC Text Categoriser (CPC prediction — web UI)

The EPO's AI-powered CPC Text Categoriser predicts CPC symbols from
text input.

**Access:**
- Web UI at https://epn.epo.org/cpc-text-categoriser (on the EPO
  Single Access Portal).
- No documented public REST API for the CPC Text Categoriser
  specifically. The tool is a web application.
- A "Confidential CPC Text Categoriser" is listed among CPC services
  on the SAP, suggesting different access tiers.

**Capabilities:**
- Text input in English, French, or German (7–1024 words).
- Returns CPC symbol predictions with confidence levels.
- Predictions link to Espacenet for searching classified documents.
- Advanced settings: adjustable confidence level and number of
  displayed symbols.
- AI model is continuously updated.
- Launched to CPC offices in March 2023; available to the public
  since November 2023.

**Limitations:**
- No public API (web UI only).
- No Turkish language support.
- Not designed for programmatic high-volume use.

Sources:
- EPO CPC Text Categoriser: https://epn.epo.org/cpc-text-categoriser
- EPO news launch: https://www.epo.org/en/news-events/news/new-cpc-text-categoriser-powered-ai
- CPC services on SAP: https://epn.epo.org/cpc/news/ecp/new-cpc-services-available-single-access-portal
- EPO CPC and AI presentation: https://www.wipo.int/edocs/mdocs/classifications/en/ipc_ce_56/ipc_ce_56_p3.pdf

#### 7.3 EPO Open Patent Services (OPS) — CPC retrieval/search (REST API)

The EPO OPS provides RESTful web services for patent data retrieval,
including classification services. This is a **data retrieval** API,
not a prediction/classification API.

**CPC-related endpoints:**
- **CPC Retrieval** — retrieve CPC scheme data.
- **CPC Media retrieval** — retrieve CPC-related media.
- **CPC Search** — search within the CPC scheme.
- **Classification Mapping service** — mapping between classification
  schemes.
- **CPC-I** — Combination-sets and CPCI condensed format.

**Access:**
- Free of charge, available 24/7.
- REST architecture (version 3.2).
- OAuth authentication (register for access credentials).
- Production authority: `ops.epo.org`
- Fair use charter applies.

This API can be used to look up CPC symbols, definitions, and
hierarchy, but **cannot classify text into CPC codes**.

Sources:
- EPO OPS: https://www.epo.org/en/searching-for-patents/data/web-services/ops
- OPS documentation (CPC services §3.6): https://link.epo.org/web/ops_v3.2_documentation_-_version_1.3.19_en.pdf

#### 7.4 IP Australia Classification Prediction API (CPC prediction — REST API, beta)

IP Australia offers a Classification Prediction API that predicts the
top CPC symbol (subgroup level) from a full-text patent specification.

**Access:**
- Test environment: `https://test.api.ipaustralia.gov.au/public/classification-prediction-api/v1/`
- **Not in production** (as of the documentation page).
- OAuth 2.0 (client credentials grant for B2B).
- JSON responses.

**Capabilities:**
- Predicts top CPC symbol at subgroup level.
- Uses state-of-the-art ML and NLP.

**Limitations:**
- Test environment only; not in production.
- Requires IP Australia developer portal registration.
- Not designed for non-Australian use cases.

Source: https://descriptions.api.gov.au/ipaustralia/classification-prediction/ip-australia-classification-prediction-api.html

### 8. Auto-classification approaches

#### 8.1 How patent offices do automated classification

**EPO** operates three AI-based classification systems:

1. **Pre-Classification** — AI engine in production for all patent
   applications. Routes files to the appropriate directorate with
   **90% accuracy**. Uses EP-BERT (upgrading to EP-RoBERTa).
2. **Full CPC Classification** — hierarchical multi-label text
   classification at the simple-family level. CPC has ~250K symbols;
   after aggregation (up to main group or until 50 docs collected),
   ~117K symbols (33% of CPC) are covered. Training on 7M families,
   test on 1M. 800K families from 2021: 60.4% unique symbol coverage,
   95.7% total symbol coverage. The internal tools are named
   **Classera** and **Canopée** (launched 2023). Auto-Classification
   is being rolled out as a Direct File Allocation System.
3. **Re-Classification** — semi-supervised classification with few
   training examples (~10 documents per target symbol). 100K–200K
   documents/year across 50–100 reclassification projects. Goal: 90%+
   quality while minimising manual effort. AI trained by examiner,
   makes suggestions, examiner checks quality of test batch.

**EP-BERT** is a domain-specific BERT model trained from scratch by
the EPO's data science department to "understand" patent terminology
and syntax. It is fine-tuned for pre-classification, classification of
specific CPC sections, and neural ranking for search. EP-BERT is
**not publicly available**.

Sources:
- EPO AI classification (2024): https://www.wipo.int/edocs/mdocs/classifications/en/ipc_ce_56/ipc_ce_56_p3.pdf
- EPO AI classification (2023): https://www.wipo.int/edocs/mdocs/classifications/en/ipc_ce_54/ipc_ce_54_p4.pdf
- EPO AI classification (2022): https://www.wipo.int/edocs/mdocs/classifications/en/ipc_ce_53/ipc_ce_53_p5.pdf
- EP-BERT JURIX 2020 abstract: https://www.cmu.edu/epp/patents/events/jurix2020/abstracts/klenner-bajaja-abstract.html
- EPO IT Report 2023 (Classera, Canopée): https://link.epo.org/web/general/annual-review-2023/en-it-report-2023.pdf

#### 8.2 Google's BERT for Patents

Google's Global Patents Team trained a BERT model on over **100
million patent publications** from the US and other countries using
open-source tooling. The model is used for:
- Prior art searching / novelty determination.
- **Automatically generating classification codes** to assist with
  patent categorisation.
- Autocomplete.

Google Patents' search interface provides **CPC autocomplete
suggestions** by machine-classifying the search query. More weight is
given to terms in the same search box. If the user begins typing a
CPC code, suggestions are restricted to codes with that prefix.

The white paper, Colab notebook, and trained model are publicly
available (released November 2020).

Sources:
- Google Cloud blog: https://cloud.google.com/blog/products/ai-machine-learning/how-ai-improves-patent-analysis
- Google Patents search help (CPC autocomplete): https://support.google.com/faqs/answer/7049475
- Patent set expansion notebook: https://github.com/google/patents-public-data/blob/master/examples/patent_set_expansion.ipynb

#### 8.3 Open-source models

Several open-source models are available for patent classification:

| Model | Labels | Task | Language | Source |
|---|---|---|---|---|
| PatentBERT | 656 CPC subclasses | CPC subclass classification | English | https://github.com/jiehsheng/PatentBERT |
| PatentBERT (PyTorch) | 656 CPC subclasses | CPC subclass classification | English | https://huggingface.co/ZoeYou/patentbert-pytorch |
| ai-patent-cpc-code-classifier | 129 CPC codes (AI-related) | Multi-label CPC from abstracts | English | https://github.com/faysalalmahmud/ai-patent-cpc-code-classifier |
| distilbert-patent-cpc-classifier | 9 CPC sections | CPC section (coarsest level) | English | https://huggingface.co/crismolav/distilbert-patent-cpc-classifier |
| KorPatBERT | Korean patent tasks | Pre-trained patent LM | Korean | https://github.com/kipi-ai/korpatbert |
| ccdv/patent-classification | Multiple | Benchmark dataset | English | Hugging Face (referenced in distilbert model card) |

**PatentBERT** is the most relevant: fine-tuned BERT-base on 3M+ US
patents, classifies at CPC subclass level (656 labels). The paper
shows that patent claims alone are sufficient for classification
(without the full specification). The USPTO-3M dataset and SQL
statements are provided for reproducibility.

**KorPatBERT** is the most relevant precedent for a non-English
patent-specific language model: pre-trained on ~4M Korean patent
documents (120GB corpus, 460M sentences). A similar approach for
Turkish would require a comparable Turkish patent corpus.

**Limitations of open-source models:**
- Most predict at the subclass level (656 labels) or section level (9
  labels), not the full ~250K CPC subgroup level.
- All are trained on English (or Korean) patents; none handle Turkish.
- Multi-label classification (a patent can have multiple CPC codes)
  is not always supported.
- Production quality (90%+ accuracy) requires either the EPO's
  internal models or significant additional training.

Sources:
- PatentBERT paper: https://arxiv.org/pdf/1906.02124
- PatentBERT GitHub: https://github.com/jiehsheng/PatentBERT
- KorPatBERT: https://github.com/kipi-ai/korpatbert

### 9. Turkish-specific classification

#### 9.1 TÜRKPATENT's use of CPC and IPC

TÜRKPATENT classifies in **both IPC and CPC** systems:

- **CPC classification launched in April 2018.** All national patents
  and utility models are classified in CPC for all technical fields.
  PCT International Search Reports (ISRs) are also classified in CPC.
- **IPC classification** continues; documents are published with IPC
  codes. Related IPC codes are based on a concordance list.
- **CPC is used for search** (internal).
- **Pre-classification** during formalities check; **final
  classification** during search and examination. No reclassification
  afterwards.
- CPC was integrated into PATUNA (TÜRKPATENT's internal patent
  documentation system) in March 2018.
- XML data regarding CPC is sent to EPO.
- Before April 2018, documents were only classified and published in
  IPC; CPC was used only for search.

TÜRKPATENT does **not** have its own separate classification system —
it uses the international IPC and CPC systems.

Sources:
- CPC at TÜRKPATENT (6th Annual Meeting): https://link.epo.org/cpc/TURKPATENT+at+6th+CPC+Annual+Meeting.pdf
- CPC at TÜRKPATENT (5th Annual Meeting): https://link.epo.org/cpc/TURKPATENT-+CPC+Fifth+Annual+Meeting.pdf
- TÜRKPATENT metadata statistics: https://www.turkpatent.gov.tr/meta-veri-istatistik
- Leo Patent on classification: https://www.leopatent.com/en/patent-class-selection-consulting/

#### 9.2 TÜRKPATENT classification API

TÜRKPATENT does **not** offer a public classification API. The
TÜRKPATENT search portal (https://www.turkpatent.gov.tr/patent-ve-faydali-model)
supports searching by IPC class and CPC class among other criteria,
but this is a web search interface, not a programmatic API.

A community-built **MCP server** (`markapatent-mcp`) wraps the
TÜRKPATENT search portal, providing programmatic access to search by
IPC/CPC classification. This is an unofficial wrapper, not a
TÜRKPATENT-sanctioned API, and relies on web scraping the portal.

Sources:
- TÜRKPATENT patent search: https://www.turkpatent.gov.tr/patent-ve-faydali-model
- Turklegal patent search guide (IPC/CPC search): https://turklegal.com.tr/en/insights/2021/09/how-to-make-a-patent-search-in-turkey/
- markapatent-mcp: https://github.com/andrianagnostic63/markapatent-mcp
- PulseMCP listing: https://www.pulsemcp.com/servers/saidsurucu-turkpatent-search

#### 9.3 Turkish language and classification

- **WIPO IPCCAT** does not support Turkish among its cross-lingual
  languages (supports Arabic, German, English, Spanish, French,
  Japanese, Korean, Portuguese, Russian, Chinese).
- **EPO CPC Text Categoriser** supports English, French, German only.
- No Turkish-language patent classification model exists in the open-
  source community (KorPatBERT is Korean; all other models are
  English).
- For Turkish-language invention disclosures, the practical path is
  to **translate to English first**, then use an English-based
  classification tool (IPCCAT, CPC Text Categoriser, or an
  open-source model). WIPO Translate or a commercial MT service can
  handle the translation.

### 10. Existing tools for classification suggestion

#### 10.1 Google Patents (CPC autocomplete)

Google Patents machine-classifies the user's search query and
suggests CPC codes as autocomplete suggestions. The underlying model
is a BERT model trained on 100M+ patent publications (see §8.2). The
suggestions appear in the "Search Terms" section of the Google Patents
interface. This is a search feature, not a standalone classification
tool — but it demonstrates that BERT-based classification from short
text (a search query) is production-viable.

Source: https://support.google.com/faqs/answer/7049475

#### 10.2 EPO CPC Text Categoriser

The most accessible public tool for CPC prediction. Web UI, English /
French / German input, 7–1024 words, returns predictions in
"fractions of a second." No API, no Turkish.

Source: https://epn.epo.org/cpc-text-categoriser

#### 10.3 WIPO IPCCAT

The most accessible public tool for IPC prediction. Web service API
available (rate-limited), cross-lingual in 10 languages (not Turkish).
Predictions at class, subclass, main group, or subgroup level with
confidence scores.

Source: https://ipcpub.wipo.int/

#### 10.4 Open-source implementations

- **PatentBERT** — CPC subclass classification (656 labels), BERT-base
  fine-tuned on 3M US patents. Colab notebook available. The most
  production-relevant open-source model, but English-only and subclass-
  level only.
- **ai-patent-cpc-code-classifier** — multi-label CPC classification
  from abstracts, RoBERTa / BERT / DistilRoBERTa, ONNX-quantised,
  deployed on Hugging Face Spaces and Render. Limited to 129 AI-related
  CPC codes.
- **distilbert-patent-cpc-classifier** — CPC section only (9 classes,
  coarsest level). Research/portfolio model, not for production.
- **KorPatBERT** — Korean patent BERT; precedent for language-specific
  patent models but not directly usable for Turkish.

### Recommendation for PatentFlow — CPC/IPC Suggestion

**Feasibility: High for a suggestion tool, moderate for high-
accuracy prediction.** Suggesting candidate CPC/IPC codes for an
invention disclosure is feasible using existing tools and models. The
key decision is whether to use an external API (WIPO IPCCAT, EPO CPC
Text Categoriser), an open-source model (PatentBERT), or an LLM-based
approach.

**Recommended approach:**

1. **Hybrid: LLM-based suggestion + external validation.**
   - Step 1: Use a multilingual LLM (GPT-4o, Claude 3) to analyse the
     invention disclosure and suggest candidate CPC/IPC codes. The LLM
     has knowledge of CPC/IPC from training data and can reason about
     the technical field. Prompt with the CPC/IPC scheme structure and
     ask for top-N candidates with reasoning.
   - Step 2: Validate / refine using the WIPO IPCCAT web service (for
     IPC) if the text is in a supported language, or the EPO CPC Text
     Categoriser (for CPC) if English/French/German.
   - Step 3: For Turkish-language disclosures, translate to English
     first (WIPO Translate or commercial MT), then classify. Present
     results to the user with the Turkish disclosure context.

2. **Why not a custom-trained model?**
   - Training a Turkish-specific patent classification model (à la
     KorPatBERT) requires a large Turkish patent corpus (millions of
     documents) with CPC labels, significant compute, and ML
     expertise. This is not feasible for PatentFlow's MVP phase.
   - PatentBERT and similar models are English-only and predict at the
     subclass level (656 labels), not the full CPC hierarchy.
   - The EPO's EP-BERT is not publicly available.
   - An LLM-based approach leverages the model's existing knowledge of
     CPC/IPC and can handle Turkish input directly, at the cost of
     lower precision than a trained classifier.

3. **CPC/IPC scheme data:**
   - Download the IPC master files from WIPO (freely available, annual
     version) for the IPC scheme hierarchy and definitions.
   - Download the CPC scheme from the EPO (CPC scheme + definitions,
     monthly revision) for the CPC hierarchy.
   - Store locally for fast lookup, hierarchy traversal, and
     definition display. Update annually (IPC) / monthly (CPC) or on
     a reasonable cadence.

4. **Turkish-specific considerations:**
   - Turkish is not supported by IPCCAT or the CPC Text Categoriser.
     Translation to English is the practical path for external
     validation.
   - TÜRKPATENT uses both IPC and CPC; suggest both to the user.
   - TÜRKPATENT publishes with IPC codes; CPC is internal. For user-
     facing suggestions, IPC may be more immediately useful for
     TÜRKPATENT filings, but CPC is increasingly important for search
     and international harmonisation.

5. **What needs custom work:**
   - LLM prompt engineering for CPC/IPC suggestion (structured output
     with code, title, confidence, reasoning).
   - Translation pipeline for Turkish → English (for external API
     validation).
   - Local CPC/IPC scheme storage and hierarchy display.
   - UI for browsing suggested codes, viewing definitions, and
     refining selections.
   - Rate-limit handling for WIPO IPCCAT ("use sparingly" caution).

6. **What can be reused:**
   - WIPO IPCCAT web service (IPC prediction, free, rate-limited).
   - EPO CPC Text Categoriser (CPC prediction, free, web UI — may need
     to remain a manual step or be used via browser automation, which
     is discouraged per the EPATS research).
   - EPO OPS API (CPC scheme retrieval, free, REST).
   - PatentBERT (open-source, CPC subclass, English — as a reference
     or fallback).
   - IPC/CPC master files from WIPO/EPO (free download).

7. **Prerequisites:**
   - The invention disclosure or patent application text must be
     available in PatentFlow.
   - A translation service (WIPO Translate or commercial) must be
     available for Turkish → English.
   - Human review gate (ADR-002) applies — suggestions are research
     assistance, not final classification.

---

## Open questions

### Claim comparison

1. **Turkish LLM validation** — How well do GPT-4o / Claude 3 perform
   on Turkish-language claim decomposition and element matching
   against Turkish prior art? No published benchmark exists. Needs
   validation with real TÜRKPATENT office action examples (3–5 cases
   with attorney review).
2. **Equivalent elements (Art. 89)** — Should the claim comparison
   tool attempt to identify equivalent elements (same function, same
   way, same result) in addition to literal matches? This requires
   deeper semantic reasoning and has higher error risk. If yes, it
   should be a separate, explicitly flagged, higher-confidence-
   threshold step.
3. **Prior art document sourcing** — How will prior-art document text
   be obtained? Must it be uploaded by the user, or will PatentFlow
   retrieve it from a licensed data source (EPO OPS, Google Patents,
   Clarivate)? This is a prerequisite from `prior_art_search.md`.
4. **Chunking strategy** — For long prior-art documents (potentially
   thousands of words), what chunking strategy maximises recall of
   relevant passages while staying within LLM context windows? The
   FiNE-Patents approach (feature-level retrieval) suggests chunking
   at the paragraph level and retrieving per-feature.
5. **Confidence calibration** — How should confidence levels (high /
   medium / low) be assigned? Should this be based on LLM self-
   reported confidence, entailment scores, or a separate calibration
   model?
6. **Dependent claim handling** — Should the tool resolve dependent
   claims into their full feature sets (union with parent claim
   limitations) before comparison, or compare each claim independently?
   Resolving inheritance chains is more accurate but adds complexity.
7. **Multi-claim comparison** — Should the tool compare a single claim
   or all claims in an application against a single prior-art document
   or multiple? The `claim_comparison.md` spec says "user-selected
   claim" — is this sufficient, or do attorneys need batch comparison?

### CPC/IPC suggestion

1. **LLM classification accuracy** — How accurate are GPT-4o / Claude
   3 at suggesting CPC/IPC codes compared to the EPO CPC Text
   Categoriser or WIPO IPCCAT? Needs validation on a test set of
   Turkish invention disclosures with known classifications.
2. **Translation quality impact** — How much does Turkish → English
   translation quality affect classification accuracy? Are there
   technical terms where translation introduces significant error?
3. **CPC vs. IPC priority** — Should PatentFlow suggest CPC, IPC, or
   both? TÜRKPATENT publishes with IPC but classifies internally in
   CPC. For filing preparation, IPC may be more immediately relevant;
   for search, CPC is more precise. User preference needed.
4. **Scheme update cadence** — How often should the local CPC/IPC
   scheme be updated? IPC is annual; CPC is monthly. For a SaaS
   product, quarterly or semi-annual updates may be sufficient, but
   this needs confirmation.
5. **WIPO IPCCAT rate limits** — The service documentation says "use
   sparingly." What are the actual rate limits? Can PatentFlow use it
   for all classification suggestions, or only as a validation step
   for LLM suggestions?
6. **Subgroup-level prediction** — Is subclass-level suggestion
   (PatentBERT's 656 labels) sufficient for PatentFlow users, or do
   they need subgroup-level precision (~250K labels)? Subgroup-level
   prediction requires either the EPO's internal models or significant
   custom training.
7. **TÜRKPATENT search integration** — Should suggested CPC/IPC codes
   be used to automatically search the TÜRKPATENT database for related
   patents? The `markapatent-mcp` community tool demonstrates this is
   possible but unofficial.
8. **CPC definition display** — Should PatentFlow display CPC/IPC
   definitions (the detailed classification instructions) alongside
   suggested codes? The definitions are part of the CPC scheme and
   are essential for attorneys to verify the suggestion. This requires
   storing the full CPC definitions locally.
