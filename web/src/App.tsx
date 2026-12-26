import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { type AskEvent, ask } from "./api";
import { Answer } from "./Answer";
import { Balloon } from "./Balloon";
import { type Entry, applyEvent, newEntry } from "./entry";
import { Logo } from "./Logo";
import { PhoneDrawing } from "./PhoneDrawing";

/** Each one is about the part with the same number in the drawing. */
const EXAMPLES = [
  "How do I replace the battery of an LG G5?",
  "Mon Xperia XZ1 Compact ne vibre plus",
  "الكاميرا الأمامية في سامسونج جالاكسي S23 لا تعمل",
];

export function App() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [question, setQuestion] = useState("");
  const running = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [part, setPart] = useState<number | null>(null);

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

  const asked = entries.length > 0;
  return (
    <>
      <header>
        <Logo />
        <span className="arabic-name" lang="ar" dir="rtl">
          دليل
        </span>
        <p>Repair answers from iFixit, offline</p>
      </header>
      <main className={asked ? "asked" : "start"}>
        <form onSubmit={onSubmit}>
          <h1>
            <label htmlFor="question">
              {asked ? "What else needs fixing?" : "What needs fixing?"}
            </label>
          </h1>
          <div className="field">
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
          <p id="hint">Name the brand and model. Each question is answered on its own.</p>
        </form>

        {!asked && (
          <>
            <ol className="examples" aria-label="Examples">
              {EXAMPLES.map((example, index) => (
                <li key={example}>
                  <button
                    type="button"
                    className={part === index + 1 ? "active" : undefined}
                    onClick={() => void submit(example)}
                    onPointerEnter={() => setPart(index + 1)}
                    onPointerLeave={() => setPart(null)}
                    onFocus={() => setPart(index + 1)}
                    onBlur={() => setPart(null)}
                  >
                    <Balloon number={index + 1} filled />
                    <span dir="auto">{example}</span>
                  </button>
                </li>
              ))}
            </ol>
            <PhoneDrawing
              active={part}
              onActive={setPart}
              onPick={(number) => void submit(EXAMPLES[number - 1]!)}
            />
          </>
        )}

        {entries.map((entry) => (
          <Answer key={entry.id} entry={entry} />
        ))}
      </main>
    </>
  );
}
