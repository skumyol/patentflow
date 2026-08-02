import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { apiClient, clearToken, getToken, setToken } from "../lib/apiClient";
import { closeWebSocket, connectWebSocket } from "../lib/ws";
import type { CurrentUser } from "../types";

interface AuthContextValue {
  user: CurrentUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    apiClient
      .get<CurrentUser>("/auth/me")
      .then((me) => {
        setUser(me);
        connectWebSocket(token);
      })
      .catch(() => {
        // apiClient already cleared the token + redirected on 401
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const { access_token } = await apiClient.post<{ access_token: string }>(
      "/auth/login",
      {
        email,
        password,
      },
    );
    setToken(access_token);
    const me = await apiClient.get<CurrentUser>("/auth/me");
    setUser(me);
    connectWebSocket(access_token);
  }, []);

  const logout = useCallback(() => {
    clearToken();
    closeWebSocket();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
