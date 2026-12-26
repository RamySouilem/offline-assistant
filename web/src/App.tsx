import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { type AskEvent, ask } from "./api";
import { Answer } from "./Answer";
import { type Entry, applyEvent, newEntry } from "./entry";

const EXAMPLES = [
  "How do I replace the battery of an LG G5?",
  "Mon Xperia XZ1 Compact ne vibre plus",
  "كيف أغير بطارية Lenovo ThinkPad X201؟",
];

export function App() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [question, setQuestion] = useState("");
  const running = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => () => running.current?.abort(), []);

  function update(id: number, event: AskEvent) {
    setEntries((all) => all.map((entry) => (entry.id === id ? applyEvent(entry, event) : entry)));
  }

  async function submit(text: string) {
    const trimmed = text.trim();
    if (!trimmed || running.current) return;
    const entry = newEntry(trimmed);
    const controller = new AbortController();
    running.current = controller;
    setBusy(true);
    setQuestion("");
    setEntries((all) => [entry, ...all]);
    try {
      let finished = false;
      for await (const event of ask(trimmed, controller.signal)) {
        update(entry.id, event);
        finished = event.type === "done" || event.type === "error";
      }
      if (!finished) throw new Error("The connection closed before the answer was complete.");
    } catch (error) {
      const message = controller.signal.aborted
        ? "Stopped."
        : error instanceof Error
          ? error.message
          : String(error);
      update(entry.id, { type: "error", message });
    } finally {
      running.current = null;
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(question);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit(question);
    }
  }

  return (
    <main>
      <header>
        <h1>Offline assistant</h1>
        <p>Repair questions, answered from iFixit on this server.</p>
      </header>

      <form onSubmit={onSubmit}>
        <label htmlFor="question">Your question</label>
        <textarea
          id="question"
          dir="auto"
          rows={2}
          maxLength={500}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={onKeyDown}
          aria-describedby="hint"
        />
        <div className="actions">
          <p id="hint">Name the brand and model. Each question is answered on its own.</p>
          {busy ? (
            <button type="button" className="stop" onClick={() => running.current?.abort()}>
              Stop
            </button>
          ) : (
            <button type="submit" disabled={!question.trim()}>
              Ask
            </button>
          )}
        </div>
      </form>

      {entries.length === 0 && (
        <section className="examples" aria-label="Examples">
          {EXAMPLES.map((example) => (
            <button key={example} type="button" dir="auto" onClick={() => void submit(example)}>
              {example}
            </button>
          ))}
        </section>
      )}

      {entries.map((entry) => (
        <Answer key={entry.id} entry={entry} />
      ))}
    </main>
  );
}
