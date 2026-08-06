import {
  type ChangeEvent,
  Fragment,
  useCallback,
  useEffect,
  useState,
} from "react";
import { useParams } from "react-router";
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
  statusTagFor,
} from "../lib/status";
import { subscribeWebSocket } from "../lib/ws";
import type {
  ClientAccount,
  DraftRecord,
  FileDetail,
  TemplateName,
} from "../types";

const TEMPLATES: { name: TemplateName; label: string }[] = [
  { name: "itiraz", label: "İtiraz taslağı" },
  { name: "savunma", label: "Savunma taslağı" },
  { name: "email", label: "E-posta taslağı" },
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
  const [file, setFile] = useState<FileDetail | null>(null);
  const [drafts, setDrafts] = useState<DraftRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [pendingTemplate, setPendingTemplate] = useState<TemplateName | null>(
    null,
  );
  const [draftError, setDraftError] = useState<string | null>(null);
  const [clients, setClients] = useState<ClientAccount[]>([]);
  const [assignError, setAssignError] = useState<string | null>(null);

  const loadFile = useCallback(() => {
    if (!id) return;
    return apiClient.get<FileDetail>(`/files/${id}`).then(setFile);
  }, [id]);

  const loadDrafts = useCallback(() => {
    if (!id) return;
    return apiClient.get<DraftRecord[]>(`/files/${id}/drafts`).then(setDrafts);
  }, [id]);

  useEffect(() => {
    setLoading(true);
    Promise.all([loadFile(), loadDrafts()]).finally(() => setLoading(false));
  }, [loadFile, loadDrafts]);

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
          </h1>
          <p className="mt-1 text-sm text-muted">
            {file.application_no} · {fileStatusLabel(file.status)}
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
          <h2 className="mb-4 text-lg font-semibold text-ink">Süreler</h2>
          {file.deadlines.length === 0 ? (
            <p className="text-sm text-muted">Henüz süre yok.</p>
          ) : (
            <div className="space-y-2.5">
              {/* Most urgent first — an overdue deadline buried under settled
                  ones is the failure this screen exists to catch. */}
              {[...file.deadlines].sort(compareDeadlines).map((deadline) => {
                const tag = deadlineTagFor(deadline.status, deadline.due_date);
                return (
                  <DeadlineRow
                    key={deadline.id}
                    title={deadline.deadline_type}
                    meta={[
                      `Son tarih: ${formatDate(deadline.due_date)}`,
                      deadline.description,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    statusLabel={tag.label}
                    statusVariant={tag.variant}
                  />
                );
              })}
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
                    ) : draft.output_text ? (
                      <>
                        <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap text-sm text-cream/82">
                          {draft.output_text}
                        </pre>
                        <button
                          type="button"
                          onClick={() => copyDraft(draft.output_text ?? "")}
                          className="mt-2 rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                        >
                          Kopyala
                        </button>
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
