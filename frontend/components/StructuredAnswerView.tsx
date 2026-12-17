"use client";

import {
  ArrowUpRight,
  Bookmark as BookmarkIcon,
  CheckCircle2,
  ChevronDown,
  FileCheck2,
  FileText,
  Info,
  Landmark,
  ListChecks,
  Sparkles,
} from "lucide-react";
import { useMemo, useState } from "react";

import { GlassButton } from "@/components/liquid-glass/glass-button";
import {
  documentTypeLabel,
  matchesChecklistDocument,
  type ParsedAttachmentResult,
} from "../lib/documentParser";
import type { SearchOption, SchemeResult } from "../lib/searchApi";
import type { Locale } from "../lib/searchState";
import { officialLink } from "../lib/sessionHistory";
import { InlineSchemeCard } from "./InlineSchemeCard";

interface StructuredAnswerViewProps {
  query: string;
  locale: Locale;
  results: SchemeResult[];
  confirmedAnswers: Record<string, string>;
  confirmedAnswerLabels?: Record<string, SearchOption>;
  attachments: ParsedAttachmentResult[];
  bookmarks: { id: string }[];
  canBookmark: boolean;
  onToggleBookmark: (scheme: SchemeResult) => void;
  onEvaluationLoaded?: (schemeId: string, schemeName: string, evaluation: never) => void;
}

const TEMPLATES: Record<
  Locale,
  {
    overviewTitle: string;
    overviewIntro: (count: number, query: string) => string;
    eligibilityNote: string;
    schemesTitle: string;
    whySuits: string;
    benefitsTitle: string;
    benefitsNone: string;
    eligibilityTitle: string;
    eligibilityNone: string;
    docsTitle: string;
    docsMatchedBadge: string;
    docsNone: string;
    applyTitle: string;
    applyOpen: string;
    applyClosed: string;
    applyUnknown: string;
    applySteps: string[];
    resourcesTitle: string;
    resourcesNone: string;
    interactiveChecklist: string;
    openPortal: string;
    statusCriteriaMet: string;
    statusNeedsAnswers: string;
    statusManualReview: string;
  }
