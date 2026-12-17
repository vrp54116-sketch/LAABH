"use client";

import {
  Bookmark as BookmarkIcon,
  CheckSquare,
  FlaskConical,
  History,
  Monitor,
  Moon,
  PanelLeftClose,
  Plus,
  RotateCcw,
  Sun,
  Trash2,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { GlassButton } from "@/components/liquid-glass/glass-button";
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogDescription,
  GlassDialogFooter,
  GlassDialogTitle,
} from "@/components/liquid-glass/glass-dialog";
import { GlassSelect } from "@/components/liquid-glass/glass-select";
import { GlassTabs } from "@/components/liquid-glass/glass-tabs";
import { Switch } from "@/components/liquid-glass/controls/Switch";
import { formatMessage, useMessages } from "../lib/i18n";
import type { SchemeEvaluation } from "../lib/searchApi";
import type { Locale } from "../lib/searchState";
import type { Bookmark, RecentSearch } from "../lib/sessionHistory";
import { useTheme, type ThemePreference } from "../lib/theme";
import { BridgeMark } from "./BridgeMark";

export const LOCALES: readonly { id: Locale; label: string }[] = [
  { id: "en", label: "English" },
  { id: "hi", label: "हिन्दी" },
  { id: "hi-Latn", label: "Hinglish" },
];

export interface ActiveChecklistSummary {
  schemeId: string;
  schemeName: string;
  evaluation: SchemeEvaluation;
}

interface SidebarProps {
  open: boolean;
  compact: boolean;
  onClose: () => void;
  locale: Locale;
  onLocaleChange: (locale: Locale) => void;
  pending: boolean;
  onNewSearch: () => void;
  historyEnabled: boolean;
  onToggleHistory: (enabled: boolean) => void;
  recent: RecentSearch[];
  onResumeSearch: (entry: RecentSearch) => void;
  onClearHistory: () => void;
  bookmarks: Bookmark[];
  onOpenBookmark: (bookmark: Bookmark) => void;
  onRemoveBookmark: (id: string) => void;
  savedDetail: { bookmark: Bookmark; summary?: string | null; error?: boolean } | null;
  onCloseSavedDetail: () => void;
  sessionNotice: boolean;
  onClearSession: () => void;
  datasetLabel: string;
  retrievalLabel: string;
  activeChecklists: ActiveChecklistSummary[];
}

