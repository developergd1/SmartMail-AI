import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useLocation } from "react-router-dom";

import { registerAuthHooks } from "@/services/api";
import {
  getCurrentMe,
  loginUser,
  logoutUser,
  refreshAuthSession,
  registerAccount,
} from "@/services/auth.service";
import type {
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  UserPublic,
  WorkspacePublic,
} from "@/types/auth";

const SESSION_HINT_KEY = "smartmail_session_hint";

const PUBLIC_PATHS = new Set([
  "/",
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/admin/login",
]);

let inFlightBootstrapRefresh: Promise<AuthResponse> | null = null;

function readSessionHint(): boolean {
  try {
    return window.localStorage.getItem(SESSION_HINT_KEY) === "1";
  } catch {
    return false;
  }
}

function writeSessionHint(active: boolean): void {
  try {
    if (active) {
      window.localStorage.setItem(SESSION_HINT_KEY, "1");
    } else {
      window.localStorage.removeItem(SESSION_HINT_KEY);
    }
  } catch {
    // Ignore storage access errors in restricted environments.
  }
}

interface AuthContextValue {
  user: UserPublic | null;
  workspace: WorkspacePublic | null;
  isAuthenticated: boolean;
  isSuperAdmin: boolean;
  isInitializing: boolean;
  login: (payload: LoginPayload) => Promise<AuthResponse>;
  register: (payload: RegisterPayload) => Promise<AuthResponse>;
  logout: () => Promise<void>;
  refreshUserContext: () => Promise<void>;
  updateUserSnapshot: (user: UserPublic) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const accessTokenRef = useRef<string | null>(null);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [workspace, setWorkspace] = useState<WorkspacePublic | null>(null);
  const [isInitializing, setIsInitializing] = useState<boolean>(true);
  const location = useLocation();
  const initialPathRef = useRef<string>(location.pathname);

  const applyAuthResponse = useCallback((res: AuthResponse) => {
    if (res.access_token) {
      accessTokenRef.current = res.access_token;
    }
    writeSessionHint(true);
    setUser(res.user);
    setWorkspace(res.workspace);
  }, []);

  const clearAuth = useCallback(() => {
    accessTokenRef.current = null;
    writeSessionHint(false);
    setUser(null);
    setWorkspace(null);
  }, []);

  const refreshSession = useCallback(async (): Promise<string | null> => {
    try {
      const res = await refreshAuthSession();
      applyAuthResponse(res);
      return res.access_token;
    } catch {
      clearAuth();
      return null;
    }
  }, [applyAuthResponse, clearAuth]);

  useEffect(() => {
    registerAuthHooks({
      getAccessToken: () => accessTokenRef.current,
      refreshSession,
      onAuthFailure: clearAuth,
    });
  }, [refreshSession, clearAuth]);

  useEffect(() => {
    let active = true;
    const shouldAttemptRefresh =
      readSessionHint() || !PUBLIC_PATHS.has(initialPathRef.current);

    if (!shouldAttemptRefresh) {
      setIsInitializing(false);
      return () => {
        active = false;
      };
    }

    if (!inFlightBootstrapRefresh) {
      inFlightBootstrapRefresh = refreshAuthSession().finally(() => {
        inFlightBootstrapRefresh = null;
      });
    }

    (async () => {
      try {
        const res = await inFlightBootstrapRefresh!;
        if (active) {
          applyAuthResponse(res);
        }
      } catch {
        if (active) {
          clearAuth();
        }
      } finally {
        if (active) {
          setIsInitializing(false);
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [applyAuthResponse, clearAuth]);

  const login = useCallback(
    async (payload: LoginPayload): Promise<AuthResponse> => {
      const res = await loginUser(payload);
      applyAuthResponse(res);
      return res;
    },
    [applyAuthResponse]
  );

  const register = useCallback(
    async (payload: RegisterPayload): Promise<AuthResponse> => {
      const res = await registerAccount(payload);
      applyAuthResponse(res);
      return res;
    },
    [applyAuthResponse]
  );

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  const refreshUserContext = useCallback(async () => {
    const res = await getCurrentMe();
    applyAuthResponse(res);
  }, [applyAuthResponse]);

  const updateUserSnapshot = useCallback((nextUser: UserPublic) => {
    setUser(nextUser);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        workspace,
        isAuthenticated: Boolean(user && workspace),
        isSuperAdmin: user?.account_type === "super_admin",
        isInitializing,
        login,
        register,
        logout,
        refreshUserContext,
        updateUserSnapshot,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
