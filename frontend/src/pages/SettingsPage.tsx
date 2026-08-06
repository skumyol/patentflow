import { type SubmitEvent, useState } from "react";
import { AppShell } from "../components/AppShell";
import { ApiError, apiClient } from "../lib/apiClient";

/**
 * Account settings — password change only (spec 012).
 *
 * Reachable by both staff and clients. The form posts to
 * /auth/change-password via `postNoRedirect`, which is the whole point: a
 * wrong current password returns 401, and the default `apiClient` would
 * intercept that, clear the token, and bounce the user to /login. A 401
 * here means "your password is wrong," not "your session is dead."
 */
export function SettingsPage() {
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
      <div className="mx-auto max-w-md px-5 py-6">
        <h1 className="mb-4 text-xl font-semibold tracking-tight text-ink">
          Hesap
        </h1>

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
              <span className="mb-1 block text-muted">Yeni şifre (tekrar)</span>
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
      </div>
    </AppShell>
  );
}
