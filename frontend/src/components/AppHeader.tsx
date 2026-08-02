import { useNavigate } from "react-router";
import { useAuth } from "../context/AuthContext";

export function AppHeader() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
      <span className="font-semibold text-slate-900">PatentFlow</span>
      <div className="flex items-center gap-4 text-sm text-slate-600">
        {user && (
          <span>
            {user.firm_name} · {user.email}
          </span>
        )}
        <button
          type="button"
          onClick={() => {
            logout();
            navigate("/login");
          }}
          className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-50"
        >
          Çıkış yap
        </button>
      </div>
    </header>
  );
}
