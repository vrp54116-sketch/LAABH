"use client";

import { Printer, ShieldCheck } from "lucide-react";
import { useState } from "react";

import { GlassButton } from "@/components/liquid-glass/glass-button";
import { formatMessage, useMessages, type Messages } from "../lib/i18n";
import type { SchemeEvaluation } from "../lib/searchApi";
import type { Locale } from "../lib/searchState";

interface ActionSummaryProps {
  evaluation: SchemeEvaluation;
  sample: boolean;
  locale: Locale;
  heldCount: number;
  totalCount: number;
  readiness: "complete" | "incomplete" | "unknown" | "unlisted";
}

export function decisionLabel(decision: string, copy: Messages["workspace"]) {
  switch (decision) {
    case "Potential match":
      return copy.potentialMatch;
    case "More information needed":
      return copy.moreInfo;
    case "Criterion not met":
      return copy.criterionFailed;
    case "Official review needed":
      return copy.officialReview;
    default:
      return decision;
  }
}

export default function ActionSummary({
  evaluation,
  sample,
  locale,
  heldCount,
  totalCount,
  readiness,
}: ActionSummaryProps) {
  const { ui: strings, workspace: copy } = useMessages(locale);
  const [printing, setPrinting] = useState(false);

  const handlePrint = () => {
    setPrinting(true);
    window.print();
    setPrinting(false);
  };

  return (
    <section className="action-summary space-y-3 border-t border-line pt-4 print:visible">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldCheck size={16} className="text-accent" />
          <h4 className="text-sm font-semibold text-ink">{copy.actionSummary}</h4>
        </div>
        <GlassButton
          type="button"
          size="sm"
          className="w-8 !px-0"
          aria-label={copy.printSummary}
          title={copy.printSummary}
          onClick={handlePrint}
          disabled={printing}
        >
          <Printer size={14} />
        </GlassButton>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-2 print:break-inside-avoid">
        <div className="rounded-xl border border-line bg-panel p-3.5 sm:col-span-2">
          <p className="text-xs text-muted">
            {copy.schemeName} · {sample ? copy.sampleWording : copy.sourceWording}
          </p>
          <p className="mt-0.5 text-sm font-semibold text-ink">
            {evaluation.scheme_name ?? evaluation.scheme_id}
          </p>
          {evaluation.reason && (
            <p className="mt-1 text-xs leading-relaxed text-muted">
              {copy.appGuidance} · <span lang="en">{evaluation.reason}</span>
            </p>
          )}
        </div>

        <div className="rounded-xl border border-line bg-panel p-3.5">
          <p className="text-xs text-muted">{copy.eligibility}</p>
          <p className="mt-0.5 text-sm font-semibold text-ink">
            {decisionLabel(evaluation.decision, copy)}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-muted">{copy.eligibilityNote}</p>
        </div>

        <div className="rounded-xl border border-line bg-panel p-3.5">
          <p className="text-xs text-muted">{copy.documents}</p>
          {readiness === "unlisted" ? (
            <p className="mt-1 text-xs leading-relaxed text-muted">{copy.checklistUnlisted}</p>
          ) : (
            <>
              <p className="mt-0.5 text-sm font-semibold text-ink">
                {formatMessage(copy.heldCount, { held: heldCount, total: totalCount })}
              </p>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                {readiness === "complete"
                  ? copy.checklistComplete
                  : readiness === "incomplete"
                    ? copy.checklistIncomplete
                    : copy.checklistUnknown}
              </p>
            </>
          )}
        </div>

        <div className="rounded-xl border border-line bg-panel p-3.5 sm:col-span-2 print:break-inside-avoid">
          <p className="text-xs text-muted">{copy.window}</p>
          <p className="mt-0.5 text-sm font-semibold text-ink">
            {strings.windowLabels[evaluation.availability.status as keyof typeof strings.windowLabels] ??
              evaluation.availability.status}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            {copy.appGuidance} · <span lang="en">{evaluation.availability.reason}</span>
          </p>
        </div>

        <div className="rounded-xl border border-line bg-panel p-3.5 sm:col-span-2 print:break-inside-avoid">
          <p className="text-xs text-muted">{copy.actions}</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-muted">
            {evaluation.availability.is_available === true && !sample ? (
              <li>{copy.actionApply}</li>
            ) : (
              evaluation.availability.status === "closed" && <li>{copy.actionNotAvailable}</li>
            )}
            <li>{copy.actionVerify}</li>
            {!sample && <li>{copy.actionOfficial}</li>}
          </ul>
        </div>

        {sample && (
          <div className="rounded-xl border border-line bg-panel p-3.5 sm:col-span-2 print:break-inside-avoid">
            <p className="text-xs font-medium text-muted">{copy.sampleDisclaimer}</p>
            <p className="mt-1 text-xs text-muted">{copy.fictionalNotice}</p>
          </div>
        )}
      </div>
    </section>
  );
}
