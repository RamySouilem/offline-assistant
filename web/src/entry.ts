import type { AskEvent, Source } from "./api";

export type Entry = {
  id: number;
  question: string;
  open: boolean;
  state:
    | "sending"
    | "waiting"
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
};

let lastId = 0;

export function newEntry(question: string): Entry {
  lastId += 1;
  return {
    id: lastId,
    question,
    open: true,
    state: "sending",
    sources: [],
    text: "",
    cited: [],
  };
}

export function isFinished(entry: Entry): boolean {
  return ["done", "stopped", "failed"].includes(entry.state);
}

export function applyEvent(entry: Entry, event: AskEvent | { type: "stopped" }): Entry {
  switch (event.type) {
    case "waiting":
    case "rephrasing":
    case "stopped":
      return { ...entry, state: event.type };
    case "searching":
      return { ...entry, state: "searching", search: event };
    case "sources":
      return { ...entry, state: "reading", sources: event.sources };
    case "text":
      return { ...entry, state: "writing", text: entry.text + event.text };
    case "done":
      return { ...entry, state: "done", cited: event.cited };
    case "error":
      return { ...entry, state: "failed", error: event.message };
    default:
      // A page that was left open can meet a newer server.
      return entry;
  }
}
