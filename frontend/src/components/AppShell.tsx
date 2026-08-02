import type { ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useAuth } from "../context/AuthContext";

/**
 * Authed app shell — dark left sidebar with gold logo mark, nav, and a
 * user/logout block at the bottom. Collapses to a top bar below 720px
 * (reference hides `.side` on mobile). One header component, not two —
 * see docs/specs/06-frontend/008-frontend-brand-restyle.md.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const navItems = [{ to: "/dashboard", label: "Dosyalar" }];
  const isActive = (to: string) => location.pathname.startsWith(to);

  return (
    <div className="flex min-h-screen bg-cream text-ink">
      {/* Sidebar — hidden below 720px, replaced by the top bar */}
      <aside className="hidden w-60 shrink-0 flex-col justify-between bg-dark p-5 text-cream md:flex">
        <div>
          <div className="mb-8 flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-gold font-serif-accent text-lg font-bold text-dark">
              P
            </span>
            <span className="text-sm font-semibold tracking-tight">
              PatentFlow TR
            </span>
          </div>
          <nav className="flex flex-col gap-1">
            {navItems.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className={`rounded-xl px-3 py-2 text-sm transition ${
                  isActive(item.to)
                    ? "bg-cream/10 text-cream"
                    : "text-cream/70 hover:bg-cream/5 hover:text-cream"
                }`}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
        <div className="border-t border-cream/10 pt-3">
          {user && (
            <p className="mb-2 truncate text-xs text-cream/60">
              {user.firm_name} · {user.email}
            </p>
          )}
          <button
            type="button"
            onClick={() => {
              logout();
              navigate("/login");
            }}
            className="text-xs text-cream/70 hover:text-cream"
          >
            Çıkış yap
          </button>
        </div>
      </aside>

      {/* Mobile top bar — shown below 720px */}
      <header className="flex items-center justify-between bg-dark px-4 py-3 text-cream md:hidden">
        <div className="flex items-center gap-2">
          <span className="grid h-7 w-7 place-items-center rounded-lg bg-gold font-serif-accent text-sm font-bold text-dark">
            P
          </span>
          <span className="text-sm font-semibold">PatentFlow TR</span>
        </div>
        <button
          type="button"
          onClick={() => {
            logout();
            navigate("/login");
          }}
          className="text-xs text-cream/70 hover:text-cream"
        >
          Çıkış
        </button>
      </header>

      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}
