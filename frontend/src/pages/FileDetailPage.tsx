import {
  type ChangeEvent,
  Fragment,
  type SubmitEvent,
  useCallback,
  useEffect,
  useState,
} from "react";
import { Link, useNavigate, useParams } from "react-router";
import { AIBox } from "../components/AIBox";
import { AppShell } from "../components/AppShell";
import { DeadlineRow } from "../components/DeadlineRow";
import { DocUploadCard } from "../components/DocUploadCard";
import { StatusTag } from "../components/StatusTag";
import { apiClient } from "../lib/apiClient";
import {
  compareDeadlines,
  deadlineTagFor,
  documentTypeLabel,
  draftTagFor,
  extractedFieldLabel,
  extractedFieldOrder,
  fileStatusLabel,
  formatDate,
  ipTypeLabel,
  statusTagFor,
} from "../lib/status";
import { subscribeWebSocket } from "../lib/ws";
import type {
  AnnuityRecord,
  ClaimComparisonSummary,
  ClassificationSuggestion,
  ClientAccount,
  DeadlineRecord,
  DraftRecord,
  EpatsChecklist,
  FileClassification,
  FileDetail,
  PriorArtSearchSummary,
  TemplateName,
} from "../types";

const TEMPLATES: { name: TemplateName; label: string }[] = [
  { name: "itiraz", label: "İtiraz taslağı" },
  { name: "savunma", label: "Savunma taslağı" },
  { name: "email", label: "E-posta taslağı" },
];

/** EPATS action types (spec 031). Labels match the backend templates. */
const EPATS_ACTION_TYPES: { value: string; label: string }[] = [
  { value: "search_request", label: "Araştırma raporu talebi" },
  { value: "examination_request", label: "İnceleme talebi" },
  { value: "annuity_payment", label: "Yıllık ücret ödemesi" },
  { value: "response_to_oa", label: "Office action cevabı" },
  { value: "divisional", label: "Bölünmüş başvuru" },
  { value: "pct_national_phase", label: "PCT ulusal faz" },
];

/** Flatten `extracted_data` into displayable [key, text] pairs, dropping
 * anything the extractor didn't find. Dates arrive as ISO strings inside a
 * list, so arrays get formatted element-wise rather than stringified. */
function extractedEntries(
  data: Record<string, unknown> | null,
): [string, string][] {
  if (!data) return [];
  const entries: [string, string][] = [];
  for (const [key, value] of Object.entries(data)) {
    if (value === null || value === undefined || value === "") continue;
    if (Array.isArray(value)) {
      if (value.length === 0) continue;
      entries.push([
        key,
        value
          .map((v) => (key === "dates" ? formatDate(String(v)) : String(v)))
          .join(", "),
      ]);
    } else {
      entries.push([key, String(value)]);
    }
  }
  return entries.sort(
    ([a], [b]) => extractedFieldOrder(a) - extractedFieldOrder(b),
  );
}

