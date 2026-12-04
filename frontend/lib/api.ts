import type {
  ResearchSession,
  KnowledgeGraph,
  ResearchReport,
  StartResearchRequest,
  SessionListResponse,
  SessionSummary,
  SessionEventsResponse,
  TrajectoryResponse,
  PredictionsResponse,
  DecisionInspectorResponse,
  SessionStateResponse,
  DatasetStats,
  DatasetResponse,
  OfflinePolicy,
  LearningStatus,
  DatasetBuildResponse,
  PoliciesResponse,
  EvaluationReport,
  EvaluationResultsResponse,
  EvaluationResultDetail,
  EvaluationRunRequest,
  MemoryListResponse,
  MemoryConflictsResponse,
  MemorySessionResponse,
  MemoryPromoteResponse,
  Account,
  AuthSession,
  LoginRequest,
  SignupRequest,
  PackagesResponse,
  CheckoutStatus,
  CheckoutResponse,
  PurchaseResult,
  PurchaseRecord,
  VerifyPaymentRequest,
} from "./types";
import { clearToken, readToken } from "./authToken";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/**
 * The API's error envelope, surfaced as an Error the UI can branch on.
 *
 * The code matters as much as the message: the console decides between the
 * pricing prompt and a plain failure by reading `code`, and the
 * message alone cannot carry that decision.
 */
export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code: string,
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  // The browser only ever sends its own bearer token: the service key is not
  // shipped to clients, so an unauthenticated request is simply refused.
  const token = readToken();
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options?.headers || {}),
    },
  });

  if (!res.ok) {
    const raw = await res.text();
    let message = raw || `HTTP ${res.status}`;
    let code = `HTTP${res.status}`;
    let details: Record<string, unknown> = {};
    // Prefer the API's standard error envelope ({"error": {...}}) so users see
    // the human-readable reason and the UI can branch on the public code.
    try {
      const parsed = JSON.parse(raw) as {
        error?: {
          message?: string;
          code?: string;
          details?: Record<string, unknown>;
        };
      };
      if (parsed?.error?.message) {
        message = parsed.error.message;
      }
      if (parsed?.error?.code) {
        code = parsed.error.code;
      }
      details = parsed?.error?.details || {};
    } catch {
      // Non-JSON body (proxy error page, plain text): keep the raw text.
    }
    // A 401 means the stored token no longer resolves: drop it here so the
    // guard sends the user to the login page instead of retrying forever.
    if (res.status === 401) clearToken();
    throw new ApiError(message, res.status, code, details);
  }

  // Handle 204 No Content
  if (res.status === 204) {
    return {} as T;
  }

  return res.json() as Promise<T>;
}

// ─── Sessions ─────────────────────────────────────────────────────────────────

