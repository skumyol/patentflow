import { useEffect, useState } from "react";
import { Link } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatusTag } from "../components/StatusTag";
import { apiBaseUrl, apiClient, getToken } from "../lib/apiClient";
import {
  DEADLINE_GROUP_LABELS,
  DEADLINE_GROUP_ORDER,
  deadlineTagFor,
  formatDate,
  groupDeadlines,
} from "../lib/status";
import type { DeadlineWithFile } from "../types";

const FILTERS = [
  { value: "", label: "Tümü" },
  { value: "pending", label: "Bekleyen" },
  { value: "completed", label: "Tamamlanan" },
];

export function DeadlinesPage() {
  const [deadlines, setDeadlines] = useState<DeadlineWithFile[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
        ) : isEmpty ? (
          <p className="rounded-[22px] border border-line bg-card p-8 text-center text-sm text-muted">
            Henüz süre yok. Süreler, yüklenen resmî yazılardan otomatik olarak
            çıkarılır.
          </p>
        ) : (
          <div className="space-y-4">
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
      </div>
    </AppShell>
  );
}
