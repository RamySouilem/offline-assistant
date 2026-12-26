import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";
import type { AskEvent } from "./api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** A server whose answer the test sends piece by piece. */
function fakeServer(status = 200) {
  let stream!: ReadableStreamDefaultController<Uint8Array>;
  const fetch = vi.fn(async (_url: string, options: RequestInit) => {
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        stream = controller;
        options.signal?.addEventListener("abort", () => controller.error(options.signal?.reason));
      },
    });
    return new Response(body, { status });
  });
  vi.stubGlobal("fetch", fetch);
  const encoder = new TextEncoder();
  return {
    fetch,
    raw: (text: string) => stream.enqueue(encoder.encode(text)),
    send: (...events: AskEvent[]) => {
      for (const event of events) stream.enqueue(encoder.encode(`${JSON.stringify(event)}\n`));
    },
    close: () => stream.close(),
  };
}

const sources = [
  { title: "LG G5 Battery Replacement", url: "http://kiwix/battery" },
  { title: "LG G5", url: "http://kiwix/g5" },
];

async function askQuestion(text: string) {
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText(/want to know/), `${text}{Enter}`);
  return user;
}

test("shows the sources while the answer is still on its way", async () => {
  const server = fakeServer();
  await askQuestion("LG G5 battery");
  server.send({ type: "searching", query: "LG G5 battery", library: "iFixit", size: "9 passages" });
  await screen.findByText("Searching iFixit (9 passages) for “LG G5 battery”");
  server.send({ type: "sources", sources });
  const link = await screen.findByRole("link", { name: "LG G5" });
  expect(link.getAttribute("href")).toBe("http://kiwix/g5");
  expect(screen.getByText("Reading 2 pages")).toBeTruthy();
  expect(JSON.parse(server.fetch.mock.calls[0]![1].body as string)).toEqual({
    question: "LG G5 battery",
  });
});

test("joins the pieces and links the citations", async () => {
  const server = fakeServer();
  await askQuestion("LG G5 battery");
  const line = `${JSON.stringify({ type: "text", text: "Pull it out [1][7]." })}\n`;
  server.send({ type: "sources", sources });
  server.raw(line.slice(0, 12));
  server.raw(line.slice(12));
  server.send({ type: "done", cited: [1] });
  server.close();
  const citation = await screen.findByRole("link", { name: "1" });
  expect(citation.getAttribute("href")).toBe("http://kiwix/battery");
  expect(screen.queryByRole("link", { name: "7" })).toBeNull();
  const list = within(screen.getByRole("list", { name: "Sources" }));
  const used = list.getAllByRole("listitem").map((item) => /used in the answer/.test(item.textContent!));
  expect(used).toEqual([true, false]);
});

