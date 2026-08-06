import { useEffect, useState } from "react";
import { AppShell } from "../components/AppShell";
import { StatusTag } from "../components/StatusTag";
import { apiClient } from "../lib/apiClient";
import {
  compareDeadlines,
  deadlineTagFor,
  fileStatusLabel,
  formatDate,
} from "../lib/status";
import type { PortalFile } from "../types";

/**
 * Müvekkil Portalı — a client's own applications, read-only (spec 010).
 *
 * There is no upload, no draft, and no document list here by design: the API
 * would refuse all three, and the portal's whole promise is that a client sees
 * their status without seeing the firm's working papers.
 */
export function PortalPage() {
  const [files, setFiles] = useState<PortalFile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .get<PortalFile[]>("/portal/files")
      .then(setFiles)
      .catch(() => setError("Dosyalarınız yüklenemedi."))
      .finally(() => setLoading(false));
  }, []);

  const openDeadlines = files.reduce(
    (total, file) =>
      total + file.deadlines.filter((d) => d.status === "pending").length,
    0,
  );

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl px-5 py-6">
        <div className="mb-4">
          <h1 className="text-xl font-semibold tracking-tight text-ink">
            Dosyalarım
          </h1>
          <p className="mt-0.5 text-xs text-muted">
            {files.length} başvuru · {openDeadlines} bekleyen süre
          </p>
        </div>

        {loading ? (
          <p className="text-sm text-muted">Yükleniyor...</p>
        ) : error ? (
          <p className="text-sm text-danger">{error}</p>
        ) : files.length === 0 ? (
          <p className="rounded-[22px] border border-line bg-card p-8 text-center text-sm text-muted">
            Adınıza kayıtlı bir başvuru bulunmuyor. Sorularınız için vekilinizle
            iletişime geçebilirsiniz.
          </p>
        ) : (
          <div className="space-y-3">
            {files.map((file) => (
              <section
                key={file.id}
                className="rounded-[22px] border border-line bg-card p-4 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="truncate text-sm font-semibold text-ink">
                      {file.title ?? "İsimsiz başvuru"}
                    </h2>
                    <p className="truncate text-xs text-muted">
                      {file.application_no}
                      {file.filing_date
                        ? ` · Başvuru: ${formatDate(file.filing_date)}`
                        : ""}
                    </p>
                  </div>
                  <span className="rounded-full bg-ink/8 px-2 py-1 text-[11px] font-bold text-muted">
                    {fileStatusLabel(file.status)}
                  </span>
                </div>

                {file.deadlines.length > 0 && (
                  <div className="mt-3 border-t border-line pt-3">
                    <p className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.08em] text-muted">
                      Süreler
                    </p>
                    <div className="space-y-1.5">
                      {[...file.deadlines]
                        .sort(compareDeadlines)
                        .map((deadline) => {
                          const tag = deadlineTagFor(
                            deadline.status,
                            deadline.due_date,
                          );
                          return (
                            <div
                              key={deadline.id}
                              className="flex items-center justify-between gap-3 rounded-[14px] bg-cream/50 px-3 py-2"
                            >
                              <div className="min-w-0">
                                <p className="truncate text-xs font-semibold text-ink">
                                  {deadline.deadline_type}
                                </p>
                                <p className="text-[11px] text-muted">
                                  Son tarih: {formatDate(deadline.due_date)}
                                </p>
                              </div>
                              <StatusTag variant={tag.variant}>
                                {tag.label}
                              </StatusTag>
                            </div>
                          );
                        })}
                    </div>
                  </div>
                )}
              </section>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
