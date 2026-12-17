export type Locale = "en" | "hi" | "hi-Latn";

export interface InferredSuggestion {
  field: string;
  value: string;
  reason: string;
  source_phrase: string;
  explicit: boolean;
}

export interface SearchState {
  original_query: string;
  locale: Locale;
  confirmed_answers: Record<string, string>;
  skipped_questions: string[];
  cleared_fields: string[];
  inferred_suggestions: Record<string, InferredSuggestion>;
  editing_question_id: string | null;
  revision: number;
  show_results: boolean;
}

export type SearchAction =
  | { type: "new_query"; query: string; locale?: Locale }
  | { type: "answer"; question_id: string; option_id?: string; text?: string }
  | { type: "skip"; question_id: string }
  | { type: "edit"; field: string; value?: string | null; question_id?: string }
  | { type: "clear"; field: string }
  | { type: "restart"; locale?: Locale }
  | { type: "set_locale"; locale: Locale }
  | { type: "view_results" };

export interface GuidedOption {
  id: string;
  label: string;
  labels: Record<string, string>;
}

export interface GuidedQuestion {
  question_id: string;
  field: string;
  label: string;
  why: string;
  labels: Record<string, string>;
  why_map: Record<string, string>;
  options: GuidedOption[];
  suggested_option_id: string | null;
  current_value: string | null;
}

export interface CandidateDocument {
  document_id: string;
  scheme_id: string;
  label: string;
  path: string;
  requirement: string;
  trigger_rule_id: string | null;
  alternative_group: string | null;
  is_hostel_specific: boolean;
  active: boolean;
  applicable: boolean | null;
}

export interface CandidateBenefit {
  label: string | null;
  amount_inr: number | null;
  period: string | null;
  conditions: string | null;
}

export interface CandidateScheme {
  scheme_id: string;
  official_name: string;
  owner: string | null;
  level: string;
  summary: string | null;
  eligibility_text: string | null;
  apply_url: string | null;
  window_status: string;
  review_status: string;
  issues: string[];
  jurisdictions: string[];
  needs: string[];
  categories: string[];
  retrieval_score: number;
  match_kind: "exact" | "component" | "potential";
  eligibility_status: "eligible" | "needs_verification" | "incomplete" | "excluded";
  matched_reasons: string[];
  unmet_reasons: string[];
  unresolved_fields: string[];
  benefits: CandidateBenefit[];
  documents: CandidateDocument[];
}

export interface ResolutionFeedback {
  status: "ok" | "skipped" | "ambiguous" | "unmatched" | "no_op";
  message: string;
  supported_options: GuidedOption[];
  matching_option_ids: string[];
  pending_new_query_confirmation: string | null;
  invalidated_fields: string[];
}

export interface TransitionResult {
  state: SearchState;
  candidates: CandidateScheme[];
  excluded_count: number;
  active_document_requirements: CandidateDocument[];
  next_question: GuidedQuestion | null;
  active_questions: GuidedQuestion[];
  resolution: ResolutionFeedback;
  revision: number;
  request_id: string | null;
}

export type TransitionTransport = (payload: {
  state: SearchState;
  action: SearchAction;
  request_id: string;
}) => Promise<TransitionResult>;

export interface DispatchOutcome {
  applied: boolean;
  ignoredAsStale: boolean;
  coalescedDuplicate: boolean;
  result: TransitionResult | null;
}

export function createInitialSearchState(locale: Locale = "en"): SearchState {
  return {
    original_query: "",
    locale,
    confirmed_answers: {},
    skipped_questions: [],
    cleared_fields: [],
    inferred_suggestions: {},
    editing_question_id: null,
    revision: 0,
    show_results: false,
  };
}

/**
 * Guard against accidentally treating a short reply typed into the top search bar
 * as a brand-new search when an active guided session is already underway.
 */
export function isShortReplyInActiveSession(
  state: SearchState,
  candidateInput: string,
  hasActiveQuestion: boolean,
): boolean {
  const trimmed = candidateInput.trim();
  if (!trimmed || !state.original_query) {
    return false;
  }
  const hasSessionProgress =
    hasActiveQuestion ||
    Object.keys(state.confirmed_answers).length > 0 ||
    state.skipped_questions.length > 0;
  if (!hasSessionProgress) {
    return false;
  }
  const words = trimmed.split(/\s+/).filter(Boolean);
  return words.length <= 3 && trimmed.length <= 40;
}

