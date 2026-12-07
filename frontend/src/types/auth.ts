/**
 * Shared auth/user types. Business-domain types (Opportunity, Campaign,
 * Payment, etc.) live in src/types/api.ts, alongside the rest of the
 * backend schema mirrors -- this file stays scoped to auth only, which
 * is still a placeholder (see AuthContext.tsx) until real backend
 * authentication exists.
 */
export interface AuthUser {
  id: string;
  email: string;
  merchantId: string;
  merchantName: string;
  role: "merchant_admin";
}

export interface AuthState {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
}
