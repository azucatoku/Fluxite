import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import type { AuthUser } from "@/types";

interface AuthState {
  user: AuthUser | null;
  loading: boolean;
  isAdmin: boolean;   // 편집 권한 — master 또는 admin
  isMaster: boolean;  // 사용자 관리 권한 — master 만
  login: (credential: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  // 마운트 시 쿠키로 세션 복원 (GET /auth/me — 미로그인이면 401 → user null)
  useEffect(() => {
    let active = true;
    v2.authMe()
      .then((u) => active && setUser(u))
      .catch(() => active && setUser(null))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  const login = async (credential: string) => {
    const u = await v2.authGoogle(credential);
    setUser(u);
  };

  const logout = async () => {
    try {
      await v2.authLogout();
    } finally {
      setUser(null);
      queryClient.clear(); // 세션 간 캐시 격리(이전 사용자 데이터 stale 노출 방지)
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAdmin: user?.role === "admin" || user?.role === "master",
        isMaster: user?.role === "master",
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth 는 AuthProvider 안에서만 사용할 수 있습니다");
  return ctx;
}
