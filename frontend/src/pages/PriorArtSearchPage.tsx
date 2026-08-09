import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatusTag } from "../components/StatusTag";
import { apiClient } from "../lib/apiClient";
import { formatDate } from "../lib/status";
import type { PriorArtResult, PriorArtSearch } from "../types";

/** Prior-art search results page (spec 033). Polls the search endpoint
 * while status='pending', then displays results with similarity scores,
 * Espacenet links, relevance toggles, and a disclaimer. Staff-only. */

const RISK_VARIANT: Record<string, "green" | "bronze" | "red"> = {
  low: "green",
  moderate: "bronze",
  high: "red",
};

const RISK_LABEL: Record<string, string> = {
  low: "Düşük risk",
  moderate: "Orta risk",
  high: "Yüksek risk",
};

function similarityPercent(score: number): string {
  return `${Math.round(score * 100)}%`;
}

export function PriorArtSearchPage() {
  const { searchId } = useParams<{ searchId: string }>();
  const [search, setSearch] = useState<PriorArtSearch | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedResult, setExpandedResult] = useState<string | null>(null);

  const loadSearch = useCallback(() => {
    if (!searchId) return;
    return apiClient
      .get<PriorArtSearch>(`/api/prior-art/searches/${searchId}`)
      .then(setSearch)
      .catch(() => setError("Arama yüklenemedi."));
  }, [searchId]);

  useEffect(() => {
    setLoading(true);
    loadSearch()?.finally(() => setLoading(false));
  }, [loadSearch]);

  // Poll while pending
  useEffect(() => {
    if (search?.status !== "pending") return;
    const interval = setInterval(() => {
      loadSearch();
    }, 3000);
    return () => clearInterval(interval);
  }, [search, loadSearch]);

  async function updateResult(
    resultId: string,
    relevant: boolean | null,
    notes: string | null,
  ) {
    if (!searchId) return;
    try {
      await apiClient.patch(`/api/prior-art/results/${resultId}`, {
        relevant,
        notes,
      });
      loadSearch();
    } catch {
      // ignore — non-critical
    }
  }

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center py-20 text-muted">
          Yükleniyor...
        </div>
      </AppShell>
    );
  }

  if (error || !search) {
    return (
      <AppShell>
        <div className="py-20 text-center">
          <p className="text-danger">{error ?? "Arama bulunamadı."}</p>
          <Link
            to="/dashboard"
            className="mt-4 inline-block rounded-xl border border-line px-4 py-2 text-sm text-ink hover:bg-card"
          >
            Panele dön
          </Link>
        </div>
      </AppShell>
    );
  }

  const isPending = search.status === "pending";
  const isFailed = search.status === "failed";

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6 p-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-ink">
            Önceki teknik araması
          </h1>
          {search.file_id && (
            <Link
              to={`/files/${search.file_id}`}
              className="rounded-xl border border-line px-3 py-1.5 text-sm text-ink hover:bg-card"
            >
              Dosyaya dön
            </Link>
          )}
        </div>

        {/* Search query */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h2 className="mb-2 text-sm font-medium text-muted">Arama metni</h2>
          <p className="whitespace-pre-wrap text-sm text-ink">
            {search.query_text}
          </p>
          {(search.extracted_keywords.length > 0 ||
            search.extracted_classes.length > 0) && (
            <div className="mt-3 flex flex-wrap gap-2">
              {search.extracted_keywords.map((kw) => (
                <span
                  key={kw}
                  className="rounded-full bg-accent/10 px-2.5 py-0.5 text-xs text-accent"
                >
                  {kw}
                </span>
              ))}
              {search.extracted_classes.map((cls) => (
                <span
                  key={cls}
                  className="rounded-full bg-bronze/10 px-2.5 py-0.5 text-xs text-bronze"
                >
                  {cls}
                </span>
              ))}
            </div>
          )}
        </section>

        {/* Status / risk */}
        {isPending && (
          <div className="rounded-[22px] border border-accent/30 bg-accent/5 p-4 text-center">
            <p className="text-sm text-accent">Arama yapılıyor...</p>
          </div>
        )}

        {isFailed && (
          <div className="rounded-[22px] border border-danger/30 bg-danger/5 p-4">
            <p className="text-sm text-danger">Arama başarısız oldu.</p>
            {search.error_message && (
              <p className="mt-1 text-xs text-muted">{search.error_message}</p>
            )}
          </div>
        )}

        {search.status === "completed" && (
          <>
            {search.novelty_risk && (
              <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
                <div className="mb-2 flex items-center gap-3">
                  <StatusTag variant={RISK_VARIANT[search.novelty_risk]}>
                    {RISK_LABEL[search.novelty_risk]}
                  </StatusTag>
                  <span className="text-sm text-muted">
                    {search.result_count} sonuç
                  </span>
                </div>
                {search.risk_summary && (
                  <p className="text-sm text-ink">{search.risk_summary}</p>
                )}
              </section>
            )}

            {/* Results */}
            <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
              <h2 className="mb-4 text-lg font-semibold text-ink">Sonuçlar</h2>
              {search.results.length === 0 ? (
                <p className="text-sm text-muted">
                  Patent corpus henüz yüklenmemiş. Yöneticinizle iletişime
                  geçin.
                </p>
              ) : (
                <div className="space-y-3">
                  {search.results.map((result) => (
                    <ResultRow
                      key={result.id}
                      result={result}
                      expanded={expandedResult === result.id}
                      onToggle={() =>
                        setExpandedResult(
                          expandedResult === result.id ? null : result.id,
                        )
                      }
                      onUpdate={(relevant, notes) =>
                        updateResult(result.id, relevant, notes)
                      }
                    />
                  ))}
                </div>
              )}
            </section>

            {/* Disclaimer */}
            <div className="rounded-xl border border-line bg-muted/5 p-3">
              <p className="text-xs text-muted">
                Bu sonuçlar araştırma yardımıdır, hukuki tamlık garantisi
                vermez. PatentFlow EPATS'ta işlem yapmaz.
              </p>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

function ResultRow({
  result,
  expanded,
  onToggle,
  onUpdate,
}: {
  result: PriorArtResult;
  expanded: boolean;
  onToggle: () => void;
  onUpdate: (relevant: boolean | null, notes: string | null) => void;
}) {
  const [notes, setNotes] = useState(result.notes ?? "");

  return (
    <div className="rounded-xl border border-line p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex items-center gap-2">
            <span className="text-xs font-medium text-muted">
              #{result.rank}
            </span>
            <span className="rounded-full bg-accent/10 px-2 py-0.5 text-xs text-accent">
              {similarityPercent(result.similarity_score)}
            </span>
            {result.reviewed && result.relevant !== null && (
              <span
                className={`rounded-full px-2 py-0.5 text-xs ${
                  result.relevant
                    ? "bg-green-100 text-green-700"
                    : "bg-red-100 text-red-700"
                }`}
              >
                {result.relevant ? "İlgili" : "İlgili değil"}
              </span>
            )}
          </div>
          <a
            href={result.url}
            target="_blank"
            rel="noopener noreferrer"
            className="block truncate text-sm font-medium text-ink hover:text-accent"
          >
            {result.title}
          </a>
          <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted">
            {result.applicants.length > 0 && (
              <span>Başvuru sahibi: {result.applicants.join(", ")}</span>
            )}
            {result.filing_date && (
              <span>Başvuru: {formatDate(result.filing_date)}</span>
            )}
            {result.publication_date && (
              <span>Yayın: {formatDate(result.publication_date)}</span>
            )}
            {result.ipc_classes.length > 0 && (
              <span>IPC: {result.ipc_classes.join(", ")}</span>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={onToggle}
          className="shrink-0 rounded-lg border border-line px-2 py-1 text-xs text-ink hover:bg-muted/10"
        >
          {expanded ? "Gizle" : "Detay"}
        </button>
      </div>

      {expanded && (
        <div className="mt-3 space-y-2 border-t border-line pt-3">
          {result.abstract && (
            <p className="text-xs text-muted">{result.abstract}</p>
          )}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onUpdate(true, notes || null)}
              className="rounded-lg bg-green-600/80 px-2.5 py-1 text-xs text-white hover:bg-green-600"
            >
              İlgili
            </button>
            <button
              type="button"
              onClick={() => onUpdate(false, notes || null)}
              className="rounded-lg border border-red-400/40 px-2.5 py-1 text-xs text-red-600 hover:bg-red-400/10"
            >
              İlgili değil
            </button>
          </div>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            onBlur={() => onUpdate(result.relevant, notes || null)}
            placeholder="Notlar..."
            rows={2}
            className="w-full rounded-lg border border-line bg-card p-2 text-xs text-ink focus:border-accent focus:outline-none"
          />
        </div>
      )}
    </div>
  );
}
