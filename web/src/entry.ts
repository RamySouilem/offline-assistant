import type { AskEvent, Exchange, Rating, Source } from "./api";

export type Entry = {
  id: number;
  question: string;
  /** What came before it, if anything. */
  previous?: Exchange;
  /** A follow-up question, written out in full by the server. */
  understood?: string;
  open: boolean;
  state:
    | "sending"
    | "waiting"
    | "understanding"
    | "rephrasing"
    | "searching"
    | "reading"
    | "writing"
    | "done"
    | "stopped"
    | "failed";
  /** What the question became for the search, and what was searched ("iFixit", "332,301 passages"). */
  search?: { query: string; library: string; size: string };
  sources: Source[];
  text: string;
  cited: number[];
  error?: string;
  /** When the answer was complete, in milliseconds. */
  answeredAt?: number;
  ratingId: string;
  rating: Rating | null;
  /** Not asked just now: from an earlier visit, or shown again for a repeated question. */
  earlier?: boolean;
  /** An earlier answer that was asked for again on this visit. */
  shown?: boolean;
};

let lastId = 0;

export function newEntry(question: string, previous?: Exchange): Entry {
  lastId += 1;
  return {
    id: lastId,
    question,
    previous,
    open: true,
    state: "sending",
    sources: [],
    text: "",
    cited: [],
    ratingId: randomId(),
    rating: null,
  };
}

/** crypto.randomUUID only exists on https pages, and Dot is served over http. */
function randomId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function isFinished(entry: Entry): boolean {
  return ["done", "stopped", "failed"].includes(entry.state);
}

export function applyEvent(entry: Entry, event: AskEvent | { type: "stopped" }): Entry {
  switch (event.type) {
    case "waiting":
    case "understanding":
    case "rephrasing":
    case "stopped":
      return { ...entry, state: event.type };
    case "understood":
      return { ...entry, understood: event.question };
    case "searching":
      return { ...entry, state: "searching", search: event };
    case "sources":
      return { ...entry, state: "reading", sources: event.sources };
    case "text":
      return { ...entry, state: "writing", text: entry.text + event.text };
    case "done":
      return { ...entry, state: "done", cited: event.cited, answeredAt: Date.now() };
    case "error":
      return { ...entry, state: "failed", error: event.message };
    default:
      // A page that was left open can meet a newer server.
      return entry;
  }
}
