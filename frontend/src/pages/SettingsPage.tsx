import { type SubmitEvent, useEffect, useState } from "react";
import { AppShell } from "../components/AppShell";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiClient } from "../lib/apiClient";
import type { DeadlineRuleConfig } from "../types";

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
