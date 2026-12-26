import { type Entry, newEntry } from "./entry";

const KEY = "history";
const KEPT = 50;

/** The answers of earlier visits, newest first. They are only kept in this browser. */
export function loadHistory(): Entry[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    if (!Array.isArray(saved)) return [];
    // The new entry gives a free id, and whatever an older version of the page didn't save.
    return saved.filter(isAnswer).map((entry) => {
      const fresh = newEntry(entry.question);
      return { ...fresh, ...entry, id: fresh.id, open: false, earlier: true, shown: false };
    });
  } catch {
    return [];
  }
}

export function saveHistory(entries: Entry[]): void {
  const answers = entries.filter(({ state }) => state === "done").slice(0, KEPT);
  try {
    localStorage.setItem(KEY, JSON.stringify(answers));
  } catch {
    // Storage can be full or blocked. The answers then last until the page is closed.
  }
}

/** An earlier answer to the same question, unless it was a bad one or found nothing. */
export function findAnswer(entries: Entry[], question: string): Entry | undefined {
  const wanted = simplify(question);
  return entries.find(
    (entry) =>
      entry.state === "done" &&
      entry.sources.length > 0 &&
      entry.rating !== "bad" &&
      simplify(entry.understood ?? entry.question) === wanted,
  );
}

function simplify(question: string): string {
  return question
    .toLowerCase()
    .replace(/[\s?.!؟]+/g, " ")
    .trim();
}

function isAnswer(value: unknown): value is Entry {
  const entry = value as Partial<Entry> | null;
  return (
    typeof entry?.question === "string" &&
    typeof entry.text === "string" &&
    entry.state === "done" &&
    Array.isArray(entry.sources) &&
    Array.isArray(entry.cited)
  );
}
