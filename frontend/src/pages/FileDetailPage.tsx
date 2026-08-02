import { type ChangeEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "react-router";
import { AIBox } from "../components/AIBox";
import { AppShell } from "../components/AppShell";
import { DeadlineRow } from "../components/DeadlineRow";
import { DocUploadCard } from "../components/DocUploadCard";
import { StatusTag, statusTagFor } from "../components/StatusTag";
import { apiClient } from "../lib/apiClient";
import { subscribeWebSocket } from "../lib/ws";
import type { DraftRecord, FileDetail, TemplateName } from "../types";

const TEMPLATES: { name: TemplateName; label: string }[] = [
  { name: "itiraz", label: "İtiraz taslağı" },
  { name: "savunma", label: "Savunma taslağı" },
  { name: "email", label: "E-posta taslağı" },
];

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
    setPendingTemplate(templateName);
    try {
      const draft = await apiClient.post<DraftRecord>(`/files/${id}/drafts`, {
        template_name: templateName,
        params: {},
      });
      setDrafts((prev) => [draft, ...prev]);
    } catch {
      setPendingTemplate(null);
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
      <div className="mx-auto max-w-4xl space-y-6 px-6 py-8">
        {/* File meta card */}
        <section className="rounded-[28px] border border-line bg-card p-6 shadow-sm">
          <h1 className="text-lg font-semibold text-ink">{file.title}</h1>
          <p className="mt-1 text-sm text-muted">
            {file.application_no} · {file.status}
          </p>
          <dl className="mt-4 grid grid-cols-2 gap-2 text-sm text-ink">
            <div>
              <dt className="text-muted">Başvuru tarihi</dt>
              <dd>{file.filing_date ?? "—"}</dd>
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
        </section>

        {/* Documents */}
        <section className="rounded-[28px] border border-line bg-card p-6 shadow-sm">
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
                    className="rounded-2xl border border-line p-3"
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="font-medium text-ink">
                          {doc.original_filename}
                        </p>
                        <p className="text-xs text-muted">
                          {doc.document_type}
                        </p>
                      </div>
                      <StatusTag variant={tag.variant}>{tag.label}</StatusTag>
                    </div>
                    {doc.extracted_data && (
                      <pre className="mt-2 overflow-x-auto rounded-xl bg-cream/60 p-2 text-xs text-ink">
                        {JSON.stringify(doc.extracted_data, null, 2)}
                      </pre>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        {/* Deadlines */}
        <section className="rounded-[28px] border border-line bg-card p-6 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-ink">Süreler</h2>
          {file.deadlines.length === 0 ? (
            <p className="text-sm text-muted">Henüz süre yok.</p>
          ) : (
            <div className="space-y-2.5">
              {file.deadlines.map((deadline) => (
                <DeadlineRow
                  key={deadline.id}
                  title={`${deadline.deadline_type} · ${deadline.due_date}`}
                  meta={deadline.description ?? undefined}
                  statusLabel={deadline.status}
                  statusVariant="bronze"
                />
              ))}
            </div>
          )}
        </section>

        {/* Drafts */}
        <section className="rounded-[28px] border border-line bg-card p-6 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-ink">Taslaklar</h2>
          <div className="mb-4 flex flex-wrap gap-2">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl.name}
                type="button"
                onClick={() => handleGenerateDraft(tpl.name)}
                disabled={pendingTemplate === tpl.name}
                className="rounded-2xl border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5 disabled:opacity-60"
              >
                {pendingTemplate === tpl.name ? "Oluşturuluyor..." : tpl.label}
              </button>
            ))}
          </div>
          {drafts.length === 0 ? (
            <p className="text-sm text-muted">Henüz taslak yok.</p>
          ) : (
            <div className="space-y-3">
              {drafts.map((draft) => (
                <AIBox key={draft.id} label={draft.template_name}>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs text-gold/70">{draft.status}</span>
                  </div>
                  {draft.output_text ? (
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
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
