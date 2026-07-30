import axios, { type InternalAxiosRequestConfig } from "axios";
import { store } from "@/store";
import { logout } from "@/store/authSlice";
import type {
  Agent,
  AuditLog,
  DashboardResponse,
  HealthResponse,
  LoginPayload,
  LoginResponse,
  RegisterAgentPayload,
  RegisterAgentResponse,
  RegisterPayload,
  ReloadRulesResponse,
  Rule,
  Session,
  User,
  Violation,
} from "@/types";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = store.getState().auth.accessToken;
  if (token) {
    config.headers = config.headers ?? {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401) {
      store.dispatch(logout());
      if (typeof window !== "undefined" && window.location.pathname !== "/login") {
        window.location.assign("/login");
      }
    }
    return Promise.reject(error);
  }
);

function unwrap<T>(payload: T | { items: T } ): T {
  if (payload && typeof payload === "object" && "items" in (payload as any)) {
    return (payload as any).items as T;
  }
  return payload as T;
}

export const authApi = {
  login: (payload: LoginPayload) =>
    api.post<LoginResponse>("/auth/login", payload).then((r) => r.data),
  register: (payload: RegisterPayload) =>
    api.post<User>("/auth/register", payload).then((r) => r.data),
};

export const agentsApi = {
  list: () => api.get<Agent[]>("/agents").then((r) => unwrap<Agent[]>(r.data)),
  register: (payload: RegisterAgentPayload) =>
    api.post<RegisterAgentResponse>("/agent/register", payload).then((r) => r.data),
};

export const rulesApi = {
  list: () => api.get<Rule[]>("/rules").then((r) => unwrap<Rule[]>(r.data)),
  reload: () => api.post<ReloadRulesResponse>("/rules/reload").then((r) => r.data),
};

export const auditApi = {
  list: (page: number, pageSize = 25) =>
    api
      .get<AuditLog[]>("/audit", { params: { page, page_size: pageSize } })
      .then((r) => unwrap<AuditLog[]>(r.data)),
};

export const violationsApi = {
  list: (page: number, pageSize = 25) =>
    api
      .get<Violation[]>("/violations", { params: { page, page_size: pageSize } })
      .then((r) => unwrap<Violation[]>(r.data)),
};

export const dashboardApi = {
  get: () => api.get<DashboardResponse>("/dashboard").then((r) => r.data),
};

export const healthApi = {
  get: () => api.get<HealthResponse>("/health").then((r) => r.data),
};

export const sessionsApi = {
  list: () => api.get<Session[]>("/sessions").then((r) => unwrap<Session[]>(r.data)),
};