> = {
  en: {
    overviewTitle: "Relevant Assistance Overview",
    overviewIntro: (count, query) =>
      `Based on your request (“${query}”) and the details you shared, LAABH identified ${count} relevant government scheme${count === 1 ? "" : "s"} in the verified catalogue.`,
    eligibilityNote:
      "Indicative guidance only — official portal verification and document checks are required before final eligibility is confirmed.",
    schemesTitle: "Recommended Government Schemes",
    whySuits: "Why this scheme may suit you",
    benefitsTitle: "Available Benefits",
    benefitsNone: "Specific benefit amounts are listed on the official scheme portal.",
    eligibilityTitle: "Eligibility Conditions",
    eligibilityNone: "Check the official guidelines linked below for detailed eligibility rules.",
    docsTitle: "Required Documents",
    docsMatchedBadge: "Matched from your attachment",
    docsNone: "No specific document checklist is recorded; carry standard ID, residence, and income proof.",
    applyTitle: "Application Instructions",
    applyOpen: "Application window is currently open or rolling.",
    applyClosed: "Note: The recorded application window is currently closed/expired — verify upcoming dates on the official portal.",
    applyUnknown: "Confirm the active intake dates on the official portal before applying.",
    applySteps: [
      "Verify your eligibility conditions and keep scanned copies of the required documents ready.",
      "Visit the official government portal linked in the resources section below.",
      "Complete the online application form (or submit through your institute/CSC if applicable) and save the acknowledgement receipt.",
    ],
    resourcesTitle: "Official Resources & Links",
    resourcesNone: "No verified external URL is recorded for this set of schemes.",
    interactiveChecklist: "Interactive Verification & Document Checklist",
    openPortal: "Official Portal",
    statusCriteriaMet: "Criteria Matched (Indicative)",
    statusNeedsAnswers: "More Details Recommended",
    statusManualReview: "Official Verification Required",
  },
  hi: {
    overviewTitle: "सहायता का सारांश",
    overviewIntro: (count, query) =>
      `आपकी खोज (“${query}”) और आपके द्वारा दी गई जानकारी के आधार पर, LAABH ने सत्यापित डेटाबेस में ${count} संभावित सरकारी योजना${count === 1 ? "" : "एँ"} खोजी हैं।`,
    eligibilityNote:
      "यह केवल प्रारंभिक मार्गदर्शन है — अंतिम पात्रता की पुष्टि आधिकारिक पोर्टल और दस्तावेज़ सत्यापन के बाद ही होगी।",
    schemesTitle: "अनुशंसित सरकारी योजनाएँ",
    whySuits: "यह योजना आपके लिए क्यों उपयुक्त हो सकती है",
    benefitsTitle: "उपलब्ध लाभ",
    benefitsNone: "लाभ की सटीक राशि आधिकारिक योजना पोर्टल पर देखें।",
    eligibilityTitle: "पात्रता शर्तें",
    eligibilityNone: "विस्तृत पात्रता नियमों के लिए नीचे दिए गए आधिकारिक लिंक देखें।",
    docsTitle: "आवश्यक दस्तावेज़",
    docsMatchedBadge: "आपके संलग्न दस्तावेज़ से मेल खाता है",
    docsNone: "कोई विशेष दस्तावेज़ सूची दर्ज नहीं है; पहचान, निवास और आय प्रमाण साथ रखें।",
    applyTitle: "आवेदन निर्देश",
    applyOpen: "आवेदन विंडो वर्तमान में खुली / सक्रिय है।",
    applyClosed: "ध्यान दें: दर्ज आवेदन अवधि समाप्त हो चुकी है — आगामी तिथियों के लिए आधिकारिक पोर्टल देखें।",
    applyUnknown: "आवेदन करने से पहले आधिकारिक पोर्टल पर सक्रिय तिथियों की पुष्टि करें।",
    applySteps: [
      "अपनी पात्रता शर्तों की जाँच करें और आवश्यक दस्तावेज़ों की प्रतियाँ तैयार रखें।",
      "नीचे दिए गए आधिकारिक संसाधन अनुभाग में सरकारी पोर्टल लिंक पर जाएँ।",
      "ऑनलाइन आवेदन पत्र भरें (या संस्थान/सीएससी के माध्यम से जमा करें) और रसीद सुरक्षित रखें।",
    ],
    resourcesTitle: "आधिकारिक संसाधन और लिंक",
    resourcesNone: "इन योजनाओं के लिए कोई सत्यापित बाहरी लिंक दर्ज नहीं है।",
    interactiveChecklist: "दस्तावेज़ जाँच और विस्तृत मूल्यांकन",
    openPortal: "आधिकारिक पोर्टल",
    statusCriteriaMet: "मानदंड मेल खाते हैं (संभावित)",
    statusNeedsAnswers: "अधिक विवरण अनुशंसित",
    statusManualReview: "आधिकारिक सत्यापन आवश्यक",
  },
  "hi-Latn": {
    overviewTitle: "Relevant Assistance Overview",
    overviewIntro: (count, query) =>
      `Aapki search (“${query}”) aur diye gaye details ke aadhar par, LAABH ne verified catalogue mein ${count} sarkari yojana${count === 1 ? "" : "en"} paayi hain.`,
    eligibilityNote:
      "Yeh sirf shuruati guidance hai — final eligibility official portal aur document verification ke baad hi confirm hogi.",
    schemesTitle: "Recommended Government Schemes",
    whySuits: "Yeh yojana aapke liye kyun sahi ho sakti hai",
    benefitsTitle: "Available Benefits",
    benefitsNone: "Benefit ki sahi rashi official scheme portal par dekhein.",
    eligibilityTitle: "Eligibility Conditions",
    eligibilityNone: "Detailed eligibility rules ke liye neeche diye official links check karein.",
    docsTitle: "Required Documents",
    docsMatchedBadge: "Aapke attached document se match hua",
    docsNone: "Koi alag checklist listed nahi hai; apna ID, residence aur income proof saath rakhein.",
    applyTitle: "Application Instructions",
    applyOpen: "Application window abhi open / active hai.",
    applyClosed: "Dhyan dein: Recorded application window abhi closed/expired hai — nayi dates official portal par check karein.",
    applyUnknown: "Apply karne se pehle official portal par active dates zaroor confirm karein.",
    applySteps: [
      "Apni eligibility conditions check karein aur zaroori documents ki copies ready rakhein.",
      "Neeche diye Official Resources section mein sarkari portal link par jayein.",
      "Online form bharein (ya college/CSC ke through submit karein) aur acknowledgement receipt save karein.",
    ],
    resourcesTitle: "Official Resources & Links",
    resourcesNone: "In schemes ke liye koi verified external link recorded nahi hai.",
    interactiveChecklist: "Interactive Verification & Document Checklist",
    openPortal: "Official Portal",
    statusCriteriaMet: "Criteria Matched (Indicative)",
    statusNeedsAnswers: "More Details Recommended",
    statusManualReview: "Official Verification Required",
  },
};

