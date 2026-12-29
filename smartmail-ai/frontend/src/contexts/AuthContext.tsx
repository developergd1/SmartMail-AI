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

import { ApiError, registerAuthHooks } from "@/services/api";
import {
  getCurrentMe,
  loginUser,
  logoutUser,
  refreshAuthSession,
  registerAccount,
} from "@/services/auth.service";
import type {
  ApprovalStatus,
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

let inFlightRefreshPromise: Promise<AuthResponse> | null = null;

function isAuthRejectedError(error: unknown): boolean {
  return (
    error instanceof ApiError && (error.status === 401 || error.status === 403)
  );
}

function isTransientRefreshError(error: unknown): boolean {
  if (!(error instanceof ApiError)) {
    return false;
  }
  return (
    error.status === 0 ||
    error.status === 408 ||
    error.status === 502 ||
    error.status === 503 ||
    error.status === 504
  );
}

async function runLockedRefresh(): Promise<AuthResponse> {
  const execute = async (): Promise<AuthResponse> => {
    try {
      return await refreshAuthSession();
    } catch (error) {
      if (isTransientRefreshError(error)) {
        await new Promise((resolve) => window.setTimeout(resolve, 900));
        return refreshAuthSession();
      }
      throw error;
    }
  };

  if (typeof navigator !== "undefined" && navigator.locks?.request) {
    return navigator.locks.request("smartmail_auth_refresh", execute);
  }
  return execute();
}

function getOrStartSharedRefresh(): Promise<AuthResponse> {
  if (!inFlightRefreshPromise) {
    inFlightRefreshPromise = runLockedRefresh().finally(() => {
      inFlightRefreshPromise = null;
    });
  }
  return inFlightRefreshPromise;
}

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
  isApproved: boolean;
  approvalStatus: ApprovalStatus | null;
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
  const proactiveTimerRef = useRef<number | null>(null);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [workspace, setWorkspace] = useState<WorkspacePublic | null>(null);
  const [isInitializing, setIsInitializing] = useState<boolean>(true);
  const location = useLocation();
  const initialPathRef = useRef<string>(location.pathname);

  const clearProactiveTimer = useCallback(() => {
    if (proactiveTimerRef.current !== null) {
      window.clearTimeout(proactiveTimerRef.current);
      proactiveTimerRef.current = null;
    }
  }, []);

  const clearAuth = useCallback(() => {
    clearProactiveTimer();
    accessTokenRef.current = null;
    writeSessionHint(false);
    setUser(null);
    setWorkspace(null);
  }, [clearProactiveTimer]);

  const scheduleProactiveRefresh = useCallback(
    (expiresInSeconds?: number | null) => {
      clearProactiveTimer();
      if (!expiresInSeconds || expiresInSeconds <= 90) {
        return;
      }
      // Refresh ~60s before JWT access token expires so active sessions never lapse.
      const delayMs = Math.max(30_000, (expiresInSeconds - 60) * 1000);
      proactiveTimerRef.current = window.setTimeout(() => {
        void (async () => {
          try {
            const res = await getOrStartSharedRefresh();
            if (res.access_token) {
              accessTokenRef.current = res.access_token;
            }
            writeSessionHint(true);
            setUser(res.user);
            setWorkspace(res.workspace);
            scheduleProactiveRefresh(res.expires_in);
          } catch (error) {
            if (isAuthRejectedError(error)) {
              clearAuth();
            } else {
              // Retry silently later on transient connectivity issues.
              scheduleProactiveRefresh(120);
            }
          }
        })();
      }, delayMs);
    },
    [clearAuth, clearProactiveTimer]
  );

  const applyAuthResponse = useCallback(
    (res: AuthResponse) => {
      if (res.access_token) {
        accessTokenRef.current = res.access_token;
      }
      writeSessionHint(true);
      setUser(res.user);
      setWorkspace(res.workspace);
      if (res.expires_in) {
        scheduleProactiveRefresh(res.expires_in);
      }
    },
    [scheduleProactiveRefresh]
  );

  const refreshSession = useCallback(async (): Promise<string | null> => {
    try {
      const res = await getOrStartSharedRefresh();
      applyAuthResponse(res);
      return res.access_token;
    } catch (error) {
      if (isAuthRejectedError(error)) {
        clearAuth();
        return null;
      }
      throw error;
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
    const handleStorage = (event: StorageEvent) => {
      if (event.key === SESSION_HINT_KEY && event.newValue === null) {
        clearProactiveTimer();
        accessTokenRef.current = null;
        setUser(null);
        setWorkspace(null);
      }
    };
    window.addEventListener("storage", handleStorage);
    return () => {
      window.removeEventListener("storage", handleStorage);
      clearProactiveTimer();
    };
  }, [clearProactiveTimer]);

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

    (async () => {
      try {
        const res = await getOrStartSharedRefresh();
        if (active) {
          applyAuthResponse(res);
        }
      } catch (error) {
        if (active && isAuthRejectedError(error)) {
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

  const isSuperAdmin = user?.account_type === "super_admin";
  const approvalStatus: ApprovalStatus | null = user
    ? isSuperAdmin
      ? "approved"
      : (user.approval_status ?? "pending")
    : null;
  const isApproved = Boolean(user && (isSuperAdmin || approvalStatus === "approved"));

  return (
    <AuthContext.Provider
      value={{
        user,
        workspace,
        isAuthenticated: Boolean(user && workspace),
        isSuperAdmin,
        isApproved,
        approvalStatus,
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
