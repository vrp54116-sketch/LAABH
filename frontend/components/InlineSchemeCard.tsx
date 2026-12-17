"use client";

import { ArrowUpRight, Bookmark as BookmarkIcon, CheckCircle2, ChevronDown, FileCheck2, HelpCircle, XCircle } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";

import { GlassButton } from "@/components/liquid-glass/glass-button";
import { useMessages } from "../lib/i18n";
import { searchApi, type SchemeEvaluation, type SchemeResult } from "../lib/searchApi";
import type { Locale } from "../lib/searchState";
import { officialLink } from "../lib/sessionHistory";
import { decisionLabel } from "./ActionSummary";
import DocumentsChecklist from "./DocumentsChecklist";

interface InlineSchemeCardProps {
  scheme: SchemeResult;
  locale: Locale;
  answers: Record<string, string>;
  bookmarked?: boolean;
  canBookmark?: boolean;
  onToggleBookmark?: () => void;
  onEvaluationLoaded?: (schemeId: string, schemeName: string, evaluation: SchemeEvaluation) => void;
}

export function InlineSchemeCard({
  scheme,
  locale,
  answers,
  bookmarked = false,
  canBookmark = false,
  onToggleBookmark,
  onEvaluationLoaded,
}: InlineSchemeCardProps) {
  const { ui: strings, workspace: copy, session: sessionCopy } = useMessages(locale);
  const sample = scheme.review_status === "sample";
  const pendingReview = scheme.review_status === "pending";
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<Awaited<ReturnType<typeof searchApi.scheme>>["scheme"] | null>(null);
  const [evaluation, setEvaluation] = useState<SchemeEvaluation | null>(null);
  const [failed, setFailed] = useState(false);

  const answersKey = JSON.stringify(answers);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    let cancelled = false;
    setFailed(false);

    Promise.all([
      searchApi.scheme(scheme.id, controller.signal).then(({ scheme: d }) => d),
      searchApi.schemeEvaluation(scheme.id, answers, controller.signal),
    ])
      .then(([d, evalResult]) => {
        if (cancelled || controller.signal.aborted) return;
        setDetail(d);
        setEvaluation(evalResult);
        onEvaluationLoaded?.(scheme.id, scheme.name ?? scheme.id, evalResult);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [open, scheme.id, scheme.name, answersKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const applyUrl = sample ? null : officialLink(detail?.apply_url ?? null);
  const status = (
    {
      criteria_met: "eligible",
      needs_answers: "incomplete",
      manual_review: "needs_verification",
    } as const
  )[scheme.match_state];
  const isWindowExpired = Boolean(
    evaluation?.availability.expired || detail?.window?.status === "closed",
  );

  return (
    <article
      data-scheme-id={scheme.id}
      className="scheme-article rounded-2xl border border-line bg-panel/85 p-5 transition-colors hover:border-line-strong"
    >
      {/* Top status row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-0.5 font-mono text-[11px] font-medium text-accent">
            {strings.statusLabels[status]}
          </span>
          {isWindowExpired && (
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
              {copy.windowExpired}
            </span>
          )}
        </div>

        {canBookmark && onToggleBookmark && (
          <GlassButton
            type="button"
            size="sm"
            material={bookmarked ? "tinted" : "clear"}
            className={bookmarked ? "bg-accent text-accent-ink" : ""}
            icon={<BookmarkIcon size={13} />}
            onClick={onToggleBookmark}
          >
            {bookmarked ? sessionCopy.remove : sessionCopy.save}
          </GlassButton>
        )}
      </div>

      {/* Scheme Title & Summary */}
      <div className="mt-3 space-y-1.5">
        <p className="text-xs text-muted">
          {sample
            ? copy.sampleWording
            : pendingReview
              ? `${copy.sourceWording} · ${copy.pendingRecord}`
              : copy.sourceWording}
        </p>
        <h3 className="text-lg font-semibold leading-snug tracking-tight text-ink">
          {scheme.name ?? scheme.id}
        </h3>
        <p className="text-sm leading-relaxed text-muted">
          {copy.appGuidance} ·{" "}
          {scheme.match_state === "criteria_met"
            ? copy.criteriaMetGuide
            : scheme.match_state === "needs_answers"
              ? copy.needsAnswersGuide
              : copy.manualReviewGuide}
        </p>
        {sample && <p className="text-xs text-faint">{copy.sampleDisclaimer}</p>}
        {pendingReview && <p className="text-xs text-faint">{copy.pendingNotice}</p>}
      </div>

      {/* Actions row: Expandable Supporting Info & Official Link */}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <GlassButton
          type="button"
          size="sm"
          aria-expanded={open}
          icon={<FileCheck2 size={14} />}
          onClick={() => setOpen((prev) => !prev)}
        >
          <span>
            {copy.searchDetails} · {sample ? copy.sampleEvidence : copy.officialEvidence}
          </span>
          <ChevronDown
            size={14}
            className={`transition-transform duration-200 ${open ? "rotate-180" : ""}`}
          />
        </GlassButton>

        {applyUrl && !sample && (
          <GlassButton
            asChild
            size="sm"
            material="tinted"
            className="bg-accent text-accent-ink"
          >
            <a href={applyUrl} target="_blank" rel="noreferrer">
              {copy.application}
              <ArrowUpRight size={14} />
            </a>
          </GlassButton>
        )}
      </div>

      {/* Expandable Supporting Information */}
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <div className="mt-4 space-y-4 border-t border-line pt-4">
              {failed && (
                <p role="status" className="text-sm text-muted">
                  {copy.evidenceUnavailable}
                </p>
              )}
              {!failed && detail === null && evaluation === null && (
                <p role="status" className="text-sm text-muted">
                  {copy.loadingEvidence}
                </p>
              )}

              {detail?.summary && (
                <p className="text-sm leading-relaxed text-ink">{detail.summary}</p>
              )}

              {detail?.window && (
                <p className="text-xs text-muted">
                  {copy.window} ·{" "}
                  <span className="font-medium text-ink">
                    {strings.windowLabels[detail.window.status as keyof typeof strings.windowLabels] ??
                      detail.window.status}
                  </span>
                </p>
              )}

              {detail && detail.benefits.length > 0 && (
                <div className="space-y-2 rounded-xl border border-line bg-raised/50 p-3.5">
                  {detail.benefits.map((benefit, index) => (
                    <div key={index} className="text-sm">
                      <span className="font-semibold text-ink">{benefit.label}</span>
                      {benefit.amount_inr !== null && (
                        <span className="font-mono text-accent">
                          {" "}
                          · ₹{benefit.amount_inr.toLocaleString("en-IN")}
                        </span>
                      )}
                      {benefit.period && (
                        <span className="text-muted"> · {benefit.period}</span>
                      )}
                      {benefit.conditions && (
                        <p className="mt-0.5 text-xs text-muted">{benefit.conditions}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {evaluation && (
                <div className="space-y-3 border-t border-line pt-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h4 className="text-xs font-medium uppercase tracking-wider text-muted">
                      {copy.eligibility} · {copy.appGuidance}
                    </h4>
                    <span className="text-sm font-semibold text-ink">
                      {decisionLabel(evaluation.decision, copy)}
                    </span>
                  </div>
                  <p className="text-xs text-muted">{copy.eligibilityNote}</p>

                  {evaluation.conditions.length > 0 && (
                    <div className="grid gap-2">
                      {evaluation.conditions.map((condition, index) => (
                        <div
                          key={`${condition.rule_id}:${condition.field}:${index}`}
                          className="flex items-start gap-2.5 rounded-xl border border-line bg-raised/40 p-3"
                        >
                          {condition.status === "pass" ? (
                            <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                          ) : condition.status === "fail" ? (
                            <XCircle size={16} className="mt-0.5 shrink-0 text-rose-600 dark:text-rose-400" />
                          ) : (
                            <HelpCircle size={16} className="mt-0.5 shrink-0 text-muted" />
                          )}
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-2">
                              <p className="text-xs font-medium text-ink">
                                {strings.fieldLabels[
                                  condition.field as keyof typeof strings.fieldLabels
                                ] ?? condition.field}
                              </p>
                              <span className="text-[11px] text-muted">
                                {condition.status === "pass"
                                  ? copy.conditionPass
                                  : condition.status === "fail"
                                    ? copy.conditionFail
                                    : copy.conditionUnknown}
                              </span>
                            </div>
                            <p className="mt-0.5 text-xs leading-relaxed text-muted" lang="en">
                              {condition.reason}
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {evaluation.official_references.length > 0 && (
                    <div className="space-y-2 border-t border-line pt-3">
                      <h4 className="text-xs font-medium uppercase tracking-wider text-muted">
                        {sample ? copy.sampleEvidence : copy.officialEvidence}
                      </h4>
                      <div className="space-y-2">
                        {evaluation.official_references.map((item) => {
                          const link = sample ? null : officialLink(item.url);
                          return (
                            <div
                              key={item.evidence_id}
                              className="rounded-xl border border-line bg-raised/30 p-3 text-xs leading-relaxed"
                            >
                              <p className="text-ink">{item.fact}</p>
                              {link ? (
                                <a
                                  className="mt-1.5 inline-flex items-center gap-1 font-medium text-accent underline underline-offset-4 hover:text-accent-hover"
                                  href={link}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  {item.locator || copy.officialEvidence}
                                  <ArrowUpRight size={13} />
                                </a>
                              ) : (
                                <p className="mt-1 text-muted">{item.locator}</p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {scheme.evidence.length === 0 &&
                (evaluation === null || evaluation.official_references.length === 0) && (
                  <p className="text-xs text-muted">{copy.noEvidence}</p>
                )}

              {(evaluation === null || evaluation.official_references.length === 0) &&
                scheme.evidence.map((item) => {
                  const link = sample ? null : officialLink(item.source_url);
                  return (
                    <div key={item.id} className="rounded-xl border border-line bg-raised/30 p-3 text-xs">
                      <p className="text-ink">{item.fact}</p>
                      {link ? (
                        <a
                          className="mt-1.5 inline-flex items-center gap-1 font-medium text-accent underline underline-offset-4"
                          href={link}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {item.locator || copy.officialEvidence}
                          <ArrowUpRight size={13} />
                        </a>
                      ) : (
                        <p className="mt-1 text-muted">{item.locator}</p>
                      )}
                    </div>
                  );
                })}

              {evaluation && (
                <DocumentsChecklist sample={sample} evaluation={evaluation} locale={locale} />
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </article>
  );
}
