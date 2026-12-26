/** `passages` is the text that Dot found on the page. */
export type Source = { title: string; url: string; passages?: string[] };

export type AskEvent =
  | { type: "waiting" }
  | { type: "understanding" }
  | { type: "understood"; question: string }
  | { type: "rephrasing" }
  | { type: "searching"; query: string; library: string; size: string }
  | { type: "sources"; sources: Source[] }
  | { type: "text"; text: string }
  | { type: "done"; cited: number[] }
  | { type: "error"; message: string };

/** The question and answer that a follow-up question can point back to. */
export type Exchange = { question: string; answer: string };

/** Yields what the server sends, one event per line, as soon as each arrives. */
export async function* ask(
  question: string,
  previous: Exchange | undefined,
  signal: AbortSignal,
): AsyncGenerator<AskEvent> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, previous }),
    signal,
  }).catch((error: unknown) => {
    if (signal.aborted) throw error;
    throw new Error("Dot can't be reached. Check that this device is connected to Tailscale.");
  });
  if (!response.ok || !response.body) {
    throw new Error(`The server answered with status ${response.status}.`);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    // A chunk can end in the middle of a line.
    const lines = (rest + value).split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) {
      if (line.trim()) yield JSON.parse(line) as AskEvent;
    }
  }
}

/** Asks the server to load the language model, so that the first answer comes faster. */
export function warmUp(): void {
  // If this fails, the first answer only takes longer.
  fetch("/api/warm-up", { method: "POST" }).catch(() => {});
}

export type Rating = "good" | "bad";

export type RatedAnswer = {
  question: string;
  query: string;
  answer: string;
  sources: Source[];
  cited: number[];
};

/** Saves the rating with the whole answer. Null takes an earlier rating back. */
export async function rate(id: string, rating: Rating | null, answer: RatedAnswer): Promise<void> {
  const response = await fetch(`/api/ratings/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      rating,
      ...answer,
      sources: answer.sources.map(({ title, url }) => ({ title, url })),
    }),
  });
  if (!response.ok) throw new Error(`The server answered with status ${response.status}.`);
}
