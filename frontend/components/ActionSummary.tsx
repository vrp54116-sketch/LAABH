"use client";

import { Printer, ShieldCheck } from "lucide-react";
import { useState } from "react";

import type { Locale } from "../lib/searchState";
import { formatMessage, useMessages, type Messages } from "../lib/i18n";
import type { SchemeEvaluation } from "../lib/searchApi";

interface ActionSummaryProps {
  evaluation: SchemeEvaluation;
  sample: boolean;
  locale: Locale;
  heldCount: number;
  totalCount: number;
  readiness: "complete" | "incomplete" | "unknown";
}

export function decisionLabel(decision: string, copy: Messages["workspace"]) {
  switch (decision) {
    case "Potential match": return copy.potentialMatch;
    case "More information needed": return copy.moreInfo;
    case "Criterion not met": return copy.criterionFailed;
    case "Official review needed": return copy.officialReview;
    default: return decision;
  }
}

export default function ActionSummary({
  evaluation, sample, locale, heldCount, totalCount, readiness,
}: ActionSummaryProps) {
  const { ui: strings, workspace: copy } = useMessages(locale);
  const [printing, setPrinting] = useState(false);

  const handlePrint = () => {
    setPrinting(true);
    window.print();
    setPrinting(false);
  };

  return (
    <section className="action-summary space-y-3 print:visible">
      <div className="flex items-center justify-between border-b border-line pb-2">
        <div className="flex items-center gap-2">
          <ShieldCheck size={16} className="text-accent" />
          <h4 className="text-base font-semibold">{copy.actionSummary}</h4>
        </div>
        <button
          type="button"
          className="control icon-button"
          aria-label={copy.printSummary}
          onClick={handlePrint}
          disabled={printing}
        >
          <Printer size={15} />
        </button>
      </div>

      <div className="grid gap-3 print:break-inside-avoid">
        <div className="rounded-control border border-line bg-panel p-3">
          <p className="text-caption text-muted">{copy.schemeName} · {sample ? copy.sampleWording : copy.sourceWording}</p>
          <p className="text-base font-semibold">{evaluation.scheme_name ?? evaluation.scheme_id}</p>
          {evaluation.reason && <p className="mt-1 text-caption text-muted">{copy.appGuidance} · <span lang="en">{evaluation.reason}</span></p>}
        </div>

        <div className="grid gap-2">
          <div className="rounded-control border border-line bg-panel p-3">
            <p className="text-caption text-muted">{copy.eligibility}</p>
            <p className="text-sm font-semibold">
              {decisionLabel(evaluation.decision, copy)}
            </p>
            <p className="mt-1 text-caption text-muted">{copy.eligibilityNote}</p>
          </div>

          <div className="rounded-control border border-line bg-panel p-3">
            <p className="text-caption text-muted">{copy.documents}</p>
            <p className="text-sm font-semibold">{formatMessage(copy.heldCount, { held: heldCount, total: totalCount })}</p>
            <p className="mt-1 text-caption text-muted">
              {readiness === "complete" ? copy.checklistComplete
                : readiness === "incomplete" ? copy.checklistIncomplete : copy.checklistUnknown}
            </p>
          </div>
        </div>

        <div className="rounded-control border border-line bg-panel p-3 print:break-inside-avoid">
          <p className="text-caption text-muted">{copy.window}</p>
          <p className="text-sm font-semibold">{strings.windowLabels[evaluation.availability.status as keyof typeof strings.windowLabels] ?? evaluation.availability.status}</p>
          <p className="mt-1 text-caption text-muted">{copy.appGuidance} · <span lang="en">{evaluation.availability.reason}</span></p>
        </div>

        <div className="rounded-control border border-line bg-panel p-3 print:break-inside-avoid">
          <p className="text-caption text-muted">{copy.actions}</p>
          <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
            {evaluation.availability.is_available === true && !sample ? (
              <li>{copy.actionApply}</li>
            ) : evaluation.availability.status === "closed" && <li>{copy.actionNotAvailable}</li>}
            <li>{copy.actionVerify}</li>
            {!sample && <li>{copy.actionOfficial}</li>}
          </ul>
        </div>

        {sample && <div className="rounded-control border border-line bg-panel p-3 print:break-inside-avoid">
          <p className="text-caption text-muted">{copy.sampleDisclaimer}</p>
          <p className="text-sm text-muted">{copy.fictionalNotice}</p>
        </div>}
      </div>
    </section>
  );
}
