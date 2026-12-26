import type { AskEvent, Source } from "./api";

export type Entry = {
  id: number;
  question: string;
  startedAt: number;
  state: "sending" | "waiting" | "searching" | "reading" | "writing" | "done" | "failed";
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
    startedAt: Date.now(),
    state: "sending",
    sources: [],
    text: "",
    cited: [],
  };
}

export function applyEvent(entry: Entry, event: AskEvent): Entry {
  switch (event.type) {
    case "waiting":
    case "searching":
      return { ...entry, state: event.type };
    case "sources":
      return { ...entry, state: "reading", sources: event.sources };
    case "text":
      return { ...entry, state: "writing", text: entry.text + event.text };
    case "done":
      return { ...entry, state: "done", cited: event.cited };
    case "error":
      return { ...entry, state: "failed", error: event.message };
  }
}
