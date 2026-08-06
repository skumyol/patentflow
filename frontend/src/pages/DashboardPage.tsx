import { type FormEvent, useEffect, useState } from "react";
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
  { key: "title", label: "Başlık", required: true },
  { key: "filing_date", label: "Başvuru tarihi", type: "date" },
  { key: "applicant", label: "Başvuru sahibi" },
  { key: "inventor", label: "Buluş sahibi" },
];

export function DashboardPage() {
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<NewFileForm>(emptyForm);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .get<FileRecord[]>("/files")
      .then(setFiles)
      // Without this, a failed request left an unhandled rejection and the
      // list fell through to "Henüz dosya yok." — a firm with files would be
      // told it had none.
      .catch(() => setLoadError("Dosyalar yüklenemedi."))
      .finally(() => setLoading(false));
  }, []);

  async function handleCreate(event: FormEvent) {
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
      <div className="mx-auto max-w-4xl px-6 py-8">
        {/* Stat cards row */}
        <section className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <StatCard label="Toplam dosya" value={totalFiles} />
          <StatCard label="Aktif" value={activeFiles} />
          <StatCard label="Bu ay eklenen" value={newThisMonth} />
        </section>

        {/* New file form */}
        <section className="mb-8 rounded-[28px] border border-line bg-card p-6 shadow-sm">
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
                  className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </label>
            ))}
            <button
              type="submit"
              disabled={creating}
              className="rounded-2xl bg-accent py-2 text-sm font-medium text-cream hover:bg-accent/90 disabled:opacity-60 sm:col-span-2"
            >
              {creating ? "Oluşturuluyor..." : "Dosya oluştur"}
            </button>
          </form>
          {error && <p className="mt-3 text-sm text-danger">{error}</p>}
        </section>

        {/* File list */}
        <section className="rounded-[28px] border border-line bg-card shadow-sm">
          <h2 className="border-b border-line px-6 py-4 text-lg font-semibold text-ink">
            Dosyalar
          </h2>
          {loading ? (
            <p className="px-6 py-6 text-sm text-muted">Yükleniyor...</p>
          ) : loadError ? (
            <p className="px-6 py-6 text-sm text-danger">{loadError}</p>
          ) : files.length === 0 ? (
            <p className="px-6 py-6 text-sm text-muted">Henüz dosya yok.</p>
          ) : (
            <ul>
              {files.map((file) => (
                <li
                  key={file.id}
                  className="flex items-center justify-between border-b border-line px-6 py-4 last:border-b-0"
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
                    className="rounded-2xl border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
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