export function StructuredAnswerView({
  query,
  locale,
  results,
  confirmedAnswers,
  confirmedAnswerLabels,
  attachments,
  bookmarks,
  canBookmark,
  onToggleBookmark,
}: StructuredAnswerViewProps) {
  const t = TEMPLATES[locale] ?? TEMPLATES.en;
  const [showDetailedCards, setShowDetailedCards] = useState(false);

  const confirmedDocTypes = useMemo(
    () =>
      new Set(
        attachments
          .filter((a) => a.confirmed && a.confirmedType !== "unknown")
          .map((a) => a.confirmedType),
      ),
    [attachments],
  );

  const officialResources = useMemo(() => {
    const seen = new Set<string>();
    const list: { url: string; label: string }[] = [];
    for (const scheme of results) {
      const sample = scheme.review_status === "sample";
      if (sample) continue;
      const apply = officialLink(scheme.apply_url ?? null);
      if (apply && !seen.has(apply)) {
        seen.add(apply);
        list.push({ url: apply, label: `${scheme.name ?? scheme.id} — ${t.openPortal}` });
      }
      for (const ev of scheme.evidence ?? []) {
        const u = officialLink(ev.source_url);
        if (u && !seen.has(u)) {
          seen.add(u);
          list.push({ url: u, label: `${scheme.name ?? scheme.id} (${ev.locator})` });
        }
      }
    }
    return list;
  }, [results, t.openPortal]);

  const answerSummaryChips = useMemo(() => {
    return Object.entries(confirmedAnswers).map(([field, value]) => {
      const label = confirmedAnswerLabels?.[field]?.labels?.[locale]
        ?? confirmedAnswerLabels?.[field]?.label
        ?? value;
      return { field, label };
    });
  }, [confirmedAnswers, confirmedAnswerLabels, locale]);

  return (
    <div className="space-y-5">
      {/* 1. Relevant Assistance Overview */}
      <section className="laabh-glass-fallback rounded-2xl border border-line bg-panel/85 p-5">
        <div className="flex items-start gap-3">
          <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
            <Sparkles size={18} />
          </div>
          <div className="min-w-0 flex-1 space-y-2">
            <h3 className="text-base font-semibold text-ink">{t.overviewTitle}</h3>
            <p className="text-sm leading-relaxed text-ink/90">
              {t.overviewIntro(results.length, query)}
            </p>
            {answerSummaryChips.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {answerSummaryChips.map((chip) => (
                  <span
                    key={chip.field}
                    className="rounded-full border border-line bg-raised px-2.5 py-0.5 text-xs text-muted"
                  >
                    {chip.label}
                  </span>
                ))}
              </div>
            )}
            {confirmedDocTypes.size > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-1 text-xs text-accent">
                <FileCheck2 size={13} />
                <span>
                  {Array.from(confirmedDocTypes)
                    .map((dt) => documentTypeLabel(dt, locale))
                    .join(", ")}
                </span>
              </div>
            )}
            <p className="flex items-start gap-1.5 pt-1 text-xs text-muted">
              <Info size={13} className="mt-0.5 shrink-0" />
              <span>{t.eligibilityNote}</span>
            </p>
          </div>
        </div>
      </section>

      {/* 2. Recommended Government Schemes (Structured Readable Explanations) */}
      <section className="space-y-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-muted">
          <Landmark size={15} className="text-accent" />
          <span>{t.schemesTitle}</span>
        </h3>

        {results.map((scheme, index) => {
          const isBookmarked = bookmarks.some((b) => b.id === scheme.id);
          const statusLabel =
            scheme.match_state === "criteria_met"
              ? t.statusCriteriaMet
              : scheme.match_state === "needs_answers"
                ? t.statusNeedsAnswers
                : t.statusManualReview;
          const activeDocs = scheme.documents.filter((d) => d.state !== "not_applicable");

          return (
            <article
              key={scheme.id}
              data-scheme-id={scheme.id}
              className="scheme-article rounded-2xl border border-line bg-panel/85 p-5 space-y-4"
            >
              {/* Header */}
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-accent">
                      #{index + 1}
                    </span>
                    <span className="inline-flex items-center rounded-full bg-accent-soft px-2.5 py-0.5 text-[11px] font-medium text-accent">
                      {statusLabel}
                    </span>
                    {scheme.jurisdictions && scheme.jurisdictions.length > 0 && (
                      <span className="rounded-full border border-line bg-raised px-2 py-0.5 text-[11px] text-muted">
                        {scheme.jurisdictions.join(", ")}
                      </span>
                    )}
                  </div>
                  <h4 className="text-lg font-semibold leading-snug text-ink">
                    {scheme.name ?? scheme.id}
                  </h4>
                  {scheme.owner && (
                    <p className="text-xs text-muted">{scheme.owner}</p>
                  )}
                </div>

                {canBookmark && (
                  <GlassButton
                    type="button"
                    size="sm"
                    material={isBookmarked ? "tinted" : "clear"}
                    className={isBookmarked ? "bg-accent text-accent-ink" : ""}
                    icon={<BookmarkIcon size={13} />}
                    onClick={() => onToggleBookmark(scheme)}
                  >
                    {isBookmarked ? "Saved" : "Save"}
                  </GlassButton>
                )}
              </div>

              {/* 3. Why each scheme may suit the user */}
              <div className="rounded-xl border border-line bg-raised/60 p-3.5 space-y-1">
                <p className="text-xs font-semibold text-ink">{t.whySuits}</p>
                <p className="text-sm leading-relaxed text-muted">
                  {scheme.summary || scheme.reason}
                </p>
                {scheme.matched_reasons && scheme.matched_reasons.length > 0 && (
                  <p className="text-xs text-accent">
                    Matched criteria: {scheme.matched_reasons.join(", ")}
                  </p>
                )}
              </div>

              {/* 4. Available Benefits & 5. Eligibility Conditions */}
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-line bg-raised/40 p-3.5 space-y-1.5">
                  <p className="text-xs font-semibold text-ink">{t.benefitsTitle}</p>
                  {scheme.benefits && scheme.benefits.length > 0 ? (
                    <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-muted">
                      {scheme.benefits.map((b, i) => (
                        <li key={i}>
                          {b.label ?? "Assistance"}
                          {b.amount_inr ? ` — ₹${b.amount_inr.toLocaleString("en-IN")}` : ""}
                          {b.period ? ` (${b.period})` : ""}
                          {b.conditions ? ` · ${b.conditions}` : ""}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-muted">{t.benefitsNone}</p>
                  )}
                </div>

                <div className="rounded-xl border border-line bg-raised/40 p-3.5 space-y-1.5">
                  <p className="text-xs font-semibold text-ink">{t.eligibilityTitle}</p>
                  <p className="text-xs leading-relaxed text-muted">
                    {scheme.eligibility_text || t.eligibilityNone}
                  </p>
                </div>
              </div>

              {/* 6. Required Documents */}
              <div className="rounded-xl border border-line bg-raised/40 p-3.5 space-y-2">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <FileText size={13} className="text-muted" />
                  <span>{t.docsTitle}</span>
                </p>
                {activeDocs.length > 0 ? (
                  <ul className="grid gap-1.5 sm:grid-cols-2">
                    {activeDocs.map((doc) => {
                      const matched = matchesChecklistDocument(
                        `${doc.label ?? ""} ${doc.id}`,
                        confirmedDocTypes,
                      );
                      return (
                        <li
                          key={doc.id}
                          className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-xs ${
                            matched
                              ? "border-accent-border bg-accent-soft/60 text-ink"
                              : "border-line bg-panel/60 text-muted"
                          }`}
                        >
                          <span className="truncate">{doc.label ?? doc.id}</span>
                          {matched && (
                            <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-medium text-accent">
                              <CheckCircle2 size={12} />
                              {t.docsMatchedBadge}
                            </span>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <p className="text-xs text-muted">{t.docsNone}</p>
                )}
              </div>

              {/* 7. Application Instructions */}
              <div className="rounded-xl border border-line bg-raised/40 p-3.5 space-y-1.5">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <ListChecks size={13} className="text-muted" />
                  <span>{t.applyTitle}</span>
                </p>
                <p className="text-xs font-medium text-ink/90">
                  {scheme.window_status === "closed"
                    ? t.applyClosed
                    : scheme.window_status === "open" || scheme.window_status === "rolling"
                      ? t.applyOpen
                      : t.applyUnknown}
                </p>
                <ol className="list-decimal space-y-1 pl-4 text-xs leading-relaxed text-muted">
                  {t.applySteps.map((step, sIdx) => (
                    <li key={sIdx}>{step}</li>
                  ))}
                </ol>
              </div>
            </article>
          );
        })}
      </section>

      {/* 8. Numbered Official Resources & Links at the end */}
      <section className="rounded-2xl border border-line bg-panel/85 p-5 space-y-2.5">
        <h3 className="text-sm font-semibold text-ink">{t.resourcesTitle}</h3>
        {officialResources.length > 0 ? (
          <ol className="list-decimal space-y-1.5 pl-5 text-xs text-muted">
            {officialResources.map((res, idx) => (
              <li key={res.url}>
                <a
                  href={res.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-accent hover:underline"
                >
                  <span>{res.label}</span>
                  <ArrowUpRight size={12} />
                </a>
                <span className="ml-2 font-mono text-[11px] text-faint">[{idx + 1}]</span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-xs text-muted">{t.resourcesNone}</p>
        )}
      </section>

      {/* Optional Interactive Checklist & Deep Evaluation Cards */}
      <div className="pt-1">
        <GlassButton
          type="button"
          size="sm"
          icon={<FileCheck2 size={14} />}
          onClick={() => setShowDetailedCards((prev) => !prev)}
        >
          <span>{t.interactiveChecklist}</span>
          <ChevronDown
            size={14}
            className={`transition-transform duration-200 ${showDetailedCards ? "rotate-180" : ""}`}
          />
        </GlassButton>

        {showDetailedCards && (
          <div className="mt-3 space-y-4">
            {results.map((scheme) => (
              <InlineSchemeCard
                key={scheme.id}
                scheme={scheme}
                locale={locale}
                answers={confirmedAnswers}
                bookmarked={bookmarks.some((b) => b.id === scheme.id)}
                canBookmark={canBookmark}
                onToggleBookmark={() => onToggleBookmark(scheme)}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
