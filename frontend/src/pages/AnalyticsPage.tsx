import { useEffect, useState } from "react";
import { AppShell } from "../components/AppShell";
import { apiClient } from "../lib/apiClient";
import { fileStatusLabel, ipTypeLabel } from "../lib/status";
import type { PortfolioAnalytics } from "../types";

/** Portfolio analytics page (spec 032). Staff-only. Shows firm-wide
 * portfolio composition, filing timeline, deadline risk distribution,
 * and annuity fee exposure for the next 3 years. Read-only — no filters,
 * no mutations. The data comes from `GET /api/analytics/portfolio` which
 * aggregates patent_files, deadlines, annuity_payments, and
 * fee_schedule_entries through the RLS-scoped session. */

const IP_TYPE_COLORS: Record<string, string> = {
  patent: "bg-accent",
  trademark: "bg-bronze",
  design: "bg-amber-500",
  utility_model: "bg-green-600",
  belirsiz: "bg-muted",
};

const STATUS_COLORS: Record<string, string> = {
  active: "bg-accent",
  closed: "bg-muted",
};

function StatCard({
  label,
  value,
  variant = "default",
}: {
  label: string;
  value: number | string;
  variant?: "default" | "danger" | "accent" | "bronze";
}) {
  const color =
    variant === "danger"
      ? "text-danger"
      : variant === "accent"
        ? "text-accent"
        : variant === "bronze"
          ? "text-bronze"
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

export function AnalyticsPage() {
  const [data, setData] = useState<PortfolioAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    apiClient
      .get<PortfolioAnalytics>("/api/analytics/portfolio")
      .then((result) => {
        if (!stale) setData(result);
      })
      .catch(() => {
        if (!stale) setError("Analiz verileri yüklenemedi.");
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

  if (!data) return null;

  const totalMatters = Object.values(data.matters_by_ip_type).reduce(
    (a, b) => a + b,
    0,
  );
  const patentCount = data.matters_by_ip_type.patent ?? 0;
  const trademarkCount = data.matters_by_ip_type.trademark ?? 0;
  const designCount = data.matters_by_ip_type.design ?? 0;
  const utilityModelCount = data.matters_by_ip_type.utility_model ?? 0;

  const dr = data.deadline_risk;
  const ae = data.annuity_exposure;

  const filingYears = Object.keys(data.filings_by_year).sort();
  const maxFilings = Math.max(...Object.values(data.filings_by_year), 1);

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl px-5 py-6">
        <h1 className="mb-6 text-xl font-semibold tracking-tight text-ink">
          Analiz
        </h1>

        {/* Portföy özeti — portfolio summary cards */}
        <section className="mb-6 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          <StatCard label="Toplam dosya" value={totalMatters} />
          <StatCard label="Patent" value={patentCount} variant="accent" />
          <StatCard label="Marka" value={trademarkCount} variant="bronze" />
          <StatCard label="Tasarım" value={designCount} />
          <StatCard label="Faydalı model" value={utilityModelCount} />
        </section>

        {/* Charts row 1: composition + status */}
        <section className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <BarChart
            title="Portföy dağılımı"
            data={data.matters_by_ip_type}
            colorMap={IP_TYPE_COLORS}
            labelFn={(key) => ipTypeLabel(key) ?? key}
          />
          <BarChart
            title="Dosya durumları"
            data={data.matters_by_status}
            colorMap={STATUS_COLORS}
            labelFn={fileStatusLabel}
          />
        </section>

        {/* Başvuru zaman çizelgesi — filing timeline bar chart */}
        <section className="mb-6 rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h3 className="mb-3 text-sm font-semibold text-ink">
            Başvuru zaman çizelgesi
          </h3>
          {filingYears.length === 0 ? (
            <p className="text-xs text-muted">Veri yok.</p>
          ) : (
            <div className="flex items-end gap-2 overflow-x-auto pb-2">
              {filingYears.map((year) => {
                const count = data.filings_by_year[year];
                const height = (count / maxFilings) * 100;
                return (
                  <div
                    key={year}
                    className="flex shrink-0 flex-col items-center gap-1"
                  >
                    <span className="text-xs font-semibold text-ink">
                      {count}
                    </span>
                    <div
                      className="w-10 rounded-t-lg bg-accent/80"
                      style={{ height: `${Math.max(height, 4)}px` }}
                    />
                    <span className="text-[10px] text-muted">{year}</span>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Süre risk dağılımı — deadline risk distribution */}
        <section className="mb-6 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <StatCard
            label="Vadesi geçmiş"
            value={dr.overdue}
            variant={dr.overdue > 0 ? "danger" : "default"}
          />
          <StatCard
            label="7 gün içinde"
            value={dr.due_within_7_days}
            variant={dr.due_within_7_days > 0 ? "accent" : "default"}
          />
          <StatCard
            label="30 gün içinde"
            value={dr.due_within_30_days}
            variant={dr.due_within_30_days > 0 ? "accent" : "default"}
          />
          <StatCard
            label="Ek sürede"
            value={dr.in_grace_period}
            variant={dr.in_grace_period > 0 ? "bronze" : "default"}
          />
          <StatCard label="Bu ay tamamlanan" value={dr.completed_this_month} />
          <StatCard label="İptal edilen" value={dr.cancelled} />
        </section>

        {/* Yıllık ücret yükü — annuity fee exposure */}
        <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h3 className="mb-4 text-sm font-semibold text-ink">
            Yıllık ücret yükü
          </h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-line bg-cream/30 p-3">
              <p className="text-xs text-muted">
                {new Date().getFullYear() + 1} yıllık ücretler
              </p>
              <p className="mt-1 text-xl font-bold text-ink">
                ₺{ae.next_year_total.toLocaleString("tr-TR")}
              </p>
              <p className="text-xs text-muted">{ae.next_year_count} patent</p>
            </div>
            <div className="rounded-2xl border border-line bg-cream/30 p-3">
              <p className="text-xs text-muted">
                {new Date().getFullYear() + 2} yıllık ücretler
              </p>
              <p className="mt-1 text-xl font-bold text-ink">
                ₺{ae.year_after_total.toLocaleString("tr-TR")}
              </p>
              <p className="text-xs text-muted">{ae.year_after_count} patent</p>
            </div>
            <div className="rounded-2xl border border-line bg-cream/30 p-3">
              <p className="text-xs text-muted">
                {new Date().getFullYear() + 3} yıllık ücretler
              </p>
              <p className="mt-1 text-xl font-bold text-ink">
                ₺{ae.three_year_total.toLocaleString("tr-TR")}
              </p>
              <p className="text-xs text-muted">{ae.three_year_count} patent</p>
            </div>
          </div>
          {ae.at_risk_count > 0 && (
            <div className="mt-4 rounded-2xl border border-bronze/30 bg-bronze/5 p-3">
              <p className="text-sm font-semibold text-bronze">
                Risk altındaki patentler: {ae.at_risk_count}
              </p>
              <p className="text-xs text-muted">
                Ek süre içinde olan yıllık ücretler — toplam ₺
                {ae.at_risk_total.toLocaleString("tr-TR")}
              </p>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
