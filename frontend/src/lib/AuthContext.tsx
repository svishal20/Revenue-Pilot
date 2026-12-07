import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { AuthState, AuthUser } from "../types/auth";

interface AuthContextValue extends AuthState {
  login: (user: AuthUser, token: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

/**
 * Placeholder auth provider.
 *
 * Holds auth state in memory only for now. Real login (calling
 * POST /api/auth/login, persisting the token, refresh handling) is
 * implemented once the backend auth endpoints exist — this just gives
 * the rest of the app a stable interface to build against.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading] = useState(false);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      isAuthenticated: Boolean(user && token),
      isLoading,
      login: (nextUser, nextToken) => {
        setUser(nextUser);
        setToken(nextToken);
      },
      logout: () => {
        setUser(null);
        setToken(null);
      },
    }),
    [user, token, isLoading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