export function FileDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [file, setFile] = useState<FileDetail | null>(null);
  const [drafts, setDrafts] = useState<DraftRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [pendingTemplate, setPendingTemplate] = useState<TemplateName | null>(
    null,
  );
  const [draftError, setDraftError] = useState<string | null>(null);
  // Draft review (spec 016): per-draft editable text + review state.
  const [editingDraftId, setEditingDraftId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [clients, setClients] = useState<ClientAccount[]>([]);
  const [assignError, setAssignError] = useState<string | null>(null);
  // Manual deadline create/edit (spec 013). The file detail page is
  // staff-only (ProtectedRoute defaults to staff; clients are redirected to
  // /portal), so these controls need no role gate here.
  const [showDeadlineForm, setShowDeadlineForm] = useState(false);
  const [deadlineForm, setDeadlineForm] = useState({
    deadline_type: "",
    due_date: "",
    description: "",
  });
  const [deadlineError, setDeadlineError] = useState<string | null>(null);
  const [editingDeadlineId, setEditingDeadlineId] = useState<string | null>(
    null,
  );
  const [editForm, setEditForm] = useState({
    deadline_type: "",
    due_date: "",
    description: "",
    status: "",
  });
  // Annuities (spec 030): patent renewal fee timeline + payment recording.
  const [annuities, setAnnuities] = useState<AnnuityRecord[]>([]);
  const [annuityError, setAnnuityError] = useState<string | null>(null);
  const [payingYear, setPayingYear] = useState<number | null>(null);
  const [payForm, setPayForm] = useState({
    paid_date: "",
    paid_amount: "",
    is_grace_period: false,
  });
  // EPATS checklists (spec 031): preparation/tracking only.
  const [checklists, setChecklists] = useState<EpatsChecklist[]>([]);
  const [checklistError, setChecklistError] = useState<string | null>(null);
  const [showChecklistForm, setShowChecklistForm] = useState(false);
  const [newChecklist, setNewChecklist] = useState({
    action_type: "search_request",
    title: "",
  });
  const [filingChecklistId, setFilingChecklistId] = useState<string | null>(
    null,
  );
  const [fileForm, setFileForm] = useState({ filed_date: "" });
  // Classification suggestions (spec 034): CPC/IPC code suggestion + review.
  const [classification, setClassification] = useState<FileClassification>({
    ipc_classes: [],
    cpc_classes: [],
  });
  const [suggestions, setSuggestions] = useState<ClassificationSuggestion[]>(
    [],
  );
  const [classificationError, setClassificationError] = useState<string | null>(
    null,
  );
  const [showClassForm, setShowClassForm] = useState(false);
  const [classLoading, setClassLoading] = useState(false);
  const [classForm, setClassForm] = useState({
    text_source: "file" as "file" | "document" | "override",
    text_override: "",
    keep_rejected: true,
  });
  // Prior-art searches (spec 033): semantic search against TR patent corpus.
  const [priorArtSearches, setPriorArtSearches] = useState<
    PriorArtSearchSummary[]
  >([]);
  const [priorArtError, setPriorArtError] = useState<string | null>(null);
  const [showPriorArtForm, setShowPriorArtForm] = useState(false);
  const [priorArtQuery, setPriorArtQuery] = useState("");
  const [submittingPriorArt, setSubmittingPriorArt] = useState(false);
  // Claim comparison (spec 035): LLM-based element-by-element comparison.
  const [claimComparisons, setClaimComparisons] = useState<
    ClaimComparisonSummary[]
  >([]);
  const [showClaimForm, setShowClaimForm] = useState(false);
  const [claimText, setClaimText] = useState("");
  const [claimLabel, setClaimLabel] = useState("");
  const [priorArtDocId, setPriorArtDocId] = useState("");
  const [submittingClaim, setSubmittingClaim] = useState(false);
  const [claimError, setClaimError] = useState<string | null>(null);

  const loadFile = useCallback(() => {
    if (!id) return;
    return apiClient.get<FileDetail>(`/files/${id}`).then(setFile);
  }, [id]);

  const loadDrafts = useCallback(() => {
    if (!id) return;
    return apiClient.get<DraftRecord[]>(`/files/${id}/drafts`).then(setDrafts);
  }, [id]);

  const loadAnnuities = useCallback(() => {
    if (!id) return;
    return apiClient
      .get<AnnuityRecord[]>(`/api/annuities/${id}`)
      .then(setAnnuities)
      .catch(() => {
        // 400 for non-patents is expected — silently skip.
        setAnnuities([]);
      });
  }, [id]);

  const loadChecklists = useCallback(() => {
    if (!id) return;
    return apiClient
      .get<EpatsChecklist[]>(`/api/epats-checklists?file_id=${id}`)
      .then(setChecklists)
      .catch(() => setChecklists([]));
  }, [id]);

  const loadPriorArtSearches = useCallback(() => {
    if (!id) return;
    return apiClient
      .get<PriorArtSearchSummary[]>(`/api/prior-art/searches?file_id=${id}`)
      .then(setPriorArtSearches)
      .catch(() => setPriorArtSearches([]));
  }, [id]);

  const loadClassification = useCallback(() => {
    if (!id) return;
    Promise.all([
      apiClient.get<FileClassification>(`/api/files/${id}/classification`),
      apiClient.get<ClassificationSuggestion[]>(
        `/api/files/${id}/classification/suggestions`,
      ),
    ])
      .then(([cls, sugg]) => {
        setClassification(cls);
        setSuggestions(sugg);
      })
      .catch(() => {
        setClassification({ ipc_classes: [], cpc_classes: [] });
        setSuggestions([]);
      });
  }, [id]);

  const loadClaimComparisons = useCallback(() => {
    if (!id) return;
    return apiClient
      .get<ClaimComparisonSummary[]>(`/api/files/${id}/claim-comparisons`)
      .then(setClaimComparisons)
      .catch(() => setClaimComparisons([]));
  }, [id]);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      loadFile(),
      loadDrafts(),
      loadChecklists(),
      loadPriorArtSearches(),
      loadClassification(),
      loadClaimComparisons(),
    ]).finally(() => setLoading(false));
  }, [
    loadFile,
    loadDrafts,
    loadChecklists,
    loadPriorArtSearches,
    loadClassification,
    loadClaimComparisons,
  ]);

  // Annuities are fetched after the file loads, so we only fetch for patents.
  useEffect(() => {
    if (file?.ip_type === "patent") {
      loadAnnuities();
    }
  }, [file?.ip_type, loadAnnuities]);

  useEffect(() => {
    // Populates the client-assignment dropdown. Failing softly on purpose:
    // a firm with no client accounts is the normal case, and this must not
    // take the whole file page down with it.
    apiClient
      .get<ClientAccount[]>("/clients")
      .then(setClients)
      .catch(() => setClients([]));
  }, []);

  useEffect(() => {
    if (!id) return;
    return subscribeWebSocket((msg) => {
      if (msg.type === "document_processed") {
        setFile((prev) =>
          prev
            ? {
                ...prev,
                documents: prev.documents.map((doc) =>
                  doc.id === msg.document_id
                    ? { ...doc, processed_status: msg.processed_status }
                    : doc,
                ),
              }
            : prev,
        );
        // Extraction may have created new deadlines alongside the status flip.
        loadFile();
      } else if (msg.type === "draft_ready" && msg.file_id === id) {
        setPendingTemplate(null);
        loadDrafts();
      }
    });
  }, [id, loadFile, loadDrafts]);

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0];
    event.target.value = "";
    if (!selected || !id) return;
    setUploadError(null);
    setUploading(true);
    try {
      const body = new FormData();
      body.append("file", selected);
      const doc = await apiClient.post<FileDetail["documents"][number]>(
        `/files/${id}/documents`,
        body,
      );
      setFile((prev) =>
        prev ? { ...prev, documents: [doc, ...prev.documents] } : prev,
      );
    } catch {
      setUploadError("Belge yüklenemedi.");
    } finally {
      setUploading(false);
    }
  }

  async function handleGenerateDraft(templateName: TemplateName) {
    if (!id) return;
    setDraftError(null);
    setPendingTemplate(templateName);
    try {
      const draft = await apiClient.post<DraftRecord>(`/files/${id}/drafts`, {
        template_name: templateName,
        params: {},
      });
      setDrafts((prev) => [draft, ...prev]);
    } catch {
      // Swallowing this left the button silently re-enabled with nothing to
      // show for the click.
      setDraftError("Taslak isteği gönderilemedi.");
      setPendingTemplate(null);
    }
  }

  async function handleAssignClient(clientUserId: string | null) {
    if (!id) return;
    setAssignError(null);
    try {
      const updated = await apiClient.patch<FileDetail>(`/files/${id}/client`, {
        client_user_id: clientUserId,
      });
      // PATCH returns PatentFileOut (no documents/deadlines), so merge rather
      // than replace — assigning a client must not blank the rest of the page.
      setFile((prev) =>
        prev ? { ...prev, client_user_id: updated.client_user_id } : prev,
      );
    } catch {
      setAssignError("Müvekkil ataması güncellenemedi.");
    }
  }

  async function copyDraft(text: string) {
    await navigator.clipboard.writeText(text);
  }

  // --- Draft review (spec 016) ---

  function startEditDraft(draft: DraftRecord) {
    setEditingDraftId(draft.id);
    setEditText(draft.output_text ?? "");
  }

  async function saveDraftEdit(draft: DraftRecord) {
    try {
      const updated = await apiClient.patch<DraftRecord>(
        `/drafts/${draft.id}`,
        { output_text: editText },
      );
      setDrafts((prev) => prev.map((d) => (d.id === draft.id ? updated : d)));
      setEditingDraftId(null);
    } catch {
      setDraftError("Taslak kaydedilemedi.");
    }
  }

  async function reviewDraft(
    draft: DraftRecord,
    nextStatus: "approved" | "rejected",
  ) {
    // If editing, send the edited text with the status so the approved text
    // is the edited version (atomic on the backend).
    const payload: { status: "approved" | "rejected"; output_text?: string } = {
      status: nextStatus,
    };
    if (editingDraftId === draft.id) {
      payload.output_text = editText;
    }
    try {
      const updated = await apiClient.patch<DraftRecord>(
        `/drafts/${draft.id}`,
        payload,
      );
      setDrafts((prev) => prev.map((d) => (d.id === draft.id ? updated : d)));
      setEditingDraftId(null);
    } catch {
      setDraftError(
        nextStatus === "approved"
          ? "Taslak onaylanamadı."
          : "Taslak reddedilemedi.",
      );
    }
  }

  async function handleCreateDeadline(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!id) return;
    setDeadlineError(null);
    try {
      const created = await apiClient.post<DeadlineRecord>(
        `/files/${id}/deadlines`,
        {
          deadline_type: deadlineForm.deadline_type,
          due_date: deadlineForm.due_date,
          description: deadlineForm.description || undefined,
        },
      );
      setFile((prev) =>
        prev ? { ...prev, deadlines: [...prev.deadlines, created] } : prev,
      );
      setDeadlineForm({ deadline_type: "", due_date: "", description: "" });
      setShowDeadlineForm(false);
    } catch {
      setDeadlineError("Süre eklenemedi.");
    }
  }

  function startEditDeadline(deadline: DeadlineRecord) {
    setEditingDeadlineId(deadline.id);
    setEditForm({
      deadline_type: deadline.deadline_type,
      due_date: deadline.due_date,
      description: deadline.description ?? "",
      status: deadline.status,
    });
  }

  async function handleUpdateDeadline(deadlineId: string) {
    setDeadlineError(null);
    try {
      const updated = await apiClient.patch<DeadlineRecord>(
        `/deadlines/${deadlineId}`,
        {
          deadline_type: editForm.deadline_type,
          due_date: editForm.due_date,
          description: editForm.description || undefined,
          status: editForm.status,
        },
      );
      setFile((prev) =>
        prev
          ? {
              ...prev,
              deadlines: prev.deadlines.map((d) =>
                d.id === deadlineId ? updated : d,
              ),
            }
          : prev,
      );
      setEditingDeadlineId(null);
    } catch {
      setDeadlineError("Süre güncellenemedi.");
    }
  }

  async function handleDeadlineStatus(
    deadline: DeadlineRecord,
    nextStatus: "completed" | "cancelled" | "pending",
  ) {
    // Optimistic update, rollback on error — same pattern as the client
    // assign select. A stuck "Tamamlandı" tag that the server rejected is
    // worse than a brief flash back.
    setFile((prev) =>
      prev
        ? {
            ...prev,
            deadlines: prev.deadlines.map((d) =>
              d.id === deadline.id ? { ...d, status: nextStatus } : d,
            ),
          }
        : prev,
    );
    try {
      const updated = await apiClient.patch<DeadlineRecord>(
        `/deadlines/${deadline.id}`,
        { status: nextStatus },
      );
      setFile((prev) =>
        prev
          ? {
              ...prev,
              deadlines: prev.deadlines.map((d) =>
                d.id === deadline.id ? updated : d,
              ),
            }
          : prev,
      );
    } catch {
      // Roll back to the pre-patch state by reloading.
      loadFile();
      setDeadlineError("Süre durumu güncellenemedi.");
    }
  }

  async function handleAnnuityPay(annuityYear: number) {
    if (!id || !payForm.paid_date || !payForm.paid_amount) return;
    setAnnuityError(null);
    try {
      await apiClient.post(`/api/annuities/${id}/${annuityYear}/pay`, {
        paid_date: payForm.paid_date,
        paid_amount: Number.parseFloat(payForm.paid_amount),
        is_grace_period: payForm.is_grace_period,
      });
      setPayingYear(null);
      setPayForm({ paid_date: "", paid_amount: "", is_grace_period: false });
      loadAnnuities();
    } catch {
      setAnnuityError("Ödeme kaydedilemedi.");
    }
  }

  async function handleCreateChecklist(e: React.FormEvent) {
    e.preventDefault();
    if (!id || !newChecklist.title) return;
    setChecklistError(null);
    try {
      await apiClient.post("/api/epats-checklists", {
        file_id: id,
        action_type: newChecklist.action_type,
        title: newChecklist.title,
      });
      setShowChecklistForm(false);
      setNewChecklist({ action_type: "search_request", title: "" });
      loadChecklists();
    } catch {
      setChecklistError("İşlem listesi oluşturulamadı.");
    }
  }

  async function handleToggleItem(
    checklistId: string,
    itemId: string,
    checked: boolean,
  ) {
    try {
      await apiClient.patch(
        `/api/epats-checklists/${checklistId}/items/${itemId}`,
        { is_checked: checked },
      );
      loadChecklists();
    } catch {
      setChecklistError("Öğe güncellenemedi.");
    }
  }

  async function handleRecordFiling(checklistId: string) {
    if (!fileForm.filed_date) return;
    setChecklistError(null);
    try {
      await apiClient.post(`/api/epats-checklists/${checklistId}/file`, {
        filed_date: fileForm.filed_date,
      });
      setFilingChecklistId(null);
      setFileForm({ filed_date: "" });
      loadChecklists();
    } catch {
      setChecklistError("İşlem kaydedilemedi.");
    }
  }

  async function handleCancelChecklist(checklistId: string) {
    setChecklistError(null);
    try {
      await apiClient.delete(`/api/epats-checklists/${checklistId}`);
      loadChecklists();
    } catch {
      setChecklistError("İşlem iptal edilemedi.");
    }
  }

  async function handleSuggestClassification() {
    if (!id) return;
    setClassLoading(true);
    setClassificationError(null);
    try {
      await apiClient.post(`/api/files/${id}/classification/suggest`, {
        scheme: "both",
        text_source: classForm.text_source,
        text_override:
          classForm.text_source === "override" ? classForm.text_override : null,
        keep_rejected: classForm.keep_rejected,
      });
      setShowClassForm(false);
      // Poll for suggestions to appear
      setTimeout(() => loadClassification(), 2000);
    } catch {
      setClassificationError(
        "Öneri alınamadı. OpenRouter API anahtarı gerekli olabilir.",
      );
    } finally {
      setClassLoading(false);
    }
  }

  async function handleReviewSuggestion(
    suggestionId: string,
    newStatus: "accepted" | "rejected",
  ) {
    setClassificationError(null);
    try {
      await apiClient.patch(`/api/classification-suggestions/${suggestionId}`, {
        status: newStatus,
      });
      loadClassification();
    } catch {
      setClassificationError("Öneri güncellenemedi.");
    }
  }

  async function handleCreatePriorArtSearch() {
    if (!id || priorArtQuery.trim().length < 50) return;
    setSubmittingPriorArt(true);
    setPriorArtError(null);
    try {
      await apiClient.post("/api/prior-art/searches", {
        query_text: priorArtQuery,
        file_id: id,
      });
      setShowPriorArtForm(false);
      setPriorArtQuery("");
      loadPriorArtSearches();
    } catch {
      setPriorArtError("Arama oluşturulamadı. Metin en az 50 karakter olmalı.");
    } finally {
      setSubmittingPriorArt(false);
    }
  }

  async function handleCreateClaimComparison() {
    if (!id || claimText.trim().length < 50 || !priorArtDocId) return;
    setSubmittingClaim(true);
    setClaimError(null);
    try {
      const result = await apiClient.post<{
        id: string;
      }>(`/api/files/${id}/claim-comparisons`, {
        claim_text: claimText,
        claim_label: claimLabel || null,
        prior_art_document_id: priorArtDocId,
      });
      setShowClaimForm(false);
      setClaimText("");
      setClaimLabel("");
      setPriorArtDocId("");
      loadClaimComparisons();
      // Navigate to the comparison page
      navigate(`/files/${id}/claim-comparison/${result.id}`);
    } catch {
      setClaimError(
        "Karşılaştırma oluşturulamadı. İstem metni en az 50 karakter olmalı.",
      );
    } finally {
      setSubmittingClaim(false);
    }
  }

  if (loading) {
    return (
      <AppShell>
        <p className="px-6 py-8 text-sm text-muted">Yükleniyor...</p>
      </AppShell>
    );
  }

  if (!file) {
    return (
      <AppShell>
        <p className="px-6 py-8 text-sm text-danger">Dosya bulunamadı.</p>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-4 px-5 py-6">
        {/* File meta card */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h1 className="text-lg font-semibold text-ink">
            {file.title ?? "İsimsiz dosya"}
            <Link
              to={`/audit?target_id=${file.id}&target_type=patent_file`}
              className="ml-3 align-middle text-xs font-normal text-muted hover:text-accent"
            >
              Denetim
            </Link>
          </h1>
          <p className="mt-1 text-sm text-muted">
            {file.application_no} · {fileStatusLabel(file.status)}
            {ipTypeLabel(file.ip_type) && (
              <span className="ml-1.5 rounded-full bg-accent/10 px-2 py-0.5 text-xs text-accent">
                {ipTypeLabel(file.ip_type)}
              </span>
            )}
          </p>
          <dl className="mt-4 grid grid-cols-2 gap-2 text-sm text-ink">
            <div>
              <dt className="text-muted">Başvuru tarihi</dt>
              <dd>{formatDate(file.filing_date)}</dd>
            </div>
            <div>
              <dt className="text-muted">Başvuru sahibi</dt>
              <dd>{file.applicant ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted">Buluş sahibi</dt>
              <dd>{file.inventor ?? "—"}</dd>
            </div>
          </dl>

          {/* Client assignment — what makes this file appear in a client's
              portal, so it lives on the file rather than in a settings screen
              (spec 010). */}
          <div className="mt-4 border-t border-line pt-3">
            <label className="block text-sm">
              <span className="mb-1 block text-muted">Müvekkil erişimi</span>
              <select
                value={file.client_user_id ?? ""}
                onChange={(e) => handleAssignClient(e.target.value || null)}
                className="w-full rounded-[14px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none sm:w-72"
              >
                <option value="">Müvekkil atanmadı</option>
                {clients.map((client) => (
                  <option key={client.id} value={client.id}>
                    {client.email}
                  </option>
                ))}
              </select>
            </label>
            {assignError && (
              <p className="mt-1.5 text-xs text-danger">{assignError}</p>
            )}
            <p className="mt-1.5 text-xs text-muted">
              Atanan müvekkil yalnızca bu dosyanın durumunu ve sürelerini görür;
              belgeler ve taslaklar paylaşılmaz.
            </p>
          </div>
        </section>

        {/* Documents */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-ink">Belgeler</h2>
          <DocUploadCard
            uploading={uploading}
            error={uploadError}
            onUpload={handleUpload}
          />
          {file.documents.length === 0 ? (
            <p className="text-sm text-muted">Henüz belge yok.</p>
          ) : (
            <ul className="space-y-3">
              {file.documents.map((doc) => {
                const tag = statusTagFor(doc.processed_status);
                return (
                  <li
                    key={doc.id}
                    className="rounded-[14px] border border-line p-3"
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="font-medium text-ink">
                          {doc.original_filename ?? "İsimsiz belge"}
                        </p>
                        <p className="text-xs text-muted">
                          {documentTypeLabel(doc.document_type)} ·{" "}
                          {formatDate(doc.upload_date)}
                        </p>
                      </div>
                      <StatusTag variant={tag.variant}>{tag.label}</StatusTag>
                    </div>
                    {doc.processed_status === "failed" &&
                      doc.processing_error && (
                        <p className="mt-2 rounded-xl bg-danger/8 p-2 text-xs text-danger">
                          {doc.processing_error}
                        </p>
                      )}
                    {/* Extraction fills these in; empty values are dropped so a
                        letter with one useful field doesn't render four dashes. */}
                    {extractedEntries(doc.extracted_data).length > 0 && (
                      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-xl bg-cream/60 p-3 text-xs">
                        {extractedEntries(doc.extracted_data).map(
                          ([key, value]) => (
                            <Fragment key={key}>
                              <dt className="text-muted">
                                {extractedFieldLabel(key)}
                              </dt>
                              <dd className="text-ink">{value}</dd>
                            </Fragment>
                          ),
                        )}
                      </dl>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        {/* Deadlines */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">Süreler</h2>
            {!showDeadlineForm && (
              <button
                type="button"
                onClick={() => setShowDeadlineForm(true)}
                className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
              >
                Süre ekle
              </button>
            )}
          </div>

          {/* Inline create form (spec 013). */}
          {showDeadlineForm && (
            <form
              onSubmit={handleCreateDeadline}
              className="mb-4 grid grid-cols-1 gap-3 rounded-[14px] border border-line bg-cream/40 p-3 sm:grid-cols-2"
            >
              <label className="block text-sm">
                <span className="mb-1 block text-muted">
                  Süre türü<span className="text-danger"> *</span>
                </span>
                <input
                  required
                  value={deadlineForm.deadline_type}
                  onChange={(e) =>
                    setDeadlineForm({
                      ...deadlineForm,
                      deadline_type: e.target.value,
                    })
                  }
                  className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </label>
              <label className="block text-sm">
                <span className="mb-1 block text-muted">
                  Son tarih<span className="text-danger"> *</span>
                </span>
                <input
                  type="date"
                  required
                  value={deadlineForm.due_date}
                  onChange={(e) =>
                    setDeadlineForm({
                      ...deadlineForm,
                      due_date: e.target.value,
                    })
                  }
                  className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </label>
              <label className="block text-sm sm:col-span-2">
                <span className="mb-1 block text-muted">Açıklama</span>
                <input
                  value={deadlineForm.description}
                  onChange={(e) =>
                    setDeadlineForm({
                      ...deadlineForm,
                      description: e.target.value,
                    })
                  }
                  className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </label>
              <div className="flex gap-2 sm:col-span-2">
                <button
                  type="submit"
                  className="rounded-[14px] bg-accent px-4 py-2 text-sm font-medium text-cream hover:bg-accent/90"
                >
                  Ekle
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setShowDeadlineForm(false);
                    setDeadlineForm({
                      deadline_type: "",
                      due_date: "",
                      description: "",
                    });
                    setDeadlineError(null);
                  }}
                  className="rounded-[14px] border border-line px-4 py-2 text-sm text-muted hover:text-ink"
                >
                  İptal
                </button>
              </div>
            </form>
          )}

          {file.deadlines.length === 0 && !showDeadlineForm ? (
            <p className="text-sm text-muted">Henüz süre yok.</p>
          ) : (
            <div className="space-y-2.5">
              {/* Most urgent first — an overdue deadline buried under settled
                  ones is the failure this screen exists to catch. */}
              {[...file.deadlines].sort(compareDeadlines).map((deadline) => {
                const tag = deadlineTagFor(deadline.status, deadline.due_date);
                const isEditing = editingDeadlineId === deadline.id;
                const isPending = deadline.status === "pending";
                return (
                  <Fragment key={deadline.id}>
                    {isEditing ? (
                      <div className="grid grid-cols-1 gap-2 rounded-2xl border border-line bg-cream/40 p-3 sm:grid-cols-2">
                        <input
                          value={editForm.deadline_type}
                          onChange={(e) =>
                            setEditForm({
                              ...editForm,
                              deadline_type: e.target.value,
                            })
                          }
                          className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                        />
                        <input
                          type="date"
                          value={editForm.due_date}
                          onChange={(e) =>
                            setEditForm({
                              ...editForm,
                              due_date: e.target.value,
                            })
                          }
                          className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                        />
                        <input
                          value={editForm.description}
                          onChange={(e) =>
                            setEditForm({
                              ...editForm,
                              description: e.target.value,
                            })
                          }
                          placeholder="Açıklama"
                          className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                        />
                        <select
                          value={editForm.status}
                          onChange={(e) =>
                            setEditForm({ ...editForm, status: e.target.value })
                          }
                          className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                        >
                          <option value="pending">Bekleyen</option>
                          <option value="completed">Tamamlanan</option>
                          <option value="cancelled">İptal edildi</option>
                        </select>
                        <div className="flex gap-2 sm:col-span-2">
                          <button
                            type="button"
                            onClick={() => handleUpdateDeadline(deadline.id)}
                            className="rounded-[14px] bg-accent px-3 py-1.5 text-xs font-medium text-cream hover:bg-accent/90"
                          >
                            Kaydet
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingDeadlineId(null)}
                            className="rounded-[14px] border border-line px-3 py-1.5 text-xs text-muted hover:text-ink"
                          >
                            İptal
                          </button>
                        </div>
                      </div>
                    ) : (
                      <DeadlineRow
                        title={deadline.deadline_type}
                        meta={[
                          `Son tarih: ${formatDate(deadline.due_date)}`,
                          deadline.description,
                          deadline.rule_id
                            ? `Kural: ${deadline.rule_id}${
                                deadline.basis_date
                                  ? ` · Basis: ${formatDate(deadline.basis_date)}`
                                  : ""
                              }${
                                deadline.offset_days != null
                                  ? ` · +${deadline.offset_days} gün`
                                  : ""
                              }`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                        statusLabel={tag.label}
                        statusVariant={tag.variant}
                        actions={
                          <div className="flex items-center gap-1.5">
                            {deadline.confidence === "low" && (
                              <span className="rounded-full bg-bronze/14 px-1.5 py-0.5 text-[11px] font-bold text-bronze">
                                Doğrulanmamış kural
                              </span>
                            )}
                            <button
                              type="button"
                              onClick={() => startEditDeadline(deadline)}
                              className="text-[11px] text-muted hover:text-ink"
                            >
                              Düzenle
                            </button>
                            {isPending && (
                              <>
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleDeadlineStatus(deadline, "completed")
                                  }
                                  className="text-[11px] text-accent hover:underline"
                                >
                                  Tamamla
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleDeadlineStatus(deadline, "cancelled")
                                  }
                                  className="text-[11px] text-danger hover:underline"
                                >
                                  İptal et
                                </button>
                              </>
                            )}
                          </div>
                        }
                      />
                    )}
                  </Fragment>
                );
              })}
            </div>
          )}
          {deadlineError && (
            <p className="mt-2 text-xs text-danger">{deadlineError}</p>
          )}
        </section>

        {/* Annuities / renewal fees (spec 030). Only shown for patents. */}
        {file.ip_type === "patent" && annuities.length > 0 && (
          <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold text-ink">
              Yıllık ücretler
            </h2>
            <div className="space-y-2.5">
              {annuities.map((ann) => {
                const paid = ann.status === "paid";
                const isPaying = payingYear === ann.annuity_year;
                return (
                  <div
                    key={ann.annuity_year}
                    className="rounded-2xl border border-line bg-cream/30 p-3"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-ink">
                          {ann.annuity_year}. yıl ücreti
                        </p>
                        <p className="text-xs text-muted">
                          Vade: {formatDate(ann.due_date)} · Ek süre:{" "}
                          {formatDate(ann.grace_deadline)}
                          {ann.fee_total != null &&
                            ` · ₺${ann.fee_total.toLocaleString("tr-TR")}`}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        {paid ? (
                          <>
                            <StatusTag variant="green">Ödendi</StatusTag>
                            <span className="text-xs text-muted">
                              {formatDate(ann.paid_date ?? "")}
                            </span>
                          </>
                        ) : ann.is_overdue ? (
                          <StatusTag variant="red">Gecikmiş</StatusTag>
                        ) : ann.is_in_grace ? (
                          <StatusTag variant="bronze">Ek sürede</StatusTag>
                        ) : (
                          <StatusTag variant="neutral">Bekleyen</StatusTag>
                        )}
                      </div>
                    </div>
                    {!paid && !isPaying && (
                      <button
                        type="button"
                        onClick={() => {
                          setPayingYear(ann.annuity_year);
                          setPayForm({
                            paid_date: new Date().toISOString().slice(0, 10),
                            paid_amount:
                              ann.fee_total != null
                                ? String(ann.fee_total)
                                : "",
                            is_grace_period: ann.is_in_grace,
                          });
                        }}
                        className="mt-2 text-[11px] text-accent hover:underline"
                      >
                        Ödeme kaydet
                      </button>
                    )}
                    {isPaying && (
                      <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
                        <label className="block text-xs">
                          <span className="mb-0.5 block text-muted">
                            Ödeme tarihi
                          </span>
                          <input
                            type="date"
                            required
                            value={payForm.paid_date}
                            onChange={(e) =>
                              setPayForm({
                                ...payForm,
                                paid_date: e.target.value,
                              })
                            }
                            className="w-full rounded-[14px] border border-line bg-card px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none"
                          />
                        </label>
                        <label className="block text-xs">
                          <span className="mb-0.5 block text-muted">
                            Tutar (₺)
                          </span>
                          <input
                            type="number"
                            step="0.01"
                            required
                            value={payForm.paid_amount}
                            onChange={(e) =>
                              setPayForm({
                                ...payForm,
                                paid_amount: e.target.value,
                              })
                            }
                            className="w-full rounded-[14px] border border-line bg-card px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none"
                          />
                        </label>
                        <div className="flex items-end gap-2">
                          <label className="flex items-center gap-1.5 text-xs text-muted">
                            <input
                              type="checkbox"
                              checked={payForm.is_grace_period}
                              onChange={(e) =>
                                setPayForm({
                                  ...payForm,
                                  is_grace_period: e.target.checked,
                                })
                              }
                            />
                            Ek sürede
                          </label>
                          <button
                            type="button"
                            onClick={() => handleAnnuityPay(ann.annuity_year)}
                            className="rounded-[14px] bg-accent px-3 py-1.5 text-xs font-medium text-cream hover:bg-accent/90"
                          >
                            Kaydet
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setPayingYear(null);
                              setPayForm({
                                paid_date: "",
                                paid_amount: "",
                                is_grace_period: false,
                              });
                            }}
                            className="text-xs text-muted hover:text-ink"
                          >
                            İptal
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            {annuityError && (
              <p className="mt-2 text-xs text-danger">{annuityError}</p>
            )}
          </section>
        )}

        {/* EPATS checklists (spec 031) — preparation/tracking only */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">EPATS işlemleri</h2>
            <button
              type="button"
              onClick={() => setShowChecklistForm((v) => !v)}
              aria-label={
                showChecklistForm
                  ? "İşlem formunu kapat"
                  : "Yeni EPATS işlemi ekle"
              }
              className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
            >
              {showChecklistForm ? "Vazgeç" : "Yeni işlem"}
            </button>
          </div>
          <p className="mb-3 text-xs text-muted">
            PatentFlow EPATS'ta işlem yapmaz — bu liste hazırlık ve takip
            içindir. İşlemi EPATS'ta manuel tamamladıktan sonra "Tamamlandı" ile
            onaylayın.
          </p>
          {checklistError && (
            <p className="mb-3 text-sm text-danger">{checklistError}</p>
          )}
          {showChecklistForm && (
            <form
              onSubmit={handleCreateChecklist}
              className="mb-4 space-y-2 rounded-[14px] border border-line bg-base p-3"
            >
              <label className="block text-sm text-ink">
                İşlem türü
                <select
                  value={newChecklist.action_type}
                  onChange={(e) =>
                    setNewChecklist((p) => ({
                      ...p,
                      action_type: e.target.value,
                    }))
                  }
                  className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
                >
                  {EPATS_ACTION_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm text-ink">
                Başlık
                <input
                  value={newChecklist.title}
                  onChange={(e) =>
                    setNewChecklist((p) => ({ ...p, title: e.target.value }))
                  }
                  placeholder="Örn. Araştırma raporu talebi"
                  className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
                />
              </label>
              <button
                type="submit"
                disabled={!newChecklist.title}
                className="rounded-[14px] bg-accent px-4 py-2 text-sm text-white disabled:opacity-50"
              >
                Oluştur
              </button>
            </form>
          )}
          {checklists.length === 0 ? (
            <p className="text-sm text-muted">Henüz EPATS işlemi yok.</p>
          ) : (
            <div className="space-y-3">
              {checklists.map((cl) => {
                const actionLabel =
                  EPATS_ACTION_TYPES.find((t) => t.value === cl.action_type)
                    ?.label ?? cl.action_type;
                const allChecked =
                  cl.items.length > 0 && cl.items.every((i) => i.is_checked);
                return (
                  <div
                    key={cl.id}
                    className="rounded-[14px] border border-line bg-base p-3"
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <div>
                        <span className="text-sm font-medium text-ink">
                          {cl.title}
                        </span>
                        <span className="ml-2 text-xs text-muted">
                          {actionLabel}
                        </span>
                      </div>
                      <StatusTag
                        variant={
                          cl.status === "filed"
                            ? "green"
                            : cl.status === "cancelled"
                              ? "neutral"
                              : "bronze"
                        }
                      >
                        {cl.status === "filed"
                          ? "Tamamlandı"
                          : cl.status === "cancelled"
                            ? "İptal"
                            : "Hazırlanıyor"}
                      </StatusTag>
                    </div>
                    {cl.status === "filed" && cl.filed_date && (
                      <p className="mb-2 text-xs text-muted">
                        Tamamlandı: {formatDate(cl.filed_date)}
                      </p>
                    )}
                    {cl.status === "preparing" && (
                      <ul className="space-y-1">
                        {cl.items.map((item) => (
                          <li key={item.id} className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              checked={item.is_checked}
                              onChange={(e) =>
                                handleToggleItem(
                                  cl.id,
                                  item.id,
                                  e.target.checked,
                                )
                              }
                              className="h-4 w-4 rounded border-line"
                            />
                            <span
                              className={`text-sm ${item.is_checked ? "text-muted line-through" : "text-ink"}`}
                            >
                              {item.label}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {cl.status === "preparing" && (
                      <div className="mt-3 flex gap-2">
                        {filingChecklistId === cl.id ? (
                          <div className="flex items-center gap-2">
                            <input
                              type="date"
                              value={fileForm.filed_date}
                              onChange={(e) =>
                                setFileForm({ filed_date: e.target.value })
                              }
                              className="rounded-[10px] border border-line bg-card px-2 py-1 text-sm"
                            />
                            <button
                              type="button"
                              onClick={() => handleRecordFiling(cl.id)}
                              disabled={!fileForm.filed_date}
                              className="rounded-[14px] bg-accent px-3 py-1.5 text-sm text-white disabled:opacity-50"
                            >
                              Onayla
                            </button>
                            <button
                              type="button"
                              onClick={() => setFilingChecklistId(null)}
                              className="rounded-[14px] border border-line px-3 py-1.5 text-sm text-muted"
                            >
                              Vazgeç
                            </button>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => setFilingChecklistId(cl.id)}
                              disabled={!allChecked}
                              className="rounded-[14px] bg-accent px-3 py-1.5 text-sm text-white disabled:opacity-50"
                              title={
                                allChecked
                                  ? "İşlemi EPATS'ta tamamladığınızı onaylayın"
                                  : "Tüm öğeleri işaretleyin"
                              }
                            >
                              Tamamlandı
                            </button>
                            <button
                              type="button"
                              onClick={() => handleCancelChecklist(cl.id)}
                              className="rounded-[14px] border border-line px-3 py-1.5 text-sm text-muted"
                            >
                              İptal
                            </button>
                          </>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Classification suggestions (spec 034) */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">Sınıflandırma</h2>
            <button
              type="button"
              onClick={() => setShowClassForm((v) => !v)}
              aria-label={
                showClassForm
                  ? "Sınıflandırma formunu kapat"
                  : "Sınıflandırma önerisi al"
              }
              className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
            >
              {showClassForm ? "Vazgeç" : "Öneri al"}
            </button>
          </div>

          {/* Accepted codes */}
          <div className="mb-3 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-muted">IPC:</span>
              {classification.ipc_classes.length === 0 ? (
                <span className="text-xs text-muted">—</span>
              ) : (
                classification.ipc_classes.map((c) => (
                  <span
                    key={c}
                    className="rounded-lg bg-accent/10 px-2 py-0.5 text-xs text-accent"
                  >
                    {c}
                  </span>
                ))
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-muted">CPC:</span>
              {classification.cpc_classes.length === 0 ? (
                <span className="text-xs text-muted">—</span>
              ) : (
                classification.cpc_classes.map((c) => (
                  <span
                    key={c}
                    className="rounded-lg bg-accent/10 px-2 py-0.5 text-xs text-accent"
                  >
                    {c}
                  </span>
                ))
              )}
            </div>
          </div>

          {classificationError && (
            <p className="mb-3 text-sm text-danger">{classificationError}</p>
          )}

          {showClassForm && (
            <div className="mb-4 space-y-2 rounded-[14px] border border-line bg-base p-3">
              <label className="block text-sm text-ink">
                Metin kaynağı
                <select
                  value={classForm.text_source}
                  onChange={(e) =>
                    setClassForm((p) => ({
                      ...p,
                      text_source: e.target.value as
                        | "file"
                        | "document"
                        | "override",
                    }))
                  }
                  className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
                >
                  <option value="file">Dosya başlığı + özet</option>
                  <option value="document">Yüklenen belge</option>
                  <option value="override">Manuel metin</option>
                </select>
              </label>
              {classForm.text_source === "override" && (
                <label className="block text-sm text-ink">
                  Buluş metni
                  <textarea
                    value={classForm.text_override}
                    onChange={(e) =>
                      setClassForm((p) => ({
                        ...p,
                        text_override: e.target.value,
                      }))
                    }
                    rows={4}
                    placeholder="Buluş açıklamasını buraya yapıştırın..."
                    className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
                  />
                </label>
              )}
              <label className="flex items-center gap-2 text-sm text-ink">
                <input
                  type="checkbox"
                  checked={classForm.keep_rejected}
                  onChange={(e) =>
                    setClassForm((p) => ({
                      ...p,
                      keep_rejected: e.target.checked,
                    }))
                  }
                />
                Reddedilen önerileri koru
              </label>
              <button
                type="button"
                onClick={handleSuggestClassification}
                disabled={classLoading}
                aria-label="Sınıflandırma önerisi iste"
                className="rounded-[14px] bg-accent px-4 py-2 text-sm text-white disabled:opacity-50"
              >
                {classLoading ? "Gönderiliyor..." : "Öner"}
              </button>
            </div>
          )}

          {/* Suggestion list */}
          {suggestions.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-sm font-medium text-ink">Öneriler</h3>
              {suggestions.map((s) => (
                <div
                  key={s.id}
                  className={`rounded-[14px] border p-3 ${
                    s.status === "rejected"
                      ? "border-line bg-base opacity-60"
                      : "border-line bg-base"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-medium text-ink">
                          {s.code}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                            s.confidence === "high"
                              ? "bg-green-100 text-green-700"
                              : s.confidence === "medium"
                                ? "bg-amber-100 text-amber-700"
                                : "bg-red-100 text-red-700"
                          }`}
                          title="Bu güven skoru LLM'nin kendi değerlendirmesidir, kalibre edilmiş bir olasılık değildir."
                        >
                          {s.confidence === "high"
                            ? "yüksek"
                            : s.confidence === "medium"
                              ? "orta"
                              : "düşük"}
                        </span>
                        <span className="text-[10px] uppercase text-muted">
                          {s.scheme}
                        </span>
                        {s.status !== "pending" && (
                          <span className="text-[10px] text-muted">
                            {s.status === "accepted"
                              ? "kabul edildi"
                              : "reddedildi"}
                          </span>
                        )}
                      </div>
                      {s.code_title && (
                        <p className="mt-0.5 text-xs text-muted">
                          {s.code_title}
                        </p>
                      )}
                      {s.reasoning && (
                        <p className="mt-1 text-xs text-ink">{s.reasoning}</p>
                      )}
                    </div>
                    {s.status === "pending" && (
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={() =>
                            handleReviewSuggestion(s.id, "accepted")
                          }
                          aria-label="Öneriyi kabul et"
                          className="rounded-lg bg-green-600 px-2 py-1 text-xs text-white hover:bg-green-700"
                        >
                          Kabul
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleReviewSuggestion(s.id, "rejected")
                          }
                          aria-label="Öneriyi reddet"
                          className="rounded-lg border border-line px-2 py-1 text-xs text-muted hover:bg-base"
                        >
                          Reddet
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Prior-art searches (spec 033) */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">
              Önceki teknik araştırması
            </h2>
            <button
              type="button"
              onClick={() => setShowPriorArtForm(!showPriorArtForm)}
              className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
            >
              {showPriorArtForm ? "İptal" : "Yeni araştırma"}
            </button>
          </div>

          {showPriorArtForm && (
            <div className="mb-4 space-y-3">
              <textarea
                value={priorArtQuery}
                onChange={(e) => setPriorArtQuery(e.target.value)}
                placeholder="Buluş açıklamasını buraya yapıştırın (en az 50 karakter)..."
                rows={5}
                className="w-full rounded-xl border border-line bg-card p-3 text-sm text-ink focus:border-accent focus:outline-none"
              />
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleCreatePriorArtSearch}
                  disabled={
                    submittingPriorArt || priorArtQuery.trim().length < 50
                  }
                  className="rounded-xl bg-accent px-4 py-2 text-sm text-white hover:bg-accent/90 disabled:opacity-60"
                >
                  {submittingPriorArt ? "Gönderiliyor..." : "Ara"}
                </button>
                <span className="text-xs text-muted">
                  {priorArtQuery.trim().length}/50 karakter
                </span>
              </div>
              {priorArtError && (
                <p className="text-sm text-danger">{priorArtError}</p>
              )}
            </div>
          )}

          {priorArtSearches.length === 0 ? (
            <p className="text-sm text-muted">
              Henüz önceki teknik araması yok.
            </p>
          ) : (
            <div className="space-y-2">
              {priorArtSearches.map((s) => (
                <Link
                  key={s.id}
                  to={`/prior-art/${s.id}`}
                  className="block rounded-xl border border-line p-3 hover:border-accent/40 hover:bg-accent/5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm text-ink">
                      {s.query_text.slice(0, 80)}
                      {s.query_text.length > 80 ? "..." : ""}
                    </span>
                    <StatusTag
                      variant={
                        s.status === "completed"
                          ? "green"
                          : s.status === "failed"
                            ? "red"
                            : "bronze"
                      }
                    >
                      {s.status === "completed"
                        ? "Tamamlandı"
                        : s.status === "failed"
                          ? "Başarısız"
                          : "Bekliyor"}
                    </StatusTag>
                  </div>
                  <div className="mt-1 flex items-center gap-3 text-xs text-muted">
                    <span>{formatDate(s.created_at)}</span>
                    {s.status === "completed" && (
                      <span>{s.result_count} sonuç</span>
                    )}
                    {s.novelty_risk && (
                      <span
                        className={
                          s.novelty_risk === "high"
                            ? "text-danger"
                            : s.novelty_risk === "moderate"
                              ? "text-amber-600"
                              : "text-green-600"
                        }
                      >
                        {s.novelty_risk === "high"
                          ? "Yüksek risk"
                          : s.novelty_risk === "moderate"
                            ? "Orta risk"
                            : "Düşük risk"}
                      </span>
                    )}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* Claim comparison (spec 035) */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">
              İstem karşılaştırma
            </h2>
            <button
              type="button"
              onClick={() => setShowClaimForm(!showClaimForm)}
              aria-label={
                showClaimForm
                  ? "İstem karşılaştırma formunu kapat"
                  : "Yeni istem karşılaştırma"
              }
              className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
            >
              {showClaimForm ? "İptal" : "Yeni karşılaştırma"}
            </button>
          </div>

          {showClaimForm && (
            <div className="mb-4 space-y-3">
              <label className="block text-sm text-ink">
                <span className="mb-1 block text-xs text-muted">
                  İstem etiketi (opsiyonel)
                </span>
                <input
                  type="text"
                  value={claimLabel}
                  onChange={(e) => setClaimLabel(e.target.value)}
                  placeholder="Örn. İstem 1"
                  className="w-full rounded-xl border border-line bg-card p-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </label>
              <label className="block text-sm text-ink">
                <span className="mb-1 block text-xs text-muted">
                  İstem metni
                </span>
                <textarea
                  value={claimText}
                  onChange={(e) => setClaimText(e.target.value)}
                  placeholder="İstem metnini buraya yapıştırın (en az 50 karakter)..."
                  rows={5}
                  className="w-full rounded-xl border border-line bg-card p-3 text-sm text-ink focus:border-accent focus:outline-none"
                />
                <span className="mt-1 block text-xs text-muted">
                  {claimText.trim().length}/50 karakter
                </span>
              </label>
              <label className="block text-sm text-ink">
                <span className="mb-1 block text-xs text-muted">
                  Önceki sanat belgesi
                </span>
                <select
                  value={priorArtDocId}
                  onChange={(e) => setPriorArtDocId(e.target.value)}
                  className="w-full rounded-xl border border-line bg-card p-2 text-sm text-ink focus:border-accent focus:outline-none"
                >
                  <option value="">Belge seçin...</option>
                  {file.documents.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.original_filename}
                    </option>
                  ))}
                </select>
              </label>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleCreateClaimComparison}
                  disabled={
                    submittingClaim ||
                    claimText.trim().length < 50 ||
                    !priorArtDocId
                  }
                  aria-label="İstem karşılaştırması başlat"
                  className="rounded-xl bg-accent px-4 py-2 text-sm text-white hover:bg-accent/90 disabled:opacity-60"
                >
                  {submittingClaim ? "Gönderiliyor..." : "Karşılaştır"}
                </button>
              </div>
              {claimError && (
                <p className="text-sm text-danger">{claimError}</p>
              )}
            </div>
          )}

          {claimComparisons.length === 0 ? (
            <p className="text-sm text-muted">
              Henüz istem karşılaştırması yok.
            </p>
          ) : (
            <div className="space-y-2">
              {claimComparisons.map((c) => (
                <Link
                  key={c.id}
                  to={`/files/${id}/claim-comparison/${c.id}`}
                  className="block rounded-xl border border-line p-3 hover:border-accent/40 hover:bg-accent/5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm text-ink">
                      {c.claim_label ?? "İstem"}
                    </span>
                    <StatusTag
                      variant={
                        c.status === "completed"
                          ? "green"
                          : c.status === "failed"
                            ? "red"
                            : "bronze"
                      }
                    >
                      {c.status === "completed"
                        ? "Tamamlandı"
                        : c.status === "failed"
                          ? "Başarısız"
                          : "Bekliyor"}
                    </StatusTag>
                  </div>
                  <div className="mt-1 flex items-center gap-3 text-xs text-muted">
                    <span>{formatDate(c.created_at)}</span>
                    {c.status === "completed" && (
                      <span>{c.element_count} eleman</span>
                    )}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* Drafts */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-ink">Taslaklar</h2>
          <div className="mb-4 flex flex-wrap gap-2">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl.name}
                type="button"
                onClick={() => handleGenerateDraft(tpl.name)}
                disabled={pendingTemplate === tpl.name}
                className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5 disabled:opacity-60"
              >
                {pendingTemplate === tpl.name ? "Oluşturuluyor..." : tpl.label}
              </button>
            ))}
          </div>
          {draftError && (
            <p className="mb-3 text-sm text-danger">{draftError}</p>
          )}
          {drafts.length === 0 ? (
            <p className="text-sm text-muted">Henüz taslak yok.</p>
          ) : (
            <div className="space-y-3">
              {drafts.map((draft) => {
                const label =
                  TEMPLATES.find((t) => t.name === draft.template_name)
                    ?.label ?? draft.template_name;
                const failed = draft.status === "failed";
                const isReady = draft.status === "ready";
                const isReviewed =
                  draft.status === "approved" || draft.status === "rejected";
                const isEditing = editingDraftId === draft.id;
                return (
                  <AIBox key={draft.id} label={label}>
                    <div className="mb-2">
                      <StatusTag variant={draftTagFor(draft.status).variant}>
                        {draftTagFor(draft.status).label}
                      </StatusTag>
                    </div>
                    {/* A failed draft has no output_text, so rendering on
                        output_text alone left it on "Bekleniyor..." forever —
                        branch on status, not on the text being present. */}
                    {failed ? (
                      <div>
                        <p className="text-sm text-cream/70">
                          Taslak oluşturulamadı.
                          {draft.output_text ? ` ${draft.output_text}` : ""}
                        </p>
                        <button
                          type="button"
                          onClick={() =>
                            handleGenerateDraft(draft.template_name)
                          }
                          className="mt-2 rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                        >
                          Tekrar dene
                        </button>
                      </div>
                    ) : isReady && isEditing ? (
                      /* Edit mode (spec 016): textarea + save/approve/reject. */
                      <>
                        <textarea
                          value={editText}
                          onChange={(e) => setEditText(e.target.value)}
                          rows={10}
                          className="max-h-64 w-full overflow-y-auto whitespace-pre-wrap rounded-xl border border-cream/20 bg-cream/5 p-3 text-sm text-cream/90 focus:border-cream/40 focus:outline-none"
                        />
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => saveDraftEdit(draft)}
                            className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                          >
                            Kaydet
                          </button>
                          <button
                            type="button"
                            onClick={() => reviewDraft(draft, "approved")}
                            className="rounded-xl bg-green-600/80 px-3 py-1 text-xs text-white hover:bg-green-600"
                          >
                            Onayla
                          </button>
                          <button
                            type="button"
                            onClick={() => reviewDraft(draft, "rejected")}
                            className="rounded-xl border border-red-400/40 px-3 py-1 text-xs text-red-300 hover:bg-red-400/10"
                          >
                            Reddet
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingDraftId(null)}
                            className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/60 hover:bg-cream/10"
                          >
                            İptal
                          </button>
                        </div>
                      </>
                    ) : isReady && draft.output_text ? (
                      /* Ready, not editing: read-only text + edit/approve/reject. */
                      <>
                        <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap text-sm text-cream/82">
                          {draft.output_text}
                        </pre>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => copyDraft(draft.output_text ?? "")}
                            className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                          >
                            Kopyala
                          </button>
                          <button
                            type="button"
                            onClick={() => startEditDraft(draft)}
                            className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                          >
                            Düzenle
                          </button>
                          <button
                            type="button"
                            onClick={() => reviewDraft(draft, "approved")}
                            className="rounded-xl bg-green-600/80 px-3 py-1 text-xs text-white hover:bg-green-600"
                          >
                            Onayla
                          </button>
                          <button
                            type="button"
                            onClick={() => reviewDraft(draft, "rejected")}
                            className="rounded-xl border border-red-400/40 px-3 py-1 text-xs text-red-300 hover:bg-red-400/10"
                          >
                            Reddet
                          </button>
                        </div>
                      </>
                    ) : isReviewed ? (
                      /* Approved/rejected: read-only text + copy. A rejected
                         draft can be re-generated from scratch. */
                      <>
                        <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap text-sm text-cream/82">
                          {draft.output_text ?? "—"}
                        </pre>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => copyDraft(draft.output_text ?? "")}
                            className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                          >
                            Kopyala
                          </button>
                          {draft.status === "rejected" && (
                            <button
                              type="button"
                              onClick={() =>
                                handleGenerateDraft(draft.template_name)
                              }
                              className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                            >
                              Tekrar dene
                            </button>
                          )}
                          {draft.status === "approved" && (
                            <button
                              type="button"
                              onClick={() => startEditDraft(draft)}
                              className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                            >
                              Düzenle
                            </button>
                          )}
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-cream/60">Bekleniyor...</p>
                    )}
                  </AIBox>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
