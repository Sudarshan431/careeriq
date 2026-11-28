import axios, { AxiosError } from "axios";
import type { ApiErrorBody } from "../types/api";
import { getToken, clearToken, getRefreshToken, setToken, setRefreshToken } from "../utils/storage";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const client = axios.create({ baseURL: API_BASE_URL });

client.interceptors.request.use((config) => {
  const token = getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let onUnauthorized: (() => void) | null = null;
export function registerUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

// Single-flight refresh: concurrent 401s share one refresh call (the refresh token rotates, so two parallel calls would clash).
let refreshing: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refresh = getRefreshToken();
  if (!refresh) return null;
  try {
    // plain axios (no interceptors) so a failing refresh can't recurse
    const res = await axios.post(`${API_BASE_URL}/api/v1/auth/refresh`, { refresh_token: refresh });
    setToken(res.data.access_token);
    if (res.data.refresh_token) setRefreshToken(res.data.refresh_token);
    return res.data.access_token as string;
  } catch {
    return null;
  }
}

const AUTH_PATHS = ["/auth/login", "/auth/refresh", "/auth/register", "/auth/password/", "/auth/email/"];

client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error?.config as (typeof error.config & { _retried?: boolean }) | undefined;
    const isAuthCall = AUTH_PATHS.some((p) => original?.url?.includes(p));
    if (error?.response?.status === 401 && original && !original._retried && !isAuthCall && getRefreshToken()) {
      original._retried = true;
      refreshing = refreshing ?? refreshAccessToken().finally(() => (refreshing = null));
      const newToken = await refreshing;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return client(original);
      }
    }
    if (error?.response?.status === 401 && !isAuthCall) {
      clearToken();
      onUnauthorized?.();
    }
    return Promise.reject(error);
  }
);

/** Extracts a user-friendly message from the backend's structured error envelope. */
export function getApiErrorMessage(error: unknown): string {
  const axiosError = error as AxiosError<ApiErrorBody>;
  if (axiosError?.response?.data?.error?.message) {
    return axiosError.response.data.error.message;
  }
  if (axiosError?.message === "Network Error") {
    return "Unable to reach the server. Please check your connection and try again.";
  }
  return "Something went wrong. Please try again.";
}

export function getApiErrorCode(error: unknown): string | null {
  const axiosError = error as AxiosError<ApiErrorBody>;
  return axiosError?.response?.data?.error?.code ?? null;
}

export function getRequestId(error: unknown): string | null {
  const axiosError = error as AxiosError<ApiErrorBody>;
  return axiosError?.response?.data?.error?.request_id ?? null;
}
