// Shapes mirror the backend REST contract exactly (see spec 007 task brief).

export type UserRole = "staff" | "client";

export interface CurrentUser {
  user_id: string;
  email: string;
  firm_id: string;
  firm_name: string;
  role: UserRole;
}

/** A client's own file, from `GET /portal/files` (spec 010). Deliberately has
 * no documents or drafts — clients never see either. */
export interface PortalFile {
  id: string;
  application_no: string;
  title: string | null;
  status: string;
  filing_date: string | null;
  deadlines: DeadlineRecord[];
}

export interface ClientAccount {
  id: string;
  email: string;
}

export interface FileRecord {
  id: string;
  application_no: string;
  // Nullable on the backend (PatentFileOut.title) — the create form requires
  // it, but a file imported another way may not have one.
  title: string | null;
  status: string;
  filing_date: string | null;
  applicant: string | null;
  inventor: string | null;
  // IP matter type (ADR-0008): patent | trademark | design | utility_model.
  // Null = unspecified (legacy rows, CSV without ip_type column).
  ip_type: string | null;
  // Which client login can see this file in the portal; null = none (spec 010).
  client_user_id: string | null;
  created_at: string;
}

export type ProcessedStatus = "pending" | "processed" | "failed";

export interface DocumentRecord {
  id: string;
  document_type: string;
  original_filename: string | null;
  processed_status: ProcessedStatus;
  // Why the OCR failed. The backend has recorded this since spec 003; the UI
  // showed a bare "İşlenemedi" without it.
  processing_error: string | null;
  ocr_text: string | null;
  extracted_data: Record<string, unknown> | null;
  upload_date: string;
}

export interface DeadlineRecord {
  id: string;
  deadline_type: string;
  due_date: string;
  description: string | null;
  status: string;
  // Explainability fields (spec 023 / ADR-005). All nullable: manual and
  // pre-migration deadlines have rule_id = null, confidence = null.
  rule_id: string | null;
  basis_date: string | null;
  offset_days: number | null;
  confidence: string | null;
}

/** A deadline joined to its file, from `GET /deadlines` (spec 009). Carries
 * the file context so a cross-file list row needs no follow-up request. */
export interface DeadlineWithFile extends DeadlineRecord {
  file_id: string;
  application_no: string;
  file_title: string | null;
}

/** A needs_review deadline with explainability, from `GET /deadlines/review`
 * (spec 023). Extends DeadlineWithFile with the rule's Turkish description. */
export interface DeadlineReview extends DeadlineWithFile {
  rule_description_tr: string | null;
}

/** A per-firm configurable deadline rule, from `GET /api/deadline-rules`
 * (spec 029). Staff can edit offsets, mark verified (legal_source), and
 * add custom rules. */
export interface DeadlineRuleConfig {
  id: string;
  rule_id: string;
  action_keyword: string;
  offset_days: number;
  basis: string;
  legal_source: string | null;
  description_tr: string;
  is_active: boolean;
}

export interface FileDetail extends FileRecord {
  documents: DocumentRecord[];
  deadlines: DeadlineRecord[];
}

export type TemplateName = "itiraz" | "savunma" | "email";

export type DraftStatus =
  | "pending"
  | "ready"
  | "failed"
  | "approved"
  | "rejected"
  | string;

export interface DraftRecord {
  id: string;
  template_name: TemplateName;
  output_text?: string | null;
  status: DraftStatus;
  created_at?: string;
}

export type WsMessage =
  | {
      type: "document_processed";
      document_id: string;
      processed_status: ProcessedStatus;
    }
  | { type: "draft_ready"; draft_id: string; file_id: string };

/** One audit trail row, from `GET /audit` (spec 014). `actor_email` is null
 * for system actions (extraction); `metadata` is a free-form JSONB blob. */
