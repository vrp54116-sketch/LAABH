import { readFile } from "node:fs/promises";
import { join } from "node:path";

import english from "../locales/en";

function withFallback<T extends object>(defaults: T, override: unknown): T {
  const values = override && typeof override === "object" ? override as Record<string, unknown> : {};
  return Object.fromEntries(Object.entries(defaults).map(([id, fallback]) => {
    const value = values[id];
    return [id, typeof fallback === "object" ? withFallback(fallback, value)
      : typeof value === "string" && value.trim() ? value : fallback];
  })) as T;
}

async function loadLocale(locale: "hi" | "hi-Latn") {
  try {
    const file = await readFile(join(process.cwd(), "locales", `${locale}.json`), "utf8");
    return withFallback(english, JSON.parse(file));
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "ENOENT" && !(error instanceof SyntaxError)) throw error;
    return english;
  }
}

export async function loadMessages() {
  const [hi, hinglish] = await Promise.all([loadLocale("hi"), loadLocale("hi-Latn")]);
  return { hi, "hi-Latn": hinglish };
}
