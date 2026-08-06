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
}

/** A deadline joined to its file, from `GET /deadlines` (spec 009). Carries
 * the file context so a cross-file list row needs no follow-up request. */
export interface DeadlineWithFile extends DeadlineRecord {
  file_id: string;
  application_no: string;
  file_title: string | null;
}

export interface FileDetail extends FileRecord {
  documents: DocumentRecord[];
  deadlines: DeadlineRecord[];
}

export type TemplateName = "itiraz" | "savunma" | "email";

export type DraftStatus = "pending" | "ready" | "failed" | string;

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
