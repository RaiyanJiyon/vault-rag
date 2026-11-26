import { createContext, useContext, useState } from 'react';
import {
  getStoredToken,
  setStoredToken,
  removeStoredToken,
  apiFetch,
} from '../services/api';
import type { JwtPayload, LoginResponse, User } from '../types/auth';

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  isAuthenticated: boolean;
  isAdmin: boolean;
  isLoading: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

function parseJwt(token: string): JwtPayload | null {
  try {
    const base64Url = token.split('.')[1];
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split('')
        .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join('')
    );
    return JSON.parse(jsonPayload);
  } catch {
    return null;
  }
}

function getInitialAuth(): { user: User | null; token: string | null } {
  const stored = getStoredToken();
  if (!stored) return { user: null, token: null };
  const payload = parseJwt(stored);
  if (payload && payload.exp * 1000 > Date.now()) {
    return {
      user: {
        id: payload.sub,
        email: payload.email,
        role: payload.role,
      },
      token: stored,
    };
  }
  removeStoredToken();
  return { user: null, token: null };
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [initialAuth] = useState(getInitialAuth);
  const [user, setUser] = useState<User | null>(initialAuth.user);
  const [token, setToken] = useState<string | null>(initialAuth.token);
  const isLoading = false;

  const login = async (email: string, password: string): Promise<void> => {
    const data = await apiFetch<LoginResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });

    setStoredToken(data.access_token);
    setToken(data.access_token);

    const payload = parseJwt(data.access_token);
    if (payload) {
      setUser({
        id: payload.sub,
        email: payload.email,
        role: payload.role,
      });
    }
  };

  const logout = (): void => {
    removeStoredToken();
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        login,
        logout,
        isAuthenticated: !!user,
        isAdmin: user?.role === 'admin',
        isLoading,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