export interface AuditEvent {
  id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  target_type: string;
  target_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

/** One parsed CSV row from `POST /files/import` preview (spec 015). */
export interface ImportRowResult {
  row_number: number;
  application_no: string | null;
  title: string | null;
  filing_date: string | null;
  applicant: string | null;
  inventor: string | null;
  valid: boolean;
  errors: string[];
}

export interface ImportPreview {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  duplicates: number;
  rows: ImportRowResult[];
  session_token: string;
  error: string | null;
}

export interface ImportResult {
  created: number;
  file_ids: string[];
}

/** Firm-wide operational metrics from `GET /reports` (spec 018). */
export interface ReportSummary {
  matters_by_status: Record<string, number>;
  overdue_deadlines: number;
  deadlines_due_within_30_days: number;
  ai_drafts_by_state: Record<string, number>;
  ai_drafts_accepted_share: number;
}

/** ETEBS tebliğ integration status (spec 025). */
export interface ETEBSPullSummary {
  ingested: number;
  skipped: number;
  failed: number;
}

export interface ETEBSStatus {
  connected: boolean;
  token_set_at: string | null;
  expires_at: string | null;
  last_pull_at: string | null;
  last_pull_summary: ETEBSPullSummary | null;
}

export interface ETEBSTokenAck {
  set_at: string;
  expires_at: string;
}

export interface ETEBSPullResponse {
  status: string;
  message: string;
}

export interface ETEBSInboxRow {
  document_id: string;
  evrak_no: string;
  dosya_no: string;
  dosya_turu: string;
  belge_aciklamasi: string;
  teblig_tarihi: string | null;
  file_id: string | null;
  application_no: string | null;
  applicant: string | null;
  processed_status: string;
  action_hint: string | null;
  deadline_date: string | null;
  review_state: "needs_review" | "ready" | "urgent";
}

/** Deadline urgency counts for nav badge and dashboard alert (spec 022).
 * Each count is independent (not cumulative). */
export interface DeadlineUrgency {
  overdue: number;
  due_today: number;
  due_within_7_days: number;
  due_within_30_days: number;
}

/** A computed or paid annuity for a patent, from `GET /api/annuities`
 * (spec 030). Annuity deadlines are computed from filing_date, not
 * stored in the deadlines table. */
export interface AnnuityRecord {
  file_id: string;
  application_no: string;
  file_title: string | null;
  filing_date: string;
  annuity_year: number;
  due_date: string;
  grace_deadline: string;
  fee_total: number | null;
  is_overdue: boolean;
  is_in_grace: boolean;
  status: "unpaid" | "paid" | "lapsed";
  paid_date: string | null;
  paid_amount: number | null;
}

/** A fee schedule entry, from `GET /api/fee-schedule` (spec 030). Global
 * reference data — not tenant-scoped. */
export interface FeeScheduleEntry {
  id: string;
  fee_code: string;
  description_tr: string;
  annuity_year: number | null;
  base_amount: number;
  vat_amount: number;
  statutory_charge: number;
  total_amount: number;
  currency: string;
  effective_from: string;
  effective_to: string | null;
  source_description: string | null;
}

/** An EPATS checklist item, from `GET /api/epats-checklists` (spec 031). */
export interface ChecklistItem {
  id: string;
  label: string;
  is_checked: boolean;
  checked_at: string | null;
  sort_order: number;
}

/** An EPATS action checklist for a matter, from `GET /api/epats-checklists`
 * (spec 031). Preparation/tracking only — PatentFlow does not file in EPATS. */
export interface EpatsChecklist {
  id: string;
  file_id: string;
  action_type: string;
  title: string;
  status: "preparing" | "filed" | "cancelled";
  filed_date: string | null;
  filed_by: string | null;
  receipt_document_id: string | null;
  notes: string | null;
  items: ChecklistItem[];
}

/** Portfolio analytics from `GET /api/analytics/portfolio` (spec 032). */
export interface DeadlineRiskDistribution {
  overdue: number;
  due_within_7_days: number;
  due_within_30_days: number;
  in_grace_period: number;
  completed_this_month: number;
  cancelled: number;
}

export interface AnnuityExposure {
  next_year_total: number;
  next_year_count: number;
  year_after_total: number;
  year_after_count: number;
  three_year_total: number;
  three_year_count: number;
  at_risk_count: number;
  at_risk_total: number;
}

export interface PortfolioAnalytics {
  matters_by_ip_type: Record<string, number>;
  matters_by_status: Record<string, number>;
  filings_by_year: Record<string, number>;
  deadline_risk: DeadlineRiskDistribution;
  annuity_exposure: AnnuityExposure;
}

/** Prior-art search types (spec 033). */

/** A prior-art search result, from `GET /api/prior-art/searches/{id}`. */
export interface PriorArtResult {
  id: string;
  similarity_score: number;
  title: string;
  abstract: string | null;
  applicants: string[];
  inventors: string[];
  ipc_classes: string[];
  cpc_classes: string[];
  filing_date: string | null;
  publication_date: string | null;
  priority_date: string | null;
  family_id: string | null;
  url: string;
  rank: number;
  reviewed: boolean;
  relevant: boolean | null;
  notes: string | null;
}

/** A prior-art search record, from `GET /api/prior-art/searches/{id}`. */
export interface PriorArtSearch {
  id: string;
  file_id: string | null;
  query_text: string;
  extracted_keywords: string[];
  extracted_classes: string[];
  status: "pending" | "completed" | "failed";
  result_count: number;
  novelty_risk: "low" | "moderate" | "high" | null;
  risk_summary: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  results: PriorArtResult[];
}

/** Summary for list view, from `GET /api/prior-art/searches`. */
export interface PriorArtSearchSummary {
  id: string;
  file_id: string | null;
  query_text: string;
  status: "pending" | "completed" | "failed";
  result_count: number;
  novelty_risk: "low" | "moderate" | "high" | null;
  created_at: string;
  completed_at: string | null;
}

/** Corpus stats from `GET /api/prior-art/corpus-stats`. */
export interface CorpusStats {
  total_patents: number;
  embedded_count: number;
  last_sync_at: string | null;
}

/** Classification suggestion (spec 034). */
export interface ClassificationSuggestion {
  id: string;
  scheme: "ipc" | "cpc";
  code: string;
  code_title: string | null;
  reasoning: string | null;
  confidence: "high" | "medium" | "low";
  status: "pending" | "accepted" | "rejected";
  model_used: string | null;
  created_at: string;
  reviewed_at: string | null;
  reviewed_by: string | null;
}

/** Accepted classification codes on a file (spec 034). */
export interface FileClassification {
  ipc_classes: string[];
  cpc_classes: string[];
}

/** Per-firm SMTP settings status (ADR-0015 / spec 036). */
export interface SmtpSettingsStatus {
  smtp_configured: boolean;
}

/** Per-firm SMS settings status (ADR-0016 / spec 036). */
export interface SmsSettingsStatus {
  sms_configured: boolean;
}

/** Per-firm reminder cadence (spec 038). */
export interface ReminderSettings {
  reminder_days: number[];
  sms_reminder_levels: number[];
  source: "per_firm" | "global_default";
}

/** Claim comparison element (spec 035). */
export interface ClaimComparisonElement {
  id: string;
  element_text: string;
  sort_order: number;
  verdict: "found" | "not_found" | "partial";
  confidence: "high" | "medium" | "low";
  source_snippet: string | null;
  reasoning: string | null;
  argument_opportunity: string | null;
  notes: string | null;
}

/** Claim comparison (spec 035). */
export interface ClaimComparison {
  id: string;
  file_id: string;
  claim_text: string;
  claim_label: string | null;
  prior_art_document_id: string;
  status: "pending" | "completed" | "failed";
  error_message: string | null;
  model_used: string | null;
  created_by: string;
  created_at: string;
  completed_at: string | null;
  elements: ClaimComparisonElement[];
}

/** Claim comparison summary (list view, spec 035). */
export interface ClaimComparisonSummary {
  id: string;
  claim_label: string | null;
  status: "pending" | "completed" | "failed";
  created_at: string;
  completed_at: string | null;
  element_count: number;
}