export function Sidebar({
  open,
  compact,
  onClose,
  locale,
  onLocaleChange,
  pending,
  onNewSearch,
  historyEnabled,
  onToggleHistory,
  recent,
  onResumeSearch,
  onClearHistory,
  bookmarks,
  onOpenBookmark,
  onRemoveBookmark,
  savedDetail,
  onCloseSavedDetail,
  sessionNotice,
  onClearSession,
  datasetLabel,
  retrievalLabel,
  activeChecklists,
}: SidebarProps) {
  const { workspace: copy, session: sessionCopy, ui: strings } = useMessages(locale);
  const { preference, resolved, setTheme } = useTheme();
  const [checklistOpen, setChecklistOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full w-[280px] flex-col bg-panel/95 text-ink backdrop-blur-xl">
      {/* Header */}
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-line px-4">
        <div className="flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-xl bg-accent-soft text-accent">
            <BridgeMark size={18} />
          </span>
          <span className="text-sm font-semibold tracking-[0.16em] text-ink">LAABH</span>
        </div>
        <GlassButton
          size="sm"
          className="w-8 !px-0"
          aria-label={copy.closeRail}
          onClick={onClose}
        >
          {compact ? <X size={16} /> : <PanelLeftClose size={16} />}
        </GlassButton>
      </div>

      {/* Scrollable Body */}
      <div className="laabh-scroll flex-1 space-y-5 overflow-y-auto px-3.5 py-4">
        {/* Primary action: New search */}
        <div>
          <GlassButton
            material="tinted"
            size="md"
            className="w-full justify-start bg-accent text-accent-ink font-medium"
            icon={<Plus size={16} />}
            onClick={() => {
              onNewSearch();
              if (compact) onClose();
            }}
          >
            {copy.newSearch}
          </GlassButton>
        </div>

        {/* Document Checklist Quick Access */}
        <section className="space-y-2 border-t border-line pt-4">
          <div className="flex items-center justify-between px-1">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-muted">
              <CheckSquare size={13} />
              {sessionCopy.documentChecklist}
            </span>
            {activeChecklists.length > 0 && (
              <span className="rounded-full bg-accent-soft px-2 py-0.5 font-mono text-[11px] font-medium text-accent">
                {activeChecklists.length}
              </span>
            )}
          </div>
          <GlassButton
            size="sm"
            className="w-full justify-start"
            icon={<CheckSquare size={14} />}
            onClick={() => setChecklistOpen(true)}
          >
            {sessionCopy.documentChecklist}
          </GlassButton>
        </section>

        {/* Current-session searches */}
        <section className="space-y-2.5 border-t border-line pt-4" aria-label={sessionCopy.section}>
          <div className="flex items-center justify-between gap-2 px-1">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-muted">
              <History size={13} />
              {sessionCopy.recent}
            </span>
            <Switch
              checked={historyEnabled}
              onChange={onToggleHistory}
              label=""
              size="sm"
              theme={resolved}
              color={resolved === "dark" ? "#D4AF63" : "#8F6B24"}
              aria-label={sessionCopy.enable}
            />
          </div>
          <p className="px-1 text-xs leading-relaxed text-muted">{sessionCopy.enable}</p>
          {sessionNotice && (
            <p role="status" className="rounded-lg border border-accent-border bg-accent-soft px-2.5 py-1.5 text-xs text-ink">
              {sessionCopy.changed}
            </p>
          )}
          {historyEnabled && (
            <div className="space-y-2 pt-1">
              {recent.length === 0 ? (
                <p className="px-1 text-xs text-faint">{sessionCopy.temporary}</p>
              ) : (
                <>
                  <ul className="space-y-1.5">
                    {recent.map((entry) => (
                      <li key={entry.query}>
                        <button
                          type="button"
                          disabled={pending}
                          onClick={() => {
                            onResumeSearch(entry);
                            if (compact) onClose();
                          }}
                          className="w-full rounded-xl border border-line bg-raised/60 px-3 py-2 text-left text-xs text-ink transition-colors hover:border-line-strong hover:bg-raised disabled:opacity-50"
                        >
                          <span className="line-clamp-2 leading-snug">{entry.query}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                  <GlassButton
                    size="sm"
                    className="w-full"
                    disabled={!recent.length}
                    icon={<Trash2 size={13} />}
                    onClick={onClearHistory}
                  >
                    {sessionCopy.clearHistory}
                  </GlassButton>
                </>
              )}
            </div>
          )}
        </section>

        {/* Saved schemes */}
        <section className="space-y-2.5 border-t border-line pt-4">
          <div className="flex items-center justify-between px-1">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-muted">
              <BookmarkIcon size={13} />
              {sessionCopy.savedSchemes}
            </span>
            {bookmarks.length > 0 && (
              <span className="rounded-full bg-raised px-2 py-0.5 font-mono text-[11px] text-muted">
                {bookmarks.length}
              </span>
            )}
          </div>
          {bookmarks.length === 0 ? (
            <p className="px-1 text-xs text-faint">{sessionCopy.noBookmarks}</p>
          ) : (
            <ul className="space-y-2">
              {bookmarks.map((bookmark) => (
                <li
                  key={bookmark.id}
                  className="flex items-center gap-2 rounded-xl border border-line bg-raised/50 p-2"
                >
                  <button
                    type="button"
                    onClick={() => onOpenBookmark(bookmark)}
                    className="min-w-0 flex-1 text-left text-xs font-medium text-ink hover:text-accent"
                  >
                    <span className="line-clamp-2 leading-snug">{bookmark.name}</span>
                  </button>
                  <button
                    type="button"
                    aria-label={`${sessionCopy.remove} — ${bookmark.name}`}
                    onClick={() => onRemoveBookmark(bookmark.id)}
                    className="grid size-7 shrink-0 place-items-center rounded-lg text-muted transition-colors hover:bg-raised hover:text-ink"
                  >
                    <X size={13} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Language Settings */}
        <section className="space-y-2 border-t border-line pt-4">
          <GlassSelect
            key={`lang-select-${resolved}`}
            label={<span className="text-xs font-medium uppercase tracking-wider text-muted">{copy.language}</span>}
            className="w-full"
            value={locale}
            disabled={pending}
            onValueChange={(val) => {
              if (val === "en" || val === "hi" || val === "hi-Latn") {
                onLocaleChange(val);
              }
            }}
            options={LOCALES.map((loc) => ({ value: loc.id, label: loc.label }))}
          />
        </section>

        {/* Appearance Settings */}
        <section className="space-y-2 border-t border-line pt-4">
          <span className="block px-1 text-xs font-medium uppercase tracking-wider text-muted">
            {sessionCopy.appearance}
          </span>
          <GlassTabs<ThemePreference>
            key={`theme-tabs-${resolved}`}
            aria-label={sessionCopy.appearance}
            size="sm"
            value={preference}
            onValueChange={setTheme}
            className="w-full"
            highlightClassName="bg-white text-zinc-900 dark:bg-zinc-800 dark:text-zinc-50"
            options={[
              { value: "light", label: sessionCopy.themeLight, icon: <Sun size={13} /> },
              { value: "dark", label: sessionCopy.themeDark, icon: <Moon size={13} /> },
              { value: "system", label: sessionCopy.themeSystem, icon: <Monitor size={13} /> },
            ]}
          />
        </section>

        {/* Clear Session */}
        <section className="border-t border-line pt-4">
          <GlassButton
            size="sm"
            className="w-full"
            icon={<RotateCcw size={13} />}
            onClick={() => {
              onClearSession();
              if (compact) onClose();
            }}
          >
            {sessionCopy.clearSession}
          </GlassButton>
        </section>
      </div>

      {/* Footer status & attribution */}
      <div className="shrink-0 border-t border-line px-4 py-3 text-xs text-muted">
        <div className="flex items-center gap-2">
          <FlaskConical size={14} className="shrink-0 text-accent" />
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium text-ink">{datasetLabel}</p>
            <p className="truncate text-[11px] text-muted">{retrievalLabel}</p>
          </div>
        </div>
        <p className="mt-2 text-[11px] text-faint">
          {sessionCopy.attribution} ·{" "}
          <a
            href="https://liquidglass.onemorethink.dev/"
            target="_blank"
            rel="noreferrer"
            className="underline decoration-line-strong underline-offset-2 hover:text-ink"
          >
            onemorethink.dev
          </a>
        </p>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop collapsible sidebar */}
      {!compact && (
        <motion.aside
          aria-label={copy.workspace}
          initial={false}
          animate={{
            width: open ? 280 : 0,
            opacity: open ? 1 : 0,
          }}
          transition={{ type: "spring", stiffness: 360, damping: 34, mass: 0.9 }}
          className="relative hidden h-dvh shrink-0 overflow-hidden border-r border-line lg:block"
          style={{ pointerEvents: open ? "auto" : "none" }}
        >
          {sidebarContent}
        </motion.aside>
      )}

      {/* Mobile slide-over drawer */}
      <AnimatePresence>
        {compact && open && (
          <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label={copy.navigation}>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="fixed inset-0 bg-black/45 backdrop-blur-xs"
              onClick={onClose}
            />
            <motion.aside
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 36 }}
              className="relative z-10 h-dvh border-r border-line shadow-2xl"
            >
              {sidebarContent}
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Saved Scheme Detail Dialog */}
      <GlassDialog
        open={Boolean(savedDetail)}
        onOpenChange={(isOpen) => {
          if (!isOpen) onCloseSavedDetail();
        }}
      >
        <GlassDialogContent className="max-w-md">
          <GlassDialogTitle>{savedDetail?.bookmark.name}</GlassDialogTitle>
          <GlassDialogDescription>{sessionCopy.savedOnly}</GlassDialogDescription>
          <div className="mt-3 text-sm leading-relaxed text-ink">
            {savedDetail?.error ? (
              <p className="text-muted">{copy.evidenceUnavailable}</p>
            ) : savedDetail?.summary === undefined ? (
              <p className="text-muted">{copy.loadingEvidence}</p>
            ) : (
              <p>{savedDetail.summary || copy.noEvidence}</p>
            )}
          </div>
          <GlassDialogFooter className="mt-5">
            {savedDetail?.error && (
              <GlassButton
                size="sm"
                onClick={() => savedDetail && onOpenBookmark(savedDetail.bookmark)}
              >
                {copy.retry}
              </GlassButton>
            )}
            <GlassDialogClose variant="solid">{strings.cancelButton === "Keep current search" ? "Close" : strings.cancelButton}</GlassDialogClose>
          </GlassDialogFooter>
        </GlassDialogContent>
      </GlassDialog>

      {/* Document Checklist Overview Dialog */}
      <GlassDialog open={checklistOpen} onOpenChange={setChecklistOpen}>
        <GlassDialogContent className="max-w-lg">
          <GlassDialogTitle>{sessionCopy.documentChecklist}</GlassDialogTitle>
          <GlassDialogDescription>{copy.privateSession}</GlassDialogDescription>
          <div className="laabh-scroll mt-4 max-h-[55vh] space-y-3 overflow-y-auto pr-1">
            {activeChecklists.length === 0 ? (
              <p className="rounded-xl border border-line bg-raised/60 p-4 text-sm text-muted">
                {sessionCopy.noChecklistActive}
              </p>
            ) : (
              activeChecklists.map((item) => (
                <div key={item.schemeId} className="space-y-2 rounded-xl border border-line bg-raised/50 p-3.5">
                  <h4 className="text-sm font-semibold text-ink">{item.schemeName}</h4>
                  {item.evaluation.readiness.documents.length === 0 ? (
                    <p className="text-xs text-muted">{copy.noChecklistListed}</p>
                  ) : (
                    <ul className="space-y-1.5">
                      {item.evaluation.readiness.documents.map((doc) => (
                        <li key={doc.document_id} className="flex items-center justify-between gap-2 text-xs">
                          <span className="text-ink">{doc.label ?? doc.document_id}</span>
                          <span className="shrink-0 rounded-md bg-accent-soft px-2 py-0.5 font-medium text-accent">
                            {doc.requirement === "mandatory" ? strings.mandatoryTag : strings.conditionalTag}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="text-xs text-muted">
                    {formatMessage(copy.documentsCount, { total: item.evaluation.readiness.documents.length })}
                  </p>
                </div>
              ))
            )}
          </div>
          <GlassDialogFooter className="mt-5">
            <GlassDialogClose variant="solid">OK</GlassDialogClose>
          </GlassDialogFooter>
        </GlassDialogContent>
      </GlassDialog>
    </>
  );
}
