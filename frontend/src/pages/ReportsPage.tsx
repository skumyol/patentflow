import { useEffect, useState } from "react";
import { AppShell } from "../components/AppShell";
import { apiClient } from "../lib/apiClient";
import { fileStatusLabel } from "../lib/status";
import type { ReportSummary } from "../types";

/** Staff-only reports dashboard (spec 018). Renders firm-wide operational
 * metrics: deadline risk, AI draft throughput, matter distribution. No
 * filters — MVP scale, the firm scope is the only dimension. */

const STATUS_COLORS: Record<string, string> = {
  active: "bg-accent",
  closed: "bg-muted",
};

const DRAFT_COLORS: Record<string, string> = {
  pending: "bg-bronze",
  ready: "bg-amber-500",
  approved: "bg-green-600",
  rejected: "bg-red-500",
  failed: "bg-red-500",
};

function StatCard({
  label,
  value,
  variant = "default",
}: {
  label: string;
  value: number | string;
  variant?: "default" | "danger" | "accent";
}) {
  const color =
    variant === "danger"
      ? "text-danger"
      : variant === "accent"
        ? "text-accent"
        : "text-ink";
  return (
    <div className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <p className="text-xs text-muted">{label}</p>
      <p className={`mt-1 text-2xl font-bold ${color}`}>{value}</p>
    </div>
  );
}

function BarChart({
  title,
  data,
  colorMap,
  labelFn,
}: {
  title: string;
  data: Record<string, number>;
  colorMap: Record<string, string>;
  labelFn: (key: string) => string;
}) {
  const entries = Object.entries(data).filter(([, v]) => v > 0);
  const max = Math.max(...entries.map(([, v]) => v), 1);

  return (
    <div className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <h3 className="mb-3 text-sm font-semibold text-ink">{title}</h3>
      {entries.length === 0 ? (
        <p className="text-xs text-muted">Veri yok.</p>
      ) : (
        <div className="space-y-2">
          {entries.map(([key, value]) => (
            <div key={key} className="flex items-center gap-3">
              <span className="w-28 shrink-0 truncate text-xs text-muted">
                {labelFn(key)}
              </span>
              <div className="h-5 flex-1 overflow-hidden rounded-full bg-cream/30">
                <div
                  className={`h-full rounded-full ${colorMap[key] ?? "bg-accent"}`}
                  style={{ width: `${(value / max) * 100}%` }}
                />
              </div>
              <span className="w-8 shrink-0 text-right text-xs font-semibold text-ink">
                {value}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ReportsPage() {
  const [report, setReport] = useState<ReportSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    apiClient
      .get<ReportSummary>("/reports")
      .then((result) => {
        if (!stale) setReport(result);
      })
      .catch(() => {
        if (!stale) setError("Raporlar yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  if (loading) {
    return (
      <AppShell>
        <div className="mx-auto max-w-6xl px-5 py-6">
          <p className="text-sm text-muted">Yükleniyor...</p>
        </div>
      </AppShell>
    );
  }

  if (error) {
    return (
      <AppShell>
        <div className="mx-auto max-w-6xl px-5 py-6">
          <p className="text-sm text-danger">{error}</p>
        </div>
      </AppShell>
    );
  }

  if (!report) return null;

  const totalMatters = Object.values(report.matters_by_status).reduce(
    (a, b) => a + b,
    0,
  );
  const draftsAwaitingReview = report.ai_drafts_by_state.ready ?? 0;
  const acceptedPercent = Math.round(report.ai_drafts_accepted_share * 100);

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl px-5 py-6">
        <h1 className="mb-6 text-xl font-semibold tracking-tight text-ink">
          Raporlar
        </h1>

        {/* Summary cards */}
        <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Vadesi geçmiş süre"
            value={report.overdue_deadlines}
            variant={report.overdue_deadlines > 0 ? "danger" : "default"}
          />
          <StatCard
            label="Önümüzdeki 30 gün"
            value={report.deadlines_due_within_30_days}
            variant={
              report.deadlines_due_within_30_days > 0 ? "accent" : "default"
            }
          />
          <StatCard
            label="İnceleme bekleyen taslak"
            value={draftsAwaitingReview}
            variant={draftsAwaitingReview > 0 ? "accent" : "default"}
          />
          <StatCard label="Onay oranı" value={`%${acceptedPercent}`} />
        </section>

        {/* Charts */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <BarChart
            title={`Dosyalar (${totalMatters})`}
            data={report.matters_by_status}
            colorMap={STATUS_COLORS}
            labelFn={fileStatusLabel}
          />
          <BarChart
            title="Taslak durumları"
            data={report.ai_drafts_by_state}
            colorMap={DRAFT_COLORS}
            labelFn={(key) => {
              const map: Record<string, string> = {
                pending: "Hazırlanıyor",
                ready: "İnceleme bekliyor",
                approved: "Onaylandı",
                rejected: "Reddedildi",
                failed: "Başarısız",
              };
              return map[key] ?? key;
            }}
          />
        </section>
      </div>
    </AppShell>
  );
}
