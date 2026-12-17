"use client";

import { Check, FileText, Minus, Plus } from "lucide-react";
import { useState } from "react";

import { formatMessage, useMessages } from "../lib/i18n";
import type { SchemeEvaluation } from "../lib/searchApi";
import type { Locale } from "../lib/searchState";
import ActionSummary from "./ActionSummary";

interface DocumentsChecklistProps {
  sample: boolean;
  evaluation: SchemeEvaluation;
  locale: Locale;
}

export default function DocumentsChecklist({
  sample,
  evaluation,
  locale,
}: DocumentsChecklistProps) {
  const { ui: strings, workspace: copy } = useMessages(locale);
  const groupLabel = (id: string) =>
    id === "HOSTEL_PROOF"
      ? copy.hostelProof
      : id === "ACCOMMODATION_PROOF"
        ? copy.accommodationProof
        : id;

  const [held, setHeld] = useState<Set<string>>(
    () =>
      new Set(
        evaluation.readiness.documents
          .filter((doc) => doc.satisfied)
          .map((doc) => doc.document_id),
      ),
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
  const applicableHeld = new Set(
    documents
      .filter((doc) => doc.applicable === true && held.has(doc.document_id))
      .map((doc) => doc.document_id),
  );
  const groups = alternative_groups.filter((group) => group.applicable === true);
  const groupSatisfied = (group: (typeof groups)[number]) =>
    group.document_ids.some((id) => applicableHeld.has(id));
  const mandatoryDocs = documents.filter(
    (doc) => doc.requirement === "mandatory" || (doc.requirement as string) === "required",
  );
  const conditionalDocs = documents.filter(
    (doc) => doc.requirement === "conditional" || (doc.requirement as string) === "alternative",
  );
  const heldCount = applicableHeld.size;
  const missingRequired = documents.filter(
    (doc) =>
      doc.applicable === true &&
      doc.requirement !== "optional" &&
      !doc.alternative_group &&
      !applicableHeld.has(doc.document_id),
  );
  const missingAlternativeGroups = groups.filter((group) => !groupSatisfied(group));
  const needsDocuments = missingRequired.length > 0 || missingAlternativeGroups.length > 0;
  const unresolved = documents.some(
    (doc) => doc.requirement !== "optional" && doc.applicable === null,
  );
  const readiness =
    documents.length === 0
      ? "unlisted"
      : needsDocuments
        ? "incomplete"
        : unresolved
          ? "unknown"
          : "complete";

  return (
    <>
      <section className="checklist space-y-3 border-t border-line pt-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileText size={16} className="text-muted" />
            <h4 className="text-sm font-semibold text-ink">{strings.documentsHeading}</h4>
          </div>
          {documents.length > 0 && (
            <span className="font-mono text-xs text-muted">
              {formatMessage(copy.heldCount, { held: heldCount, total: documents.length })}
            </span>
          )}
        </div>

        <p className="text-xs text-muted">
          {sample ? copy.sampleWording : copy.sourceWording}
        </p>

        <div className="grid gap-2.5">
          {documents.length === 0 ? (
            <p className="rounded-xl border border-line bg-panel p-3.5 text-xs leading-relaxed text-muted">
              {copy.noChecklistListed}
            </p>
          ) : null}

          <div className="grid gap-2">
            {mandatoryDocs.map((doc) => {
              const isHeld = applicableHeld.has(doc.document_id);
              return (
                <div
                  key={doc.document_id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-line bg-panel p-3"
                >
                  <label className="flex min-w-0 flex-1 cursor-pointer select-none items-center gap-2.5">
                    <input
                      type="checkbox"
                      className="size-4 shrink-0 rounded accent-accent"
                      checked={isHeld}
                      disabled={doc.applicable !== true}
                      onChange={() => toggleDocument(doc.document_id)}
                      aria-label={formatMessage(copy.markHeld, {
                        name: doc.label ?? doc.document_id,
                      })}
                    />
                    <span className="text-xs font-medium leading-snug text-ink sm:text-sm">
                      {doc.label ?? doc.document_id}
                    </span>
                  </label>
                  <span className="shrink-0 rounded-md bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent">
                    {strings.mandatoryTag}
                  </span>
                </div>
              );
            })}
          </div>

          {conditionalDocs.length > 0 && (
            <div className="space-y-2 pt-2">
              <h5 className="text-xs font-medium text-muted">{strings.conditionalTag}</h5>
              <div className="grid gap-2">
                {conditionalDocs.map((doc) => {
                  const isHeld = held.has(doc.document_id);
                  const isApplicable = doc.applicable === true;
                  return (
                    <div
                      key={doc.document_id}
                      className="flex items-center justify-between gap-3 rounded-xl border border-line bg-panel p-3"
                    >
                      <label className="flex min-w-0 flex-1 cursor-pointer select-none items-center gap-2.5">
                        <input
                          type="checkbox"
                          className="size-4 shrink-0 rounded accent-accent"
                          checked={isApplicable ? isHeld : false}
                          disabled={!isApplicable}
                          onChange={isApplicable ? () => toggleDocument(doc.document_id) : undefined}
                          aria-label={
                            isApplicable
                              ? formatMessage(copy.markHeld, {
                                  name: doc.label ?? doc.document_id,
                                })
                              : formatMessage(copy.notApplicable, {
                                  name: doc.label ?? doc.document_id,
                                })
                          }
                        />
                        <span className="text-xs leading-snug text-ink sm:text-sm">
                          {doc.label ?? doc.document_id}
                        </span>
                      </label>
                      <span className="flex shrink-0 items-center gap-1 text-xs">
                        {!isApplicable && <Minus size={14} className="text-faint" />}
                        {isApplicable && doc.alternative_group && (
                          <span className="rounded-md bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent">
                            {strings.conditionalTag}
                          </span>
                        )}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {groups.length > 0 && (
            <div className="space-y-2 pt-2">
              <h5 className="text-xs font-medium text-muted">
                {formatMessage(copy.proofCount, {
                  held: groups.filter(groupSatisfied).length,
                  total: groups.length,
                })}
              </h5>
              <div className="grid gap-2">
                {groups.map((group) => (
                  <div
                    key={group.group_id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel p-3"
                  >
                    <span className="text-xs text-muted">{groupLabel(group.group_id)}</span>
                    <span className="flex items-center gap-1">
                      {groupSatisfied(group) ? (
                        <Check size={14} className="text-accent" />
                      ) : (
                        <span className="text-xs text-faint">—</span>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {needsDocuments && (
            <div className="flex items-start gap-2 rounded-xl border border-accent-border bg-accent-soft p-3 text-xs text-ink">
              <Plus size={14} className="mt-0.5 shrink-0 text-accent" />
              <span>
                {copy.stillNeeded} ·{" "}
                {[
                  ...missingRequired.map((doc) => doc.label ?? doc.document_id),
                  ...missingAlternativeGroups.map((group) => groupLabel(group.group_id)),
                ].join(", ")}
              </span>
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
    </>
  );
}
