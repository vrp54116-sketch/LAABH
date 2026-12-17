"use client";

import {
  ArrowDownRight, ArrowLeft, ArrowRight, ArrowUpRight, Check, ChevronDown, CircleHelp,
  FileCheck2, Files, FlaskConical, Globe2, GraduationCap, LoaderCircle,
  PanelLeft, PanelRight, Plus, Search, ShieldCheck, TriangleAlert, X,
} from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { EXAMPLE_QUERIES, formatMessage, localizedLabel, MessagesContext, useMessages, type Messages } from "../lib/i18n";
import type { Locale } from "../lib/searchState";
import { ApiError, searchApi, SearchRequests, unavailableReason, type SearchFailure, type SearchModes, type SchemeEvaluation, type SchemeResult, type SearchResponse, type SearchSnapshot, type TypedReply } from "../lib/searchApi";
import { prepareSearch } from "../lib/searchPrivacy";
import { datasetKey, officialLink, rememberSearch, type Bookmark, type RecentSearch } from "../lib/sessionHistory";
import DocumentsChecklist from "./DocumentsChecklist";
import { decisionLabel } from "./ActionSummary";

const LOCALES: readonly { id: Locale; label: string }[] = [
  { id: "en", label: "English" },
  { id: "hi", label: "हिन्दी" },
  { id: "hi-Latn", label: "Hinglish" },
];

