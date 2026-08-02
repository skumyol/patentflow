import { type ChangeEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "react-router";
import { AppHeader } from "../components/AppHeader";
import { apiClient } from "../lib/apiClient";
import { subscribeWebSocket } from "../lib/ws";
import type { DraftRecord, FileDetail, TemplateName } from "../types";

const TEMPLATES: { name: TemplateName; label: string }[] = [
  { name: "itiraz", label: "İtiraz taslağı" },
  { name: "savunma", label: "Savunma taslağı" },
  { name: "email", label: "E-posta taslağı" },
];

function statusBadge(status: string) {
  const styles: Record<string, string> = {
    pending: "bg-amber-100 text-amber-800",
    processed: "bg-green-100 text-green-800",
    failed: "bg-red-100 text-red-800",
  };
  const label: Record<string, string> = {
    pending: "İşleniyor",
    processed: "İşlendi",
    failed: "İşlenemedi",
  };
  const cls = styles[status] ?? "bg-slate-100 text-slate-700";
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>
      {label[status] ?? status}
    </span>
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
      <div className="min-h-screen bg-slate-50">
        <AppHeader />
        <p className="px-6 py-8 text-sm text-slate-500">Yükleniyor...</p>
      </div>
    );
  }

  if (!file) {
    return (
      <div className="min-h-screen bg-slate-50">
        <AppHeader />
        <p className="px-6 py-8 text-sm text-red-600">Dosya bulunamadı.</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-4xl space-y-6 px-6 py-8">
        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="text-lg font-semibold text-slate-900">{file.title}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {file.application_no} · {file.status}
          </p>
          <dl className="mt-4 grid grid-cols-2 gap-2 text-sm text-slate-700">
            <div>
              <dt className="text-slate-500">Başvuru tarihi</dt>
              <dd>{file.filing_date ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Başvuru sahibi</dt>
              <dd>{file.applicant ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Buluş sahibi</dt>
              <dd>{file.inventor ?? "—"}</dd>
            </div>
          </dl>
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-slate-900">Belgeler</h2>
            <label className="cursor-pointer rounded bg-brand px-3 py-1.5 text-sm text-white hover:bg-brand-dark">
              {uploading ? "Yükleniyor..." : "Belge yükle"}
              <input
                type="file"
                className="hidden"
                onChange={handleUpload}
                disabled={uploading}
              />
            </label>
          </div>
          {uploadError && (
            <p className="mb-3 text-sm text-red-600">{uploadError}</p>
          )}
          {file.documents.length === 0 ? (
            <p className="text-sm text-slate-500">Henüz belge yok.</p>
          ) : (
            <ul className="space-y-3">
              {file.documents.map((doc) => (
                <li
                  key={doc.id}
                  className="rounded border border-slate-200 p-3"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-medium text-slate-900">
                        {doc.original_filename}
                      </p>
                      <p className="text-xs text-slate-500">
                        {doc.document_type}
                      </p>
                    </div>
                    {statusBadge(doc.processed_status)}
                  </div>
                  {doc.extracted_data && (
                    <pre className="mt-2 overflow-x-auto rounded bg-slate-50 p-2 text-xs text-slate-700">
                      {JSON.stringify(doc.extracted_data, null, 2)}
                    </pre>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-slate-900">Süreler</h2>
          {file.deadlines.length === 0 ? (
            <p className="text-sm text-slate-500">Henüz süre yok.</p>
          ) : (
            <ul className="space-y-2">
              {file.deadlines.map((deadline) => (
                <li
                  key={deadline.id}
                  className="rounded border border-slate-200 p-3 text-sm"
                >
                  <p className="font-medium text-slate-900">
                    {deadline.deadline_type} · {deadline.due_date}
                  </p>
                  {deadline.description && (
                    <p className="text-slate-600">{deadline.description}</p>
                  )}
                  <p className="text-xs text-slate-500">{deadline.status}</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-slate-900">
            Taslaklar
          </h2>
          <div className="mb-4 flex gap-2">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl.name}
                type="button"
                onClick={() => handleGenerateDraft(tpl.name)}
                disabled={pendingTemplate === tpl.name}
                className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-60"
              >
                {pendingTemplate === tpl.name ? "Oluşturuluyor..." : tpl.label}
              </button>
            ))}
          </div>
          {drafts.length === 0 ? (
            <p className="text-sm text-slate-500">Henüz taslak yok.</p>
          ) : (
            <ul className="space-y-3">
              {drafts.map((draft) => (
                <li
                  key={draft.id}
                  className="rounded border border-slate-200 p-3"
                >
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-sm font-medium text-slate-900">
                      {draft.template_name}
                    </span>
                    <span className="text-xs text-slate-500">
                      {draft.status}
                    </span>
                  </div>
                  {draft.output_text ? (
                    <>
                      <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs text-slate-700">
                        {draft.output_text}
                      </pre>
                      <button
                        type="button"
                        onClick={() => copyDraft(draft.output_text ?? "")}
                        className="mt-2 rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50"
                      >
                        Kopyala
                      </button>
                    </>
                  ) : (
                    <p className="text-xs text-slate-500">Bekleniyor...</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
