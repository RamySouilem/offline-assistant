import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { ask, type Exchange, type Rating, warmUp } from "./api";
import { Answer } from "./Answer";
import { Balloon } from "./Balloon";
import { type Entry, applyEvent, isFinished, newEntry } from "./entry";
import { findAnswer, loadHistory, saveHistory } from "./history";
import { LibraryDrawing } from "./LibraryDrawing";
import { Logo } from "./Logo";
import { ThemeSwitch } from "./ThemeSwitch";

/** The server shortens longer questions. */
const MAX_QUESTION = 500;

/** Each one is about the part with the same number in the drawing. */
const EXAMPLES = [
  "How do I replace the battery of an LG G5?",
  "Quelle est la plus haute montagne d'Afrique ?",
  "من هو ابن خلدون؟",
];

export function App() {
  const [entries, setEntries] = useState<Entry[]>(loadHistory);
  /** What "Clear history" removed, for "Undo". */
  const [cleared, setCleared] = useState<Entry[]>([]);
  const [question, setQuestion] = useState("");
  const running = useRef(new Map<number, AbortController>());
  const [part, setPart] = useState<number | null>(null);

  useEffect(() => {
    const controllers = running.current;
    return () => controllers.forEach((controller) => controller.abort());
  }, []);

  useEffect(() => {
    warmUp();
    // The server unloads the model after a few minutes without questions.
    const onReturn = () => {
      if (document.visibilityState === "visible") warmUp();
    };
    document.addEventListener("visibilitychange", onReturn);
    return () => document.removeEventListener("visibilitychange", onReturn);
  }, []);

  useEffect(() => {
    // Not for every word of an answer.
    if (entries.every(isFinished)) saveHistory(entries);
  }, [entries]);

  function update(id: number, event: Parameters<typeof applyEvent>[1]) {
    setEntries((all) => all.map((entry) => (entry.id === id ? applyEvent(entry, event) : entry)));
  }

  /** The question appears at once, before the server has answered. */
  async function submit(text: string, previous?: Exchange, replacedId?: number) {
    const trimmed = text.trim();
    if (!trimmed) return;
    setCleared([]);
    const known = replacedId === undefined && findAnswer(entries, trimmed);
    if (known) {
      setEntries((all) => [
        { ...known, open: true, earlier: true, shown: true },
        ...all.filter(({ id }) => id !== known.id).map(fold),
      ]);
      return;
    }
    const entry = newEntry(trimmed, previous);
    const controller = new AbortController();
    running.current.set(entry.id, controller);
    setEntries((all) => [
      entry,
      // Earlier answers fold away. One that is still being written stays open.
      ...all.filter(({ id }) => id !== replacedId).map(fold),
    ]);
    try {
      let finished = false;
      for await (const event of ask(trimmed, previous, controller.signal)) {
        update(entry.id, event);
        finished = event.type === "done" || event.type === "error";
      }
      if (!finished) throw new Error("The connection closed before the answer was complete.");
    } catch (error) {
      if (controller.signal.aborted) {
        update(entry.id, { type: "stopped" });
      } else {
        const message = error instanceof Error ? error.message : String(error);
        update(entry.id, { type: "error", message });
      }
    } finally {
      running.current.delete(entry.id);
    }
  }

  function submitTyped() {
    void submit(question, lastExchange(current));
    setQuestion("");
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    submitTyped();
  }

  function toggle(id: number) {
    setEntries((all) =>
      all.map((entry) => (entry.id === id ? { ...entry, open: !entry.open } : entry)),
    );
  }

  function onRate(id: number, rating: Rating | null) {
    setEntries((all) => all.map((entry) => (entry.id === id ? { ...entry, rating } : entry)));
  }

  function clearHistory() {
    setCleared(entries.filter(isFinished));
    setEntries((all) => all.filter((entry) => !isFinished(entry)));
  }

  function undoClear() {
    setEntries((all) => [...all, ...cleared]);
    setCleared([]);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submitTyped();
    }
  }

  const current = entries.filter((entry) => !entry.earlier || entry.shown);
  const earlier = entries.filter((entry) => entry.earlier && !entry.shown);
  const asked = current.length > 0;
  const answer = (entry: Entry) => (
    <Answer
      key={entry.id}
      entry={entry}
      onToggle={() => toggle(entry.id)}
      onStop={() => running.current.get(entry.id)?.abort()}
      onAskAgain={() => void submit(entry.question, entry.previous, entry.id)}
      onAskAlone={() => {
        running.current.get(entry.id)?.abort();
        void submit(entry.question, undefined, entry.id);
      }}
      onRate={(rating) => onRate(entry.id, rating)}
    />
  );
  const tooLong = question.trim().length > MAX_QUESTION;
  return (
    <>
      <header>
        <Logo />
        <p>Answers from Wikipedia and iFixit, offline</p>
        <ThemeSwitch />
      </header>
      <main className={asked ? "asked" : "start"}>
        <form onSubmit={onSubmit}>
          <h1>
            <label htmlFor="question">
              {asked ? "What else do you want to know?" : "What do you want to know?"}
            </label>
          </h1>
          <div className="field">
            <textarea
              id="question"
              dir="auto"
              rows={2}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={onKeyDown}
              aria-describedby="hint"
            />
            <button type="submit" disabled={!question.trim()}>
              Ask
            </button>
          </div>
          <p id="hint">
            {tooLong
              ? `Only the first ${MAX_QUESTION} characters will be used.`
              : asked
                ? "This can be a follow-up to the last answer, like “how long does it take?”"
                : "For a repair, name the brand and model."}
          </p>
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
            <LibraryDrawing
              active={part}
              onActive={setPart}
              onPick={(number) => void submit(EXAMPLES[number - 1]!)}
            />
          </>
        )}

        {current.map(answer)}
        {(earlier.length > 0 || cleared.length > 0) && (
          <section className="history" aria-labelledby="history">
            <h2 id="history">Earlier questions</h2>
            {cleared.length > 0 ? (
              <button type="button" className="secondary" onClick={undoClear}>
                Undo
              </button>
            ) : (
              <button type="button" className="secondary" onClick={clearHistory}>
                Clear history
              </button>
            )}
            <p role="status">
              {cleared.length > 0 ? "History cleared." : "Only saved in this browser."}
            </p>
            {earlier.map(answer)}
          </section>
        )}
      </main>
    </>
  );
}

/** What a follow-up question points back to: the newest answer on the page. */
function lastExchange(entries: Entry[]): Exchange | undefined {
  const last = entries.find(({ state, sources }) => state === "done" && sources.length > 0);
  return last && { question: last.understood ?? last.question, answer: last.text };
}

/** Earlier answers fold away. One that is still being written stays open. */
function fold(entry: Entry): Entry {
  return isFinished(entry) ? { ...entry, open: false } : entry;
}
