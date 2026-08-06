import type { ReactNode } from "react";
import { Navigate } from "react-router";
import { useAuth } from "../context/AuthContext";
import type { UserRole } from "../types";

/**
 * Auth gate, plus role routing (spec 010).
 *
 * `requiredRole` names who the screen is for. A user in the wrong role is
 * redirected to their own home rather than shown the screen: the API would
 * deny the requests anyway, so without this a client lands on the staff
 * dashboard and sees a page of error states instead of being told where to go.
 *
 * Named `requiredRole`, not `role` — a JSX prop called `role` is the ARIA
 * attribute to every linter and to anyone reading the call site.
 */
export function ProtectedRoute({
  children,
  requiredRole = "staff",
}: {
  children: ReactNode;
  requiredRole?: UserRole | null;
}) {
  const { user, loading } = useAuth();

  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  // `null` means "any authenticated role" — used by /settings (spec 012),
  // which both staff and clients need to reach.
  if (requiredRole != null && user.role !== requiredRole) {
    return <Navigate to={homeFor(user.role)} replace />;
  }
  return <>{children}</>;
}

/** Where a role belongs when it has no business being where it is. */
export function homeFor(role: UserRole): string {
  return role === "client" ? "/portal" : "/dashboard";
}
