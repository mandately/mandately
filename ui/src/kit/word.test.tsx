// @vitest-environment jsdom
// kit/word.tsx: a word's question stays open while the screen's read draws it anew (STK-3915, shell.js
// `keptQuestion`), and the word, once said, says so in a toast and draws its button off (the owner's decision of
// 2026-11-27, STK-4287).
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { toasts } from "./overlays";
import { Word } from "./word";

const client = new QueryClient();
const DOWN = { word: "down", label: "Stop Ann's box", target: "WX-90", does: "Its machine stops now.", keep: "runner" };
const SAID = /^You said down on WX-90 at \d\d:\d\d\. Mandately records it on its next pass\.$/;
/** The word drawn as said: its one button off, with the time it was said, today's sentence its description. */
const saidButton = () => {
  const b = screen.getByRole("button", { name: "Stop Ann's box", description: SAID }) as HTMLButtonElement;
  expect([b.disabled, /^\d\d:\d\d$/.test(b.dataset.said || "")]).toEqual([true, true]);
  expect(screen.getAllByRole("button")).toHaveLength(1);
  expect(screen.queryByRole("status")).toBeNull();
};
const drawn = (props: Partial<React.ComponentProps<typeof Word>> & { n?: number }) => (
  <QueryClientProvider client={client}><Word key={props.n} {...DOWN} {...props} /></QueryClientProvider>
);

describe("Word", () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });
  it("keeps its question open when the read draws it anew, and says it was said in a toast", async () => {
    const toast = vi.spyOn(toasts, "add");
    let said = 0;
    const say = async () => { said += 1; return { at: "2026-11-26T14:05:00Z" }; };
    const { rerender } = render(drawn({ say, n: 1 }));
    fireEvent.click(screen.getByRole("button", { name: "Stop Ann's box" }));
    await screen.findByText("Say down on WX-90? Its machine stops now.");
    rerender(drawn({ say, n: 2 }));                     // a new word in the same place: the read drew the box again
    await act(async () => { await new Promise((r) => setTimeout(r, 10)); });
    expect(screen.getByText("Say down on WX-90? Its machine stops now.")).toBeTruthy();
    const yes = screen.getAllByRole("button", { name: "Stop Ann's box" }).find((b) => b.closest(".confirm"))!;
    fireEvent.click(yes);
    await waitFor(saidButton);
    expect(said).toBe(1);
    expect(toast).toHaveBeenCalledTimes(1);
    const { title, description } = toast.mock.calls[0][0] as { title: string; description: string };
    expect(`${title} ${description}`).toMatch(SAID);
  });
  it("draws itself said when a read brings it while its question is open, and asks no more", async () => {
    const say = async () => ({ at: "2026-11-26T14:05:00Z" });
    const { rerender } = render(drawn({ say, keep: "starting" }));
    fireEvent.click(screen.getByRole("button", { name: "Stop Ann's box" }));
    await screen.findByText("Say down on WX-90? Its machine stops now.");
    rerender(drawn({ say, keep: "starting", said: "2026-11-26T14:07:00Z" }));
    saidButton();
    expect(screen.queryByText("Say down on WX-90? Its machine stops now.")).toBeNull();
  });
  it("says a refusal under its button, in the stack's words", async () => {
    const say = async () => { throw new Error("Only Ann Smith may stop it."); };
    render(drawn({ say, keep: undefined }));
    fireEvent.click(screen.getByRole("button", { name: "Stop Ann's box" }));
    const yes = (await screen.findAllByRole("button", { name: "Stop Ann's box" })).find((b) => b.closest(".confirm"))!;
    fireEvent.click(yes);
    expect((await screen.findByRole("alert")).textContent).toBe("Only Ann Smith may stop it.");
  });
  it("is off with no stack: words go through it", () => {
    render(drawn({ keep: undefined }));
    expect((screen.getByRole("button", { name: "Stop Ann's box" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Words go through your stack.")).toBeTruthy();
  });
});
