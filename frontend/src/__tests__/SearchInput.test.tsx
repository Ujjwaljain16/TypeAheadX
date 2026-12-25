import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { SearchInput } from "@/components/SearchInput";

let posted: string[];
let postOk: boolean;
let suggest: (query: string) => Promise<unknown>;

const answer = async (query: string) => ({
  ok: true,
  json: async () => ({ prefix: query, total_results: 1, suggestions: [{ query: `${query} 15 pro case`, historical_count: 9 }] }),
});

const type = (value: string) => {
  const box = screen.getByRole("combobox");
  fireEvent.focus(box);
  fireEvent.change(box, { target: { value } });
  return box;
};
const settle = () => act(async () => { await vi.advanceTimersByTimeAsync(400); });

beforeEach(() => {
  vi.useFakeTimers();
  posted = [];
  postOk = true;
  suggest = answer;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      posted.push(JSON.parse(String(init.body)).query);
      return { ok: postOk };
    }
    return suggest(decodeURIComponent(url.split("q=")[1]));
  }));
  render(<SearchInput />);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("SearchInput", () => {
  it("submits the highlighted suggestion", async () => {
    const box = type("iph");
    await settle();
    fireEvent.keyDown(box, { key: "ArrowDown" });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(posted).toEqual(["iph 15 pro case"]);
    await settle();
  });

  it("typing on drops the highlight, so Enter submits the typed text", async () => {
    const box = type("iph");
    await settle();
    fireEvent.keyDown(box, { key: "ArrowDown" });
    type("iphone");
    fireEvent.keyDown(box, { key: "Enter" });
    expect(posted).toEqual(["iphone"]);
    await settle();
  });

  it("the previous list cannot be picked while the next one is loading", async () => {
    const box = type("iph");
    await settle();
    suggest = () => new Promise(() => {});
    type("iphone");
    await settle();
    fireEvent.keyDown(box, { key: "ArrowDown" });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(posted).toEqual(["iphone"]);
    await settle();
  });

  it("Enter during an IME composition does not submit", async () => {
    const box = type("にほん");
    fireEvent.keyDown(box, { key: "Enter", isComposing: true });
    expect(posted).toEqual([]);
    await settle();
  });

  it("confirms a search only when the server accepted it", async () => {
    fireEvent.keyDown(type("abc"), { key: "Enter" });
    await settle();
    expect(screen.queryByText(/Search recorded/)).not.toBeNull();

    postOk = false;
    fireEvent.keyDown(type("abd"), { key: "Enter" });
    await settle();
    expect(screen.queryByText(/Search recorded/)).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("could not be recorded");
  });
});
