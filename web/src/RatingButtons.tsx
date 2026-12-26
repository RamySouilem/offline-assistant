import { useRef, useState } from "react";
import { type Rating, rate } from "./api";
import type { Entry } from "./entry";

const BUTTONS = [
  { value: "good", label: "Good answer", className: "up" },
  { value: "bad", label: "Bad answer", className: "down" },
] as const;

/** Thumbs up and down. Pressing the same one again takes the rating back. */
export function RatingButtons({ entry }: { entry: Entry }) {
  const [id] = useState(randomId);
  const [rating, setRating] = useState<Rating | null>(null);
  const [message, setMessage] = useState("");
  const saving = useRef(false);

  async function choose(value: Rating) {
    if (saving.current) return; // two requests could arrive in the wrong order
    saving.current = true;
    const next = rating === value ? null : value;
    setRating(next);
    setMessage("");
    try {
      await rate(id, next, {
        question: entry.question,
        query: entry.search?.query ?? "",
        answer: entry.text,
        sources: entry.sources,
        cited: entry.cited,
      });
      setMessage(next ? "Saved with the question and answer, to test Dot with." : "Rating removed.");
    } catch {
      setRating(rating);
      setMessage("The rating couldn't be saved. Try again.");
    } finally {
      saving.current = false;
    }
  }

  return (
    <div className="rating" role="group" aria-label="Rate this answer">
      {BUTTONS.map(({ value, label, className }) => (
        <button
          key={value}
          type="button"
          className={className}
          aria-label={label}
          title={label}
          aria-pressed={rating === value}
          onClick={() => void choose(value)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M7 10.5v10M7 10.5l4-7.5a2.6 2.6 0 0 1 2.6 2.6V9h5.1a2 2 0 0 1 2 2.3l-1.3 7.5a2 2 0 0 1-2 1.7H7M7 10.5H3.5v10H7" />
          </svg>
        </button>
      ))}
      <span role="status">{message}</span>
    </div>
  );
}

/** crypto.randomUUID only exists on https pages, and Dot is served over http. */
function randomId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}
