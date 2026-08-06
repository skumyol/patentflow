// SubmitEvent, not FormEvent: React 19's types deprecate FormEvent outright
// ("FormEvent doesn't actually exist"), and onSubmit is typed SubmitEventHandler.
import { type SubmitEvent, useEffect, useState } from "react";
import { Link } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatCard } from "../components/StatCard";
import { apiClient } from "../lib/apiClient";
import { fileStatusLabel } from "../lib/status";
import type { FileRecord } from "../types";

interface NewFileForm {
  application_no: string;
  title: string;
  filing_date: string;
  applicant: string;
  inventor: string;
}

const emptyForm: NewFileForm = {
  application_no: "",
  title: "",
  filing_date: "",
  applicant: "",
  inventor: "",
};

const FIELDS: {
  key: keyof NewFileForm;
  label: string;
  required?: boolean;
  type?: string;
}[] = [
  { key: "application_no", label: "Başvuru no", required: true },
  { key: "title", label: "Başvuru sahibi", required: true },
  { key: "filing_date", label: "Başvuru tarihi", type: "date" },
  { key: "applicant", label: "Vekil" },
  { key: "inventor", label: "Buluş sahibi" },
];

const STATUS_FILTERS = [
  { value: "", label: "Tümü" },
  { value: "active", label: "Aktif" },
  { value: "closed", label: "Kapalı" },
  { value: "archived", label: "Arşivlendi" },
];

export function DashboardPage() {
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<NewFileForm>(emptyForm);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Debounced search + status filter drive GET /files?q=&status= (spec 009).
  // 300ms matches the reference: short enough to feel instant, long enough to
  // not fire on every keystroke of a fast typist.
  useEffect(() => {
    const params = new URLSearchParams();
    if (search) params.set("q", search);
    if (statusFilter) params.set("status", statusFilter);
    const query = params.toString() ? `?${params}` : "";
    setLoading(true);

    // `stale` guards against out-of-order responses: debouncing narrows the
    // window but does not close it, and a slow request for "a" landing after
    // a fast one for "ab" would leave the list showing results for a query the
    // user has already moved on from.
    let stale = false;
    const timer = setTimeout(() => {
      apiClient
        .get<FileRecord[]>(`/files${query}`)
        .then((result) => {
          if (stale) return;
          setFiles(result);
          // Cleared on success — otherwise one transient failure pins the
          // error message in place for the rest of the session.
          setLoadError(null);
        })
        .catch(() => {
          if (!stale) setLoadError("Dosyalar yüklenemedi.");
        })
        .finally(() => {
          if (!stale) setLoading(false);
        });
    }, 300);

    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [search, statusFilter]);

  async function handleCreate(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setCreating(true);
    try {
      const payload = {
        application_no: form.application_no,
        title: form.title,
        filing_date: form.filing_date || undefined,
        applicant: form.applicant || undefined,
        inventor: form.inventor || undefined,
      };
      const created = await apiClient.post<FileRecord>("/files", payload);
      setFiles((prev) => [created, ...prev]);
      setForm(emptyForm);
    } catch {
      setError("Dosya oluşturulamadı.");
    } finally {
      setCreating(false);
    }
  }

  // Stat cards derived client-side from the files list — no new endpoint
  // (spec 008). GET /files returns PatentFileOut, which carries no deadline or
  // document counts, so the stats stay within status and created_at.
  const totalFiles = files.length;
  const activeFiles = files.filter((f) => f.status === "active").length;
  const thisMonth = new Date().toISOString().slice(0, 7);
  const newThisMonth = files.filter((f) =>
    f.created_at.startsWith(thisMonth),
  ).length;

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl px-5 py-6">
        {/* Stat cards row */}
        <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <StatCard label="Toplam dosya" value={totalFiles} />
          <StatCard label="Aktif" value={activeFiles} />
          <StatCard label="Bu ay eklenen" value={newThisMonth} />
        </section>

        {/* New file form */}
        <section className="mb-6 rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-ink">Yeni dosya</h2>
          {/* Real <label>s, not placeholder-only fields: a placeholder is not an
              accessible name, and it vanishes the moment the user types. */}
          <form
            onSubmit={handleCreate}
            className="grid grid-cols-1 gap-3 sm:grid-cols-2"
          >
            {FIELDS.map((field) => (
              <label key={field.key} className="block text-sm">
                <span className="mb-1 block text-muted">
                  {field.label}
                  {field.required && <span className="text-danger"> *</span>}
                </span>
                <input
                  type={field.type ?? "text"}
                  required={field.required}
                  value={form[field.key]}
                  onChange={(e) =>
                    setForm({ ...form, [field.key]: e.target.value })
                  }
                  className="w-full rounded-[14px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </label>
            ))}
            <button
              type="submit"
              disabled={creating}
              className="rounded-[14px] bg-accent py-2 text-sm font-medium text-cream hover:bg-accent/90 disabled:opacity-60 sm:col-span-2"
            >
              {creating ? "Oluşturuluyor..." : "Dosya oluştur"}
            </button>
          </form>
          {error && <p className="mt-3 text-sm text-danger">{error}</p>}
        </section>

        {/* File list with search + status filter (spec 009) */}
        <section className="rounded-[22px] border border-line bg-card shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
            <h2 className="text-lg font-semibold text-ink">Dosyalar</h2>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Ara: başvuru no, başlık, vekil..."
                className="w-56 rounded-[14px] border border-line bg-cream/40 px-3 py-1.5 text-sm text-ink placeholder:text-muted/60 focus:border-accent focus:outline-none"
              />
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-[14px] border border-line bg-cream/40 px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none"
              >
                {STATUS_FILTERS.map((f) => (
                  <option key={f.value} value={f.value}>
                    {f.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {loading ? (
            <p className="px-4 py-6 text-sm text-muted">Yükleniyor...</p>
          ) : loadError ? (
            <p className="px-4 py-6 text-sm text-danger">{loadError}</p>
          ) : files.length === 0 ? (
            <p className="px-4 py-6 text-sm text-muted">
              {search || statusFilter
                ? "Aramanızla eşleşen dosya yok."
                : "Henüz dosya yok."}
            </p>
          ) : (
            <ul>
              {files.map((file) => (
                <li
                  key={file.id}
                  className="flex items-center justify-between border-b border-line px-4 py-2.5 last:border-b-0"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink">
                      {file.title ?? "İsimsiz dosya"}
                    </p>
                    <p className="truncate text-sm text-muted">
                      {file.application_no} · {fileStatusLabel(file.status)}
                    </p>
                  </div>
                  <Link
                    to={`/files/${file.id}`}
                    className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
                  >
                    Aç / Belge yükle
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </AppShell>
  );
}