function BridgeMark({ size = 26 }: { size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 32 32" fill="none">
      <path d="M2 22h28M7 26V8m18 18V8M7 10c2.8 5.2 5.8 7.8 9 7.8s6.2-2.6 9-7.8M12 17v5m8-5v5"
        stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function SchemeCard({ scheme, locale, answers, bookmarkAction }: {
  scheme: SchemeResult; locale: Locale; answers: Record<string, string>;
  bookmarkAction?: { label: string; run: () => void };
}) {
  const { ui: strings, workspace: copy } = useMessages(locale);
  const sample = scheme.review_status === "sample";
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<Awaited<ReturnType<typeof searchApi.scheme>>["scheme"] | null>(null);
  const [evaluation, setEvaluation] = useState<SchemeEvaluation | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    let cancelled = false;
    Promise.all([
      searchApi.scheme(scheme.id, controller.signal).then(({ scheme: d }) => d),
      searchApi.schemeEvaluation(scheme.id, answers, controller.signal),
    ]).then(([d, evalResult]) => {
      if (cancelled || controller.signal.aborted) return;
      setDetail(d);
      setEvaluation(evalResult);
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    });
    return () => { cancelled = true; controller.abort(); };
  }, [open, scheme.id, JSON.stringify(answers)]);

  const applyUrl = sample ? null : officialLink(detail?.apply_url ?? null);
  const status = ({ criteria_met: "eligible", needs_answers: "incomplete", manual_review: "needs_verification" } as const)[scheme.match_state];

  return (
    <article className="scheme" data-scheme-id={scheme.id}>
      <p className="status-label text-accent">{strings.statusLabels[status]}</p>
      <p className="text-caption text-muted">{sample ? copy.sampleWording : copy.sourceWording}</p>
      <h3>{scheme.name ?? scheme.id}</h3>
      <p className="text-muted">{copy.appGuidance} · {scheme.match_state === "criteria_met" ? copy.criteriaMetGuide
        : scheme.match_state === "needs_answers" ? copy.needsAnswersGuide : copy.manualReviewGuide}</p>
      {sample && <p className="text-caption text-muted">{copy.sampleDisclaimer}</p>}
      {bookmarkAction && <button type="button" className="control" onClick={bookmarkAction.run}>{bookmarkAction.label}</button>}
      <details onToggle={(event) => {
        if (event.currentTarget.open) setFailed(false);
        setOpen(event.currentTarget.open);
      }}>
        <summary className="evidence-toggle">
          <FileCheck2 size={16} /> {copy.searchDetails} · {sample ? copy.sampleEvidence : copy.officialEvidence}
          <ChevronDown className="ml-auto" size={15} />
        </summary>
        <div className="space-y-3 pt-2">
          {failed && <p role="status" className="text-muted">{copy.evidenceUnavailable}</p>}
          {!failed && detail === null && evaluation === null && <p role="status" className="text-muted">{copy.loadingEvidence}</p>}
          {detail?.summary && <p className="text-muted">{detail.summary}</p>}
          {detail?.window && <p className="text-caption text-muted">{copy.window} · {strings.windowLabels[detail.window.status as keyof typeof strings.windowLabels] ?? detail.window.status}</p>}
          {detail?.benefits.map((benefit, index) => (
            <p key={index}>
              <strong>{benefit.label}</strong>
              {benefit.amount_inr !== null && ` · ₹${benefit.amount_inr.toLocaleString("en-IN")}`}
              {benefit.period && ` · ${benefit.period}`}
              {benefit.conditions && <span className="block text-muted">{benefit.conditions}</span>}
            </p>
          ))}
          {evaluation && (
            <div className="border-t border-line pt-3 space-y-2">
              <h4 className="text-caption text-muted">{copy.eligibility} · {copy.appGuidance}</h4>
              <p className="text-sm font-semibold">{decisionLabel(evaluation.decision, copy)}</p>
              <p className="text-caption text-muted">{copy.eligibilityNote}</p>
              {evaluation.conditions.length > 0 && (
                <div className="grid gap-2">
                  {evaluation.conditions.map((condition, index) => (
                    <div key={`${condition.rule_id}:${condition.field}:${index}`} className="rounded-control border border-line bg-panel p-3 flex items-start gap-2">
                      <span className="text-caption font-medium">{condition.status === "pass" ? copy.conditionPass : condition.status === "fail" ? copy.conditionFail : copy.conditionUnknown}</span>
                      <div>
                        <p className="text-sm">{strings.fieldLabels[condition.field as keyof typeof strings.fieldLabels] ?? condition.field}</p>
                        <p className="text-caption text-muted" lang="en">{condition.reason}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {evaluation.official_references.length > 0 && (
                <div className="border-t border-line pt-3 space-y-2">
                  <h4 className="text-caption text-muted">{sample ? copy.sampleEvidence : copy.officialEvidence}</h4>
                  {evaluation.official_references.map((item) => {
                    const link = sample ? null : officialLink(item.url);
                    return (
                      <div key={item.evidence_id} className="text-sm">
                        <p>{item.fact}</p>
                        {link ? (
                          <a className="source-link" href={link} target="_blank" rel="noreferrer">
                            {item.locator || copy.officialEvidence} <ArrowUpRight size={14} />
                          </a>
                        ) : <p className="text-muted">{item.locator}</p>}
                      </div>
                    );
                  })}
                </div>
              )}
              {availabilityBlock(evaluation.availability, strings, copy, sample)}
            </div>
          )}
          {scheme.evidence.length === 0 && evaluation === null && <p className="text-muted">{copy.noEvidence}</p>}
          {scheme.evidence.map((item) => {
            const link = sample ? null : officialLink(item.source_url);
            return (
              <div key={item.id}>
                <p>{item.fact}</p>
                {link ? (
                  <a className="source-link" href={link} target="_blank" rel="noreferrer">
                    {item.locator || copy.officialEvidence} <ArrowUpRight size={14} />
                  </a>
                ) : <p className="text-muted">{item.locator}</p>}
              </div>
            );
          })}
          {evaluation && (
            <DocumentsChecklist
              sample={sample}
              evaluation={evaluation}
              locale={locale}
            />
          )}
        </div>
      </details>
      {applyUrl && !sample && (
        <a className="source-link" href={applyUrl} target="_blank" rel="noreferrer">
          {copy.application} <ArrowUpRight size={14} />
        </a>
      )}
    </article>
  );
}

function availabilityBlock(availability: SchemeEvaluation["availability"], strings: Messages["ui"], copy: Messages["workspace"], sample: boolean) {
  return (
    <div className="border-t border-line pt-3 space-y-2">
      <h4 className="text-caption text-muted">{copy.window}</h4>
      <p className="text-sm font-semibold">{strings.windowLabels[availability.status as keyof typeof strings.windowLabels] ?? availability.status}</p>
      <p className="text-caption text-muted">{copy.appGuidance} · <span lang="en">{availability.reason}</span></p>
      {availability.status === "closed" && sample && <p className="text-caption text-muted">{copy.actionNotAvailable}</p>}
    </div>
  );
}

type Submission = {
  choice?: string;
  typed?: TypedReply;
  answeredField?: string;
  newQuery?: boolean;
};

export default function GuidedSearch({ messages }: { messages: Partial<Record<Locale, Messages>> }) {
  return <MessagesContext.Provider value={messages}><SearchWorkspace /></MessagesContext.Provider>;
}

const compactLayout = "(width < 64rem)";
const ease = "cubic-bezier(0.2, 0.7, 0.25, 1)";

function animate(element: HTMLElement | null, frames: Keyframe[], duration: number) {
  if (!element || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  return element.animate(frames, { duration, easing: ease });
}

function SearchWorkspace() {
  const [requests] = useState(() => new SearchRequests());
  const [locale, setLocale] = useState<Locale>("en");
  const [result, setResult] = useState<{ response: SearchResponse; snapshot: SearchSnapshot } | null>(null);
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState<SearchSnapshot | null>(null);
  const [failed, setFailed] = useState<{ snapshot: SearchSnapshot; submission: Submission; reason: SearchFailure } | null>(null);
  const [draftAnswer, setDraftAnswer] = useState("");
  const [answerWarning, setAnswerWarning] = useState(false);
  const [pendingChoice, setPendingChoice] = useState<string>();
  const [answerEffect, setAnswerEffect] = useState<{ before: number; after: number }>();
  const [reappeared, setReappeared] = useState(false);
  const [fieldHistory, setFieldHistory] = useState<string[]>([]);
  const busy = useRef(false);
  const seenQuestions = useRef(new Set<string>());
  const corrected = useRef(false);
  const [privacyWarning, setPrivacyWarning] = useState(false);
  const [compact, setCompact] = useState(false);
  const [railOpen, setRailOpen] = useState(true);
  const [paneOpen, setPaneOpen] = useState(true);
  const [modes, setModes] = useState<Awaited<ReturnType<typeof searchApi.health>> | null>(null);
  const [historyEnabled, setHistoryEnabled] = useState(false);
  const historyOn = useRef(false);
  const historyVersion = useRef(0);
  const datasetVersion = useRef(0);
  const [recent, setRecent] = useState<RecentSearch[]>([]);
  const [bookmarks, setBookmarks] = useState<Bookmark[]>([]);
  const bookmarkRequest = useRef<AbortController | null>(null);
  const [saved, setSaved] = useState<{ bookmark: Bookmark; summary?: string | null; error?: boolean } | null>(null);
  const [sessionNotice, setSessionNotice] = useState(false);
  const currentDataset = useRef<string | null>(null);
  const composing = useRef(false);
  const composer = useRef<HTMLTextAreaElement>(null);
  const stepHeading = useRef<HTMLHeadingElement>(null);
  const workspace = useRef<HTMLDivElement>(null);
  const welcomeMark = useRef<HTMLDivElement>(null);
  const composerForm = useRef<HTMLFormElement>(null);
  const composerStart = useRef<DOMRect | null>(null);
  const navDialog = useRef<HTMLDialogElement>(null);
  const resultsDialog = useRef<HTMLDialogElement>(null);
  const resultsHeading = useRef<HTMLHeadingElement>(null);
  const resultsContent = useRef<HTMLDivElement>(null);
  const resultCount = useRef<HTMLSpanElement>(null);
  const previousCount = useRef(0);
  const modalTrigger = useRef<HTMLElement | null>(null);
  const requestFocus = useRef<Element | null>(null);
  const desktopResultsToggle = useRef<HTMLButtonElement>(null);
  const replyInput = useRef<HTMLInputElement>(null);
  const focusNextStep = useRef<"heading" | "reply" | null>(null);

  const { ui: strings, workspace: copy, controls, session: sessionCopy, failures } = useMessages(locale);
  const response = result?.response;
  const snapshot = result?.snapshot;
  const modesInUse = modes;
  const question = response?.question;
  const backField = fieldHistory.findLast((field) =>
    field !== question?.field && (snapshot?.answers[field] || snapshot?.skipped_fields.includes(field)),
  );
  const candidates = response?.results ?? [];
  const shortlist = Boolean(response && !question && !failed);
  const submitted = Boolean(snapshot || pending || failed);
  const privacy = prepareSearch(query);
  const countMessage = (count: number) => formatMessage(count === 1 ? controls.countOne : controls.count, { count });
  const datasetLabel = modesInUse?.data_mode === "sample" ? copy.sampleData : modesInUse ? copy.officialData : copy.dataUnknown;
  const retrievalLabel = modesInUse?.search_mode === "param2" ? copy.paramRetrieval : modesInUse ? copy.keywordRetrieval : copy.retrievalUnknown;

  const count = response?.candidate_count;
  const visibleResults = shortlist ? (candidates.map((scheme) => `${scheme.id}:${scheme.match_state}`).join(",") || "empty") : "";
  useLayoutEffect(() => {
    let animation: Animation | undefined;
    const frame = requestAnimationFrame(() => {
      animation = animate(welcomeMark.current, [
        { opacity: 0.5, transform: "translateY(5px)" }, { opacity: 1, transform: "none" },
      ], 240);
    });
    return () => {
      cancelAnimationFrame(frame);
      animation?.cancel();
    };
  }, []);

  useLayoutEffect(() => {
    const before = composerStart.current;
    const form = composerForm.current;
    composerStart.current = null;
    if (!before || !form || workspace.current?.dataset.keyboard === "true") return;
    const after = form.getBoundingClientRect();
    const animation = animate(form, [
      { transform: `translate(${before.left - after.left}px, ${before.top - after.top}px)` },
      { transform: "none" },
    ], 260);
    return () => animation?.cancel();
  }, [submitted]);

  useEffect(() => {
    const before = previousCount.current;
    previousCount.current = count ?? 0;
    if (count === undefined || count === before) return;
    const animation = animate(resultCount.current, [{ opacity: 0.55 }, { opacity: 1 }], 180);
    return () => animation?.cancel();
  }, [count]);

  useEffect(() => {
    if (!visibleResults) return;
    const animation = animate(resultsContent.current, [
      { opacity: 0.5, transform: "translateY(5px)" }, { opacity: 1, transform: "none" },
    ], 200);
    return () => animation?.cancel();
  }, [visibleResults]);

  useLayoutEffect(() => {
    const media = window.matchMedia(compactLayout);
    function updateLayout() {
      setCompact(media.matches);
      if (!media.matches) {
        if (navDialog.current?.open) {
          navDialog.current.close();
          requestAnimationFrame(() => workspace.current?.querySelector<HTMLButtonElement>(".rail-toggle")?.focus());
        }
        if (resultsDialog.current?.matches(":modal")) {
          resultsDialog.current.close();
          setPaneOpen(true);
          requestAnimationFrame(() => resultsHeading.current?.focus());
        }
        modalTrigger.current = null;
      } else if (resultsDialog.current?.contains(document.activeElement)) {
        workspace.current?.querySelector<HTMLButtonElement>(".mobile-results")?.focus();
      } else if (document.activeElement?.closest(".rail")) {
        workspace.current?.querySelector<HTMLButtonElement>(".mobile-nav")?.focus();
      }
    }

    const viewport = window.visualViewport;
    let scrollFrame = 0;
    function updateViewport() {
      const shell = workspace.current;
      if (!shell) return;
      const field = shell.querySelector<HTMLElement>("input:focus, textarea:focus");
      cancelAnimationFrame(scrollFrame);
      if (media.matches && viewport && viewport.scale === 1 &&
          window.innerHeight - viewport.height > 100 && field) {
        shell.dataset.keyboard = "true";
        shell.style.setProperty("--keyboard-height", `${viewport.height}px`);
        shell.style.setProperty("--keyboard-top", `${viewport.offsetTop}px`);
        scrollFrame = requestAnimationFrame(() => {
          if (document.activeElement !== field) return;
          const rect = field.getBoundingClientRect();
          if (rect.top < viewport.offsetTop || rect.bottom > viewport.offsetTop + viewport.height) {
            field.scrollIntoView({ block: "nearest" });
          }
        });
      } else {
        delete shell.dataset.keyboard;
        shell.style.removeProperty("--keyboard-height");
        shell.style.removeProperty("--keyboard-top");
      }
    }
    updateLayout();
    media.addEventListener("change", updateLayout);
    media.addEventListener("change", updateViewport);
    viewport?.addEventListener("resize", updateViewport);
    viewport?.addEventListener("scroll", updateViewport);
    document.addEventListener("focusin", updateViewport);
    document.addEventListener("focusout", updateViewport);
    return () => {
      cancelAnimationFrame(scrollFrame);
      media.removeEventListener("change", updateLayout);
      media.removeEventListener("change", updateViewport);
      viewport?.removeEventListener("resize", updateViewport);
      viewport?.removeEventListener("scroll", updateViewport);
      document.removeEventListener("focusin", updateViewport);
      document.removeEventListener("focusout", updateViewport);
    };
  }, []);

  function openModal(dialog: HTMLDialogElement | null, trigger: HTMLElement) {
    if (!dialog || dialog.open) return;
    modalTrigger.current = trigger;
    dialog.showModal();
    dialog.querySelector<HTMLElement>("[data-dialog-focus]")?.focus();
  }

  function closeModal(dialog: HTMLDialogElement | null) {
    if (!dialog?.open) return;
    dialog.close();
    modalTrigger.current?.focus();
    modalTrigger.current = null;
  }

  function showResults(trigger: HTMLElement) {
    if (compact) {
      openModal(resultsDialog.current, trigger);
    } else {
      setPaneOpen(true);
      requestAnimationFrame(() => resultsHeading.current?.focus());
    }
  }

  function updateDataset(next: SearchModes) {
    datasetVersion.current += 1;
    const key = datasetKey(next);
    if (currentDataset.current && currentDataset.current !== key) {
      setRecent([]);
      setBookmarks([]);
      bookmarkRequest.current?.abort();
      setSaved(null);
      setResult(null);
      setSessionNotice(true);
    }
    currentDataset.current = key;
    setModes(next);
  }

  useEffect(() => {
    let controller: AbortController;
    function refresh() {
      controller?.abort();
      controller = new AbortController();
      const { signal } = controller;
      const version = datasetVersion.current;
      searchApi.health(signal).then((health) => {
        if (!signal.aborted && !busy.current && version === datasetVersion.current) updateDataset(health);
      }).catch(() => {});
    }
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      controller.abort();
      bookmarkRequest.current?.abort();
      requests.cancel();
    };
  }, [requests]);

  useEffect(() => {
    if (pending || !focusNextStep.current) return;
    const target = focusNextStep.current === "reply" ? replyInput.current : null;
    focusNextStep.current = null;
    if (!navDialog.current?.open && !resultsDialog.current?.matches(":modal") &&
        (document.activeElement === requestFocus.current || document.activeElement === document.body)) {
      (target ?? stepHeading.current)?.focus();
    }
  }, [pending, result, failed]);

  function changeQuery(text: string) {
    setQuery(text);
    setPrivacyWarning(false);
    setFailed(null);
  }

  function resetQuestionHistory() {
    seenQuestions.current.clear();
    corrected.current = false;
    setFieldHistory([]);
    setDraftAnswer("");
    setAnswerWarning(false);
    setAnswerEffect(undefined);
    setReappeared(false);
  }

  function newSearch() {
    closeModal(navDialog.current);
    if (submitted) composerStart.current = composerForm.current?.getBoundingClientRect() ?? null;
    requests.cancel();
    busy.current = false;
    setPending(null);
    setPendingChoice(undefined);
    setResult(null);
    changeQuery("");
    resetQuestionHistory();
    focusNextStep.current = null;
    composer.current?.focus();
  }

  function clearHistory() {
    historyVersion.current += 1;
    setRecent([]);
  }

  function clearSession() {
    newSearch();
    requests.reset();
    historyOn.current = false;
    setHistoryEnabled(false);
    clearHistory();
    setBookmarks([]);
    setSessionNotice(false);
    bookmarkRequest.current?.abort();
    setSaved(null);
  }

  function removeBookmark(id: string) {
    setBookmarks((items) => items.filter((item) => item.id !== id));
    if (saved?.bookmark.id === id) {
      bookmarkRequest.current?.abort();
      setSaved(null);
    }
  }

  async function openBookmark(bookmark: Bookmark) {
    bookmarkRequest.current?.abort();
    const controller = new AbortController();
    bookmarkRequest.current = controller;
    setSaved({ bookmark });
    try {
      const detail = await searchApi.scheme(bookmark.id, controller.signal);
      if (controller.signal.aborted) return;
      if (datasetKey({ ...detail, search_mode: modes?.search_mode ?? "local" }) !== currentDataset.current) {
        updateDataset({ ...detail, search_mode: modes?.search_mode ?? "local" });
        return;
      }
      setSaved({ bookmark, summary: detail.scheme.summary });
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError && error.status === 404) {
        removeBookmark(bookmark.id);
        setSaved(null);
        setSessionNotice(true);
      } else {
        setSaved({ bookmark, error: true });
      }
    }
  }

  function resume(entry: RecentSearch) {
    if (!modes?.catalogue_fingerprint || busy.current) return;
    newSearch();
    setQuery(entry.query);
    run({ ...entry, locale, catalogue_fingerprint: modes.catalogue_fingerprint }, { newQuery: true });
  }

  function run(next: SearchSnapshot, submission: Submission = {}) {
    if (busy.current) return;
    const historyAtSubmission = historyVersion.current;
    busy.current = true;
    requestFocus.current = document.activeElement;
    if (!submitted) composerStart.current = composerForm.current?.getBoundingClientRect() ?? null;

    function finish(failure?: SearchFailure) {
      busy.current = false;
      setFailed(failure ? { snapshot: next, submission, reason: failure } : null);
      setPending(null);
      setPendingChoice(undefined);
      focusNextStep.current = submission.typed && !failure ? "reply" : "heading";
    }

    void requests.run(next, {
      start: () => {
        setPending(next);
        setPendingChoice(submission.choice);
        setFailed(null);
      },
      success: (reply) => {
        updateDataset(reply);
        if (reply.action === "unavailable") {
          finish(unavailableReason(reply.warnings));
          return;
        }
        if (submission.newQuery) resetQuestionHistory();
        const applied = Boolean(submission.answeredField && !reply.clarification);
        const current: SearchSnapshot = {
          ...next,
          catalogue_fingerprint: reply.catalogue_fingerprint ?? undefined,
          answers: Object.fromEntries(Object.entries(reply.confirmed_answers ?? {}).map(([field, option]) => [field, option.id])),
          skipped_fields: reply.skipped_fields ?? [],
          edit_field: applied ? undefined : next.edit_field,
          show_results: applied && submission.typed ? false : next.show_results,
        };
        if (applied && submission.answeredField) {
          const field = submission.answeredField;
          setFieldHistory((history) => [...history.filter((previous) => previous !== field), field]);
          if (snapshot?.edit_field && (snapshot.answers[field] !== current.answers[field] ||
              snapshot.skipped_fields.includes(field) !== current.skipped_fields.includes(field))) {
            corrected.current = true;
          }
          if (response) setAnswerEffect({ before: response.candidate_count, after: reply.candidate_count });
        }
        const nextId = reply.question?.question_id;
        if (submission.newQuery || nextId !== question?.question_id || applied || next.edit_field !== snapshot?.edit_field) {
          setDraftAnswer("");
          setAnswerWarning(false);
        }
        if (nextId !== question?.question_id || submission.newQuery) {
          setReappeared(Boolean(nextId && !current.edit_field && corrected.current && seenQuestions.current.has(nextId)));
        }
        if (nextId) seenQuestions.current.add(nextId);
        setResult({ response: reply, snapshot: current });
        if (historyOn.current && historyVersion.current === historyAtSubmission && datasetKey(reply)) {
          setRecent((items) => rememberSearch(items, current));
        }
        finish();
      },
      failure: finish,
    }, submission.typed);
  }

  function search() {
    if (composing.current || busy.current) return;
    if (privacy.hasSensitiveDetails) {
      setPrivacyWarning(true);
      return;
    }
    if (!query.trim()) return;
    run({ query, locale, answers: {}, skipped_fields: [], show_results: false }, { newQuery: true });
  }

  function choose(option: string) {
    if (!question || !snapshot || !question.options.some((choice) => choice.id === option)) return;
    if (option === "view_results") {
      run({ ...snapshot, locale, edit_field: undefined, show_results: true }, { choice: option });
      return;
    }
    const field = question.field;
    const answers = { ...snapshot.answers };
    const skipped = snapshot.skipped_fields.filter((previous) => previous !== field);
    if (option === "unsure") {
      delete answers[field];
      skipped.push(field);
    } else {
      answers[field] = option;
    }
    run({ ...snapshot, locale, answers, skipped_fields: skipped, edit_field: undefined, show_results: false },
      { choice: option, answeredField: field });
  }

  function submitReply() {
    if (!question || !snapshot || busy.current) return;
    const reply = prepareSearch(draftAnswer);
    if (reply.hasSensitiveDetails) {
      setAnswerWarning(true);
      return;
    }
    if (!reply.phrase) return;
    run({ ...snapshot, locale }, {
      typed: { question_id: question.question_id, text: reply.phrase },
      answeredField: question.field,
    });
  }

  const choices = question?.options.filter((option) => !["unsure", "view_results"].includes(option.id)) ?? [];

  function edit(field?: string) {
    if (snapshot) run({ ...snapshot, locale, edit_field: field });
  }

  const sessionPanel = (
    <section className="rail-session rail-text" aria-label={sessionCopy.section}>
      <label className="flex items-start gap-2">
        <input type="checkbox" checked={historyEnabled} onChange={(event) => {
          historyOn.current = event.target.checked;
          setHistoryEnabled(event.target.checked);
          if (!event.target.checked) clearHistory();
        }} />
        {sessionCopy.enable}
      </label>
      <p className="text-muted">{sessionCopy.temporary}</p>
      {sessionNotice && <p role="status">{sessionCopy.changed}</p>}
      {historyEnabled && <>
        <h2 className="status-label">{sessionCopy.recent}</h2>
        {recent.map((entry) => <div key={entry.query}>
          <p>{entry.query}</p>
          <button type="button" className="control" disabled={Boolean(pending)} onClick={() => resume(entry)}
            aria-label={`${sessionCopy.resume} — ${entry.query}`}>{sessionCopy.resume}</button>
        </div>)}
        <button type="button" className="control" disabled={!recent.length} onClick={clearHistory}>{sessionCopy.clearHistory}</button>
      </>}
      <h2 className="status-label">{sessionCopy.bookmarks}</h2>
      {bookmarks.map((bookmark) => <div key={bookmark.id}>
        <button type="button" className="control" onClick={() => void openBookmark(bookmark)}>{bookmark.name}</button>
        <button type="button" className="control" onClick={() => removeBookmark(bookmark.id)}
          aria-label={`${sessionCopy.remove} — ${bookmark.name}`}>{sessionCopy.remove}</button>
      </div>)}
      {saved && <article aria-live="polite">
        <h3>{saved.bookmark.name}</h3>
        <p className="text-muted">{sessionCopy.savedOnly}</p>
        {saved.error ? <button type="button" className="control" onClick={() => void openBookmark(saved.bookmark)}>{copy.retry}</button>
          : <p>{saved.summary === undefined ? copy.loadingEvidence : saved.summary}</p>}
      </article>}
      <button type="button" className="control" onClick={clearSession}>{sessionCopy.clearSession}</button>
    </section>
  );

  return (
    <div ref={workspace} className="workspace" data-rail-open={railOpen} data-pane-open={paneOpen} lang={locale}>
      <aside id="workspace-rail" className="rail" aria-label={copy.workspace}>
        <div className="rail-header toolbar">
          <div className="brand"><BridgeMark /><span>LAABH</span></div>
          <button type="button" className="icon-button rail-toggle" aria-label={railOpen ? copy.closeRail : copy.openRail}
            aria-controls="rail-content" aria-expanded={railOpen} title={railOpen ? copy.closeRail : copy.openRail}
            onClick={() => setRailOpen(!railOpen)}>
            <PanelLeft size={17} />
          </button>
        </div>
        <div id="rail-content" className="rail-content">
          <button type="button" className="new-search control" onClick={newSearch} title={copy.newSearch}>
            <Plus size={17} /><span className="rail-text">{copy.newSearch}</span>
          </button>
          <div className="rail-section">
            <p className="status-label rail-text">{copy.workspace}</p>
            <button type="button" className="rail-active control" title={copy.guidedSearch} onClick={() => {
              (composer.current ?? stepHeading.current)?.focus();
            }}>
              <Search size={16} /><span className="rail-text">{copy.guidedSearch}</span>
            </button>
          </div>
          {!compact && sessionPanel}
          <div className="dataset">
            <FlaskConical size={17} className="text-accent" />
            <div className="rail-text">
              <p className="dataset-title">{datasetLabel}</p>
              <p className="text-muted">{retrievalLabel}</p>
            </div>
            <span className="compact-data">{datasetLabel}<br />{retrievalLabel}</span>
          </div>
        </div>
      </aside>

      <dialog ref={navDialog} id="mobile-navigation" className="mobile-dialog navigation-drawer"
        aria-labelledby="navigation-heading" onCancel={(event) => {
          event.preventDefault();
          closeModal(navDialog.current);
        }}>
        <div className="toolbar">
          <h2 id="navigation-heading" className="font-semibold" tabIndex={-1} data-dialog-focus>{copy.navigation}</h2>
          <button type="button" className="icon-button ml-auto" aria-label={copy.closeNavigation}
            onClick={() => closeModal(navDialog.current)}><X size={19} /></button>
        </div>
        <nav className="drawer-content" aria-label={copy.navigation}>
          <button type="button" className="new-search control" onClick={newSearch}><Plus size={17} />{copy.newSearch}</button>
          <p className="dataset-title">{datasetLabel}</p>
          <p className="text-muted">{retrievalLabel}</p>
          {compact && sessionPanel}
        </nav>
      </dialog>

      <main className="centre">
        <header className="toolbar centre-header">
          <button type="button" className="control mobile-nav" aria-haspopup="dialog" aria-controls="mobile-navigation"
            onClick={(event) => openModal(navDialog.current, event.currentTarget)}>
            <PanelLeft size={17} />{copy.navigation}
          </button>
          {submitted
            ? <h1 className="workspace-title"><Search size={16} /><span>{copy.guidedSearch}</span></h1>
            : <div className="workspace-title"><Search size={16} /><span>{copy.guidedSearch}</span></div>}
          <div className="header-controls">
            <span id="language-label">{copy.language}</span>
            <label className="language control">
              <Globe2 size={16} />
              <select aria-labelledby="language-label" value={locale} disabled={Boolean(pending)} onChange={(event) => {
                const value = event.target.value as Locale;
                setLocale(value);
              }}>
                {LOCALES.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
              </select>
              <ChevronDown size={13} />
            </label>
            <button ref={desktopResultsToggle} type="button" className="icon-button pane-toggle" title={paneOpen ? copy.closeResults : copy.openResults}
              aria-label={paneOpen ? copy.closeResults : copy.openResults} aria-controls="results-pane"
              aria-expanded={paneOpen}
              onClick={() => setPaneOpen(!paneOpen)}>
              <PanelRight size={17} />
            </button>
          </div>
          <button type="button" className="control mobile-results" aria-haspopup="dialog" aria-controls="results-pane"
            onClick={(event) => showResults(event.currentTarget)}>
            <Files size={17} />{copy.matchesDocuments}
          </button>
        </header>

        <div className="centre-scroll" data-welcome={!submitted}>
          <div className={submitted ? "reading-column session" : "reading-column welcome"}>
            <div className="workflow">
              <div hidden={submitted}>
                <div className="welcome-mark" ref={welcomeMark}><BridgeMark size={34} /></div>
                <h1>{copy.welcome}</h1>
                <p className="intro">{copy.intro}</p>
              </div>

              {failed && (
                <section className="step feedback" role="alert">
                  <TriangleAlert className="text-accent" size={22} aria-hidden="true" />
                  <h2 ref={stepHeading} tabIndex={-1}>{copy.unavailable}</h2>
                  <p>{failures[failed.reason]}</p>
                  <div className="flex flex-wrap gap-2">
                    {failed.reason !== "invalid" && failed.reason !== "changed" &&
                      <button className="control primary" type="button" onClick={() => run({ ...failed.snapshot, locale }, failed.submission)}>{copy.retry}</button>}
                    <button className="control" type="button" onClick={() => {
                      setFailed(null);
                      composer.current?.focus();
                    }}>{strings.editButton}</button>
                  </div>
                </section>
              )}

              <div role="status" className="sr-only">
                {count !== undefined ? countMessage(count) : ""}
              </div>
              {snapshot && response && (
                <details className="search-context" open={!compact}>
                  <summary className="control">{copy.searchContext}</summary>
                  <div className="query-summary">
                    <p className="status-label">{copy.yourSearch}</p>
                    <p>{snapshot.query}</p>
                  </div>
                  <div className="criteria">
                    <div className="text-caption text-muted">
                      {answerEffect ? formatMessage(answerEffect.after === 1 ? controls.effectOne : controls.effect, answerEffect) : countMessage(response.candidate_count)}
                    </div>
                    <h2 className="status-label">{strings.confirmedAnswersLabel}</h2>
                    {Object.keys(snapshot.answers).length === 0 && <p className="text-caption text-muted">{strings.noAnswersYet}</p>}
                    {Object.entries(response.confirmed_answers ?? {}).map(([field, option]) => (
                      <div className="criterion" key={field} data-field={field} data-option-id={option.id}>
                        <div><strong>{strings.fieldLabels[field as keyof typeof strings.fieldLabels] ?? field}</strong><p>{localizedLabel(locale, option.label, option.labels)}</p></div>
                        <button className="control" type="button" disabled={Boolean(pending)}
                          aria-label={`${strings.editButton} ${strings.fieldLabels[field as keyof typeof strings.fieldLabels] ?? field}`}
                          onClick={() => edit(field)}>{strings.editButton}</button>
                      </div>
                    ))}
                  </div>
                </details>
              )}

              <div id="guided-steps" aria-busy={Boolean(pending)} onKeyDown={(event) => {
                if (event.key === "Enter" && event.repeat) event.preventDefault();
              }}>
                {!failed && question && (
                  <section className="step step-in" key={question.question_id} data-question-id={question.question_id}
                    aria-labelledby="active-question" onKeyDown={(event) => {
                      if (pending || event.defaultPrevented || event.repeat || event.nativeEvent.isComposing ||
                          event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
                          !(event.target instanceof HTMLButtonElement) || !/^[1-9]$/.test(event.key)) return;
                      const option = choices[Number(event.key) - 1];
                      if (option) {
                        event.preventDefault();
                        choose(option.id);
                      }
                    }}>
                    <h2 id="active-question" ref={stepHeading} tabIndex={-1}>{localizedLabel(locale, question.label, question.labels)}</h2>
                    {reappeared && <p className="text-caption">{controls.reappeared}</p>}
                    <details className="question-help text-caption text-muted">
                      <summary className="flex items-center gap-2"><CircleHelp size={16} />{controls.why}</summary>
                      <p className="mt-2">{localizedLabel(locale, question.why, question.why_labels)}</p>
                    </details>
                    {response?.clarification && <p role="alert" className="text-caption">{localizedLabel(locale, response.clarification, response.clarification_labels)}</p>}
                    <div className="choices grid gap-2">
                      {choices.map((option, index) => {
                        const selected = question.current_value === option.id;
                        return (
                          <button className="control option" key={option.id} data-option-id={option.id} type="button"
                            aria-pressed={selected} aria-disabled={Boolean(pending)} data-pending={pendingChoice === option.id}
                            aria-keyshortcuts={index < 9 ? String(index + 1) : undefined}
                            onClick={() => choose(option.id)}>
                            {index < 9 && <kbd className="option-key" aria-hidden="true">{index + 1}</kbd>}
                            <span className="option-label">{localizedLabel(locale, option.label, option.labels)}</span>
                            {option.id === question.suggested_option_id && <span className="text-accent">{strings.suggestedBadge}</span>}
                            {selected && <Check className="ml-auto shrink-0" size={18} aria-hidden="true" />}
                          </button>
                        );
                      })}
                    </div>
                    <form className="answer-form" onSubmit={(event) => { event.preventDefault(); submitReply(); }}>
                      <label className="w-full text-caption font-medium" htmlFor="typed-reply">{controls.reply}</label>
                      <input id="typed-reply" ref={replyInput} value={draftAnswer} maxLength={256} autoComplete="off"
                        placeholder={controls.reply} readOnly={Boolean(pending)} onChange={(event) => {
                          setDraftAnswer(event.target.value);
                          setAnswerWarning(false);
                        }}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" && (event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229)) {
                            event.preventDefault();
                          }
                        }} />
                      <button className="control" type="submit" disabled={!draftAnswer.trim() || Boolean(pending)}>
                        {strings.submitAnswerButton}
                      </button>
                      {answerWarning && <p role="alert" className="w-full text-caption text-muted">{copy.privacyWarning}</p>}
                    </form>
                    <div className="question-actions">
                      {snapshot?.edit_field && (
                        <button className="control" type="button" aria-disabled={Boolean(pending)}
                          onClick={() => edit()}>{strings.cancelButton}</button>
                      )}
                      {!snapshot?.edit_field && backField && (
                        <button className="control" type="button" aria-disabled={Boolean(pending)}
                          onClick={() => edit(backField)}><ArrowLeft size={16} />{controls.back}</button>
                      )}
                      {question.options.filter((option) => ["unsure", "view_results"].includes(option.id)).map((option) => (
                        <button className="control" key={option.id} data-option-id={option.id} type="button" aria-disabled={Boolean(pending)}
                          data-pending={pendingChoice === option.id}
                          aria-pressed={option.id === "unsure" ? question.current_value === option.id : undefined}
                          onClick={() => choose(option.id)}>{localizedLabel(locale, option.label, option.labels)}</button>
                      ))}
                    </div>
                  </section>
                )}

                {!pending && !failed && shortlist && (
                  <section className="step step-in">
                    <h2 ref={stepHeading} tabIndex={-1}>{candidates.length ? copy.shortlistReady : copy.noMatches}</h2>
                    <p>{candidates.length ? copy.shortlistHint : copy.noMatchesHint}</p>
                    {backField && <button className="control" type="button" onClick={() => edit(backField)}>
                      <ArrowLeft size={16} />{controls.back}
                    </button>}
                    {candidates.length > 0 && <button className="primary control" type="button"
                      onClick={(event) => showResults(event.currentTarget)}>{copy.matchesDocuments}<ArrowRight size={16} /></button>}
                  </section>
                )}

              </div>

              <div id="search-progress">
                {pending && <p className="loading"><LoaderCircle size={18} className="progress-icon" aria-hidden="true" />{copy.searching}</p>}
              </div>
            </div>

            <div className="composer-dock">
              <form ref={composerForm} className="composer" aria-controls="guided-steps" aria-describedby={pending ? "search-progress" : undefined}
                onSubmit={(event) => { event.preventDefault(); search(); }}>
                <label className="composer-label" htmlFor="search-query">{copy.yourSearch}</label>
                <textarea id="search-query" ref={composer} rows={2} maxLength={1000} autoComplete="off" value={query}
                  onChange={(event) => changeQuery(event.target.value)}
                  placeholder={copy.placeholder}
                  aria-describedby={privacyWarning ? "search-privacy search-warning" : "search-privacy"}
                  onCompositionStart={() => { composing.current = true; }}
                  onCompositionEnd={() => { composing.current = false; }}
                  onKeyDown={(event) => {
                    if (event.key !== "Enter" || event.shiftKey || composing.current ||
                        event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) return;
                    event.preventDefault();
                    if (!event.repeat) event.currentTarget.form?.requestSubmit();
                  }} />
                <p className="px-4 pb-2 text-caption text-muted" id="search-privacy">
                  {copy.privacy}
                </p>
                {privacyWarning && (
                  <div className="mx-4 mb-3 space-y-2">
                    <p id="search-warning" role="alert">{copy.privacyWarning}</p>
                    <button className="control border border-line" type="button" onClick={() => {
                      changeQuery(privacy.phrase);
                      composer.current?.focus();
                    }}>{copy.privacyRemove}</button>
                  </div>
                )}
                <div className="composer-footer">
                  <span>{copy.inputLanguages}</span>
                  <button className="control primary" type="submit" disabled={!query.trim()} aria-disabled={Boolean(pending)}>
                    {strings.searchButton}<ArrowRight size={17} />
                  </button>
                </div>
              </form>

              <details className="mt-3 text-caption text-muted">
                <summary className="w-fit py-2 font-medium">{copy.voiceTitle}</summary>
                <p>{copy.voiceHelp}</p>
              </details>

              {!submitted && (
                <div className="examples">
                  <p className="status-label">{copy.examples}</p>
                  {EXAMPLE_QUERIES.map((example) => (
                    <button className="example control" key={example.query} type="button" onClick={() => {
                      changeQuery(example.query);
                      composer.current?.focus();
                    }}>
                      <span className="example-icon"><GraduationCap size={19} /></span>
                      <span className="example-copy"><strong>{copy[example.id]}</strong><span lang={example.lang}>{example.query}</span></span>
                      <ArrowDownRight size={17} className="ml-auto shrink-0 text-muted" />
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
        <footer className="session-footer"><ShieldCheck size={15} />{copy.privateSession}</footer>
      </main>

      <dialog ref={resultsDialog} id="results-pane" className="mobile-dialog results-pane"
        open={!compact} aria-labelledby="results-heading" inert={!compact && !paneOpen}
        onCancel={(event) => {
          event.preventDefault();
          closeModal(resultsDialog.current);
        }}>
        <div className="toolbar results-header">
          <Files size={17} className="text-muted" />
          <h2 id="results-heading" ref={resultsHeading} tabIndex={-1} data-dialog-focus>{copy.matchesDocuments}</h2>
          {!failed && <span ref={resultCount} className="result-count" aria-label={countMessage(count ?? 0)}>{count ?? 0}</span>}
          <button type="button" className="icon-button ml-auto" aria-label={copy.closeResults} title={copy.closeResults}
            onClick={() => {
              if (compact) {
                closeModal(resultsDialog.current);
              } else {
                setPaneOpen(false);
                requestAnimationFrame(() => desktopResultsToggle.current?.focus());
              }
            }}>{compact ? <X size={19} /> : <PanelRight size={17} />}</button>
        </div>
        <div className="results-scroll">
          <div ref={resultsContent}>
            {shortlist && candidates.length > 0 ? (
              <div className="result-list" key={`${datasetKey(response)}:${snapshot?.query}`}>
                {candidates.map((scheme) => <SchemeCard key={scheme.id} scheme={scheme} locale={locale} answers={snapshot?.answers ?? {}}
                  bookmarkAction={response && datasetKey(response) ? bookmarks.some((item) => item.id === scheme.id)
                    ? { label: sessionCopy.remove, run: () => removeBookmark(scheme.id) }
                    : { label: sessionCopy.save, run: () => setBookmarks((items) =>
                      items.some((item) => item.id === scheme.id) ? items : [...items, { id: scheme.id, name: scheme.name ?? scheme.id }]) }
                    : undefined} />)}
              </div>
            ) : (
              <div className="empty-results">
                <div className="empty-icon"><Files size={24} /></div>
                <h3>{failed ? copy.unavailable : shortlist ? copy.noMatches : copy.noResultsYet}</h3>
                <p>{failed ? failures[failed.reason] : shortlist ? copy.noMatchesHint : question ? copy.waitForAnswers : copy.resultsHint}</p>
              </div>
            )}
          </div>
        </div>
        <div className="results-footer"><FileCheck2 size={15} />{modesInUse?.data_mode === "sample" ? copy.sampleEvidence : datasetLabel}</div>
      </dialog>
    </div>
  );
}
