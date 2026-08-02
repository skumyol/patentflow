# Repository Tree

```text
.
├── .github
│   ├── ISSUE_TEMPLATE
│   │   └── spec_task.md
│   └── pull_request_template.md
├── adr
│   ├── ADR-001-modular-monolith.md
│   ├── ADR-002-human-review-for-ai.md
│   └── ADR-003-csv-import-before-direct-marksoft-integration.md
├── backlog
│   ├── mvp_epics.md
│   ├── release_plan.md
│   └── sprint_0.md
├── docs
│   ├── competitive_research_matrix.md
│   ├── domain_assumptions.md
│   ├── glossary_tr_en.md
│   ├── product_brief.md
│   ├── source_notes.md
│   └── user_roles.md
├── engineering
│   ├── ai
│   │   └── ai_orchestration.md
│   ├── backend
│   │   ├── api_guidelines.md
│   │   └── service_boundaries.md
│   ├── database
│   │   └── schema_notes.md
│   ├── devops
│   │   └── deployment.md
│   ├── frontend
│   │   └── ui_architecture.md
│   └── qa
│       └── test_strategy.md
├── prototypes
│   ├── interaction_flows
│   │   └── upload_to_draft.md
│   └── screen_specs
│       ├── 01_dashboard_today_ip_desk.md
│       ├── 02_matter_list.md
│       ├── 03_patent_matter_cockpit.md
│       ├── 04_upload_official_letter.md
│       ├── 05_extraction_review.md
│       ├── 06_ai_draft_studio.md
│       ├── 07_draft_review.md
│       ├── 08_deadline_explainability.md
│       ├── 09_client_portal_status.md
│       └── 10_admin_templates.md
├── research
│   ├── competitor_review_template.md
│   ├── interview_questions.md
│   └── legal_research_backlog.md
├── specs
│   ├── _templates
│   │   ├── adr_template.md
│   │   ├── api_spec_template.md
│   │   ├── feature_spec_template.md
│   │   ├── module_spec_template.md
│   │   └── prompt_contract_template.md
│   ├── modules
│   │   ├── 01_foundation
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── data_model.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 02_matters
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── csv_marksoft_import.feature.md
│   │   │   ├── data_model.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── patent_matter_cockpit.feature.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 03_documents
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── data_model.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── ocr_pipeline.md
│   │   │   ├── official_letter_parser.feature.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 04_deadlines
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── data_model.md
│   │   │   ├── deadline_rule_engine.feature.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── reminder_system.feature.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 05_ai_draft_studio
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── data_model.md
│   │   │   ├── evaluation.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── prompt_contracts.md
│   │   │   ├── quality_risks.md
│   │   │   ├── rag_context.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 06_client_portal
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── client_status_page.feature.md
│   │   │   ├── data_model.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 07_reporting
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── data_model.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── module.spec.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   ├── 08_integrations
│   │   │   ├── acceptance_tests.md
│   │   │   ├── api_contract.md
│   │   │   ├── data_model.md
│   │   │   ├── epats_helper.md
│   │   │   ├── implementation_plan.md
│   │   │   ├── marksoft_bridge.md
│   │   │   ├── module.spec.md
│   │   │   ├── quality_risks.md
│   │   │   ├── README.md
│   │   │   ├── todos.md
│   │   │   └── user_stories.md
│   │   └── 09_future_patent_intelligence
│   │       ├── acceptance_tests.md
│   │       ├── api_contract.md
│   │       ├── claim_comparison.md
│   │       ├── data_model.md
│   │       ├── implementation_plan.md
│   │       ├── module.spec.md
│   │       ├── prior_art_search.md
│   │       ├── quality_risks.md
│   │       ├── README.md
│   │       ├── todos.md
│   │       └── user_stories.md
│   ├── system
│   │   ├── ai_governance.md
│   │   ├── architecture.md
│   │   ├── data_model_overview.md
│   │   ├── integration_strategy.md
│   │   ├── non_functional_requirements.md
│   │   ├── security_kvkk.md
│   │   └── system_overview.md
│   └── README.md
├── README.md
├── repo_manifest.json
├── ROADMAP.md
├── SPEC_DRIVEN_DEVELOPMENT.md
└── TODO.md
```
