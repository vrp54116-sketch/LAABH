"use client";

import { ArrowUp, CheckCircle2, FileText, LoaderCircle, Mic, Paperclip, Plus, ShieldAlert, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState, type ChangeEvent, type RefObject } from "react";

import { GlassButton } from "@/components/liquid-glass/glass-button";
import { GlassLayer } from "@/components/liquid-glass/glass-layer";
import {
  GlassPopover,
  GlassPopoverClose,
  GlassPopoverContent,
  GlassPopoverDescription,
  GlassPopoverTitle,
  GlassPopoverTrigger,
} from "@/components/liquid-glass/glass-popover";
import {
  DOCUMENT_TYPE_OPTIONS,
  documentTypeLabel,
  parseLocalAttachment,
  type DocumentTypeId,
  type ParsedAttachmentResult,
} from "../lib/documentParser";
import { useMessages } from "../lib/i18n";
import type { Locale } from "../lib/searchState";
import { useTheme } from "../lib/theme";

export type SessionAttachment = ParsedAttachmentResult;

interface ComposerProps {
  locale: Locale;
  query: string;
  onQueryChange: (next: string) => void;
  onSubmit: () => void;
  pending: boolean;
  submitted: boolean;
  privacyWarning: boolean;
  sanitizedPhrase: string;
  onApplySanitized: (phrase: string) => void;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  attachments: SessionAttachment[];
  onAddAttachments: (files: SessionAttachment[]) => void;
  onUpdateAttachment: (id: string, patch: Partial<SessionAttachment>) => void;
  onRemoveAttachment: (id: string) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function Composer({
  locale,
  query,
  onQueryChange,
  onSubmit,
  pending,
  submitted,
  privacyWarning,
  sanitizedPhrase,
  onApplySanitized,
  textareaRef,
  attachments,
  onAddAttachments,
  onUpdateAttachment,
  onRemoveAttachment,
}: ComposerProps) {
  const { workspace: copy, session: sessionCopy, ui: strings } = useMessages(locale);
  const { resolved } = useTheme();
  const composing = useRef(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const glassHostRef = useRef<HTMLFormElement>(null);
  const [focused, setFocused] = useState(false);

  // Auto-expand textarea height smoothly with content
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const maxHeight = submitted ? 140 : 180;
    el.style.height = `${Math.min(el.scrollHeight, maxHeight)}px`;
    glassHostRef.current?.dispatchEvent(new CustomEvent("glass-measure"));
  }, [query, submitted, attachments.length, privacyWarning, textareaRef]);

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    if (files.length === 0) return;
    event.target.value = "";
    const parsed = await Promise.all(
      files.map((file) =>
        parseLocalAttachment(
          file,
          `${file.name}-${file.size}-${crypto.randomUUID().slice(0, 6)}`,
        ),
      ),
    );
    onAddAttachments(parsed);
  };

  const canSubmit = Boolean(query.trim()) && !pending;

  return (
    <motion.div
      layout
      transition={{ type: "spring", stiffness: 320, damping: 32 }}
      className="composer-region w-full"
    >
      <form
        ref={glassHostRef}
        data-glass-host=""
        aria-controls="guided-steps"
        aria-describedby={pending ? "search-progress" : undefined}
        onSubmit={(event) => {
          event.preventDefault();
          if (!composing.current && !pending) onSubmit();
        }}
        className={`laabh-glass-fallback relative flex flex-col rounded-[26px] transition-shadow duration-200 ${
          focused ? "ring-1 ring-accent-border" : ""
        }`}
      >
        <GlassLayer
          key={resolved}
          material="clear"
          blur={14}
          tint={resolved === "dark" ? 0.52 : 0.76}
          swell={false}
          pull={false}
        />

        {/* Attachment Preview Area */}
        <AnimatePresence initial={false}>
          {attachments.length > 0 && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.18 }}
              className="relative z-10 overflow-hidden px-4 pt-3"
            >
              <div className="flex flex-col gap-2">
                {attachments.map((file) => (
                  <motion.div
                    key={file.id}
                    initial={{ opacity: 0, scale: 0.96 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.96 }}
                    transition={{ duration: 0.16 }}
                    className="flex flex-col gap-1.5 rounded-xl border border-line bg-panel/85 px-3 py-2 text-xs text-ink"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <FileText size={14} className="shrink-0 text-accent" />
                        <span className="max-w-[180px] truncate font-medium">{file.name}</span>
                        <span className="text-[11px] text-muted">{formatBytes(file.size)}</span>
                        {file.confirmed && file.confirmedType !== "unknown" && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-2 py-0.5 text-[10px] font-medium text-accent">
                            <CheckCircle2 size={11} />
                            {documentTypeLabel(file.confirmedType, locale)}
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5">
                        <select
                          aria-label={`Document type for ${file.name}`}
                          value={file.confirmedType}
                          onChange={(e) => {
                            const nextType = e.target.value as DocumentTypeId;
                            onUpdateAttachment(file.id, {
                              confirmedType: nextType,
                              confirmed: nextType !== "unknown",
                            });
                          }}
                          className="rounded-lg border border-line bg-raised px-2 py-1 text-[11px] text-ink outline-none focus:border-accent"
                        >
                          <option value="unknown">{documentTypeLabel("unknown", locale)}</option>
                          {DOCUMENT_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.id} value={opt.id}>
                              {opt.labels[locale] ?? opt.labels.en}
                            </option>
                          ))}
                        </select>
                        {!file.confirmed && file.confirmedType !== "unknown" && (
                          <button
                            type="button"
                            onClick={() => onUpdateAttachment(file.id, { confirmed: true })}
                            className="rounded-lg bg-accent px-2 py-1 text-[11px] font-medium text-accent-ink"
                          >
                            Confirm
                          </button>
                        )}
                        <button
                          type="button"
                          aria-label={`${sessionCopy.removeAttachment} ${file.name}`}
                          onClick={() => onRemoveAttachment(file.id)}
                          className="grid size-6 place-items-center rounded-md text-muted transition-colors hover:bg-raised hover:text-ink"
                        >
                          <X size={12} />
                        </button>
                      </div>
                    </div>

                    {file.error ? (
                      <p className="text-[11px] text-amber-600 dark:text-amber-400">
                        Unsupported format. Please upload a text-based PDF, DOCX, or TXT file.
                      </p>
                    ) : file.isScanned ? (
                      <p className="text-[11px] text-amber-600 dark:text-amber-400">
                        Scanned / image PDF detected — no readable text found locally. Please select the document type manually above.
                      </p>
                    ) : file.previewSnippet ? (
                      <p className="truncate text-[11px] text-muted" title={file.previewSnippet}>
                        Preview: {file.previewSnippet}
                      </p>
                    ) : null}
                  </motion.div>
                ))}
              </div>
              <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-muted">
                <Paperclip size={11} />
                {sessionCopy.attachmentPrivacy}
              </p>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Textarea */}
        <div className="relative z-10 px-4 pt-3.5 pb-1">
          <label className="sr-only" htmlFor="search-query">
            {copy.yourSearch}
          </label>
          <textarea
            id="search-query"
            ref={textareaRef}
            rows={submitted ? 1 : 2}
            maxLength={1000}
            autoComplete="off"
            value={query}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            onChange={(event) => onQueryChange(event.target.value)}
            placeholder={copy.placeholder}
            aria-describedby={privacyWarning ? "search-privacy search-warning" : "search-privacy"}
            onCompositionStart={() => {
              composing.current = true;
            }}
            onCompositionEnd={() => {
              composing.current = false;
            }}
            onKeyDown={(event) => {
              if (
                event.key !== "Enter" ||
                event.shiftKey ||
                composing.current ||
                event.nativeEvent.isComposing ||
                event.nativeEvent.keyCode === 229
              ) {
                return;
              }
              event.preventDefault();
              if (!event.repeat) event.currentTarget.form?.requestSubmit();
            }}
            className="laabh-scroll block w-full resize-none bg-transparent text-[15px] leading-relaxed text-ink outline-none placeholder:text-muted focus-visible:outline-none"
          />
        </div>

        {/* Privacy warning */}
        <AnimatePresence initial={false}>
          {privacyWarning && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="relative z-10 mx-4 mb-2 overflow-hidden rounded-xl border border-accent-border bg-accent-soft p-3 text-xs text-ink"
            >
              <div className="flex items-start gap-2">
                <ShieldAlert size={15} className="mt-0.5 shrink-0 text-accent" />
                <div className="flex-1 space-y-2">
                  <p id="search-warning" role="alert">
                    {copy.privacyWarning}
                  </p>
                  <GlassButton
                    size="sm"
                    onClick={() => {
                      onApplySanitized(sanitizedPhrase);
                      textareaRef.current?.focus();
                    }}
                  >
                    {copy.privacyRemove}
                  </GlassButton>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Bottom Action Bar (40px row: md buttons, 8px+ gaps) */}
        <div className="relative z-10 flex items-center justify-between gap-2 px-3 pt-1 pb-3">
          <div className="flex items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.docx,.txt"
              className="hidden"
              onChange={handleFileChange}
            />
            <GlassButton
              key={`attach-${resolved}`}
              type="button"
              size="md"
              className="w-10 !px-0"
              aria-label={sessionCopy.attachFile}
              title={sessionCopy.attachFile}
              onClick={() => fileInputRef.current?.click()}
            >
              <Plus size={18} />
            </GlassButton>

            <GlassPopover key={`voice-${resolved}`} from="top">
              <GlassPopoverTrigger
                type="button"
                aria-label={copy.voiceTitle}
                title={copy.voiceTitle}
                className="inline-flex h-10 w-10 items-center justify-center rounded-full"
              >
                <Mic size={16} />
              </GlassPopoverTrigger>
              <GlassPopoverContent over="edge" side="top" className="max-w-xs">
                <GlassPopoverTitle>{copy.voiceTitle}</GlassPopoverTitle>
                <GlassPopoverDescription className="mt-1 text-xs leading-relaxed">
                  {copy.voiceHelp}
                </GlassPopoverDescription>
                <div className="mt-3 flex justify-end">
                  <GlassPopoverClose variant="solid">OK</GlassPopoverClose>
                </div>
              </GlassPopoverContent>
            </GlassPopover>

            <span id="search-privacy" className="hidden pl-1 text-xs text-muted sm:inline">
              {submitted ? copy.inputLanguages : copy.privacy}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <GlassButton
              key={`submit-${resolved}-${canSubmit}`}
              type="submit"
              size="md"
              material={canSubmit ? "tinted" : "clear"}
              disabled={!query.trim()}
              aria-disabled={pending}
              aria-label={strings.searchButton}
              title={`${strings.searchButton} (Enter)`}
              className={`w-10 !px-0 rounded-full ${
                canSubmit
                  ? "bg-accent text-accent-ink"
                  : "text-muted"
              }`}
            >
              {pending ? (
                <LoaderCircle size={17} className="animate-spin" />
              ) : (
                <ArrowUp size={18} />
              )}
            </GlassButton>
          </div>
        </div>
      </form>

      {!submitted && (
        <p className="mt-2.5 text-center text-xs text-muted sm:hidden">
          {copy.privacy}
        </p>
      )}
    </motion.div>
  );
}
