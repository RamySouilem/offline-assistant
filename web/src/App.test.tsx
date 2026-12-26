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
  await user.type(screen.getByLabelText(/needs fixing/), `${text}{Enter}`);
  return user;
}

test("shows the sources while the answer is still on its way", async () => {
  const server = fakeServer();
  await askQuestion("LG G5 battery");
  server.send({ type: "searching" });
  await screen.findByText("Searching iFixit");
  server.send({ type: "sources", sources });
  const link = await screen.findByRole("link", { name: "LG G5" });
  expect(link.getAttribute("href")).toBe("http://kiwix/g5");
  expect(screen.getByText("Reading the sources")).toBeTruthy();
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
  expect(await screen.findByRole("button", { name: "Ask" })).toBeTruthy();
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
  server.send({ type: "searching" });
  await user.click(await screen.findByRole("button", { name: "Stop" }));
  await screen.findByText("Stopped.");
  await user.type(screen.getByLabelText(/needs fixing/), "again{Enter}");
  expect(server.fetch).toHaveBeenCalledTimes(2);
});

test("reports a server error and a lost connection", async () => {
  fakeServer(502);
  const user = await askQuestion("one");
  await screen.findByText(/status 502/);
  const server = fakeServer();
  await user.type(screen.getByLabelText(/needs fixing/), "two{Enter}");
  server.send({ type: "text", text: "Pull" });
  server.close();
  await screen.findByText(/connection closed/);
});
