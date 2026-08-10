import { useEffect } from "react";
import { Link, useParams } from "react-router";
import { AppShell } from "../../components/AppShell";
import { fileStatusLabel, formatDate, ipTypeLabel } from "../../lib/status";
import { subscribeWebSocket } from "../../lib/ws";
import { ClaimComparisonSection } from "./ClaimComparisonSection";
import { ClassificationSection } from "./ClassificationSection";
import { DeadlinesSection } from "./DeadlinesSection";
import { DocumentsSection } from "./DocumentsSection";
import { DraftsSection } from "./DraftsSection";
import { EpatsSection } from "./EpatsSection";
import { FileDetailContext } from "./FileDetailContext";
import { PriorArtSection } from "./PriorArtSection";
import { useDrafts } from "./useDrafts";
import { useFileData } from "./useFileData";

export function FileDetailPage() {
  const { id } = useParams<{ id: string }>();
  const fileId = id ?? "";
  const {
    file,
    setFile,
    loading,
    setLoading,
    clients,
    assignError,
    priorArtDocId,
    setPriorArtDocId,
    loadFile,
    refreshFile,
    patchDocumentStatus,
    handleAssignClient,
  } = useFileData(fileId);

  // useDrafts is called here so the parent can wire reloadDrafts and
  // clearPendingTemplate into the WebSocket handler (spec Q2). The DraftsSection
  // receives the returned state/handlers via props — it does NOT call useDrafts
  // itself, to avoid a second independent drafts state.
  const drafts = useDrafts(fileId);

  // Initial load: file + drafts + all section data. Each section hook loads
  // its own data on mount, so the parent only needs to coordinate file + drafts.
  useEffect(() => {
    setLoading(true);
    Promise.all([loadFile(), drafts.reloadDrafts()]).finally(() =>
      setLoading(false),
    );
  }, [loadFile, drafts.reloadDrafts, setLoading]);

  // WebSocket subscription: routes document_processed and draft_ready events.
  useEffect(() => {
    if (!fileId) return;
    return subscribeWebSocket((msg) => {
      if (msg.type === "document_processed") {
        patchDocumentStatus(msg.document_id, msg.processed_status);
        // Extraction may have created new deadlines alongside the status flip.
        refreshFile();
      } else if (msg.type === "draft_ready" && msg.file_id === fileId) {
        drafts.clearPendingTemplate();
        drafts.reloadDrafts();
      }
    });
  }, [fileId, patchDocumentStatus, refreshFile, drafts]);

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
      <FileDetailContext.Provider
        value={{
          fileId,
          file,
          loading,
          refreshFile,
          patchDocumentStatus,
          setFile,
          loadFile,
        }}
      >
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
            <dl className="mt-4 grid grid-cols-1 gap-2 text-sm text-ink sm:grid-cols-2">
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
                Atanan müvekkil yalnızca bu dosyanın durumunu ve sürelerini
                görür; belgeler ve taslaklar paylaşılmaz.
              </p>
            </div>
          </section>

          <DocumentsSection />
          <DeadlinesSection />
          <EpatsSection />
          <ClassificationSection />
          <PriorArtSection />
          <ClaimComparisonSection
            priorArtDocId={priorArtDocId}
            setPriorArtDocId={setPriorArtDocId}
          />
          <DraftsSection draftsHook={drafts} />
        </div>
      </FileDetailContext.Provider>
    </AppShell>
  );
}
