import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router";
import { AppShell } from "../components/AppShell";
import { StatCard } from "../components/StatCard";
import { apiClient } from "../lib/apiClient";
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

export function DashboardPage() {
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<NewFileForm>(emptyForm);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .get<FileRecord[]>("/files")
      .then(setFiles)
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

  // Stat cards derived client-side from the files list — no new endpoint (spec 008).
  const totalFiles = files.length;
  const activeFiles = files.filter((f) => f.status === "active").length;
  const otherFiles = totalFiles - activeFiles;

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl px-6 py-8">
        {/* Stat cards row */}
        <section className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <StatCard label="Toplam dosya" value={totalFiles} />
          <StatCard label="Aktif" value={activeFiles} />
          <StatCard label="Diğer" value={otherFiles} />
        </section>

        {/* New file form */}
        <section className="mb-8 rounded-[28px] border border-line bg-card p-6 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-ink">Yeni dosya</h2>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
            <input
              required
              placeholder="Başvuru no"
              value={form.application_no}
              onChange={(e) =>
                setForm({ ...form, application_no: e.target.value })
              }
              className="rounded-2xl border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
            <input
              required
              placeholder="Başlık"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="rounded-2xl border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="date"
              placeholder="Başvuru tarihi"
              value={form.filing_date}
              onChange={(e) =>
                setForm({ ...form, filing_date: e.target.value })
              }
              className="rounded-2xl border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
            <input
              placeholder="Başvuru sahibi"
              value={form.applicant}
              onChange={(e) => setForm({ ...form, applicant: e.target.value })}
              className="rounded-2xl border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
            <input
              placeholder="Buluş sahibi"
              value={form.inventor}
              onChange={(e) => setForm({ ...form, inventor: e.target.value })}
              className="rounded-2xl border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
            <button
              type="submit"
              disabled={creating}
              className="col-span-2 rounded-2xl bg-accent py-2 text-sm font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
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
          ) : files.length === 0 ? (
            <p className="px-6 py-6 text-sm text-muted">Henüz dosya yok.</p>
          ) : (
            <ul>
              {files.map((file) => (
                <li
                  key={file.id}
                  className="flex items-center justify-between border-b border-line px-6 py-4 last:border-b-0"
                >
                  <div>
                    <p className="font-medium text-ink">{file.title}</p>
                    <p className="text-sm text-muted">
                      {file.application_no} · {file.status}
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
