import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router";
import { AppHeader } from "../components/AppHeader";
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

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-4xl px-6 py-8">
        <section className="mb-8 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold text-slate-900">
            Yeni dosya
          </h2>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
            <input
              required
              placeholder="Başvuru no"
              value={form.application_no}
              onChange={(e) =>
                setForm({ ...form, application_no: e.target.value })
              }
              className="rounded border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Başlık"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="rounded border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="date"
              placeholder="Başvuru tarihi"
              value={form.filing_date}
              onChange={(e) =>
                setForm({ ...form, filing_date: e.target.value })
              }
              className="rounded border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              placeholder="Başvuru sahibi"
              value={form.applicant}
              onChange={(e) => setForm({ ...form, applicant: e.target.value })}
              className="rounded border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              placeholder="Buluş sahibi"
              value={form.inventor}
              onChange={(e) => setForm({ ...form, inventor: e.target.value })}
              className="rounded border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={creating}
              className="col-span-2 rounded bg-brand py-2 text-sm text-white hover:bg-brand-dark disabled:opacity-60"
            >
              {creating ? "Oluşturuluyor..." : "Dosya oluştur"}
            </button>
          </form>
          {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white shadow-sm">
          <h2 className="border-b border-slate-200 px-6 py-4 text-lg font-semibold text-slate-900">
            Dosyalar
          </h2>
          {loading ? (
            <p className="px-6 py-6 text-sm text-slate-500">Yükleniyor...</p>
          ) : files.length === 0 ? (
            <p className="px-6 py-6 text-sm text-slate-500">Henüz dosya yok.</p>
          ) : (
            <ul>
              {files.map((file) => (
                <li
                  key={file.id}
                  className="flex items-center justify-between border-b border-slate-100 px-6 py-4 last:border-b-0"
                >
                  <div>
                    <p className="font-medium text-slate-900">{file.title}</p>
                    <p className="text-sm text-slate-500">
                      {file.application_no} · {file.status}
                    </p>
                  </div>
                  <Link
                    to={`/files/${file.id}`}
                    className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50"
                  >
                    Aç / Belge yükle
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
