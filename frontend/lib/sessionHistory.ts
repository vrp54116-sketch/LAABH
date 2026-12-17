import type { SearchModes, SearchSnapshot } from "./searchApi";

export type RecentSearch = Pick<SearchSnapshot, "query" | "answers" | "skipped_fields" | "show_results">;
export type Bookmark = { id: string; name: string };

export function datasetKey(modes?: SearchModes | null): string | null {
  return modes?.catalogue_fingerprint ? `${modes.data_mode}:${modes.catalogue_fingerprint}` : null;
}

export function rememberSearch(history: RecentSearch[], snapshot: SearchSnapshot): RecentSearch[] {
  const { query, answers, skipped_fields, show_results } = snapshot;
  return [{ query, answers, skipped_fields, show_results }, ...history.filter((entry) => entry.query !== query)].slice(0, 5);
}

export function officialLink(value: string | null) {
  if (!value || value.includes("\\")) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.port && !url.username && !url.password
      && /^(?:[a-z0-9-]+\.)+(?:gov|nic)\.in$/.test(url.hostname) ? url.href : null;
  } catch {
    return null;
  }
}
