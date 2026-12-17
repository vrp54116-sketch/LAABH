import type { Locale } from "./searchState";

export interface SearchSnapshot {
  query: string;
  locale: Locale;
  answers: Record<string, string>;
  skipped_fields: string[];
  show_results: boolean;
  edit_field?: string;
  catalogue_fingerprint?: string;
}

export interface TypedReply {
  question_id: string;
  text: string;
}

export interface SearchModes {
  catalogue_fingerprint?: string | null;
  data_mode: "sample" | "real";
  search_mode: "local" | "param2";
}

export interface SearchOption {
  id: string;
  label: string;
  labels?: Record<string, string>;
}

export interface SearchQuestion {
  question_id: string;
  field: string;
  label: string;
  why: string;
  labels?: Record<string, string>;
  why_labels?: Record<string, string>;
  options: SearchOption[];
  suggested_option_id: string | null;
  current_value?: string | null;
}

export interface Evidence {
  id: string;
  source_url: string;
  locator: string;
  fact: string;
}

export interface SchemeCondition {
  rule_id: string;
  field: string;
  status: string;
  reason: string;
}

export interface OfficialReference {
  evidence_id: string;
  source_id: string;
  url: string | null;
  locator: string;
  fact: string;
}

export interface SchemeAvailability {
  status: string;
  is_available: boolean | null;
  expired: boolean;
  cycle: string | null;
  start: string | null;
  end: string | null;
  reason: string;
}

export interface SchemeEvaluation {
  scheme_id: string;
  scheme_name: string | null;
  decision: string;
  eligibility_status: string;
  reason: string;
  conditions: SchemeCondition[];
  official_references: OfficialReference[];
  availability: SchemeAvailability;
  readiness: {
    status: string;
    path: string;
    documents: SchemeDocumentCheck[];
    alternative_groups: SchemeAlternativeGroup[];
    missing_document_ids: string[];
    missing_alternative_groups: string[];
    reason: string;
  };
}

export interface SchemeDocumentCheck {
  document_id: string;
  label: string | null;
  requirement: "mandatory" | "conditional" | "optional";
  applicable: boolean | null;
  satisfied: boolean | null;
  alternative_group: string | null;
}

export interface SchemeAlternativeGroup {
  group_id: string;
  document_ids: string[];
  applicable: boolean | null;
}

export interface SchemeBenefit {
  label: string | null;
  amount_inr: number | null;
  period: string | null;
  conditions: string | null;
}

export interface SchemeResult {
  id: string;
  name: string | null;
  review_status: string;
  reason: string;
  match_state: "criteria_met" | "needs_answers" | "manual_review";
  documents: { id: string; label: string | null; state: "applies" | "conditional" | "not_applicable" }[];
  evidence: Evidence[];
  summary?: string | null;
  eligibility_text?: string | null;
  apply_url?: string | null;
  owner?: string | null;
  level?: string | null;
  jurisdictions?: string[];
  window_status?: string | null;
  benefits?: SchemeBenefit[];
  matched_reasons?: string[];
}

export interface ReadinessPayload {
  held_document_ids: string[];
  answers: Record<string, string>;
  path: "fresh" | "renewal";
}

interface SchemeDetail {
  data_mode: SearchModes["data_mode"];
  catalogue_fingerprint: string;
  scheme: {
    summary: string | null;
    apply_url: string | null;
    window: { status: string } | null;
    benefits: { label: string | null; amount_inr: number | null; period: string | null; conditions: string | null }[];
  };
}

export interface SearchResponse extends SearchModes {
  revision: number;
  action: "clarify" | "results" | "no_match" | "manual_review" | "unavailable";
  question: SearchQuestion | null;
  candidate_count: number;
  results: SchemeResult[];
  warnings: string[];
  confirmed_answers?: Record<string, SearchOption>;
  skipped_fields?: string[];
  clarification?: string | null;
  clarification_labels?: Record<string, string>;
}

export type SearchFailure = "invalid" | "timeout" | "rate_limit" | "authorization" |
  "catalogue" | "index" | "changed" | "configuration" | "service";

