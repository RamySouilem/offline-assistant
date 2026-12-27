import { useRef, useState } from "react";
import type { Rating, Source } from "./api";
import { Balloon } from "./Balloon";
import { type Entry, isFinished } from "./entry";
import { RatingButtons } from "./RatingButtons";
import LatticeLoader from "./react-bits/LatticeLoader";

const STEPS = ["Rephrase", "Search", "Read", "Write"];

/** The position in STEPS. */
const STEP: Partial<Record<Entry["state"], number>> = {
  understanding: 0,
  rephrasing: 0,
  searching: 1,
  reading: 2,
  writing: 3,
};

type Props = {
  entry: Entry;
  onToggle: () => void;
  onStop: () => void;
  onAskAgain: () => void;
  /** Asks a misunderstood follow-up again, as a question of its own. */
  onAskAlone: () => void;
  onRate: (rating: Rating | null) => void;
};

export function Answer({ entry, onToggle, onStop, onAskAgain, onAskAlone, onRate }: Props) {
  const sheet = useRef<HTMLElement>(null);
  const [pointed, setPointed] = useState<number | null>(null);
  const [leader, setLeader] = useState("");
  const working = !isFinished(entry);
  const notFound = entry.state === "done" && entry.sources.length === 0;
  const hasSources = entry.sources.length > 0;

  /** Highlights a source and, next to a wide answer, draws the line that leads to it. */
  function point(number: number | null, citation?: HTMLElement) {
    setPointed(number);
    const target = sheet.current?.querySelector(`[data-source="${number}"] .balloon`);
    setLeader(citation && target ? leaderLine(sheet.current!, citation, target) : "");
  }

  return (
    <article ref={sheet} className={hasSources || working ? "sheet with-sources" : "sheet"}>
      <h2>
        <button type="button" dir="auto" aria-expanded={entry.open} onClick={onToggle}>
          <span>{entry.question}</span>
          <svg className="chevron" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M3 5.5 8 10.5 13 5.5" />
          </svg>
        </button>
      </h2>
      {/* Hidden rather than removed, or the timer would start again. */}
      <div className="answer" hidden={!entry.open}>
        {entry.understood && (
          <p className="understood">
            Understood as “<span dir="auto">{entry.understood}</span>”.{" "}
            <button type="button" onClick={onAskAlone}>
              Ask it as a new question
            </button>
          </p>
        )}
        <div aria-live="polite">
          {entry.text && (
            <p dir="auto">
              <Cited text={entry.text} sources={entry.sources} onPoint={point} />
            </p>
          )}
          {notFound && (
            <p>
              I couldn't find anything about this
              {entry.search && <> with the search “{entry.search.query}”</>}. Try other words, or
              name the brand and model for a repair.
            </p>
          )}
          {entry.state === "stopped" && <p>Stopped.</p>}
          {entry.error && <p className="error">{entry.error}</p>}
        </div>
        {working && !entry.text && <Preview entry={entry} />}
        {(entry.state === "failed" || entry.state === "stopped") && (
          <button type="button" className="secondary" onClick={onAskAgain}>
            Ask again
          </button>
        )}
      </div>
      {(hasSources || working) && (
        <section className="sources" hidden={!entry.open}>
          <h3 id={`sources-${entry.id}`}>Sources</h3>
          {hasSources ? (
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
                    <div>
                      <a href={source.url} target="_blank" rel="noreferrer">
                        {source.title}
                      </a>
                      {used && <span className="visually-hidden"> (used in the answer)</span>}
                      {source.passages && <Passages texts={source.passages} />}
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <SourcesSkeleton />
          )}
        </section>
      )}
      <footer hidden={!entry.open}>
        {working && <Steps current={STEP[entry.state] ?? -1} />}
        {entry.earlier ? (
          <p>Answered {when(entry.answeredAt)}</p>
        ) : (
        <LatticeLoader
          status={working ? "working" : entry.state === "done" ? "done" : "error"}
          label={progress(entry)}
          doneLabel="Finished in"
          errorLabel="Ended after"
          shape="square"
          color="var(--ink)"
          cellSize={5}
          fontSize={15}
          doneColor="var(--ink)"
          errorColor={entry.state === "failed" ? "var(--danger)" : "var(--ink)"}
        />
        )}
        {working && (
          <button type="button" className="secondary" onClick={onStop}>
            Stop
          </button>
        )}
        {entry.state === "done" && !notFound && (
          <p>Answers can contain mistakes. Check the sources.</p>
        )}
        {entry.state === "done" && (
          <>
            <RatingButtons entry={entry} onRate={onRate} />
            {entry.earlier && (
              <button type="button" className="secondary" onClick={onAskAgain}>
                Ask again
              </button>
            )}
          </>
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

/** The text found on a page, to check the answer without leaving. Both libraries are in English. */
function Passages({ texts }: { texts: string[] }) {
  return (
    <details>
      <summary>{texts.length === 1 ? "Passage" : "Passages"}</summary>
      <div lang="en" dir="ltr" tabIndex={0}>
        {texts.map((text, index) => (
          <p key={index}>{text}</p>
        ))}
      </div>
    </details>
  );
}

function when(time?: number): string {
  if (!time) return "earlier";
  return `on ${new Date(time).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}`;
}

/** What the server is doing right now, from the events it sends. */
function progress({ state, search, sources }: Entry): string {
  switch (state) {
    case "sending":
      return "Sending the question";
    case "waiting":
      return "Waiting for another question to finish";
    case "understanding":
      return "Working out what the question is about";
    case "rephrasing":
      return "Turning the question into a search";
    case "searching":
      return `Searching ${search?.library} (${search?.size}) for “${search?.query}”`;
    case "reading":
      return sources.length === 1 ? "Reading 1 page" : `Reading ${sources.length} pages`;
    case "writing":
      return "Writing the answer";
    default:
      return "";
  }
}

/** Hidden from screen readers, which hear the same from the label below it. */
function Steps({ current }: { current: number }) {
  return (
    <ol className="steps" aria-hidden="true">
      {STEPS.map((step, index) => (
        <li key={step} className={index < current ? "past" : index === current ? "current" : ""}>
          {step}
        </li>
      ))}
    </ol>
  );
}

/** Something to read while the model reads: the first passage that was found. */
function Preview({ entry }: { entry: Entry }) {
  const source = entry.sources[0];
  const passage = source?.passages?.[0];
  if (!passage) return <Skeleton lines={3} />;
  return (
    <figure className="preview">
      <figcaption>
        From “{source.title}”, while Dot writes the answer:
      </figcaption>
      <blockquote lang="en" dir="ltr">
        {passage}
      </blockquote>
    </figure>
  );
}

function Skeleton({ lines }: { lines: number }) {
  return (
    <div className="skeleton" aria-hidden="true">
      {Array.from({ length: lines }, (_, line) => (
        <span key={line} />
      ))}
    </div>
  );
}

/** As many rows as there will be sources. */
function SourcesSkeleton() {
  return (
    <ol className="skeleton" aria-hidden="true">
      {[1, 2, 3].map((number) => (
        <li key={number}>
          <Balloon number={number} filled={false} />
          <span />
        </li>
      ))}
    </ol>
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

/** Turns [1] or [1, 2] into links to the sources. Arabic answers can have Arabic digits. */
function Cited({
  text,
  sources,
  onPoint,
}: {
  text: string;
  sources: Source[];
  onPoint: (number: number | null, citation?: HTMLElement) => void;
}) {
  return text.split(/(\[[\d٠-٩,،\s]+\])/).map((part, position) => {
    if (position % 2 === 0) return part;
    const numbers = part.match(/[\d٠-٩]+/g) ?? [];
    return numbers.map((digits) => {
      const number = Number(digits.replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit))));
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