function actionFingerprint(action: SearchAction): string {
  switch (action.type) {
    case "answer":
      return `answer:${action.question_id}:${action.option_id ?? ""}:${action.text ?? ""}`;
    case "skip":
      return `skip:${action.question_id}`;
    case "clear":
      return `clear:${action.field}`;
    case "edit":
      return `edit:${action.field}:${action.value ?? ""}:${action.question_id ?? ""}`;
    case "set_locale":
      return `set_locale:${action.locale}`;
    case "restart":
      return `restart:${action.locale ?? ""}`;
    case "new_query":
      return `new_query:${action.query.trim()}:${action.locale ?? ""}`;
    case "view_results":
      return "view_results";
  }
}

/**
 * In-memory session controller enforcing:
 * - Zero persistent storage or user identification
 * - Monotonic request IDs and revision checks (out-of-order responses ignored)
 * - Repeated-click / duplicate in-flight coalescing
 */
export class SearchSessionController {
  private state: SearchState;
  private lastResult: TransitionResult | null = null;
  private requestCounter = 0;
  private latestRequestSeq = 0;
  private inFlightFingerprint: string | null = null;
  private inFlightPromise: Promise<DispatchOutcome> | null = null;
  private readonly transport: TransitionTransport;

  constructor(transport: TransitionTransport, initialLocale: Locale = "en") {
    this.transport = transport;
    this.state = createInitialSearchState(initialLocale);
  }

  getState(): SearchState {
    return this.state;
  }

  getLastResult(): TransitionResult | null {
    return this.lastResult;
  }

  getLatestRequestSeq(): number {
    return this.latestRequestSeq;
  }

  async dispatch(action: SearchAction): Promise<DispatchOutcome> {
    const fp = actionFingerprint(action);

    // Repeated-click guard: if the exact same transition is already in flight, coalesce it.
    if (this.inFlightPromise !== null && this.inFlightFingerprint === fp) {
      return this.inFlightPromise;
    }

    // Repeated-click guard for already-skipped or already-confirmed actions on the same state.
    if (
      action.type === "skip" &&
      this.state.skipped_questions.includes(action.question_id)
    ) {
      return {
        applied: false,
        ignoredAsStale: false,
        coalescedDuplicate: true,
        result: this.lastResult,
      };
    }

    this.requestCounter += 1;
    const seq = this.requestCounter;
    this.latestRequestSeq = seq;
    const requestId = `req-${seq}`;
    const snapshotState = this.state;

    const run = async (): Promise<DispatchOutcome> => {
      try {
        const result = await this.transport({
          state: snapshotState,
          action,
          request_id: requestId,
        });

        // Stale response check:
        // 1) A newer request was dispatched after this one (`seq < this.latestRequestSeq`), OR
        // 2) The response revision is older than our current accepted revision.
        if (
          seq < this.latestRequestSeq ||
          result.revision < this.state.revision
        ) {
          return {
            applied: false,
            ignoredAsStale: true,
            coalescedDuplicate: false,
            result: null,
          };
        }

        // Also enforce request_id match if server echoed one.
        if (result.request_id !== null && result.request_id !== requestId) {
          return {
            applied: false,
            ignoredAsStale: true,
            coalescedDuplicate: false,
            result: null,
          };
        }

        this.state = result.state;
        this.lastResult = result;
        return {
          applied: true,
          ignoredAsStale: false,
          coalescedDuplicate: false,
          result,
        };
      } finally {
        if (seq === this.latestRequestSeq && this.inFlightFingerprint === fp) {
          this.inFlightFingerprint = null;
          this.inFlightPromise = null;
        }
      }
    };

    const promise = run();
    this.inFlightFingerprint = fp;
    this.inFlightPromise = promise;
    return promise;
  }
}

export async function defaultFetchTransport(payload: {
  state: SearchState;
  action: SearchAction;
  request_id: string;
}): Promise<TransitionResult> {
  const response = await fetch("/api/search/transition", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`Transition request failed (${response.status})`);
  }
  return (await response.json()) as TransitionResult;
}
