import { type SubmitEvent, useEffect, useState } from "react";
import { AppShell } from "../components/AppShell";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiClient } from "../lib/apiClient";
import type {
  DeadlineRuleConfig,
  FeeScheduleEntry,
  ReminderSettings,
  SmsSettingsStatus,
  SmtpSettingsStatus,
} from "../types";

const BASIS_OPTIONS = [
  "notification_date",
  "publication_date",
  "filing_date",
  "priority_date",
];

/**
 * Account settings — password change (spec 012) + deadline rules (spec 029).
 *
 * Reachable by both staff and clients. The password form posts to
 * /auth/change-password via `postNoRedirect`, which is the whole point: a
 * wrong current password returns 401, and the default `apiClient` would
 * intercept that, clear the token, and bounce the user to /login. A 401
 * here means "your password is wrong," not "your session is dead."
 *
 * The deadline rules section is staff-only — the backend enforces
 * require_staff on every /api/deadline-rules endpoint, so a client who
 * somehow reaches this section gets 403, not data.
 */
export function SettingsPage() {
  const { user } = useAuth();
  const isStaff = user?.role !== "client";

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccess(false);

    if (newPassword !== confirmPassword) {
      setError("Yeni şifreler eşleşmiyor.");
      return;
    }

    setSubmitting(true);
    try {
      await apiClient.postNoRedirect("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setSuccess(true);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.detail);
      } else {
        setError("Şifre değiştirilemedi.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-2xl px-5 py-6">
        <h1 className="mb-4 text-xl font-semibold tracking-tight text-ink">
          Ayarlar
        </h1>

        <div className="space-y-6">
          <div className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
            <h2 className="mb-1 text-sm font-semibold text-ink">
              Şifre değiştir
            </h2>
            <p className="mb-4 text-xs text-muted">
              Mevcut şifrenizi girerek yeni bir şifre belirleyebilirsiniz.
            </p>

            <form onSubmit={handleSubmit} className="space-y-3">
              <label className="block text-sm">
                <span className="mb-1 block text-muted">Mevcut şifre</span>
                <input
                  type="password"
                  required
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
                />
              </label>

              <label className="block text-sm">
                <span className="mb-1 block text-muted">Yeni şifre</span>
                <input
                  type="password"
                  required
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
                />
              </label>

              <label className="block text-sm">
                <span className="mb-1 block text-muted">
                  Yeni şifre (tekrar)
                </span>
                <input
                  type="password"
                  required
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
                />
              </label>

              {error && <p className="text-sm text-danger">{error}</p>}
              {success && (
                <p className="text-sm text-green-600">Şifreniz değiştirildi.</p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-2xl bg-accent py-2.5 font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
              >
                {submitting ? "Değiştiriliyor..." : "Şifreyi değiştir"}
              </button>
            </form>
          </div>

          {isStaff && <DeadlineRulesSection />}
          {isStaff && <FeeScheduleSection />}
          {isStaff && <SmtpSettingsSection />}
          {isStaff && <SmsSettingsSection />}
          {isStaff && <ReminderSettingsSection />}
        </div>
      </div>
    </AppShell>
  );
}

/** Deadline rules management (spec 029). Staff-only — the backend enforces
 * require_staff on every endpoint, so this section is hidden for clients
 * in the UI as a second line of defence. */
function DeadlineRulesSection() {
  const [rules, setRules] = useState<DeadlineRuleConfig[]>([]);
  const [loading, setLoading] = useState(true);
  const [rulesError, setRulesError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState({
    offset_days: "",
    description_tr: "",
    legal_source: "",
    action_keyword: "",
    basis: "",
  });
  const [showAddForm, setShowAddForm] = useState(false);
  const [addForm, setAddForm] = useState({
    rule_id: "",
    action_keyword: "",
    offset_days: "",
    basis: "notification_date",
    legal_source: "",
    description_tr: "",
  });
  const [addError, setAddError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    apiClient
      .get<DeadlineRuleConfig[]>("/api/deadline-rules")
      .then((result) => {
        if (!stale) setRules(result);
      })
      .catch(() => {
        if (!stale) setRulesError("Süre kuralları yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  function startEdit(rule: DeadlineRuleConfig) {
    setEditingId(rule.id);
    setEditForm({
      offset_days: String(rule.offset_days),
      description_tr: rule.description_tr,
      legal_source: rule.legal_source ?? "",
      action_keyword: rule.action_keyword,
      basis: rule.basis,
    });
  }

  async function saveEdit(ruleId: string) {
    setRulesError(null);
    try {
      const updated = await apiClient.patch<DeadlineRuleConfig>(
        `/api/deadline-rules/${ruleId}`,
        {
          offset_days: Number(editForm.offset_days) || undefined,
          description_tr: editForm.description_tr || undefined,
          legal_source: editForm.legal_source || null,
          action_keyword: editForm.action_keyword || undefined,
          basis: editForm.basis || undefined,
        },
      );
      setRules((prev) => prev.map((r) => (r.id === ruleId ? updated : r)));
      setEditingId(null);
    } catch {
      setRulesError("Kural güncellenemedi.");
    }
  }

  async function deactivateRule(ruleId: string) {
    setRulesError(null);
    try {
      const updated = await apiClient.delete<DeadlineRuleConfig>(
        `/api/deadline-rules/${ruleId}`,
      );
      setRules((prev) => prev.map((r) => (r.id === ruleId ? updated : r)));
    } catch {
      setRulesError("Kural devre dışı bırakılamadı.");
    }
  }

  async function addRule() {
    setAddError(null);
    if (
      !addForm.rule_id ||
      !addForm.action_keyword ||
      !addForm.description_tr
    ) {
      setAddError(
        "Kural kimliği, işlem anahtar kelimesi ve açıklama zorunludur.",
      );
      return;
    }
    const offset = Number(addForm.offset_days);
    if (!offset || offset < 1) {
      setAddError("Gün sayısı 1 veya daha büyük olmalıdır.");
      return;
    }
    try {
      const created = await apiClient.post<DeadlineRuleConfig>(
        "/api/deadline-rules",
        {
          rule_id: addForm.rule_id,
          action_keyword: addForm.action_keyword,
          offset_days: offset,
          basis: addForm.basis,
          legal_source: addForm.legal_source || null,
          description_tr: addForm.description_tr,
        },
      );
      setRules((prev) => [...prev, created]);
      setAddForm({
        rule_id: "",
        action_keyword: "",
        offset_days: "",
        basis: "notification_date",
        legal_source: "",
        description_tr: "",
      });
      setShowAddForm(false);
    } catch (e) {
      if (e instanceof Error && e.message.includes("409")) {
        setAddError("Bu kural kimliği zaten mevcut.");
      } else {
        setAddError("Kural eklenemedi.");
      }
    }
  }

  return (
    <div className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-ink">Süre kuralları</h2>
          <p className="text-xs text-muted">
            Resmî yazılardan çıkarılan süreleri belirleyen kurallar. Doğrulanmış
            kurallar (kaynak belirtilmiş) doğrudan yayına alınır.
          </p>
        </div>
        {!showAddForm && (
          <button
            type="button"
            onClick={() => setShowAddForm(true)}
            className="rounded-full bg-accent px-3 py-1.5 text-xs font-semibold text-cream hover:bg-accent/90"
          >
            Kural ekle
          </button>
        )}
      </div>

      {loading ? (
        <p className="text-sm text-muted">Yükleniyor...</p>
      ) : rulesError ? (
        <p className="text-sm text-danger">{rulesError}</p>
      ) : (
        <div className="space-y-2">
          {showAddForm && (
            <div className="rounded-2xl border border-accent/30 bg-cream/40 p-3">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <input
                  value={addForm.rule_id}
                  onChange={(e) =>
                    setAddForm({ ...addForm, rule_id: e.target.value })
                  }
                  placeholder="Kural kimliği (örn. yenileme)"
                  className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
                <input
                  value={addForm.action_keyword}
                  onChange={(e) =>
                    setAddForm({ ...addForm, action_keyword: e.target.value })
                  }
                  placeholder="İşlem anahtar kelimesi"
                  className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
                <input
                  type="number"
                  value={addForm.offset_days}
                  onChange={(e) =>
                    setAddForm({ ...addForm, offset_days: e.target.value })
                  }
                  placeholder="Gün sayısı"
                  className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
                <select
                  value={addForm.basis}
                  onChange={(e) =>
                    setAddForm({ ...addForm, basis: e.target.value })
                  }
                  className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                >
                  {BASIS_OPTIONS.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
                <input
                  value={addForm.legal_source}
                  onChange={(e) =>
                    setAddForm({ ...addForm, legal_source: e.target.value })
                  }
                  placeholder="Yasal kaynak (opsiyonel)"
                  className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none sm:col-span-2"
                />
                <input
                  value={addForm.description_tr}
                  onChange={(e) =>
                    setAddForm({ ...addForm, description_tr: e.target.value })
                  }
                  placeholder="Açıklama (Türkçe)"
                  className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none sm:col-span-2"
                />
              </div>
              <div className="mt-2 flex gap-2">
                <button
                  type="button"
                  onClick={addRule}
                  className="rounded-[14px] bg-accent px-3 py-1.5 text-xs font-medium text-cream hover:bg-accent/90"
                >
                  Ekle
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setShowAddForm(false);
                    setAddError(null);
                  }}
                  className="rounded-[14px] border border-line px-3 py-1.5 text-xs text-muted hover:text-ink"
                >
                  İptal
                </button>
              </div>
              {addError && (
                <p className="mt-1.5 text-xs text-danger">{addError}</p>
              )}
            </div>
          )}

          {rules.map((rule) => {
            const isEditing = editingId === rule.id;
            return (
              <div
                key={rule.id}
                className={`rounded-2xl border p-3 ${
                  rule.is_active
                    ? "border-line bg-card"
                    : "border-line bg-cream/20 opacity-60"
                }`}
              >
                {isEditing ? (
                  <div className="space-y-2">
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <input
                        value={editForm.action_keyword}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            action_keyword: e.target.value,
                          })
                        }
                        placeholder="İşlem anahtar kelimesi"
                        className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <input
                        type="number"
                        value={editForm.offset_days}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            offset_days: e.target.value,
                          })
                        }
                        placeholder="Gün sayısı"
                        className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <select
                        value={editForm.basis}
                        onChange={(e) =>
                          setEditForm({ ...editForm, basis: e.target.value })
                        }
                        className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      >
                        {BASIS_OPTIONS.map((b) => (
                          <option key={b} value={b}>
                            {b}
                          </option>
                        ))}
                      </select>
                      <input
                        value={editForm.legal_source}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            legal_source: e.target.value,
                          })
                        }
                        placeholder="Yasal kaynak (opsiyonel)"
                        className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <input
                        value={editForm.description_tr}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            description_tr: e.target.value,
                          })
                        }
                        placeholder="Açıklama (Türkçe)"
                        className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none sm:col-span-2"
                      />
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => saveEdit(rule.id)}
                        className="rounded-[14px] bg-accent px-3 py-1.5 text-xs font-medium text-cream hover:bg-accent/90"
                      >
                        Kaydet
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded-[14px] border border-line px-3 py-1.5 text-xs text-muted hover:text-ink"
                      >
                        İptal
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="text-sm font-semibold text-ink">
                          {rule.rule_id}
                        </p>
                        {!rule.is_active && (
                          <span className="rounded-full bg-ink/8 px-1.5 py-0.5 text-[11px] font-bold text-muted">
                            Pasif
                          </span>
                        )}
                        {rule.legal_source && (
                          <span className="rounded-full bg-ok/12 px-1.5 py-0.5 text-[11px] font-bold text-ok">
                            Doğrulanmış
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-xs text-muted">
                        {rule.description_tr}
                      </p>
                      <p className="mt-0.5 text-[11px] text-muted/70">
                        {rule.action_keyword} · +{rule.offset_days} gün ·{" "}
                        {rule.basis}
                        {rule.legal_source ? ` · ${rule.legal_source}` : ""}
                      </p>
                    </div>
                    {rule.is_active && (
                      <div className="flex shrink-0 gap-1.5">
                        <button
                          type="button"
                          onClick={() => startEdit(rule)}
                          className="text-[11px] text-muted hover:text-ink"
                        >
                          Düzenle
                        </button>
                        <button
                          type="button"
                          onClick={() => deactivateRule(rule.id)}
                          className="text-[11px] text-danger hover:underline"
                        >
                          Devre dışı bırak
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** Fee schedule management (spec 030). Staff-only — the backend enforces
 * require_staff on every /api/fee-schedule endpoint. Shows the active
 * TÜRKPATENT fee tariff and allows adding new entries (which closes the
 * previous active entry for the same fee_code). */
function FeeScheduleSection() {
  const [entries, setEntries] = useState<FeeScheduleEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    fee_code: "",
    description_tr: "",
    annuity_year: "",
    base_amount: "",
    total_amount: "",
    effective_from: "",
  });

  useEffect(() => {
    let stale = false;
    apiClient
      .get<FeeScheduleEntry[]>("/api/fee-schedule")
      .then((result) => {
        if (!stale) setEntries(result);
      })
      .catch(() => {
        if (!stale) setError("Ücret tarifesi yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      await apiClient.post("/api/fee-schedule", {
        fee_code: form.fee_code,
        description_tr: form.description_tr,
        annuity_year: form.annuity_year
          ? Number.parseInt(form.annuity_year, 10)
          : null,
        base_amount: Number.parseFloat(form.base_amount),
        total_amount: Number.parseFloat(form.total_amount),
        effective_from: form.effective_from,
      });
      setShowForm(false);
      setForm({
        fee_code: "",
        description_tr: "",
        annuity_year: "",
        base_amount: "",
        total_amount: "",
        effective_from: "",
      });
      const refreshed =
        await apiClient.get<FeeScheduleEntry[]>("/api/fee-schedule");
      setEntries(refreshed);
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.detail : "Ücret girişi eklenemedi.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="rounded-[22px] border border-line bg-card p-5">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-ink">Ücret tarifesi</h2>
        {!showForm && (
          <button
            type="button"
            onClick={() => setShowForm(true)}
            className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
          >
            Yeni tarife ekle
          </button>
        )}
      </div>

      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="mb-4 grid grid-cols-1 gap-3 rounded-[14px] border border-line bg-cream/40 p-3 sm:grid-cols-2"
        >
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Ücret kodu<span className="text-danger"> *</span>
            </span>
            <input
              required
              placeholder="01.01.03"
              value={form.fee_code}
              onChange={(e) => setForm({ ...form, fee_code: e.target.value })}
              className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Açıklama<span className="text-danger"> *</span>
            </span>
            <input
              required
              placeholder="3. yıl yıllık ücret"
              value={form.description_tr}
              onChange={(e) =>
                setForm({ ...form, description_tr: e.target.value })
              }
              className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Yıllık ücret yılı</span>
            <input
              type="number"
              placeholder="3"
              value={form.annuity_year}
              onChange={(e) =>
                setForm({ ...form, annuity_year: e.target.value })
              }
              className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Geçerlilik başlangıcı<span className="text-danger"> *</span>
            </span>
            <input
              type="date"
              required
              value={form.effective_from}
              onChange={(e) =>
                setForm({ ...form, effective_from: e.target.value })
              }
              className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Taban tutar (₺)<span className="text-danger"> *</span>
            </span>
            <input
              type="number"
              step="0.01"
              required
              value={form.base_amount}
              onChange={(e) =>
                setForm({ ...form, base_amount: e.target.value })
              }
              className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Toplam tutar (₺)<span className="text-danger"> *</span>
            </span>
            <input
              type="number"
              step="0.01"
              required
              value={form.total_amount}
              onChange={(e) =>
                setForm({ ...form, total_amount: e.target.value })
              }
              className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <div className="flex gap-2 sm:col-span-2">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-[14px] bg-accent px-4 py-2 text-sm font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
            >
              {submitting ? "Ekleniyor..." : "Ekle"}
            </button>
            <button
              type="button"
              onClick={() => {
                setShowForm(false);
                setFormError(null);
              }}
              className="rounded-[14px] border border-line px-4 py-2 text-sm text-muted hover:text-ink"
            >
              İptal
            </button>
          </div>
          {formError && (
            <p className="text-xs text-danger sm:col-span-2">{formError}</p>
          )}
        </form>
      )}

      {loading ? (
        <p className="text-sm text-muted">Yükleniyor...</p>
      ) : error ? (
        <p className="text-sm text-danger">{error}</p>
      ) : entries.length === 0 ? (
        <p className="text-sm text-muted">Henüz ücret tarifesi yok.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="pb-2 pr-3 font-semibold">Kod</th>
                <th className="pb-2 pr-3 font-semibold">Açıklama</th>
                <th className="pb-2 pr-3 text-right font-semibold">Tutar</th>
                <th className="pb-2 pr-3 font-semibold">Geçerli</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.id} className="border-b border-line/50">
                  <td className="py-2 pr-3 font-mono text-xs text-ink">
                    {entry.fee_code}
                  </td>
                  <td className="py-2 pr-3 text-ink">{entry.description_tr}</td>
                  <td className="py-2 pr-3 text-right font-semibold text-ink">
                    ₺{entry.total_amount.toLocaleString("tr-TR")}
                  </td>
                  <td className="py-2 pr-3 text-xs text-muted">
                    {entry.effective_from}
                    {entry.effective_to ? ` → ${entry.effective_to}` : " →"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** Per-firm SMTP settings (ADR-0015 / spec 036). Staff-only — the backend
 * enforces require_staff on every /settings/smtp endpoint. When configured,
 * shows a green badge + delete button. When not configured, shows the entry
 * form. Credentials are never read back — the backend returns only a boolean. */
function SmtpSettingsSection() {
  const [configured, setConfigured] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    smtp_host: "",
    smtp_port: "587",
    smtp_user: "",
    smtp_password: "",
    smtp_from: "",
    smtp_reply_to: "",
    smtp_use_tls: true,
  });

  useEffect(() => {
    let stale = false;
    apiClient
      .get<SmtpSettingsStatus>("/settings/smtp")
      .then((result) => {
        if (!stale) setConfigured(result.smtp_configured);
      })
      .catch(() => {
        if (!stale) setError("SMTP durumu yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.put<SmtpSettingsStatus>("/settings/smtp", {
        smtp_host: form.smtp_host,
        smtp_port: Number(form.smtp_port) || 587,
        smtp_user: form.smtp_user,
        smtp_password: form.smtp_password,
        smtp_from: form.smtp_from,
        smtp_reply_to: form.smtp_reply_to || null,
        smtp_use_tls: form.smtp_use_tls,
      });
      setConfigured(true);
      setForm({
        smtp_host: "",
        smtp_port: "587",
        smtp_user: "",
        smtp_password: "",
        smtp_from: "",
        smtp_reply_to: "",
        smtp_use_tls: true,
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "SMTP ayarları kaydedilemedi.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    setError(null);
    try {
      await apiClient.delete<SmtpSettingsStatus>("/settings/smtp");
      setConfigured(false);
    } catch {
      setError("SMTP ayarları silinemedi.");
    }
  }

  return (
    <div className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
      <h2 className="mb-1 text-sm font-semibold text-ink">SMTP ayarları</h2>
      <p className="mb-4 text-xs text-muted">
        E-posta gönderimi için firma özel SMTP sunucu ayarları. Silindiğinde
        genel sunucu ayarlarına dönülür.
      </p>

      {loading ? (
        <p className="text-sm text-muted">Yükleniyor...</p>
      ) : configured ? (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-ok/12 px-2 py-0.5 text-xs font-bold text-ok">
              Yapılandırıldı
            </span>
            <span className="text-xs text-muted">
              Ayarlara yeniden girmek için silin.
            </span>
          </div>
          <button
            type="button"
            onClick={handleDelete}
            className="rounded-2xl border border-danger/30 px-3 py-1.5 text-xs font-medium text-danger hover:bg-danger/5"
          >
            SMTP ayarlarını sil
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              SMTP sunucu<span className="text-danger"> *</span>
            </span>
            <input
              required
              placeholder="smtp.firma.com.tr"
              value={form.smtp_host}
              onChange={(e) => setForm({ ...form, smtp_host: e.target.value })}
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          <div className="grid grid-cols-2 gap-3">
            <label className="block text-sm">
              <span className="mb-1 block text-muted">
                Port<span className="text-danger"> *</span>
              </span>
              <input
                type="number"
                required
                value={form.smtp_port}
                onChange={(e) =>
                  setForm({ ...form, smtp_port: e.target.value })
                }
                className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
              />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block text-muted">TLS kullan</span>
              <input
                type="checkbox"
                checked={form.smtp_use_tls}
                onChange={(e) =>
                  setForm({ ...form, smtp_use_tls: e.target.checked })
                }
                className="mt-2 h-4 w-4 rounded border-line text-accent focus:ring-accent"
              />
            </label>
          </div>

          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Kullanıcı adı<span className="text-danger"> *</span>
            </span>
            <input
              required
              placeholder="vekil@firma.com.tr"
              value={form.smtp_user}
              onChange={(e) => setForm({ ...form, smtp_user: e.target.value })}
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Şifre<span className="text-danger"> *</span>
            </span>
            <input
              type="password"
              required
              value={form.smtp_password}
              onChange={(e) =>
                setForm({ ...form, smtp_password: e.target.value })
              }
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Gönderen adresi<span className="text-danger"> *</span>
            </span>
            <input
              type="email"
              required
              placeholder="no-reply@firma.com.tr"
              value={form.smtp_from}
              onChange={(e) => setForm({ ...form, smtp_from: e.target.value })}
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          <label className="block text-sm">
            <span className="mb-1 block text-muted">Yanıt adresi</span>
            <input
              type="email"
              placeholder="opsiyonel"
              value={form.smtp_reply_to}
              onChange={(e) =>
                setForm({ ...form, smtp_reply_to: e.target.value })
              }
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          {error && <p className="text-sm text-danger">{error}</p>}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-2xl bg-accent py-2.5 font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
          >
            {submitting ? "Kaydediliyor..." : "SMTP ayarlarını kaydet"}
          </button>
        </form>
      )}
    </div>
  );
}

/** Per-firm SMS gateway settings (ADR-0016 / spec 036). Staff-only — same
 * pattern as SmtpSettingsSection. Credentials are never read back. */
function SmsSettingsSection() {
  const [configured, setConfigured] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    api_key: "",
    api_hash: "",
    sender_id: "",
  });

  useEffect(() => {
    let stale = false;
    apiClient
      .get<SmsSettingsStatus>("/settings/sms")
      .then((result) => {
        if (!stale) setConfigured(result.sms_configured);
      })
      .catch(() => {
        if (!stale) setError("SMS durumu yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.put<SmsSettingsStatus>("/settings/sms", {
        api_key: form.api_key,
        api_hash: form.api_hash,
        sender_id: form.sender_id,
      });
      setConfigured(true);
      setForm({ api_key: "", api_hash: "", sender_id: "" });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "SMS ayarları kaydedilemedi.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    setError(null);
    try {
      await apiClient.delete<SmsSettingsStatus>("/settings/sms");
      setConfigured(false);
    } catch {
      setError("SMS ayarları silinemedi.");
    }
  }

  return (
    <div className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
      <h2 className="mb-1 text-sm font-semibold text-ink">SMS ayarları</h2>
      <p className="mb-4 text-xs text-muted">
        SMS hatırlatmaları için iletiMerkezi API bilgileri. Silindiğinde genel
        sunucu ayarlarına dönülür.
      </p>

      {loading ? (
        <p className="text-sm text-muted">Yükleniyor...</p>
      ) : configured ? (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-ok/12 px-2 py-0.5 text-xs font-bold text-ok">
              Yapılandırıldı
            </span>
            <span className="text-xs text-muted">
              Ayarlara yeniden girmek için silin.
            </span>
          </div>
          <button
            type="button"
            onClick={handleDelete}
            className="rounded-2xl border border-danger/30 px-3 py-1.5 text-xs font-medium text-danger hover:bg-danger/5"
          >
            SMS ayarlarını sil
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              API anahtarı<span className="text-danger"> *</span>
            </span>
            <input
              type="password"
              required
              value={form.api_key}
              onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              API hash<span className="text-danger"> *</span>
            </span>
            <input
              type="password"
              required
              value={form.api_hash}
              onChange={(e) => setForm({ ...form, api_hash: e.target.value })}
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          <label className="block text-sm">
            <span className="mb-1 block text-muted">
              Gönderici adı<span className="text-danger"> *</span>
            </span>
            <input
              required
              maxLength={11}
              placeholder="FIRMA"
              value={form.sender_id}
              onChange={(e) => setForm({ ...form, sender_id: e.target.value })}
              className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
            />
          </label>

          {error && <p className="text-sm text-danger">{error}</p>}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-2xl bg-accent py-2.5 font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
          >
            {submitting ? "Kaydediliyor..." : "SMS ayarlarını kaydet"}
          </button>
        </form>
      )}
    </div>
  );
}

/** Per-firm reminder cadence (spec 038). Staff-only — the backend enforces
 * require_staff on every /settings/reminders endpoint. Shows the current
 * reminder days and SMS levels, with a source badge indicating whether
 * values come from per-firm config or the global default. */
function ReminderSettingsSection() {
  const [settings, setSettings] = useState<ReminderSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [daysText, setDaysText] = useState("");
  const [smsLevels, setSmsLevels] = useState<Set<number>>(new Set());

  useEffect(() => {
    let stale = false;
    apiClient
      .get<ReminderSettings>("/settings/reminders")
      .then((result) => {
        if (!stale) {
          setSettings(result);
          setDaysText(result.reminder_days.join(", "));
          setSmsLevels(new Set(result.sms_reminder_levels));
        }
      })
      .catch(() => {
        if (!stale) setError("Hatırlatma ayarları yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  function parseDays(text: string): number[] | null {
    const parts = text
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const days: number[] = [];
    for (const part of parts) {
      const n = Number(part);
      if (!Number.isInteger(n) || n < 1) return null;
      days.push(n);
    }
    return days.length > 0 ? days : null;
  }

  async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    const days = parseDays(daysText);
    if (!days) {
      setError(
        "Hatırlatma günleri virgülle ayrılmış pozitif tam sayılar olmalıdır.",
      );
      return;
    }
    const sms = [...smsLevels].filter((l) => days.includes(l));
    setSubmitting(true);
    try {
      const result = await apiClient.put<ReminderSettings>(
        "/settings/reminders",
        {
          reminder_days: days,
          sms_reminder_levels: sms,
        },
      );
      setSettings(result);
      setDaysText(result.reminder_days.join(", "));
      setSmsLevels(new Set(result.sms_reminder_levels));
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Hatırlatma ayarları kaydedilemedi.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReset() {
    setError(null);
    try {
      const result = await apiClient.delete<ReminderSettings>(
        "/settings/reminders",
      );
      setSettings(result);
      setDaysText(result.reminder_days.join(", "));
      setSmsLevels(new Set(result.sms_reminder_levels));
    } catch {
      setError("Genel ayarlara dönülemedi.");
    }
  }

  if (loading) {
    return (
      <div className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
        <p className="text-sm text-muted">Yükleniyor...</p>
      </div>
    );
  }

  const currentDays = settings ? settings.reminder_days : [];

  return (
    <div className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
      <div className="mb-1 flex items-center gap-2">
        <h2 className="text-sm font-semibold text-ink">Hatırlatma takvimi</h2>
        {settings && (
          <span
            className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
              settings.source === "per_firm"
                ? "bg-ok/12 text-ok"
                : "bg-ink/8 text-muted"
            }`}
          >
            {settings.source === "per_firm" ? "Firma özel" : "Genel varsayılan"}
          </span>
        )}
      </div>
      <p className="mb-4 text-xs text-muted">
        Vade tarihinden kaç gün önce hatırlatma gönderileceğini belirler. Boş
        bırakılırsa genel sunucu ayarı kullanılır.
      </p>

      <form onSubmit={handleSubmit} className="space-y-4">
        <label className="block text-sm">
          <span className="mb-1 block text-muted">
            Hatırlatma günleri (vade öncesi gün sayıları)
          </span>
          <input
            value={daysText}
            onChange={(e) => setDaysText(e.target.value)}
            placeholder="30, 14, 7, 1"
            className="w-full rounded-2xl border border-line bg-cream/40 px-3 py-2 text-ink focus:border-accent focus:outline-none"
          />
        </label>

        {currentDays.length > 0 && (
          <div>
            <span className="mb-2 block text-sm text-muted">
              SMS ile hatırlatılacak seviyeler
            </span>
            <div className="flex flex-wrap gap-2">
              {currentDays.map((day) => (
                <label
                  key={day}
                  className="flex items-center gap-1.5 rounded-2xl border border-line bg-cream/40 px-3 py-1.5 text-sm"
                >
                  <input
                    type="checkbox"
                    checked={smsLevels.has(day)}
                    onChange={(e) => {
                      setSmsLevels((prev) => {
                        const next = new Set(prev);
                        if (e.target.checked) next.add(day);
                        else next.delete(day);
                        return next;
                      });
                    }}
                    className="h-4 w-4 rounded border-line text-accent focus:ring-accent"
                  />
                  <span className="text-ink">{day} gün</span>
                </label>
              ))}
            </div>
            <p className="mt-1 text-xs text-muted">
              Gecikmiş (overdue) hatırlatmalar her zaman SMS gönderir.
            </p>
          </div>
        )}

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex gap-2">
          <button
            type="submit"
            disabled={submitting}
            className="rounded-2xl bg-accent px-4 py-2 text-sm font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
          >
            {submitting ? "Kaydediliyor..." : "Kaydet"}
          </button>
          {settings?.source === "per_firm" && (
            <button
              type="button"
              onClick={handleReset}
              className="rounded-2xl border border-line px-4 py-2 text-sm text-muted hover:text-ink"
            >
              Genel varsayılana dön
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