export function unavailableReason(warnings: string[]): SearchFailure {
  if (warnings.includes("catalogue_unavailable")) return "catalogue";
  if (warnings.includes("index_unavailable")) return "index";
  if (warnings.includes("dataset_changed")) return "changed";
  if (warnings.includes("authorization_failure")) return "authorization";
  if (warnings.includes("rate_limit")) return "rate_limit";
  if (warnings.includes("timeout")) return "timeout";
  if (warnings.some((warning) => ["missing_configuration", "endpoint_mismatch", "embedding_unavailable"].includes(warning))) return "configuration";
  return "service";
}

export class ApiError extends Error {
  readonly reason: SearchFailure;
  readonly status?: number;

  constructor(reason: SearchFailure, status?: number) {
    super(reason);
    this.reason = reason;
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const timeout = AbortSignal.timeout(20_000);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  try {
    const response = await fetch(path, { ...options, signal, cache: "no-store", credentials: "omit", redirect: "error" });
    if (!response.ok) {
      const reason = ({ 422: "invalid", 429: "rate_limit", 504: "timeout" } as const)[response.status as 422 | 429 | 504];
      throw new ApiError(reason ?? "service", response.status);
    }
    return await response.json() as T;
  } catch (error) {
    if (timeout.aborted) throw new ApiError("timeout");
    throw error;
  }
}

type SearchRequest = SearchSnapshot & { revision: number; typed_reply?: TypedReply; session_id?: string };
type SearchTransport = (payload: SearchRequest, signal: AbortSignal) => Promise<SearchResponse>;

export const searchApi = {
  health: (signal: AbortSignal) => request<SearchModes>("/api/health", { signal }),
  scheme: (id: string, signal: AbortSignal) => request<SchemeDetail>(`/api/schemes/${encodeURIComponent(id)}`, { signal }),
  schemeEvaluation: (id: string, answers: Record<string, string>, signal: AbortSignal) =>
    request<SchemeEvaluation>(`/api/schemes/${encodeURIComponent(id)}/evaluation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
      signal,
    }),
  schemeReadiness: (id: string, payload: ReadinessPayload, signal: AbortSignal) =>
    request<SchemeEvaluation["readiness"]>(`/api/schemes/${encodeURIComponent(id)}/readiness`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    }),
  search: (payload: SearchRequest, signal: AbortSignal) => request<SearchResponse>("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  }),
};

export class SearchRequests {
  private revision = 0;
  private sessionId?: string;

  reset() {
    this.cancel();
    this.sessionId = undefined;
  }
  private active: { fingerprint: string; controller: AbortController } | null = null;

  private readonly transport: SearchTransport;

  constructor(transport: SearchTransport = searchApi.search) {
    this.transport = transport;
  }

  cancel() {
    this.active?.controller.abort();
    this.active = null;
  }

  async run(snapshot: SearchSnapshot, callbacks: {
    start: () => void;
    success: (result: SearchResponse) => void;
    failure: (reason: SearchFailure) => void;
  }, typedReply?: TypedReply) {
    if (!snapshot.query.trim()) return;
    const fingerprint = JSON.stringify({ snapshot, typedReply });
    if (this.active?.fingerprint === fingerprint) return;

    this.cancel();
    const active = { fingerprint, controller: new AbortController() };
    this.active = active;
    const revision = ++this.revision;
    callbacks.start();

    let result: SearchResponse;
    try {
      this.sessionId ??= crypto.randomUUID().replaceAll("-", "");
      result = await this.transport({ ...snapshot, revision, typed_reply: typedReply, session_id: this.sessionId }, active.controller.signal);
      if (result.revision !== revision || !["clarify", "results", "no_match", "manual_review", "unavailable"].includes(result.action)
          || !Array.isArray(result.results) || !Array.isArray(result.warnings)) throw new ApiError("service");
    } catch (error) {
      if (this.active === active) {
        this.active = null;
        callbacks.failure(error instanceof ApiError ? error.reason : "service");
      }
      return;
    }
    if (this.active === active) {
      this.active = null;
      callbacks.success(result);
    }
  }
}
