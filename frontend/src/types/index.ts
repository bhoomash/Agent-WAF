export type Decision = "allow" | "confirm" | "block" | string;

export type Severity = "low" | "medium" | "high" | "critical" | string;

export interface User {
  id: string;
  email: string;
  username: string;
  full_name?: string;
  role?: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface LoginPayload {
  username: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  username: string;
  password: string;
  full_name?: string;
  role?: string;
}

export interface Agent {
  id: string;
  name: string;
  description?: string;
  department?: string;
  status: string;
  trust_score: number;
  created_at: string;
}

export interface RegisterAgentPayload {
  name: string;
  description?: string;
  department?: string;
}

export interface RegisterAgentResponse {
  id: string;
  name: string;
  api_key: string;
}

export interface Rule {
  id: string;
  name: string;
  rule_type: string;
  description?: string;
  severity: Severity;
  is_active: boolean;
  config?: Record<string, unknown>;
  risk_weight: number;
}

export interface ReloadRulesResponse {
  reloaded: boolean;
  rule_count: number;
  version_hash: string;
}

export interface AuditLog {
  id: string;
  timestamp: string;
  correlation_id: string;
  agent_id: string;
  action: string;
  tool: string;
  decision: Decision;
  risk_score: number;
  execution_time_ms: number;
}

export interface Violation {
  id: string;
  created_at: string;
  rule_name: string;
  rule_type: string;
  severity: Severity;
  agent_id: string;
  details: Record<string, unknown>;
  correlation_id: string;
}

export interface DashboardSummary {
  total_requests: number;
  allowed: number;
  blocked: number;
  confirmations_required: number;
  threats_detected: number;
  rate_limit_violations: number;
  injection_attempts: number;
  average_response_time_ms: number;
  active_sessions: number;
  policy_hits: number;
}

export interface KeyCount {
  key: string;
  count: number;
}

export interface RequestTimeseriesPoint {
  timestamp: string;
  decision: Decision;
  risk_score: number;
}

export interface DashboardResponse {
  summary: DashboardSummary;
  top_agents: KeyCount[];
  top_tools: KeyCount[];
  top_violations: KeyCount[];
  requests_timeseries: RequestTimeseriesPoint[];
}

export interface HealthResponse {
  status: string;
  database: string;
  redis: string;
  llm: string;
  version: string;
  build: string;
  uptime_seconds: number;
}

export interface Session {
  id: string;
  agent_id?: string;
  user_id?: string;
  started_at?: string;
  last_active_at?: string;
  status?: string;
  ip_address?: string;
  [key: string]: unknown;
}

export interface Paginated<T> {
  items: T[];
  page: number;
  page_size: number;
  total?: number;
}

export interface WsAlertPayload {
  severity: Severity;
  title: string;
  message: string;
  source: string;
  created_at: string;
}

export interface WsMessage<T = unknown> {
  type: string;
  data: T;
}
