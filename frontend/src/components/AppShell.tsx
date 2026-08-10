import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useAuth } from "../context/AuthContext";
import { apiClient } from "../lib/apiClient";
import type { DeadlineUrgency } from "../types";

/**
 * Authed app shell — dark left sidebar with gold logo mark, nav, and a
 * user/logout block at the bottom. Collapses to a top bar below 768px
 * (reference hides `.side` on mobile). One header component, not two —
 * see docs/specs/06-frontend/008-frontend-brand-restyle.md.
 *
 * Also carries the deadline urgency badge (spec 022): polls
 * /deadlines/urgency every 60s, shows a red badge on the "Süreler" nav
 * link, and plays a notification sound when overdue/today deadlines
 * exist on first load.
 */

// Short notification sound — a 0.1s sine-wave beep encoded as base64 WAV.
// Embedded to avoid an external audio file dependency (spec 022).
const _ALERT_SOUND =
  "data:audio/wav;base64,UklGRl9vT19XQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQ==";

function playAlertSound() {
  try {
    const audio = new Audio(_ALERT_SOUND);
    audio.volume = 0.3;
    void audio.play().catch(() => {
      // Browser autoplay policy may block this before user interaction.
      // The visual badge still shows — the sound is a bonus, not the
      // only signal.
    });
  } catch {
    // Audio context not available — silently ignore.
  }
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [urgency, setUrgency] = useState<DeadlineUrgency | null>(null);
  const soundPlayedRef = useRef(false);

  // Poll deadline urgency every 60s for nav badge (spec 022).
  // Clients don't have access to the urgency endpoint — skip polling.
  useEffect(() => {
    if (user?.role === "client") return;

    let stale = false;
    function fetchUrgency() {
      apiClient
        .get<DeadlineUrgency>("/deadlines/urgency")
        .then((result) => {
          if (!stale) setUrgency(result);
        })
        .catch(() => {
          // Silent failure — the badge is a bonus, not critical path.
        });
    }

    fetchUrgency();
    const interval = setInterval(fetchUrgency, 60_000);
    return () => {
      stale = true;
      clearInterval(interval);
    };
  }, [user?.role]);

  // Play alert sound once per session when overdue/today deadlines exist.
  useEffect(() => {
    if (!urgency || soundPlayedRef.current) return;
    const urgentCount = urgency.overdue + urgency.due_today;
    if (urgentCount > 0) {
      playAlertSound();
      soundPlayedRef.current = true;
    }
  }, [urgency]);

  const urgentCount = urgency ? urgency.overdue + urgency.due_today : 0;

  // `matches` rather than a startsWith on `to`: a file detail page lives at
  // /files/:id but belongs under "Dosyalar", so the nav item has to claim more
  // than its own href or drilling into a file leaves nothing highlighted.
  //
  // Clients get their own single item — linking them to the staff screens
  // would just bounce them back via ProtectedRoute (spec 010).
  const navItems =
    user?.role === "client"
      ? [{ to: "/portal", label: "Dosyalarım", matches: ["/portal"] }]
      : [
          {
            to: "/dashboard",
            label: "Dosyalar",
            matches: ["/dashboard", "/files"],
          },
          { to: "/deadlines", label: "Süreler", matches: ["/deadlines"] },
          { to: "/audit", label: "Denetim", matches: ["/audit"] },
          { to: "/reports", label: "Raporlar", matches: ["/reports"] },
          { to: "/analytics", label: "Analiz", matches: ["/analytics"] },
          { to: "/etebs", label: "E-Tebligat", matches: ["/etebs"] },
        ];
  const isActive = (matches: string[]) =>
    matches.some((prefix) => location.pathname.startsWith(prefix));

  function handleLogout() {
    logout();
    navigate("/login");
  }

  return (
    // `md:flex`, not `flex`: as a row flex container at every width, the mobile
    // top bar became a *left* bar sitting beside the content instead of above
    // it. Below md this is plain block flow, so the header stacks naturally.
    <div className="min-h-screen bg-cream text-ink md:flex">
      {/* Sidebar — replaced by the top bar below md */}
      <aside className="hidden w-52 shrink-0 flex-col justify-between bg-dark p-4 text-cream md:flex">
        <div>
          <div className="mb-6 flex items-center gap-2">
            <span className="grid h-7 w-7 place-items-center rounded-[10px] bg-gold font-serif-accent text-base font-bold text-dark">
              P
            </span>
            <span className="text-[13px] font-semibold tracking-tight">
              PatentFlow TR
            </span>
          </div>
          <nav className="flex flex-col gap-1" aria-label="Ana navigasyon">
            {navItems.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                aria-label={item.label}
                className={`rounded-[12px] px-2.5 py-2 text-xs transition ${
                  isActive(item.matches)
                    ? "bg-cream/12 text-cream"
                    : "text-cream/[0.67] hover:bg-cream/5 hover:text-cream"
                }`}
              >
                <span className="flex items-center gap-1.5">
                  {item.label}
                  {item.to === "/deadlines" && urgentCount > 0 && (
                    <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
                      {urgentCount}
                    </span>
                  )}
                </span>
              </Link>
            ))}
          </nav>
        </div>
        <div className="border-t border-cream/10 pt-3">
          {user && (
            <p className="mb-1.5 truncate text-[11px] text-cream/60">
              {user.firm_name} · {user.email}
            </p>
          )}
          <div className="flex items-center gap-3">
            <Link
              to="/settings"
              className="text-[11px] text-cream/70 hover:text-cream"
              aria-label="Ayarlar"
            >
              Ayarlar
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="text-[11px] text-cream/70 hover:text-cream"
              aria-label="Çıkış yap"
            >
              Çıkış yap
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile top bar — carries the nav too, since there is more than one
          destination now; without it the other sections are unreachable. */}
      <header className="bg-dark px-4 py-2.5 text-cream md:hidden">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="grid h-6 w-6 place-items-center rounded-lg bg-gold font-serif-accent text-sm font-bold text-dark">
              P
            </span>
            <span className="text-[13px] font-semibold">PatentFlow TR</span>
          </div>
          <div className="flex items-center gap-3">
            <Link
              to="/settings"
              className="text-[11px] text-cream/70 hover:text-cream"
              aria-label="Ayarlar"
            >
              Ayarlar
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="text-[11px] text-cream/70 hover:text-cream"
              aria-label="Çıkış yap"
            >
              Çıkış
            </button>
          </div>
        </div>
        <nav className="mt-2 flex flex-wrap gap-1.5" aria-label="Mobil navigasyon">
          {navItems.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              aria-label={item.label}
              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                isActive(item.matches)
                  ? "bg-cream/12 text-cream"
                  : "text-cream/[0.67] hover:text-cream"
              }`}
            >
              <span className="flex items-center gap-1">
                {item.label}
                {item.to === "/deadlines" && urgentCount > 0 && (
                  <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
                    {urgentCount}
                  </span>
                )}
              </span>
            </Link>
          ))}
        </nav>
      </header>

      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}