test("says when nothing was found", async () => {
  const server = fakeServer();
  await askQuestion("boil an egg");
  server.send({ type: "sources", sources: [] }, { type: "done", cited: [] });
  server.close();
  await screen.findByText(/couldn't find anything/);
});

test("Stop ends the question and allows the next one", async () => {
  const server = fakeServer();
  const user = await askQuestion("LG G5 battery");
  server.send({ type: "rephrasing" });
  await user.click(await screen.findByRole("button", { name: "Stop" }));
  await screen.findByText("Stopped.");
  await user.type(screen.getByLabelText(/want to know/), "again{Enter}");
  expect(server.fetch).toHaveBeenCalledTimes(2);
});

test("reports a server error and a lost connection", async () => {
  fakeServer(502);
  const user = await askQuestion("one");
  await screen.findByText(/status 502/);
  const server = fakeServer();
  await user.type(screen.getByLabelText(/want to know/), "two{Enter}");
  server.send({ type: "text", text: "Pull" });
  server.close();
  await screen.findByText(/connection closed/);
});

test("shows the question before the server has answered", async () => {
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  await askQuestion("LG G5 battery");
  expect(screen.getByRole("heading", { name: "LG G5 battery" })).toBeTruthy();
  expect((screen.getByLabelText(/want to know/) as HTMLTextAreaElement).value).toBe("");
});

test("folds earlier answers away, but not one that is still being written", async () => {
  const first = fakeServer();
  const user = await askQuestion("one");
  fakeServer();
  await user.type(screen.getByLabelText(/want to know/), "two{Enter}");
  const toggle = (name: string) => screen.getByRole("button", { name });
  expect(toggle("one").getAttribute("aria-expanded")).toBe("true");

  first.send({ type: "sources", sources }, { type: "text", text: "Pull." }, { type: "done", cited: [] });
  first.close();
  await screen.findByText("Pull.");
  await user.type(screen.getByLabelText(/want to know/), "three{Enter}");
  expect(screen.getByText("Pull.").closest("[hidden]")).toBeTruthy();
  await user.click(toggle("one"));
  expect(screen.getByText("Pull.").closest("[hidden]")).toBeNull();
});

test("asks again after a failure, in place of the failed question", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  const user = await askQuestion("LG G5 battery");
  await screen.findByText(/can't be reached/);
  const server = fakeServer();
  await user.click(screen.getByRole("button", { name: "Ask again" }));
  expect(server.fetch).toHaveBeenCalledTimes(1);
  expect(screen.getAllByRole("heading", { name: "LG G5 battery" })).toHaveLength(1);
});

test("accepts what an unexpected server or model sends", async () => {
  const server = fakeServer();
  await askQuestion("بطارية LG G5");
  server.send({ type: "sources", sources });
  server.raw('\n{"type":"news","text":"?"}\n');
  server.send({ type: "text", text: "اسحبها [١، ٢]." }, { type: "done", cited: [1, 2] });
  server.close();
  const links = await screen.findAllByRole("link", { name: /^[12]$/ });
  expect(links.map((link) => link.getAttribute("href"))).toEqual(sources.map(({ url }) => url));
});

test("says when a pasted question will be shortened", async () => {
  const user = await askQuestion("");
  await user.click(screen.getByLabelText(/want to know/));
  await user.paste("word ".repeat(200));
  expect(screen.getByText(/first 500 characters/)).toBeTruthy();
});

test("is dark until light is chosen, and remembers the choice", async () => {
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: "Light mode" }));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("theme")).toBe("light");
  await user.click(screen.getByRole("button", { name: "Dark mode" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("theme")).toBe("dark");
});

test("saves a rating with the answer, changes it and takes it back", async () => {
  const server = fakeServer();
  const user = await askQuestion("LG G5 battery");
  server.send({ type: "searching", query: "LG G5 battery replacement", library: "iFixit", size: "9 passages" });
  server.send({ type: "sources", sources }, { type: "text", text: "Pull it out [1]." });
  await screen.findByText(/Pull it out/);
  expect(screen.queryByRole("button", { name: "Good answer" })).toBeNull();
  server.send({ type: "done", cited: [1] });
  server.close();

  const saved: [string, unknown][] = [];
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    saved.push([url, JSON.parse(options.body as string)]);
    return new Response(null, { status: 204 });
  });
  const good = await screen.findByRole("button", { name: "Good answer" });
  const bad = screen.getByRole("button", { name: "Bad answer" });
  await user.click(good);
  await screen.findByText(/^Saved/);
  expect(good.getAttribute("aria-pressed")).toBe("true");
  await user.click(bad);
  await screen.findByText(/^Saved/);
  expect(good.getAttribute("aria-pressed")).toBe("false");
  await user.click(bad);
  await screen.findByText("Rating removed.");

  const answer = {
    question: "LG G5 battery",
    query: "LG G5 battery replacement",
    answer: "Pull it out [1].",
    sources,
    cited: [1],
  };
  expect(saved.map(([, body]) => body)).toEqual([
    { rating: "good", ...answer },
    { rating: "bad", ...answer },
    { rating: null, ...answer },
  ]);
  expect(new Set(saved.map(([url]) => url)).size).toBe(1);
  expect(saved[0]![0]).toMatch(/^\/api\/ratings\/[0-9a-f]{32}$/);
});

test("says when a rating couldn't be saved, and doesn't show it as saved", async () => {
  const server = fakeServer();
  const user = await askQuestion("boil an egg");
  server.send({ type: "sources", sources: [] }, { type: "done", cited: [] });
  server.close();
  const bad = await screen.findByRole("button", { name: "Bad answer" });
  fakeServer(500);
  await user.click(bad);
  await screen.findByText(/couldn't be saved/);
  expect(bad.getAttribute("aria-pressed")).toBe("false");
});
