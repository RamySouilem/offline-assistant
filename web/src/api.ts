export type Source = { title: string; url: string };

export type AskEvent =
  | { type: "waiting" }
  | { type: "searching" }
  | { type: "sources"; sources: Source[] }
  | { type: "text"; text: string }
  | { type: "done"; cited: number[] }
  | { type: "error"; message: string };

/** Yields what the server sends, one event per line, as soon as each arrives. */
export async function* ask(question: string, signal: AbortSignal): AsyncGenerator<AskEvent> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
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
    for (const line of lines) yield JSON.parse(line) as AskEvent;
  }
}
