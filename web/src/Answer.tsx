import { useEffect, useState } from "react";
import type { Source } from "./api";
import type { Entry } from "./entry";

const PROGRESS: Partial<Record<Entry["state"], string>> = {
  sending: "Sending the question",
  waiting: "Waiting for another question to finish",
  searching: "Searching iFixit",
  reading: "Reading the pages below",
};

export function Answer({ entry }: { entry: Entry }) {
  const progress = PROGRESS[entry.state];
  const notFound = entry.state === "done" && entry.sources.length === 0;
  return (
    <article>
      <h2 dir="auto">{entry.question}</h2>
      <div aria-live="polite">
        {progress && <Progress text={progress} startedAt={entry.startedAt} />}
        {entry.text && (
          <p className="answer" dir="auto">
            <Cited text={entry.text} sources={entry.sources} />
          </p>
        )}
        {notFound && (
          <p>I couldn't find anything about this in iFixit. Try naming the brand and model.</p>
        )}
        {entry.error && <p className="error">{entry.error}</p>}
      </div>
      {entry.sources.length > 0 && (
        <>
          <ol className="sources" aria-label="Sources">
            {entry.sources.map((source, index) => (
              <li key={source.url} className={entry.cited.includes(index + 1) ? "used" : undefined}>
                <a href={source.url} target="_blank" rel="noreferrer">
                  {source.title}
                </a>
              </li>
            ))}
          </ol>
          {entry.state === "done" && (
            <p className="note">Answers can contain mistakes. Check the guide before a repair.</p>
          )}
        </>
      )}
    </article>
  );
}

function Progress({ text, startedAt }: { text: string; startedAt: number }) {
  const [now, setNow] = useState(startedAt);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const seconds = Math.max(0, Math.round((now - startedAt) / 1000));
  return (
    <p className="progress">
      {text}
      {/* Hidden from screen readers, or they would read out every second. */}
      <span aria-hidden="true"> · {seconds} s</span>
    </p>
  );
}

/** Turns [1] or [1, 2] into links to the sources. */
function Cited({ text, sources }: { text: string; sources: Source[] }) {
  return text.split(/(\[[\d,\s]+\])/).map((part, position) => {
    if (position % 2 === 0) return part;
    const numbers = part.match(/\d+/g) ?? [];
    return numbers.map((number) => {
      const source = sources[Number(number) - 1];
      return source ? (
        <a
          key={`${position}-${number}`}
          className="citation"
          href={source.url}
          target="_blank"
          rel="noreferrer"
          title={source.title}
        >
          {number}
        </a>
      ) : null;
    });
  });
}
