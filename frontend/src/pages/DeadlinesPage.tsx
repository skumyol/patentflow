import { useEffect, useState } from "react";
import { Link } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatusTag } from "../components/StatusTag";
import { VirtualList } from "../components/VirtualList";
import { apiBaseUrl, apiClient, getToken } from "../lib/apiClient";
import {
  DEADLINE_GROUP_LABELS,
  DEADLINE_GROUP_ORDER,
  deadlineTagFor,
  formatDate,
  groupDeadlines,
} from "../lib/status";
import type { AnnuityRecord, DeadlineReview, DeadlineWithFile } from "../types";

const FILTERS = [
  { value: "", label: "Tümü" },
  { value: "pending", label: "Bekleyen" },
  { value: "completed", label: "Tamamlanan" },
];

export function DeadlinesPage() {
  const [deadlines, setDeadlines] = useState<DeadlineWithFile[]>([]);
  const [reviewQueue, setReviewQueue] = useState<DeadlineReview[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [overrideId, setOverrideId] = useState<string | null>(null);
  const [overrideDate, setOverrideDate] = useState("");
  const [annuities, setAnnuities] = useState<AnnuityRecord[]>([]);
  const [annuityError, setAnnuityError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    const query = statusFilter ? `?status=${statusFilter}` : "";

    // Same out-of-order guard as the dashboard: clicking through the filters
    // faster than the network responds must not leave the wrong set on screen.
    let stale = false;
    apiClient
      .get<DeadlineWithFile[]>(`/deadlines${query}`)
      .then((result) => {
        if (!stale) setDeadlines(result);
      })
      .catch(() => {
        if (!stale) setError("Süreler yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });

    return () => {
      stale = true;
    };
  }, [statusFilter]);

  // Review queue (spec 023): needs_review deadlines with explainability.
  // Fetched once on mount — approving a deadline removes it from this list.
  useEffect(() => {
    let stale = false;
    apiClient
      .get<DeadlineReview[]>("/deadlines/review")
      .then((result) => {
        if (!stale) setReviewQueue(result);
      })
      .catch(() => {
        // 403 for clients is expected — the nav hides this page for them,
        // but a direct visit should not crash.
        if (!stale) setReviewQueue([]);
      });
    return () => {
      stale = true;
    };
  }, []);

  // Annuities (spec 030): upcoming patent renewal fees. Fetched once on
  // mount — separate from the prosecution deadlines above.
  useEffect(() => {
    let stale = false;
    apiClient
      .get<AnnuityRecord[]>("/api/annuities?years_ahead=3")
      .then((result) => {
        if (!stale) setAnnuities(result);
      })
      .catch(() => {
        if (!stale) {
          setAnnuities([]);
          setAnnuityError("Yıllık ücretler yüklenemedi.");
        }
      });
    return () => {
      stale = true;
    };
  }, []);

  async function approveDeadline(
    deadlineId: string,
    dueDate?: string,
  ): Promise<void> {
    setReviewError(null);
    setApprovingId(deadlineId);
    try {
      await apiClient.post(`/deadlines/${deadlineId}/approve`, {
        due_date: dueDate ?? undefined,
      });
      setReviewQueue((prev) => prev.filter((d) => d.id !== deadlineId));
      // Refresh the normal list so the approved deadline appears there.
      const refreshed = await apiClient.get<DeadlineWithFile[]>("/deadlines");
      setDeadlines(refreshed);
    } catch {
      setReviewError("Süre onaylanamadı.");
    } finally {
      setApprovingId(null);
      setOverrideId(null);
      setOverrideDate("");
    }
  }

  const groups = groupDeadlines(deadlines);
  const isEmpty = deadlines.length === 0;

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl px-5 py-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-semibold tracking-tight text-ink">
            Süreler
          </h1>
          <div className="flex items-center gap-2">
            {/* ICS calendar export (spec 017) — calendar clients need the
                token in the query string since they can't set headers. */}
            {getToken() && (
              <a
                href={`${apiBaseUrl()}/deadlines.ics?token=${getToken()}`}
                aria-label="Süreleri takvime aktar (.ics)"
                className="rounded-full border border-line bg-card px-3 py-1.5 text-xs font-semibold text-muted hover:text-ink"
              >
                Takvime Aktar
              </a>
            )}
            <div className="flex gap-1.5">
              {FILTERS.map((filter) => (
                <button
                  key={filter.value}
                  type="button"
                  onClick={() => setStatusFilter(filter.value)}
                  className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                    statusFilter === filter.value
                      ? "bg-accent text-cream"
                      : "border border-line bg-card text-muted hover:text-ink"
                  }`}
                >
                  {filter.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {loading ? (
          <p className="text-sm text-muted">Yükleniyor...</p>
        ) : error ? (
          <p className="text-sm text-danger">{error}</p>
        ) : (
          <div className="space-y-4">
            {/* Review queue (spec 023 / ADR-005): unverified-rule deadlines
                awaiting human approval. Shown above the normal list because
                these are the things the engine guessed at — they need attention
                before they go live. */}
            {reviewQueue.length > 0 && (
              <section>
                <div className="mb-1.5 flex items-baseline gap-2">
                  <h2 className="text-[11px] font-bold uppercase tracking-[0.08em] text-bronze">
                    İnceleme bekleyen
                  </h2>
                  <span className="text-[11px] text-muted/70">
                    {reviewQueue.length}
                  </span>
                </div>
                <div className="overflow-hidden rounded-[22px] border border-line bg-card">
                  <VirtualList
                    items={reviewQueue}
                    estimateSize={100}
                    renderItem={(deadline) => (
                      <div
                        key={deadline.id}
                        className="border-b border-line px-4 py-3 last:border-b-0"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-ink">
                              {deadline.deadline_type}
                            </p>
                            <p className="truncate text-xs text-muted">
                              {deadline.application_no}
                              {deadline.file_title
                                ? ` · ${deadline.file_title}`
                                : ""}
                            </p>
                          </div>
                          <span className="shrink-0 text-xs text-muted">
                            {formatDate(deadline.due_date)}
                          </span>
                        </div>
                        {/* Explainability: rule, basis, offset, confidence. */}
                        {deadline.rule_id && (
                          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                            {deadline.rule_description_tr && (
                              <span>{deadline.rule_description_tr}</span>
                            )}
                            {deadline.basis_date && (
                              <span>
                                · Basis: {formatDate(deadline.basis_date)}
                              </span>
                            )}
                            {deadline.offset_days != null && (
                              <span>· +{deadline.offset_days} gün</span>
                            )}
                            {deadline.confidence === "low" && (
                              <span className="rounded-full bg-bronze/14 px-1.5 py-0.5 font-bold text-bronze">
                                Doğrulanmamış kural
                              </span>
                            )}
                          </div>
                        )}
                        {/* Approve actions (spec 023). */}
                        <div className="mt-2 flex items-center gap-2">
                          <button
                            type="button"
                            disabled={approvingId === deadline.id}
                            onClick={() => approveDeadline(deadline.id)}
                            aria-label={`Süreyi onayla: ${deadline.deadline_type}`}
                            className="rounded-full bg-accent px-3 py-1 text-[11px] font-semibold text-cream hover:bg-accent/90 disabled:opacity-60"
                          >
                            {approvingId === deadline.id
                              ? "Onaylanıyor..."
                              : "Onayla"}
                          </button>
                          {overrideId === deadline.id ? (
                            <div className="flex items-center gap-1.5">
                              <input
                                type="date"
                                value={overrideDate}
                                onChange={(e) =>
                                  setOverrideDate(e.target.value)
                                }
                                className="rounded-full border border-line bg-card px-2 py-1 text-[11px] text-ink focus:border-accent focus:outline-none"
                              />
                              <button
                                type="button"
                                disabled={!overrideDate}
                                onClick={() =>
                                  approveDeadline(deadline.id, overrideDate)
                                }
                                className="rounded-full bg-accent px-2 py-1 text-[11px] font-semibold text-cream hover:bg-accent/90 disabled:opacity-60"
                              >
                                Kaydet
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setOverrideId(null);
                                  setOverrideDate("");
                                }}
                                className="text-[11px] text-muted hover:text-ink"
                              >
                                İptal
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              disabled={approvingId === deadline.id}
                              onClick={() => {
                                setOverrideId(deadline.id);
                                setOverrideDate(deadline.due_date);
                              }}
                              className="text-[11px] text-muted hover:text-ink"
                            >
                              Onayla + Tarih Değiştir
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  />
                </div>
                {reviewError && (
                  <p className="mt-1.5 text-xs text-danger">{reviewError}</p>
                )}
              </section>
            )}
            {isEmpty && reviewQueue.length === 0 && (
              <p className="rounded-[22px] border border-line bg-card p-8 text-center text-sm text-muted">
                Henüz süre yok. Süreler, yüklenen resmî yazılardan otomatik
                olarak çıkarılır.
              </p>
            )}
            {/* Empty groups are omitted rather than rendered as empty headings —
                a "Geciken" heading with nothing under it reads as a warning. */}
            {DEADLINE_GROUP_ORDER.filter((key) => groups[key].length > 0).map(
              (key) => (
                <section key={key}>
                  <div className="mb-1.5 flex items-baseline gap-2">
                    <h2 className="text-[11px] font-bold uppercase tracking-[0.08em] text-muted">
                      {DEADLINE_GROUP_LABELS[key]}
                      {key === "geciken" && (
                        <span className="ml-1.5 inline-block h-2 w-2 animate-pulse rounded-full bg-red-500 align-middle" />
                      )}
                    </h2>
                    <span className="text-[11px] text-muted/70">
                      {groups[key].length}
                    </span>
                  </div>
                  <div className="overflow-hidden rounded-[22px] border border-line bg-card">
                    {groups[key].map((deadline) => {
                      const tag = deadlineTagFor(
                        deadline.status,
                        deadline.due_date,
                      );
                      return (
                        <Link
                          key={deadline.id}
                          to={`/files/${deadline.file_id}`}
                          className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5 last:border-b-0 hover:bg-cream/40"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-ink">
                              {deadline.deadline_type}
                            </p>
                            <p className="truncate text-xs text-muted">
                              {deadline.application_no}
                              {deadline.file_title
                                ? ` · ${deadline.file_title}`
                                : ""}
                            </p>
                          </div>
                          <div className="flex shrink-0 items-center gap-3">
                            <span className="hidden text-xs text-muted sm:inline">
                              {formatDate(deadline.due_date)}
                            </span>
                            <StatusTag variant={tag.variant}>
                              {tag.label}
                            </StatusTag>
                          </div>
                        </Link>
                      );
                    })}
                  </div>
                </section>
              ),
            )}
          </div>
        )}

        {/* Annuities / renewal fees (spec 030). Computed from filing_date,
            not stored in the deadlines table. Shown as a separate section
            below prosecution deadlines. */}
        {(annuities.length > 0 || annuityError) && (
          <section className="mt-6">
            <div className="mb-1.5 flex items-baseline gap-2">
              <h2 className="text-[11px] font-bold uppercase tracking-[0.08em] text-muted">
                Yıllık ücretler
              </h2>
              <span className="text-[11px] text-muted/70">
                {annuities.length}
              </span>
            </div>
            {annuityError ? (
              <p className="text-xs text-danger">{annuityError}</p>
            ) : (
              <div className="overflow-hidden rounded-[22px] border border-line bg-card">
                <VirtualList
                  items={annuities}
                  estimateSize={56}
                  renderItem={(ann) => {
                    const overdue = ann.is_overdue;
                    const inGrace = ann.is_in_grace;
                    const paid = ann.status === "paid";
                    return (
                      <Link
                        key={`${ann.file_id}-${ann.annuity_year}`}
                        to={`/files/${ann.file_id}`}
                        className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5 last:border-b-0 hover:bg-cream/40"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-ink">
                            {ann.annuity_year}. yıl ücreti
                          </p>
                          <p className="truncate text-xs text-muted">
                            {ann.application_no}
                            {ann.file_title ? ` · ${ann.file_title}` : ""}
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-3">
                          <div className="hidden text-right text-xs text-muted sm:block">
                            {ann.fee_total != null && (
                              <p className="font-semibold text-ink">
                                ₺{ann.fee_total.toLocaleString("tr-TR")}
                              </p>
                            )}
                            <p>
                              {paid
                                ? `Ödendi ${formatDate(ann.paid_date ?? "")}`
                                : formatDate(ann.due_date)}
                            </p>
                          </div>
                          {paid ? (
                            <StatusTag variant="green">Ödendi</StatusTag>
                          ) : overdue ? (
                            <StatusTag variant="red">Gecikmiş</StatusTag>
                          ) : inGrace ? (
                            <StatusTag variant="bronze">Ek sürede</StatusTag>
                          ) : (
                            <StatusTag variant="neutral">Bekleyen</StatusTag>
                          )}
                        </div>
                      </Link>
                    );
                  }}
                />
              </div>
            )}
          </section>
        )}
      </div>
    </AppShell>
  );
}
