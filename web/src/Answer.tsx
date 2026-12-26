import { useRef, useState } from "react";
import type { Source } from "./api";
import { Balloon } from "./Balloon";
import type { Entry } from "./entry";
import LatticeLoader from "./react-bits/LatticeLoader";

const PROGRESS: Partial<Record<Entry["state"], string>> = {
  sending: "Sending the question",
  waiting: "Waiting for another question to finish",
  searching: "Searching iFixit",
  reading: "Reading the sources",
  writing: "Writing the answer",
};

export function Answer({ entry }: { entry: Entry }) {
  const sheet = useRef<HTMLElement>(null);
  const [pointed, setPointed] = useState<number | null>(null);
  const [leader, setLeader] = useState("");
  const notFound = entry.state === "done" && entry.sources.length === 0;

  /** Highlights a source and, next to a wide answer, draws the line that leads to it. */
  function point(number: number | null, citation?: HTMLElement) {
    setPointed(number);
    const target = sheet.current?.querySelector(`[data-source="${number}"] .balloon`);
    setLeader(citation && target ? leaderLine(sheet.current!, citation, target) : "");
  }

  return (
    <article ref={sheet} className={entry.sources.length > 0 ? "sheet with-sources" : "sheet"}>
      <h2 dir="auto">{entry.question}</h2>
      <div className="answer" aria-live="polite">
        {entry.text && (
          <p dir="auto">
            <Cited text={entry.text} sources={entry.sources} onPoint={point} />
          </p>
        )}
        {notFound && (
          <p>I couldn't find anything about this in iFixit. Try naming the brand and model.</p>
        )}
        {entry.error && <p className="error">{entry.error}</p>}
      </div>
      {entry.sources.length > 0 && (
        <section className="sources">
          <h3 id={`sources-${entry.id}`}>Sources</h3>
          <ol aria-labelledby={`sources-${entry.id}`}>
            {entry.sources.map((source, index) => {
              const used = entry.cited.includes(index + 1);
              return (
                <li
                  key={source.url}
                  data-source={index + 1}
                  className={pointed === index + 1 ? "pointed" : undefined}
                >
                  <Balloon number={index + 1} filled={used} />
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>
                  {used && <span className="visually-hidden"> (used in the answer)</span>}
                </li>
              );
            })}
          </ol>
        </section>
      )}
      <footer>
        <LatticeLoader
          status={
            entry.state === "failed" ? "error" : entry.state === "done" ? "done" : "working"
          }
          label={PROGRESS[entry.state] ?? ""}
          doneLabel="Finished in"
          errorLabel="Ended after"
          shape="square"
          color="var(--ink)"
          cellSize={5}
          fontSize={15}
          doneColor="var(--ink)"
          errorColor="var(--danger)"
        />
        {entry.state === "done" && !notFound && (
          <p>Answers can contain mistakes. Check the guide before a repair.</p>
        )}
      </footer>
      {leader && (
        <svg className="leader-line" aria-hidden="true">
          <path d={leader} pathLength={1} />
        </svg>
      )}
    </article>
  );
}

/** A slanted line and then a level one, as in a parts drawing. Empty when the sources are below. */
function leaderLine(sheet: HTMLElement, from: Element, to: Element): string {
  const origin = sheet.getBoundingClientRect();
  const start = from.getBoundingClientRect();
  const end = to.getBoundingClientRect();
  if (end.left <= start.right) return "";
  const x1 = start.right - origin.left;
  const y1 = start.top + start.height / 2 - origin.top;
  const x2 = end.left - origin.left;
  const y2 = end.top + end.height / 2 - origin.top;
  const slant = Math.min(Math.abs(y2 - y1), x2 - x1);
  return `M${x1} ${y1}L${x2 - slant} ${y1}L${x2} ${y2}`;
}

/** Turns [1] or [1, 2] into links to the sources. */
function Cited({
  text,
  sources,
  onPoint,
}: {
  text: string;
  sources: Source[];
  onPoint: (number: number | null, citation?: HTMLElement) => void;
}) {
  return text.split(/(\[[\d,\s]+\])/).map((part, position) => {
    if (position % 2 === 0) return part;
    const numbers = part.match(/\d+/g) ?? [];
    return numbers.map((digits) => {
      const number = Number(digits);
      const source = sources[number - 1];
      return source ? (
        <a
          key={`${position}-${digits}`}
          className="citation"
          href={source.url}
          target="_blank"
          rel="noreferrer"
          title={source.title}
          onPointerEnter={(event) => onPoint(number, event.currentTarget)}
          onPointerLeave={() => onPoint(null)}
          onFocus={(event) => onPoint(number, event.currentTarget)}
          onBlur={() => onPoint(null)}
        >
          <Balloon number={number} filled />
        </a>
      ) : null;
    });
  });
}
