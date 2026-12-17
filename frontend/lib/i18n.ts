"use client";

import { createContext, useContext } from "react";

import english from "../locales/en";
import type { Locale } from "./searchState";

export type Messages = typeof english;
export const MessagesContext = createContext<Partial<Record<Locale, Messages>>>({});

export function useMessages(locale: Locale) {
  return useContext(MessagesContext)[locale] ?? english;
}

export function formatMessage(template: string, values: Record<string, string | number>) {
  return template.replace(/\{(\w+)\}/g, (placeholder, key: string) => String(values[key] ?? placeholder));
}

export function localizedLabel(locale: Locale, fallback: string, labels?: Record<string, string>) {
  return labels?.[locale] || labels?.en || fallback;
}

export const EXAMPLE_QUERIES = [
  { id: "exampleBroad", query: "Mujhe college ki fees bharne mein dikkat ho rahi hai.", lang: "hi-Latn" },
  { id: "exampleTuition", query: "I need help with college tuition fees only.", lang: "en" },
  { id: "exampleNone", query: "I need help buying a telescope.", lang: "en" },
] as const;