export async function startResearch(
  body: StartResearchRequest
): Promise<ResearchSession> {
  return apiFetch<ResearchSession>("/api/research/start", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function stopResearch(sessionId: string): Promise<void> {
  return apiFetch<void>(`/api/research/${sessionId}/stop`, { method: "POST" });
}

export async function getSession(
  sessionId: string
): Promise<ResearchSession> {
  return apiFetch<ResearchSession>(`/api/research/${sessionId}`);
}

export async function listSessions(): Promise<SessionSummary[]> {
  const res = await apiFetch<SessionListResponse>("/api/sessions");
  return res.sessions || [];
}

export async function deleteSession(sessionId: string): Promise<void> {
  return apiFetch<void>(`/api/sessions/${sessionId}`, { method: "DELETE" });
}

/**
 * Persisted progress events for a session.
 *
 * Live updates only exist on the WebSocket, so a finished investigation has no
 * stream left to subscribe to: these events are what make its activity log
 * replayable.
 */
export async function listSessionEvents(
  sessionId: string,
  afterSeq = 0,
  limit = 500
): Promise<SessionEventsResponse> {
  return apiFetch<SessionEventsResponse>(
    `/api/research/${sessionId}/events?after_seq=${afterSeq}&limit=${limit}`
  );
}

/**
 * Re-run report synthesis over the evidence a finished run already gathered.
 *
 * Synthesis is the one step that degrades silently when a provider rate limits,
 * so this recovers a run with a rule-based summary without re-running research.
 */
export async function retryReportSynthesis(
  sessionId: string
): Promise<ResearchReport> {
  const res = await apiFetch<{ report_data: ResearchReport }>(
    `/api/research/${sessionId}/retry-synthesis`,
    { method: "POST" }
  );
  return res.report_data;
}

// ─── Knowledge & Reports ─────────────────────────────────────────────────────

export async function getKnowledgeGraph(
  sessionId: string
): Promise<KnowledgeGraph> {
  return apiFetch<KnowledgeGraph>(`/api/research/${sessionId}/knowledge`);
}

export async function getReport(
  sessionId: string
): Promise<ResearchReport> {
  return apiFetch<ResearchReport>(`/api/research/${sessionId}/report`);
}

export async function getHealth(): Promise<{
  status: string;
  environment: string;
  timestamp: string;
}> {
  return apiFetch("/health");
}// ─── V2: trajectory / decision inspector / state ─────────────────────────────
export async function getSessionTrajectory(
  sessionId: string,
  limit = 200
): Promise<TrajectoryResponse> {
  return apiFetch<TrajectoryResponse>(`/api/research/${sessionId}/trajectory?limit=${limit}`);
}

export async function getDecisionInspector(
  sessionId: string
): Promise<DecisionInspectorResponse> {
  return apiFetch<DecisionInspectorResponse>(`/api/research/${sessionId}/decisions`);
}

export async function getSessionState(
  sessionId: string
): Promise<SessionStateResponse> {
  return apiFetch<SessionStateResponse>(`/api/research/${sessionId}/state`);
}

export async function getSessionPredictions(
  sessionId: string,
  limit = 200
): Promise<PredictionsResponse> {
  return apiFetch<PredictionsResponse>(`/api/research/${sessionId}/predictions?limit=${limit}`);
}

// ─── V2: offline dataset / policies / evaluation ──────────────────────────────
export async function getDataset(
  sessionIds?: string | null,
  includeIncomplete = false,
  limit = 1000
): Promise<DatasetResponse> {
  const params = new URLSearchParams();
  if (includeIncomplete) params.set("include_incomplete", "true");
  if (sessionIds) params.set("session_ids", sessionIds);
  params.set("limit", String(limit));
  return apiFetch<DatasetResponse>(`/api/evaluation/dataset?${params.toString()}`);
}

export async function getDatasetStats(
  includeIncomplete = false
): Promise<DatasetStats> {
  const params = new URLSearchParams();
  if (includeIncomplete) params.set("include_incomplete", "true");
  return apiFetch<DatasetStats>(`/api/evaluation/dataset/stats?${params.toString()}`);
}

export async function buildDataset(
  opts: {
    sessionIds?: string[] | null;
    includeIncomplete?: boolean;
    train?: boolean;
    activate?: boolean;
    policyName?: string;
    backfill?: boolean;
  } = {}
): Promise<DatasetBuildResponse> {
  return apiFetch<DatasetBuildResponse>("/api/evaluation/dataset/build", {
    method: "POST",
    body: JSON.stringify({
      session_ids: opts.sessionIds ?? null,
      include_incomplete: opts.includeIncomplete ?? false,
      train: opts.train ?? false,
      activate: opts.activate ?? true,
      policy_name: opts.policyName ?? "jev-baseline-shadow",
      backfill: opts.backfill ?? false,
    }),
  });
}

export async function runEvaluation(
  opts: EvaluationRunRequest = { policy: "rl", baseline: "jev" }
): Promise<EvaluationReport> {
  return apiFetch<EvaluationReport>("/api/evaluation/run", {
    method: "POST",
    body: JSON.stringify(opts),
  });
}

export async function listEvaluationResults(
  limit = 20
): Promise<EvaluationResultsResponse> {
  return apiFetch<EvaluationResultsResponse>(`/api/evaluation/results?limit=${limit}`);
}

export async function getEvaluationResult(
  runId: string
): Promise<EvaluationResultDetail> {
  return apiFetch<EvaluationResultDetail>(`/api/evaluation/results/${runId}`);
}

export async function listPolicies(): Promise<PoliciesResponse> {
  return apiFetch<PoliciesResponse>(`/api/evaluation/policies`);
}

export async function getLearningStatus(): Promise<LearningStatus> {
  return apiFetch<LearningStatus>(`/api/evaluation/learning`);
}

export async function trainPolicy(
  opts: {
    includeIncomplete?: boolean;
    activate?: boolean;
    name?: string;
  } = {}
): Promise<DatasetBuildResponse> {
  const params = new URLSearchParams();
  if (opts.includeIncomplete) params.set("include_incomplete", "true");
  if (opts.activate !== undefined) params.set("activate", String(opts.activate));
  if (opts.name) params.set("name", opts.name);
  return apiFetch<DatasetBuildResponse>(`/api/evaluation/policies/train?${params.toString()}`, {
    method: "POST",
  });
}

export async function activatePolicy(policyId: string): Promise<{ policy: OfflinePolicy; message: string }> {
  return apiFetch<{ policy: OfflinePolicy; message: string }>(`/api/evaluation/policies/${policyId}/activate`, {
    method: "POST",
  });
}
export async function getRewardFormula(): Promise<{
  reward: Record<string, unknown>;
  actions: { executable: string[]; all: Record<string, unknown>[] };
  dataset_version: string;
}> {
  return apiFetch(`/api/evaluation/reward-formula`);
}

// ─── V2: long-term memory ─────────────────────────────────────────────────────
export async function listMemory(
  kind?: string,
  search?: string,
  limit = 200
): Promise<MemoryListResponse> {
  const params = new URLSearchParams();
  if (kind) params.set("kind", kind);
  if (search) params.set("search", search);
  params.set("limit", String(limit));
  return apiFetch<MemoryListResponse>(`/api/memory?${params.toString()}`);
}

export async function searchMemory(
  query: string,
  limit = 50
): Promise<MemoryListResponse> {
  const params = new URLSearchParams();
  // The backend's search and recall routes both take `q`, not `query`.
  params.set("q", query);
  params.set("limit", String(limit));
  return apiFetch<MemoryListResponse>(`/api/memory/search?${params.toString()}`);
}

export async function getMemoryForSession(
  sessionId: string
): Promise<MemorySessionResponse> {
  return apiFetch<MemorySessionResponse>(`/api/memory/session/${sessionId}`);
}

export async function getMemoryConflicts(
  statusFilter?: string | null
): Promise<MemoryConflictsResponse> {
  const params = new URLSearchParams();
  if (statusFilter) params.set("status", statusFilter);
  return apiFetch<MemoryConflictsResponse>(`/api/memory/conflicts?${params.toString()}`);
}

export async function promoteMemory(
  sessionId: string,
  maxClaims = 25,
  maxSources = 10
): Promise<MemoryPromoteResponse> {
  return apiFetch<MemoryPromoteResponse>(`/api/memory/promote`, {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, max_claims: maxClaims, max_sources: maxSources }),
  });
}
export async function memoryStats(): Promise<{
  total: number;
  kinds: Record<string, number>;
  embedded: number;
  provider: string;
  mean_weight: number;
  max_items: number;
  half_life_days: number;
}> {
  return apiFetch(`/api/memory/stats`);
}
export async function recallMemory(
  query: string,
  limit = 20
): Promise<MemoryListResponse> {
  const params = new URLSearchParams();
  params.set("q", query);
  params.set("limit", String(limit));
  return apiFetch<MemoryListResponse>(`/api/memory/recall?${params.toString()}`);
}
export async function pruneMemory(): Promise<{ removed_decayed: number; removed_overflow: number }> {
  return apiFetch(`/api/memory/prune`, { method: "POST" });
}
export async function forgetMemoryItem(itemId: string): Promise<void> {
  return apiFetch<void>(`/api/memory/${itemId}`, { method: "DELETE" });
}

