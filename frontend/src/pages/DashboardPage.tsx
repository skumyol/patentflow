// SubmitEvent, not FormEvent: React 19's types deprecate FormEvent outright
// ("FormEvent doesn't actually exist"), and onSubmit is typed SubmitEventHandler.
import { type ChangeEvent, type SubmitEvent, useEffect, useState } from "react";
import { Link } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatCard } from "../components/StatCard";
import { VirtualList } from "../components/VirtualList";
import { apiClient } from "../lib/apiClient";
import { fileStatusLabel, formatDate, ipTypeLabel } from "../lib/status";
import type { DeadlineUrgency, FileRecord, ImportPreview } from "../types";

interface NewFileForm {
  application_no: string;
  title: string;
  filing_date: string;
  applicant: string;
  inventor: string;
  ip_type: string;
}

const emptyForm: NewFileForm = {
  application_no: "",
  title: "",
  filing_date: "",
  applicant: "",
  inventor: "",
  ip_type: "",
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

const IP_TYPE_FILTERS = [
  { value: "", label: "Tüm türler" },
  { value: "patent", label: "Patent" },
  { value: "trademark", label: "Marka" },
  { value: "design", label: "Tasarım" },
  { value: "utility_model", label: "Faydalı model" },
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
  const [ipTypeFilter, setIpTypeFilter] = useState("");
  // CSV import (spec 015). The file is held in state so confirm can re-send
  // it alongside the session token -- the feature is stateless server-side.
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importPreview, setImportPreview] = useState<ImportPreview | null>(
    null,
  );
  const [importBusy, setImportBusy] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [importSuccess, setImportSuccess] = useState<string | null>(null);
  // Deadline urgency for dashboard alert banner (spec 022).
  const [urgency, setUrgency] = useState<DeadlineUrgency | null>(null);

  // Fetch urgency counts for the alert banner (spec 022).
  useEffect(() => {
    let stale = false;
    apiClient
      .get<DeadlineUrgency>("/deadlines/urgency")
      .then((result) => {
        if (!stale) setUrgency(result);
      })
      .catch(() => {
        // Silent — the banner is a bonus, not critical path.
      });
    return () => {
      stale = true;
    };
  }, []);

  const urgentCount = urgency ? urgency.overdue + urgency.due_today : 0;

  // Debounced search + status filter drive GET /files?q=&status= (spec 009).
  // 300ms matches the reference: short enough to feel instant, long enough to
  // not fire on every keystroke of a fast typist.
  useEffect(() => {
    const params = new URLSearchParams();
    if (search) params.set("q", search);
    if (statusFilter) params.set("status", statusFilter);
    if (ipTypeFilter) params.set("ip_type", ipTypeFilter);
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
  }, [search, statusFilter, ipTypeFilter]);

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
        ip_type: form.ip_type || undefined,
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

  function handlePickImport(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0];
    event.target.value = "";
    if (!selected) return;
    setImportFile(selected);
    setImportPreview(null);
    setImportError(null);
    setImportSuccess(null);
  }

  async function handlePreviewImport() {
    if (!importFile) return;
    setImportBusy(true);
    setImportError(null);
    setImportSuccess(null);
    try {
      const body = new FormData();
      body.append("file", importFile);
      const preview = await apiClient.post<ImportPreview>(
        "/files/import",
        body,
      );
      setImportPreview(preview);
    } catch {
      setImportError("Önizleme alınamadı.");
    } finally {
      setImportBusy(false);
    }
  }

  async function handleConfirmImport() {
    if (!importFile || !importPreview?.session_token) return;
    setImportBusy(true);
    setImportError(null);
    try {
      const body = new FormData();
      body.append("file", importFile);
      body.append("session_token", importPreview.session_token);
      const result = await apiClient.post<{
        created: number;
        file_ids: string[];
      }>("/files/import/confirm", body);
      setImportSuccess(`${result.created} dosya içe aktarıldı.`);
      setImportPreview(null);
      setImportFile(null);
      // Refresh the file list so the new files appear.
      setLoadError(null);
      const params = new URLSearchParams();
      if (search) params.set("q", search);
      if (statusFilter) params.set("status", statusFilter);
      const query = params.toString() ? `?${params}` : "";
      apiClient
        .get<FileRecord[]>(`/files${query}`)
        .then(setFiles)
        .catch(() => {});
    } catch {
      setImportError("İçe aktarma başarısız.");
    } finally {
      setImportBusy(false);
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
        {/* Deadline urgency alert banner (spec 022) */}
        {urgency && urgentCount > 0 && (
          <Link
            to="/deadlines"
            className="mb-4 flex items-center justify-between rounded-[22px] border border-red-200 bg-red-50 p-4 transition hover:bg-red-100"
          >
            <div className="flex items-center gap-3">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-red-500 text-sm font-bold text-white">
                !
              </span>
              <div>
                <p className="text-sm font-semibold text-red-800">
                  {urgency.overdue > 0 && `${urgency.overdue} gecikmiş süre`}
                  {urgency.overdue > 0 && urgency.due_today > 0 && " · "}
                  {urgency.due_today > 0 &&
                    `${urgency.due_today} bugün son gün`}
                </p>
                <p className="text-xs text-red-600">
                  Süreler sayfasına gitmek için tıklayın
                </p>
              </div>
            </div>
            <span className="text-sm font-semibold text-red-700">→</span>
          </Link>
        )}

        {/* Stat cards row */}
        <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <StatCard label="Toplam dosya" value={totalFiles} />
          <StatCard label="Aktif" value={activeFiles} />
          <StatCard label="Bu ay eklenen" value={newThisMonth} />
        </section>

        {/* CSV import (spec 015). Two-step: preview, then confirm. */}
        <section className="mb-6 rounded-[22px] border border-line bg-card p-4 shadow-sm">
          <h2 className="mb-3 text-lg font-semibold text-ink">İçe aktar</h2>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="file"
              accept=".csv"
              onChange={handlePickImport}
              className="text-sm text-muted file:mr-3 file:rounded-[14px] file:border file:border-line file:bg-cream/40 file:px-3 file:py-1.5 file:text-sm file:text-ink hover:file:bg-cream/60"
            />
            <button
              type="button"
              onClick={handlePreviewImport}
              disabled={!importFile || importBusy}
              className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5 disabled:opacity-60"
            >
              {importBusy ? "İşleniyor..." : "Önizle"}
            </button>
          </div>
          {importSuccess && (
            <p className="mt-3 text-sm text-accent">{importSuccess}</p>
          )}
          {importError && (
            <p className="mt-3 text-sm text-danger">{importError}</p>
          )}
          {importPreview?.error && (
            <p className="mt-3 text-sm text-danger">{importPreview.error}</p>
          )}
          {importPreview && !importPreview.error && (
            <div className="mt-4">
              <p className="mb-2 text-xs text-muted">
                {importPreview.total_rows} satır: {importPreview.valid_rows}{" "}
                geçerli, {importPreview.invalid_rows} hatalı,{" "}
                {importPreview.duplicates} tekrar
              </p>
              {importPreview.rows.length > 0 && (
                <div className="overflow-x-auto rounded-[14px] border border-line">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-line text-left text-muted">
                        <th className="px-2 py-1.5">#</th>
                        <th className="px-2 py-1.5">Başvuru no</th>
                        <th className="px-2 py-1.5">Başvuru sahibi</th>
                        <th className="px-2 py-1.5">Tarih</th>
                        <th className="px-2 py-1.5">Durum</th>
                      </tr>
                    </thead>
                    <tbody>
                      {importPreview.rows.map((row) => (
                        <tr
                          key={row.row_number}
                          className={`border-b border-line last:border-b-0 ${
                            row.valid ? "" : "bg-danger/5"
                          }`}
                        >
                          <td className="px-2 py-1.5 text-muted">
                            {row.row_number}
                          </td>
                          <td className="px-2 py-1.5 text-ink">
                            {row.application_no ?? "—"}
                          </td>
                          <td className="px-2 py-1.5 text-ink">
                            {row.title ?? "—"}
                          </td>
                          <td className="px-2 py-1.5 text-muted">
                            {formatDate(row.filing_date)}
                          </td>
                          <td className="px-2 py-1.5 text-danger">
                            {row.errors.join(", ")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  onClick={handleConfirmImport}
                  disabled={importPreview.valid_rows === 0 || importBusy}
                  className="rounded-[14px] bg-accent px-4 py-2 text-sm font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
                >
                  {importBusy
                    ? "İçe aktarılıyor..."
                    : `İçe aktar (${importPreview.valid_rows})`}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setImportPreview(null);
                    setImportFile(null);
                    setImportError(null);
                  }}
                  className="rounded-[14px] border border-line px-4 py-2 text-sm text-muted hover:text-ink"
                >
                  İptal
                </button>
              </div>
            </div>
          )}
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
            <label className="block text-sm">
              <span className="mb-1 block text-muted">IP türü</span>
              <select
                value={form.ip_type}
                onChange={(e) => setForm({ ...form, ip_type: e.target.value })}
                className="w-full rounded-[14px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              >
                <option value="">Seçiniz (opsiyonel)</option>
                <option value="patent">Patent</option>
                <option value="trademark">Marka</option>
                <option value="design">Tasarım</option>
                <option value="utility_model">Faydalı model</option>
              </select>
            </label>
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
                className="w-full max-w-56 rounded-[14px] border border-line bg-cream/40 px-3 py-1.5 text-sm text-ink placeholder:text-muted/60 focus:border-accent focus:outline-none"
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
              <select
                value={ipTypeFilter}
                onChange={(e) => setIpTypeFilter(e.target.value)}
                className="rounded-[14px] border border-line bg-cream/40 px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none"
              >
                {IP_TYPE_FILTERS.map((f) => (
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
              <VirtualList
                items={files}
                estimateSize={56}
                renderItem={(file) => (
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
                        {ipTypeLabel(file.ip_type) && (
                          <span className="ml-1.5 rounded-full bg-accent/10 px-2 py-0.5 text-xs text-accent">
                            {ipTypeLabel(file.ip_type)}
                          </span>
                        )}
                      </p>
                    </div>
                    <Link
                      to={`/files/${file.id}`}
                      className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
                    >
                      Aç / Belge yükle
                    </Link>
                  </li>
                )}
              />
            </ul>
          )}
        </section>
      </div>
    </AppShell>
  );
}
