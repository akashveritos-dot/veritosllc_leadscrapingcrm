import {createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode} from 'react';
import {ApiError, request, setAuthErrorHandler, setCsrfToken} from '../lib/api';

export type Role = 'admin' | 'manager' | 'sales' | 'viewer';
export type User = {id: number; email: string; name: string; role: Role; must_change_password: boolean; permissions: string[]};
type Session = {user: User; csrf_token: string};

export const ROLE_LABEL: Record<Role, string> = {admin: 'Administrator', manager: 'Manager', sales: 'Sales', viewer: 'Viewer'};

type Auth = {
  /** undefined while the first /me check runs; null when signed out. */
  user: User | null | undefined;
  bootError: unknown;
  retry: () => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  changePassword: (current: string, next: string) => Promise<void>;
  can: (perm: string) => boolean;
};

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({children}: {children: ReactNode}) {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [bootError, setBootError] = useState<unknown>(null);

  const start = useCallback((s: Session) => { setCsrfToken(s.csrf_token); setUser(s.user); }, []);
  const end = useCallback(() => { setCsrfToken(''); setUser(null); }, []);

  const check = useCallback(() => {
    setBootError(null);
    setUser(undefined);
    request<Session>('/api/auth/me').then(start).catch((e: unknown) => {
      if (e instanceof ApiError && e.status === 401) end();
      else setBootError(e);
    });
  }, [start, end]);

  useEffect(() => {
    setAuthErrorHandler(e => {
      // A wrong password on login or change-password is a 401 too, but the session (if any) stays valid.
      if (e.status === 401 && e.detail !== 'invalid_credentials') end();
      if (e.status === 403 && e.detail === 'password_change_required') setUser(u => u && {...u, must_change_password: true});
    });
    check();
    return () => setAuthErrorHandler(null);
  }, [check, end]);

  const value = useMemo<Auth>(() => ({
    user, bootError, retry: check,
    login: async (email, password) => start(await request<Session>('/api/auth/login', {method: 'POST', body: {email, password}})),
    logout: async () => {
      try { await request('/api/auth/logout', {method: 'POST'}); } finally { end(); }
    },
    changePassword: async (current_password, new_password) =>
      start(await request<Session>('/api/auth/change-password', {method: 'POST', body: {current_password, new_password}})),
    can: perm => !!user?.permissions.includes(perm),
  }), [user, bootError, check, start, end]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  const a = useContext(AuthContext);
  if (!a) throw new Error('useAuth must be used inside AuthProvider');
  return a;
}
