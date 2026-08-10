import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatusTag } from "../components/StatusTag";
import { apiClient } from "../lib/apiClient";
import { formatDate } from "../lib/status";
import type { ClaimComparison } from "../types";

/** Claim comparison detail page (spec 035). Shows the claim chart with
 * verdict/confidence badges, source snippets, reasoning, and editable
 * notes. Polls while status='pending'. Staff-only. */

const VERDICT_VARIANT: Record<string, "green" | "bronze" | "red"> = {
  found: "green",
  partial: "bronze",
  not_found: "red",
};

const VERDICT_LABEL: Record<string, string> = {
  found: "Bulundu",
  partial: "Kısmi",
  not_found: "Bulunamadı",
};

const CONFIDENCE_VARIANT: Record<string, "green" | "bronze" | "red"> = {
  high: "green",
  medium: "bronze",
  low: "red",
};

const CONFIDENCE_LABEL: Record<string, string> = {
  high: "Yüksek",
  medium: "Orta",
  low: "Düşük",
};

export function ClaimComparisonPage() {
  const { fileId, comparisonId } = useParams<{
    fileId: string;
    comparisonId: string;
  }>();
  const [comparison, setComparison] = useState<ClaimComparison | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notesDraft, setNotesDraft] = useState<Record<string, string>>({});

  const loadComparison = useCallback(() => {
    if (!comparisonId) return;
    return apiClient
      .get<ClaimComparison>(`/api/claim-comparisons/${comparisonId}`)
      .then(setComparison)
      .catch(() => setError("Karşılaştırma yüklenemedi."));
  }, [comparisonId]);

  useEffect(() => {
    setLoading(true);
    loadComparison()?.finally(() => setLoading(false));
  }, [loadComparison]);

  // Poll while pending
  useEffect(() => {
    if (comparison?.status !== "pending") return;
    const interval = setInterval(() => loadComparison(), 3000);
    return () => clearInterval(interval);
  }, [comparison, loadComparison]);

  async function saveNotes(elementId: string) {
    const notes = notesDraft[elementId];
    if (notes === undefined) return;
    try {
      await apiClient.patch(`/api/claim-comparison-elements/${elementId}`, {
        notes: notes || null,
      });
    } catch {
      // non-critical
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

  if (error || !comparison) {
    return (
      <AppShell>
        <div className="py-20 text-center">
          <p className="text-danger">{error ?? "Karşılaştırma bulunamadı."}</p>
          {fileId && (
            <Link
              to={`/files/${fileId}`}
              className="mt-4 inline-block rounded-xl border border-line px-4 py-2 text-sm text-ink hover:bg-card"
            >
              Dosyaya dön
            </Link>
          )}
        </div>
      </AppShell>
    );
  }

  const isPending = comparison.status === "pending";
  const isFailed = comparison.status === "failed";

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6 p-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-ink">
            İstem karşılaştırma
            {comparison.claim_label && (
              <span className="ml-2 text-sm font-normal text-muted">
                {comparison.claim_label}
              </span>
            )}
          </h1>
          {fileId && (
            <Link
              to={`/files/${fileId}`}
              className="rounded-xl border border-line px-3 py-1.5 text-sm text-ink hover:bg-card"
            >
              Dosyaya dön
            </Link>
          )}
        </div>

        {/* Disclaimer */}
        <div className="rounded-xl border border-line bg-muted/5 p-3">
          <p className="text-xs text-muted">
            Bu analiz araştırma amaçlıdır, hukuki görüş değildir. Sonuçlar
            avukat tarafından incelenmelidir.
          </p>
        </div>

        {/* Claim text */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h2 className="mb-2 text-sm font-medium text-muted">İstem metni</h2>
          <p className="whitespace-pre-wrap text-sm text-ink">
            {comparison.claim_text}
          </p>
          <div className="mt-3 flex items-center gap-3 text-xs text-muted">
            <span>{formatDate(comparison.created_at)}</span>
            {comparison.model_used && (
              <span>Model: {comparison.model_used}</span>
            )}
          </div>
        </section>

        {/* Status */}
        {isPending && (
          <div className="rounded-[22px] border border-accent/30 bg-accent/5 p-4 text-center">
            <p className="text-sm text-accent">Analiz yapılıyor...</p>
          </div>
        )}

        {isFailed && (
          <div className="rounded-[22px] border border-danger/30 bg-danger/5 p-4">
            <p className="text-sm text-danger">Analiz başarısız oldu.</p>
            {comparison.error_message && (
              <p className="mt-1 text-xs text-muted">
                {comparison.error_message}
              </p>
            )}
          </div>
        )}

        {/* Claim chart */}
        {comparison.status === "completed" && (
          <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold text-ink">
              İstem tablosu
            </h2>
            {comparison.elements.length === 0 ? (
              <p className="text-sm text-muted">
                Eleman bulunamadı. LLM ayrıştırma başarısız olabilir.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line text-left text-xs text-muted">
                      <th className="py-2 pr-3">#</th>
                      <th className="py-2 pr-3">İstem elemanı</th>
                      <th className="py-2 pr-3">Durum</th>
                      <th className="py-2 pr-3">Güven</th>
                      <th className="py-2 pr-3">Önceki sanat metni</th>
                      <th className="py-2 pr-3">Gerekçe</th>
                      <th className="py-2 pr-3">Argüman fırsatı</th>
                      <th className="py-2 pr-3">Notlar</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.elements.map((el, i) => (
                      <tr key={el.id} className="border-b border-line">
                        <td className="py-3 pr-3 text-xs text-muted">
                          {i + 1}
                        </td>
                        <td className="py-3 pr-3 text-ink">
                          {el.element_text}
                        </td>
                        <td className="py-3 pr-3">
                          <StatusTag variant={VERDICT_VARIANT[el.verdict]}>
                            {VERDICT_LABEL[el.verdict]}
                          </StatusTag>
                        </td>
                        <td className="py-3 pr-3">
                          <StatusTag
                            variant={CONFIDENCE_VARIANT[el.confidence]}
                          >
                            {CONFIDENCE_LABEL[el.confidence]}
                          </StatusTag>
                        </td>
                        <td className="py-3 pr-3">
                          {el.source_snippet ? (
                            <blockquote className="rounded-lg border border-line bg-muted/5 p-2 font-mono text-xs text-ink">
                              {el.source_snippet}
                            </blockquote>
                          ) : (
                            <span className="text-xs text-muted">—</span>
                          )}
                        </td>
                        <td className="py-3 pr-3 text-xs text-muted">
                          {el.reasoning ?? "—"}
                        </td>
                        <td className="py-3 pr-3 text-xs text-muted">
                          {el.argument_opportunity ?? "—"}
                        </td>
                        <td className="py-3 pr-3">
                          <textarea
                            value={notesDraft[el.id] ?? el.notes ?? ""}
                            onChange={(e) =>
                              setNotesDraft({
                                ...notesDraft,
                                [el.id]: e.target.value,
                              })
                            }
                            onBlur={() => saveNotes(el.id)}
                            placeholder="Not..."
                            rows={2}
                            className="w-full rounded-lg border border-line bg-card p-2 text-xs text-ink focus:border-accent focus:outline-none"
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </div>
    </AppShell>
  );
}
