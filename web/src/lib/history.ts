import type { HistoryEntry } from "../types";

const KEY = "image-to-pbr.history.v1";
const MAX_ENTRIES = 10;
const MAX_THUMB_CHARS = 20_000;

function isEntry(value: unknown): value is HistoryEntry {
  if (!value || typeof value !== "object") return false;
  const entry = value as Partial<HistoryEntry>;
  return (
    typeof entry.id === "string" &&
    typeof entry.createdAt === "number" &&
    typeof entry.thumb === "string" &&
    entry.thumb.startsWith("data:image/") &&
    entry.thumb.length <= MAX_THUMB_CHARS
  );
}

export function loadHistory(): HistoryEntry[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isEntry).slice(0, MAX_ENTRIES);
  } catch {
    return [];
  }
}

/** Persist newest-first, dropping the oldest entries if storage is full. */
function persist(entries: HistoryEntry[]): HistoryEntry[] {
  let next = entries.slice(0, MAX_ENTRIES);
  while (next.length > 0) {
    try {
      localStorage.setItem(KEY, JSON.stringify(next));
      return next;
    } catch {
      next = next.slice(0, next.length - 1);
    }
  }
  try {
    localStorage.removeItem(KEY);
  } catch {
    // ignore
  }
  return [];
}

export function addHistory(entry: HistoryEntry): HistoryEntry[] {
  if (!entry.thumb || entry.thumb.length > MAX_THUMB_CHARS) {
    return loadHistory();
  }
  const rest = loadHistory().filter((item) => item.id !== entry.id);
  return persist([entry, ...rest]);
}

export function clearHistory(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}
