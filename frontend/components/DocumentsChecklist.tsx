"use client";

import { Check, FileText, Minus, Plus } from "lucide-react";
import { useState } from "react";

import ActionSummary from "./ActionSummary";
import type { Locale } from "../lib/searchState";
import { formatMessage, useMessages } from "../lib/i18n";
import type {
  SchemeEvaluation,
} from "../lib/searchApi";

interface DocumentsChecklistProps {
  sample: boolean;
  evaluation: SchemeEvaluation;
  locale: Locale;
}

export default function DocumentsChecklist({
  sample, evaluation, locale,
}: DocumentsChecklistProps) {
  const { ui: strings, workspace: copy } = useMessages(locale);
  const groupLabel = (id: string) => id === "HOSTEL_PROOF" ? copy.hostelProof : id;
  const [held, setHeld] = useState<Set<string>>(
    () => new Set(evaluation.readiness.documents
      .filter((doc) => doc.satisfied)
      .map((doc) => doc.document_id)),
  );

  function toggleDocument(documentId: string) {
    setHeld((current) => {
      const next = new Set(current);
      if (next.has(documentId)) next.delete(documentId);
      else next.add(documentId);
      return next;
    });
  }

  const { documents, alternative_groups } = evaluation.readiness;
  const applicableHeld = new Set(documents
    .filter((doc) => doc.applicable === true && held.has(doc.document_id))
    .map((doc) => doc.document_id));
  const groups = alternative_groups.filter((group) => group.applicable === true);
  const groupSatisfied = (group: (typeof groups)[number]) =>
    group.document_ids.some((id) => applicableHeld.has(id));
  const mandatoryDocs = documents.filter((doc) => doc.requirement === "mandatory");
  const conditionalDocs = documents.filter((doc) => doc.requirement === "conditional");
  const heldCount = applicableHeld.size;
  const missingRequired = documents.filter((doc) => doc.applicable === true &&
    doc.requirement !== "optional" && !doc.alternative_group && !applicableHeld.has(doc.document_id));
  const missingAlternativeGroups = groups.filter((group) => !groupSatisfied(group));
  const needsDocuments = missingRequired.length > 0 || missingAlternativeGroups.length > 0;
  const unresolved = documents.some((doc) => doc.requirement !== "optional" && doc.applicable === null);
  const readiness = needsDocuments ? "incomplete" : unresolved ? "unknown" : "complete";

  return (<>
    <section className="checklist space-y-3">
      <div className="flex items-center gap-2 border-b border-line pb-2">
        <FileText size={16} className="text-muted" />
        <h4 className="text-base font-semibold">{strings.documentsHeading}</h4>
      </div>

      <p className="text-caption text-muted">{sample ? copy.sampleWording : copy.sourceWording}</p>
      <div className="grid gap-3">
        <div className="flex items-center justify-between text-caption text-muted">
          <span>{formatMessage(copy.documentsCount, { total: documents.length })}</span>
          <span className="font-mono">{formatMessage(copy.heldCount, { held: heldCount, total: documents.length })}</span>
        </div>

        <div className="grid gap-2">
          {mandatoryDocs.map((doc) => {
            const isHeld = applicableHeld.has(doc.document_id);
            return (
              <div key={doc.document_id} className="flex items-center gap-2 rounded-control border border-line bg-panel p-3">
                <label className="flex items-center gap-2 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    className="accent-accent shrink-0"
                    checked={isHeld}
                    disabled={doc.applicable !== true}
                    onChange={() => toggleDocument(doc.document_id)}
                    aria-label={formatMessage(copy.markHeld, { name: doc.label ?? doc.document_id })}
                  />
                  <span className="text-sm leading-snug">{doc.label ?? doc.document_id}</span>
                </label>
                <span className="ml-auto max-w-[40%] shrink-0 text-caption font-medium text-accent">{strings.mandatoryTag}</span>
              </div>
            );
          })}
        </div>

        {conditionalDocs.length > 0 && (
          <div className="border-t border-line pt-3">
            <h5 className="text-caption text-muted mb-2">{strings.conditionalTag}</h5>
            <div className="grid gap-2">
              {conditionalDocs.map((doc) => {
                const isHeld = held.has(doc.document_id);
                const isApplicable = doc.applicable === true;
                return (
                  <div key={doc.document_id} className="flex items-center gap-2 rounded-control border border-line bg-panel p-3">
                    <label className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        className="accent-accent shrink-0"
                        checked={isApplicable ? isHeld : false}
                        disabled={!isApplicable}
                        onChange={isApplicable ? () => toggleDocument(doc.document_id) : undefined}
                        aria-label={isApplicable
                          ? formatMessage(copy.markHeld, { name: doc.label ?? doc.document_id })
                          : formatMessage(copy.notApplicable, { name: doc.label ?? doc.document_id })}
                      />
                      <span className="text-sm leading-snug">{doc.label ?? doc.document_id}</span>
                    </label>
                    <span className="ml-auto flex items-center gap-1 text-caption">
                      {!isApplicable && <Minus size={14} className="opacity-50" />}
                      {isApplicable && doc.alternative_group && <span className="font-medium text-accent">{strings.conditionalTag}</span>}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {groups.length > 0 && (
          <div className="border-t border-line pt-3">
            <h5 className="text-caption text-muted mb-2">
              {formatMessage(copy.proofCount, { held: groups.filter(groupSatisfied).length, total: groups.length })}
            </h5>
            <div className="grid gap-2">
              {groups.map((group) => (
                <div key={group.group_id} className="flex items-center gap-2 rounded-control border border-line bg-panel p-3">
                  <span className="text-sm leading-snug text-muted">{groupLabel(group.group_id)}</span>
                  <span className="ml-auto flex items-center gap-1">
                    {groupSatisfied(group) ? (
                      <Check size={14} className="text-accent" />
                    ) : (
                      <span className="text-caption">—</span>
                    )}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {needsDocuments && (
          <div className="rounded-control border border-line bg-panel p-3 text-caption text-muted">
            <Plus size={14} className="text-accent shrink-0" />
            <span>{copy.stillNeeded} · {[
              ...missingRequired.map((doc) => doc.label ?? doc.document_id),
              ...missingAlternativeGroups.map((group) => groupLabel(group.group_id)),
            ].join(", ")}</span>
          </div>
        )}
      </div>

    </section>
    <ActionSummary
      evaluation={evaluation}
      sample={sample}
      locale={locale}
      heldCount={heldCount}
      totalCount={documents.length}
      readiness={readiness}
    />
  </>);
}