// ─── WebSocket factory ────────────────────────────────────────────────────────
export function createResearchSocket(sessionId: string): WebSocket {
  const wsBase =
    process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
  // Sockets cannot send headers, so the bearer token travels as a query
  // parameter; the server refuses the connection before accepting it when the
  // token does not resolve, or when the session belongs to someone else.
  const token = readToken();
  const query = token ? `?token=${encodeURIComponent(token)}` : "";
  return new WebSocket(`${wsBase}/api/research/ws/${sessionId}${query}`);
}

// ─── Accounts ────────────────────────────────────────────────────────────────

export async function signup(body: SignupRequest): Promise<AuthSession> {
  return apiFetch<AuthSession>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function login(body: LoginRequest): Promise<AuthSession> {
  return apiFetch<AuthSession>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function logout(): Promise<void> {
  return apiFetch<void>("/api/auth/logout", { method: "POST" });
}

export async function getMe(): Promise<Account> {
  return apiFetch<Account>("/api/auth/me");
}

// ─── Billing ────────────────────────────────────────────────────────────────

export async function listPackages(): Promise<PackagesResponse> {
  return apiFetch<PackagesResponse>("/api/billing/packages");
}

export async function getCheckoutStatus(): Promise<CheckoutStatus> {
  return apiFetch<CheckoutStatus>("/api/billing/status");
}

export async function startCheckout(
  packageCode: string
): Promise<CheckoutResponse> {
  return apiFetch<CheckoutResponse>("/api/billing/checkout", {
    method: "POST",
    body: JSON.stringify({ package_code: packageCode }),
  });
}

export async function verifyPayment(
  body: VerifyPaymentRequest
): Promise<PurchaseResult> {
  return apiFetch<PurchaseResult>("/api/billing/verify", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function devPay(purchaseId: string): Promise<PurchaseResult> {
  return apiFetch<PurchaseResult>(
    `/api/billing/purchases/${purchaseId}/dev-pay`,
    { method: "POST" }
  );
}

export async function listPurchases(): Promise<PurchaseRecord[]> {
  const res = await apiFetch<{ total: number; purchases: PurchaseRecord[] }>(
    "/api/billing/purchases"
  );
  return res.purchases || [];
}

