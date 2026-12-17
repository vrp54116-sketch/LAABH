"use client";

import {
  ArrowLeft,
  Check,
  CircleHelp,
  Globe2,
  GraduationCap,
  LoaderCircle,
  Moon,
  PanelLeft,
  ShieldCheck,
  Sparkles,
  Sun,
  TriangleAlert,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { GlassButton } from "@/components/liquid-glass/glass-button";
import {
  GlassDropdownMenu,
  GlassDropdownMenuContent,
  GlassDropdownMenuItem,
  GlassDropdownMenuTrigger,
} from "@/components/liquid-glass/glass-dropdown-menu";
import { GlassInput } from "@/components/liquid-glass/glass-input";
import {
  EXAMPLE_QUERIES,
  formatMessage,
  localizedLabel,
  MessagesContext,
  useMessages,
  type Messages,
} from "../lib/i18n";
import {
  ApiError,
  searchApi,
  SearchRequests,
  unavailableReason,
  type SchemeEvaluation,
  type SearchFailure,
  type SearchModes,
  type SearchResponse,
  type SearchSnapshot,
  type TypedReply,
} from "../lib/searchApi";
import { prepareSearch } from "../lib/searchPrivacy";
import type { Locale } from "../lib/searchState";
import {
  datasetKey,
  rememberSearch,
  type Bookmark,
  type RecentSearch,
} from "../lib/sessionHistory";
import { useTheme } from "../lib/theme";
import { AmbientBackdrop } from "./AmbientBackdrop";
import { BridgeMark } from "./BridgeMark";
import { Composer, type SessionAttachment } from "./Composer";
import { LOCALES, Sidebar, type ActiveChecklistSummary } from "./Sidebar";
import { StructuredAnswerView } from "./StructuredAnswerView";

type Submission = {
  choice?: string;
  typed?: TypedReply;
  answeredField?: string;
  newQuery?: boolean;
};

export default function GuidedSearch({
  messages,
}: {
  messages: Partial<Record<Locale, Messages>>;
}) {
  return (
    <MessagesContext.Provider value={messages}>
      <SearchWorkspace />
    </MessagesContext.Provider>
  );
}

const compactLayout = "(width < 64rem)";

function SearchWorkspace() {
  const [requests] = useState(() => new SearchRequests());
  const [locale, setLocale] = useState<Locale>("en");
  const [result, setResult] = useState<{
    response: SearchResponse;
    snapshot: SearchSnapshot;
  } | null>(null);
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState<SearchSnapshot | null>(null);
  const [failed, setFailed] = useState<{
    snapshot: SearchSnapshot;
    submission: Submission;
    reason: SearchFailure;
  } | null>(null);
  const [draftAnswer, setDraftAnswer] = useState("");
  const [answerWarning, setAnswerWarning] = useState(false);
  const [pendingChoice, setPendingChoice] = useState<string>();
  const [answerEffect, setAnswerEffect] = useState<{
    before: number;
    after: number;
  }>();
  const [reappeared, setReappeared] = useState(false);
  const [fieldHistory, setFieldHistory] = useState<string[]>([]);
  const busy = useRef(false);
  const seenQuestions = useRef(new Set<string>());
  const corrected = useRef(false);
  const [privacyWarning, setPrivacyWarning] = useState(false);
  const [compact, setCompact] = useState(false);
  const [railOpen, setRailOpen] = useState(true);
  const [modes, setModes] = useState<SearchModes | null>(null);
  const [historyEnabled, setHistoryEnabled] = useState(false);
  const historyOn = useRef(false);
  const historyVersion = useRef(0);
  const datasetVersion = useRef(0);
  const [recent, setRecent] = useState<RecentSearch[]>([]);
  const [bookmarks, setBookmarks] = useState<Bookmark[]>([]);
  const bookmarkRequest = useRef<AbortController | null>(null);
  const [saved, setSaved] = useState<{
    bookmark: Bookmark;
    summary?: string | null;
    error?: boolean;
  } | null>(null);
  const [sessionNotice, setSessionNotice] = useState(false);
  const [attachments, setAttachments] = useState<SessionAttachment[]>([]);
  const [activeChecklists, setActiveChecklists] = useState<
    Record<string, ActiveChecklistSummary>
  >({});
  const [whyOpen, setWhyOpen] = useState(false);

  const currentDataset = useRef<string | null>(null);
  const composing = useRef(false);
  const composer = useRef<HTMLTextAreaElement>(null);
  const stepHeading = useRef<HTMLHeadingElement>(null);
  const replyInput = useRef<HTMLInputElement>(null);
  const focusNextStep = useRef<"heading" | "reply" | null>(null);
  const feedEndRef = useRef<HTMLDivElement>(null);

  const { resolved, setTheme } = useTheme();
  const {
    ui: strings,
    workspace: copy,
    controls,
    session: sessionCopy,
    failures,
  } = useMessages(locale);

  const response = result?.response;
  const snapshot = result?.snapshot;
  const modesInUse = modes;
  const question = response?.question;
  const backField = fieldHistory.findLast(
    (field) =>
      field !== question?.field &&
      (snapshot?.answers[field] || snapshot?.skipped_fields.includes(field)),
  );
  const candidates = response?.results ?? [];
  const shortlist = Boolean(response && !question && !failed);
  const submitted = Boolean(snapshot || pending || failed);
  const privacy = prepareSearch(query);
  const countMessage = (count: number) =>
    formatMessage(count === 1 ? controls.countOne : controls.count, { count });
  const datasetLabel =
    modesInUse?.data_mode === "sample"
      ? copy.sampleData
      : modesInUse
        ? copy.officialData
        : copy.dataUnknown;
  const retrievalLabel =
    modesInUse?.search_mode === "param2"
      ? copy.paramRetrieval
      : modesInUse
        ? copy.keywordRetrieval
        : copy.retrievalUnknown;
  const count = response?.candidate_count;

  useLayoutEffect(() => {
    const media = window.matchMedia(compactLayout);
    function updateLayout() {
      setCompact(media.matches);
      if (media.matches) {
        setRailOpen(false);
      } else {
        setRailOpen(true);
      }
    }
    updateLayout();
    media.addEventListener("change", updateLayout);
    return () => media.removeEventListener("change", updateLayout);
  }, []);

  function updateDataset(next: SearchModes) {
    datasetVersion.current += 1;
    const key = datasetKey(next);
    if (currentDataset.current && currentDataset.current !== key) {
      setRecent([]);
      setBookmarks([]);
      setActiveChecklists({});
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
      searchApi
        .health(signal)
        .then((health) => {
          if (
            !signal.aborted &&
            !busy.current &&
            version === datasetVersion.current
          ) {
            updateDataset(health);
          }
        })
        .catch(() => {});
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
    if (document.activeElement === document.body) {
      (target ?? stepHeading.current)?.focus();
    }
  }, [pending, result, failed]);

  // Reset whyOpen whenever active question changes
  useEffect(() => {
    setWhyOpen(false);
  }, [question?.question_id]);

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
    requests.cancel();
    busy.current = false;
    setPending(null);
    setPendingChoice(undefined);
    setResult(null);
    setActiveChecklists({});
    setAttachments([]);
    changeQuery("");
    resetQuestionHistory();
    focusNextStep.current = null;
    requestAnimationFrame(() => composer.current?.focus());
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
      if (
        datasetKey({ ...detail, search_mode: modes?.search_mode ?? "local" }) !==
        currentDataset.current
      ) {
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
    run(
      { ...entry, locale, catalogue_fingerprint: modes.catalogue_fingerprint },
      { newQuery: true },
    );
  }

  function run(next: SearchSnapshot, submission: Submission = {}) {
    if (busy.current) return;
    const historyAtSubmission = historyVersion.current;
    busy.current = true;

    function finish(failure?: SearchFailure) {
      busy.current = false;
      setFailed(
        failure ? { snapshot: next, submission, reason: failure } : null,
      );
      setPending(null);
      setPendingChoice(undefined);
      focusNextStep.current =
        submission.typed && !failure ? "reply" : "heading";
    }

    void requests.run(
      next,
      {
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
          const applied = Boolean(
            submission.answeredField && !reply.clarification,
          );
          const current: SearchSnapshot = {
            ...next,
            catalogue_fingerprint: reply.catalogue_fingerprint ?? undefined,
            answers: Object.fromEntries(
              Object.entries(reply.confirmed_answers ?? {}).map(
                ([field, option]) => [field, option.id],
              ),
            ),
            skipped_fields: reply.skipped_fields ?? [],
            edit_field: applied ? undefined : next.edit_field,
            show_results:
              applied && submission.typed ? false : next.show_results,
          };
          if (applied && submission.answeredField) {
            const field = submission.answeredField;
            setFieldHistory((history) => [
              ...history.filter((previous) => previous !== field),
              field,
            ]);
            if (
              snapshot?.edit_field &&
              (snapshot.answers[field] !== current.answers[field] ||
                snapshot.skipped_fields.includes(field) !==
                  current.skipped_fields.includes(field))
            ) {
              corrected.current = true;
            }
            if (response)
              setAnswerEffect({
                before: response.candidate_count,
                after: reply.candidate_count,
              });
          }
          const nextId = reply.question?.question_id;
          if (
            submission.newQuery ||
            nextId !== question?.question_id ||
            applied ||
            next.edit_field !== snapshot?.edit_field
          ) {
            setDraftAnswer("");
            setAnswerWarning(false);
          }
          if (nextId !== question?.question_id || submission.newQuery) {
            setReappeared(
              Boolean(
                nextId &&
                  !current.edit_field &&
                  corrected.current &&
                  seenQuestions.current.has(nextId),
              ),
            );
          }
          if (nextId) seenQuestions.current.add(nextId);
          setResult({ response: reply, snapshot: current });
          if (
            historyOn.current &&
            historyVersion.current === historyAtSubmission &&
            datasetKey(reply)
          ) {
            setRecent((items) => rememberSearch(items, current));
          }
          finish();
        },
        failure: finish,
      },
      submission.typed,
    );
  }

  function search() {
    if (composing.current || busy.current) return;
    if (privacy.hasSensitiveDetails) {
      setPrivacyWarning(true);
      return;
    }
    if (!query.trim()) return;
    run(
      { query, locale, answers: {}, skipped_fields: [], show_results: false },
      { newQuery: true },
    );
  }

  function choose(option: string) {
    if (
      !question ||
      !snapshot ||
      !question.options.some((choice) => choice.id === option)
    )
      return;
    if (option === "view_results") {
      run(
        { ...snapshot, locale, edit_field: undefined, show_results: true },
        { choice: option },
      );
      return;
    }
    const field = question.field;
    const answers = { ...snapshot.answers };
    const skipped = snapshot.skipped_fields.filter(
      (previous) => previous !== field,
    );
    if (option === "unsure") {
      delete answers[field];
      skipped.push(field);
    } else {
      answers[field] = option;
    }
    run(
      {
        ...snapshot,
        locale,
        answers,
        skipped_fields: skipped,
        edit_field: undefined,
        show_results: false,
      },
      { choice: option, answeredField: field },
    );
  }

  function submitReply() {
    if (!question || !snapshot || busy.current) return;
    const reply = prepareSearch(draftAnswer);
    if (reply.hasSensitiveDetails) {
      setAnswerWarning(true);
      return;
    }
    if (!reply.phrase) return;
    run(
      { ...snapshot, locale },
      {
        typed: { question_id: question.question_id, text: reply.phrase },
        answeredField: question.field,
      },
    );
  }

  const choices =
    question?.options.filter(
      (option) => !["unsure", "view_results"].includes(option.id),
    ) ?? [];

  function edit(field?: string) {
    if (snapshot) run({ ...snapshot, locale, edit_field: field });
  }

  const handleEvaluationLoaded = useCallback(
    (schemeId: string, schemeName: string, evaluation: SchemeEvaluation) => {
      setActiveChecklists((prev) => ({
        ...prev,
        [schemeId]: { schemeId, schemeName, evaluation },
      }));
    },
    [],
  );

  return (
    <div
      className="relative flex h-dvh w-full overflow-hidden text-ink"
      lang={locale}
    >
      <AmbientBackdrop />

      {/* Collapsible Left Navigation Sidebar */}
      <Sidebar
        open={railOpen}
        compact={compact}
        onClose={() => setRailOpen(false)}
        locale={locale}
        onLocaleChange={setLocale}
        pending={Boolean(pending)}
        onNewSearch={newSearch}
        historyEnabled={historyEnabled}
        onToggleHistory={(enabled) => {
          historyOn.current = enabled;
          setHistoryEnabled(enabled);
          if (!enabled) clearHistory();
        }}
        recent={recent}
        onResumeSearch={resume}
        onClearHistory={clearHistory}
        bookmarks={bookmarks}
        onOpenBookmark={openBookmark}
        onRemoveBookmark={removeBookmark}
        savedDetail={saved}
        onCloseSavedDetail={() => setSaved(null)}
        sessionNotice={sessionNotice}
        onClearSession={clearSession}
        datasetLabel={datasetLabel}
        retrievalLabel={retrievalLabel}
        activeChecklists={Object.values(activeChecklists)}
      />

      {/* Main Central Workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Minimal Top Navigation (40px md control height, 8px+ gaps) */}
        <header className="flex h-14 shrink-0 items-center justify-between gap-2 px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            {(!railOpen || compact) && (
              <GlassButton
                size="md"
                className="w-10 !px-0"
                aria-label={copy.openRail}
                title={copy.openRail}
                onClick={() => setRailOpen(true)}
              >
                <PanelLeft size={17} />
              </GlassButton>
            )}
            {(!railOpen || compact) && (
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold tracking-[0.14em] text-ink">
                  LAABH
                </span>
              </div>
            )}
            {modesInUse && (
              <span
                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                  modesInUse.data_mode === "sample"
                    ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                    : "border-accent-border bg-accent-soft text-accent"
                }`}
              >
                {modesInUse.data_mode === "sample" ? "Sample" : "Live"}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <GlassDropdownMenu key={`header-lang-${resolved}`}>
              <GlassDropdownMenuTrigger
                aria-label={copy.language}
                className="h-10 gap-1.5 px-3.5 text-xs font-medium"
              >
                <Globe2 size={15} />
                <span className="hidden sm:inline">
                  {LOCALES.find((l) => l.id === locale)?.label ?? "English"}
                </span>
              </GlassDropdownMenuTrigger>
              <GlassDropdownMenuContent>
                {LOCALES.map((loc) => (
                  <GlassDropdownMenuItem
                    key={loc.id}
                    disabled={Boolean(pending)}
                    onSelect={() => setLocale(loc.id)}
                  >
                    <span className="flex w-full items-center justify-between gap-3">
                      <span>{loc.label}</span>
                      {locale === loc.id && <Check size={14} className="text-accent" />}
                    </span>
                  </GlassDropdownMenuItem>
                ))}
              </GlassDropdownMenuContent>
            </GlassDropdownMenu>

            <GlassButton
              key={`header-theme-${resolved}`}
              size="md"
              className="w-10 !px-0"
              aria-label={
                resolved === "dark" ? sessionCopy.themeLight : sessionCopy.themeDark
              }
              title={
                resolved === "dark" ? sessionCopy.themeLight : sessionCopy.themeDark
              }
              onClick={() => setTheme(resolved === "dark" ? "light" : "dark")}
            >
              {resolved === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </GlassButton>
          </div>
        </header>

        {/* Central Guided-Search Workspace */}
        {!submitted ? (
          /* Initial Welcome Screen */
          <main className="laabh-scroll flex flex-1 flex-col items-center justify-center overflow-y-auto px-4 py-8 sm:px-6">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              className="flex w-full max-w-[780px] flex-col items-center text-center"
            >
              <div className="mb-5 grid size-14 place-items-center rounded-2xl border border-line bg-panel/80 text-accent shadow-sm backdrop-blur-md">
                <BridgeMark size={28} />
              </div>

              <h1 className="max-w-xl text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
                {copy.welcome}
              </h1>
              <p className="mt-2.5 max-w-lg text-sm leading-relaxed text-muted sm:text-base">
                {copy.intro}
              </p>

              <div className="mt-8 w-full text-left">
                <Composer
                  locale={locale}
                  query={query}
                  onQueryChange={changeQuery}
                  onSubmit={search}
                  pending={Boolean(pending)}
                  submitted={false}
                  privacyWarning={privacyWarning}
                  sanitizedPhrase={privacy.phrase}
                  onApplySanitized={changeQuery}
                  textareaRef={composer}
                  attachments={attachments}
                  onAddAttachments={(files) =>
                    setAttachments((prev) => [...prev, ...files])
                  }
                  onUpdateAttachment={(id, patch) =>
                    setAttachments((prev) =>
                      prev.map((item) => (item.id === id ? { ...item, ...patch } : item)),
                    )
                  }
                  onRemoveAttachment={(id) =>
                    setAttachments((prev) => prev.filter((f) => f.id !== id))
                  }
                />
              </div>

              {/* Understated example searches */}
              <div className="mt-8 w-full max-w-[680px]">
                <p className="mb-3 text-xs font-medium uppercase tracking-wider text-faint">
                  {modesInUse?.data_mode === "sample"
                    ? copy.examples
                    : copy.examplesReal}
                </p>
                <div className="grid gap-2 sm:grid-cols-3">
                  {EXAMPLE_QUERIES.map((example) => {
                    const exampleTitle =
                      example.id === "exampleNone" &&
                      modesInUse?.data_mode !== "sample"
                        ? copy.exampleNoneReal
                        : copy[example.id];
                    return (
                      <button
                        key={example.query}
                        type="button"
                        onClick={() => {
                          changeQuery(example.query);
                          composer.current?.focus();
                        }}
                        className="group flex flex-col items-start gap-1.5 rounded-2xl border border-line bg-panel/60 p-3.5 text-left transition-all hover:border-accent-border hover:bg-panel"
                      >
                        <span className="flex items-center gap-1.5 text-xs font-medium text-ink group-hover:text-accent">
                          <GraduationCap size={14} className="text-accent" />
                          {exampleTitle}
                        </span>
                        <span
                          lang={example.lang}
                          className="line-clamp-2 text-xs leading-relaxed text-muted"
                        >
                          {example.query}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </motion.div>
          </main>
        ) : (
          /* Active Search Conversation & Inline Results */
          <main className="flex min-h-0 flex-1 flex-col">
            <div className="laabh-scroll flex-1 overflow-y-auto px-4 pt-3 pb-6 sm:px-6">
              <div
                id="guided-steps"
                aria-busy={Boolean(pending)}
                className="mx-auto w-full max-w-[780px] space-y-6"
                onKeyDown={(event) => {
                  if (event.key === "Enter" && event.repeat)
                    event.preventDefault();
                }}
              >
                <div role="status" className="sr-only">
                  {count !== undefined ? countMessage(count) : ""}
                </div>

                {/* User Query & Confirmed Criteria */}
                {snapshot && response && (
                  <motion.section
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.22 }}
                    className="space-y-3"
                  >
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl rounded-br-md border border-line bg-panel/90 px-4 py-3 text-sm leading-relaxed text-ink shadow-xs">
                        <p className="mb-0.5 text-[11px] font-medium uppercase tracking-wider text-muted">
                          {copy.yourSearch}
                        </p>
                        <p>{snapshot.query}</p>
                      </div>
                    </div>

                    {/* Confirmed Answers Bar */}
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-line bg-panel/50 px-4 py-2.5 text-xs">
                      <span className="font-medium text-muted">
                        {answerEffect
                          ? formatMessage(
                              answerEffect.after === 1
                                ? controls.effectOne
                                : controls.effect,
                              answerEffect,
                            )
                          : countMessage(response.candidate_count)}
                      </span>
                      {Object.keys(response.confirmed_answers ?? {}).length >
                        0 && (
                        <div className="flex flex-wrap items-center gap-1.5">
                          {Object.entries(response.confirmed_answers ?? {}).map(
                            ([field, option]) => (
                              <button
                                key={field}
                                type="button"
                                disabled={Boolean(pending)}
                                onClick={() => edit(field)}
                                aria-label={`${strings.editButton} ${
                                  strings.fieldLabels[
                                    field as keyof typeof strings.fieldLabels
                                  ] ?? field
                                }`}
                                className="inline-flex items-center gap-1.5 rounded-full border border-line bg-raised/80 px-2.5 py-1 text-xs text-ink transition-colors hover:border-accent-border hover:text-accent disabled:opacity-50"
                              >
                                <span className="text-muted">
                                  {strings.fieldLabels[
                                    field as keyof typeof strings.fieldLabels
                                  ] ?? field}
                                  :
                                </span>
                                <span className="font-medium">
                                  {localizedLabel(
                                    locale,
                                    option.label,
                                    option.labels,
                                  )}
                                </span>
                              </button>
                            ),
                          )}
                        </div>
                      )}
                    </div>
                  </motion.section>
                )}

                {/* Failure / Unavailable State */}
                {failed && (
                  <motion.section
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    role="alert"
                    className="space-y-3 rounded-2xl border border-accent-border bg-accent-soft p-5"
                  >
                    <div className="flex items-center gap-2.5">
                      <TriangleAlert
                        className="shrink-0 text-accent"
                        size={20}
                        aria-hidden="true"
                      />
                      <h2
                        ref={stepHeading}
                        tabIndex={-1}
                        className="text-base font-semibold text-ink outline-none"
                      >
                        {copy.unavailable}
                      </h2>
                    </div>
                    <p className="text-sm text-muted">
                      {failures[failed.reason]}
                    </p>
                    <div className="flex flex-wrap gap-2 pt-1">
                      {failed.reason !== "invalid" &&
                        failed.reason !== "changed" && (
                          <GlassButton
                            material="tinted"
                            size="sm"
                            className="bg-accent text-accent-ink"
                            onClick={() =>
                              run(
                                { ...failed.snapshot, locale },
                                failed.submission,
                              )
                            }
                          >
                            {copy.retry}
                          </GlassButton>
                        )}
                      <GlassButton
                        size="sm"
                        onClick={() => {
                          setFailed(null);
                          composer.current?.focus();
                        }}
                      >
                        {strings.editButton}
                      </GlassButton>
                    </div>
                  </motion.section>
                )}

                {/* Clarifying Question Step */}
                <AnimatePresence mode="wait">
                  {!failed && question && (
                    <motion.section
                      key={question.question_id}
                      data-question-id={question.question_id}
                      aria-labelledby="active-question"
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -6 }}
                      transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                      onKeyDown={(event) => {
                        if (
                          pending ||
                          event.defaultPrevented ||
                          event.repeat ||
                          event.nativeEvent.isComposing ||
                          event.altKey ||
                          event.ctrlKey ||
                          event.metaKey ||
                          event.shiftKey ||
                          !(event.target instanceof HTMLButtonElement) ||
                          !/^[1-9]$/.test(event.key)
                        )
                          return;
                        const option = choices[Number(event.key) - 1];
                        if (option) {
                          event.preventDefault();
                          choose(option.id);
                        }
                      }}
                      className="space-y-4 rounded-2xl border border-line bg-panel/75 p-5 sm:p-6"
                    >
                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-accent">
                          <Sparkles size={13} />
                          <span>{copy.clarification}</span>
                        </div>
                        <h2
                          id="active-question"
                          ref={stepHeading}
                          tabIndex={-1}
                          className="text-xl font-semibold leading-snug text-ink outline-none sm:text-2xl"
                        >
                          {localizedLabel(
                            locale,
                            question.label,
                            question.labels,
                          )}
                        </h2>
                        {reappeared && (
                          <p className="text-xs text-accent">
                            {controls.reappeared}
                          </p>
                        )}
                      </div>

                      {/* Expandable Why this question? */}
                      <div>
                        <button
                          type="button"
                          onClick={() => setWhyOpen((prev) => !prev)}
                          aria-expanded={whyOpen}
                          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted transition-colors hover:text-ink"
                        >
                          <CircleHelp size={14} />
                          <span>{controls.why}</span>
                        </button>
                        <AnimatePresence initial={false}>
                          {whyOpen && (
                            <motion.p
                              initial={{ opacity: 0, height: 0 }}
                              animate={{ opacity: 1, height: "auto" }}
                              exit={{ opacity: 0, height: 0 }}
                              transition={{ duration: 0.18 }}
                              className="mt-2 overflow-hidden text-xs leading-relaxed text-muted"
                            >
                              {localizedLabel(
                                locale,
                                question.why,
                                question.why_labels,
                              )}
                            </motion.p>
                          )}
                        </AnimatePresence>
                      </div>

                      {response?.clarification && (
                        <p
                          role="alert"
                          className="rounded-xl border border-accent-border bg-accent-soft px-3.5 py-2 text-xs text-ink"
                        >
                          {localizedLabel(
                            locale,
                            response.clarification,
                            response.clarification_labels,
                          )}
                        </p>
                      )}

                      {/* Question Choices with Liquid Glass Buttons */}
                      <div className="choices flex flex-wrap gap-2.5">
                        {choices.map((option, index) => {
                          const selected = question.current_value === option.id;
                          return (
                            <GlassButton
                              key={option.id}
                              type="button"
                              size="md"
                              material={selected ? "tinted" : "clear"}
                              data-option-id={option.id}
                              data-pending={pendingChoice === option.id}
                              aria-pressed={selected}
                              aria-disabled={Boolean(pending)}
                              aria-keyshortcuts={
                                index < 9 ? String(index + 1) : undefined
                              }
                              onClick={() => choose(option.id)}
                              className={`justify-start text-left ${
                                selected ? "bg-accent text-accent-ink" : ""
                              }`}
                            >
                              {index < 9 && (
                                <kbd
                                  aria-hidden="true"
                                  className={`grid size-5 shrink-0 place-items-center rounded-md border text-[11px] font-mono ${
                                    selected
                                      ? "border-accent-ink/30 text-accent-ink"
                                      : "border-line text-muted"
                                  }`}
                                >
                                  {index + 1}
                                </kbd>
                              )}
                              <span>
                                {localizedLabel(
                                  locale,
                                  option.label,
                                  option.labels,
                                )}
                              </span>
                              {option.id === question.suggested_option_id && (
                                <span
                                  className={`text-[11px] font-medium ${
                                    selected ? "text-accent-ink/90" : "text-accent"
                                  }`}
                                >
                                  · {strings.suggestedBadge}
                                </span>
                              )}
                              {selected && (
                                <Check
                                  size={15}
                                  className="ml-1 shrink-0"
                                  aria-hidden="true"
                                />
                              )}
                            </GlassButton>
                          );
                        })}
                      </div>

                      {/* Inline Typed Reply */}
                      <form
                        className="flex flex-wrap items-center gap-2 pt-1"
                        onSubmit={(event) => {
                          event.preventDefault();
                          submitReply();
                        }}
                      >
                        <label className="sr-only" htmlFor="typed-reply">
                          {controls.reply}
                        </label>
                        <div className="min-w-[200px] flex-1">
                          <GlassInput
                            id="typed-reply"
                            ref={replyInput}
                            value={draftAnswer}
                            maxLength={256}
                            autoComplete="off"
                            placeholder={controls.reply}
                            readOnly={Boolean(pending)}
                            onChange={(event) => {
                              setDraftAnswer(event.target.value);
                              setAnswerWarning(false);
                            }}
                            onKeyDown={(event) => {
                              if (
                                event.key === "Enter" &&
                                (event.nativeEvent.isComposing ||
                                  event.nativeEvent.keyCode === 229)
                              ) {
                                event.preventDefault();
                              }
                            }}
                          />
                        </div>
                        <GlassButton
                          type="submit"
                          size="md"
                          disabled={!draftAnswer.trim() || Boolean(pending)}
                        >
                          {strings.submitAnswerButton}
                        </GlassButton>
                        {answerWarning && (
                          <p
                            role="alert"
                            className="w-full text-xs text-accent"
                          >
                            {copy.privacyWarning}
                          </p>
                        )}
                      </form>

                      {/* Question Navigation Actions */}
                      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
                        {snapshot?.edit_field && (
                          <GlassButton
                            type="button"
                            size="sm"
                            aria-disabled={Boolean(pending)}
                            onClick={() => edit()}
                          >
                            {strings.cancelButton}
                          </GlassButton>
                        )}
                        {!snapshot?.edit_field && backField && (
                          <GlassButton
                            type="button"
                            size="sm"
                            aria-disabled={Boolean(pending)}
                            icon={<ArrowLeft size={14} />}
                            onClick={() => edit(backField)}
                          >
                            {controls.back}
                          </GlassButton>
                        )}
                        {question.options
                          .filter((option) =>
                            ["unsure", "view_results"].includes(option.id),
                          )
                          .map((option) => (
                            <GlassButton
                              key={option.id}
                              type="button"
                              size="sm"
                              data-option-id={option.id}
                              data-pending={pendingChoice === option.id}
                              aria-disabled={Boolean(pending)}
                              aria-pressed={
                                option.id === "unsure"
                                  ? question.current_value === option.id
                                  : undefined
                              }
                              onClick={() => choose(option.id)}
                            >
                              {localizedLabel(
                                locale,
                                option.label,
                                option.labels,
                              )}
                            </GlassButton>
                          ))}
                      </div>
                    </motion.section>
                  )}
                </AnimatePresence>

                {/* Inline Results / Shortlist */}
                {!pending && !failed && shortlist && (
                  <motion.section
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
                    className="space-y-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h2
                          ref={stepHeading}
                          tabIndex={-1}
                          className="text-xl font-semibold tracking-tight text-ink outline-none"
                        >
                          {candidates.length
                            ? copy.shortlistReady
                            : copy.noMatches}
                        </h2>
                        <p className="mt-0.5 text-sm text-muted">
                          {candidates.length
                            ? copy.shortlistHint
                            : copy.noMatchesHint}
                        </p>
                      </div>
                      {backField && (
                        <GlassButton
                          type="button"
                          size="sm"
                          icon={<ArrowLeft size={14} />}
                          onClick={() => edit(backField)}
                        >
                          {controls.back}
                        </GlassButton>
                      )}
                    </div>

                    {candidates.length > 0 && (
                      <div
                        className="space-y-4"
                        key={`${datasetKey(response)}:${snapshot?.query}`}
                      >
                        <StructuredAnswerView
                          query={snapshot?.query ?? query}
                          locale={locale}
                          results={candidates}
                          confirmedAnswers={snapshot?.answers ?? {}}
                          confirmedAnswerLabels={response?.confirmed_answers}
                          attachments={attachments}
                          bookmarks={bookmarks}
                          canBookmark={Boolean(response && datasetKey(response))}
                          onToggleBookmark={(scheme) => {
                            const isBookmarked = bookmarks.some((item) => item.id === scheme.id);
                            if (isBookmarked) {
                              removeBookmark(scheme.id);
                            } else {
                              setBookmarks((items) =>
                                items.some((item) => item.id === scheme.id)
                                  ? items
                                  : [...items, { id: scheme.id, name: scheme.name ?? scheme.id }],
                              );
                            }
                          }}
                        />
                      </div>
                    )}
                  </motion.section>
                )}

                {/* Loading indicator */}
                {pending && (
                  <div
                    id="search-progress"
                    className="flex items-center gap-2.5 rounded-2xl border border-line bg-panel/60 px-4 py-3 text-sm text-muted"
                  >
                    <LoaderCircle
                      size={17}
                      className="animate-spin text-accent"
                      aria-hidden="true"
                    />
                    <span>{copy.searching}</span>
                  </div>
                )}

                <div ref={feedEndRef} />
              </div>
            </div>

            {/* Floating Bottom Composer */}
            <div className="shrink-0 px-4 pt-1 pb-3 sm:px-6 sm:pb-4">
              <div className="mx-auto w-full max-w-[780px]">
                <Composer
                  locale={locale}
                  query={query}
                  onQueryChange={changeQuery}
                  onSubmit={search}
                  pending={Boolean(pending)}
                  submitted={true}
                  privacyWarning={privacyWarning}
                  sanitizedPhrase={privacy.phrase}
                  onApplySanitized={changeQuery}
                  textareaRef={composer}
                  attachments={attachments}
                  onAddAttachments={(files) =>
                    setAttachments((prev) => [...prev, ...files])
                  }
                  onUpdateAttachment={(id, patch) =>
                    setAttachments((prev) =>
                      prev.map((item) => (item.id === id ? { ...item, ...patch } : item)),
                    )
                  }
                  onRemoveAttachment={(id) =>
                    setAttachments((prev) => prev.filter((f) => f.id !== id))
                  }
                />
                <p className="mt-2 flex items-center justify-center gap-1.5 text-[11px] text-faint">
                  <ShieldCheck size={12} />
                  <span>{copy.privateSession}</span>
                </p>
              </div>
            </div>
          </main>
        )}
      </div>
    </div>
  );
}
