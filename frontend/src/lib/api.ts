import type {
  AgentQueryRequest,
  AgentQueryResponse,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  WhatIfRequest,
  WhatIfResponse,
} from "@/lib/thinkmiles";

const DEFAULT_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_BASE_URL).replace(/\/$/, "");
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    const detail = data?.detail || `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function login(body: LoginRequest): Promise<LoginResponse> {
  return postJson<LoginResponse>("/auth/login", body);
}

export function register(body: RegisterRequest): Promise<LoginResponse> {
  return postJson<LoginResponse>("/auth/register", body);
}

export function agentQuery(body: AgentQueryRequest): Promise<AgentQueryResponse> {
  return postJson<AgentQueryResponse>("/agent/query", body);
}

export function agentWhatIf(body: WhatIfRequest): Promise<WhatIfResponse> {
  return postJson<WhatIfResponse>("/agent/what-if", body);
}

export function orchestrateQuery(body: AgentQueryRequest): Promise<AgentQueryResponse> {
  return postJson<AgentQueryResponse>("/agent/orchestrate", body);
}

export interface RAGQueryResponse {
  answer: string;
  sources: { score: number; text: string; metadata: Record<string, string> }[];
}

export function ragQuery(query: string, top_k = 5): Promise<RAGQueryResponse> {
  return postJson<RAGQueryResponse>("/rag/query", { query, top_k });
}
