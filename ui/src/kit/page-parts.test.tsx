// @vitest-environment jsdom
// The page's parts (STK-5450 build 4) in their states: a section's skeleton after 0.3 s and "Still working" after 4 s,
// the last data kept under "Updating" while a new query reads, an older version never drawn over a newer, a fold read
// only on open and read again behind what it drew, J and K across a page and the next, only the rows in view drawn,
// a word shown at once and undone on a refusal, its number key, a link read ahead on hover or focus, the panel's Escape.
import * as React from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { keepPreviousData, QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { patched, useRead, useReadAhead } from "@/lib/reads";
import { PagedList, type PageOf } from "./paged";
import { Beside } from "./panel";
import { ReadFold, Section } from "./section";
import { Word, Words } from "./word";

type Data = { as_of?: string; reading?: boolean; version?: number | string; says: string };
let client: QueryClient;
let answers: Record<string, (() => Promise<unknown>) | undefined>;
let asked: string[];
const wrap = (ui: React.ReactNode) => <QueryClientProvider client={client}>{ui}</QueryClientProvider>;
const draw = (ui: React.ReactNode) => render(wrap(ui));

beforeEach(() => {
  client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  answers = {};
  asked = [];
  vi.stubGlobal("fetch", async (path: string) => {
    asked.push(path);
    const body = await (answers[path] ?? (async () => ({})))();
    return { ok: true, status: 200, json: async () => body };
  });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

/** A promise and its resolve, for a read held on its way. */
function held<T>() {
  let done!: (v: T) => void;
  const p = new Promise<T>((ok) => { done = ok; });
  return { p, done };
}

function Says({ route, query, keep }: { route: string; query?: Record<string, string>; keep?: boolean }) {
  const read = useRead<Data>(route, query, true, keep);
  return <Section name="s" title="Progress" read={read} shape={<p>shape</p>}>{(d) => <p data-says="">{d.says}</p>}</Section>;
}

describe("A part built behind its page", () => {
  it("draws its skeleton while nothing is kept, the last one under Updating while read again, then the new one", async () => {
    answers["/api/behind"] = async () => ({ as_of: null, reading: true });
    draw(<Says route="/api/behind" />);
    await waitFor(() => expect(asked).toEqual(["/api/behind"]));
    const box = document.querySelector("[data-section=s]")!;
    await waitFor(() => expect(box.getAttribute("aria-busy")).toBe("true"));
    expect(screen.getByText("shape")).toBeTruthy();
    answers["/api/behind"] = async () => ({ as_of: "t1", reading: true, says: "kept" });
    await act(() => client.invalidateQueries());
    await waitFor(() => expect(screen.getByText("kept")).toBeTruthy());
    expect(box.getAttribute("aria-busy")).toBe("true");                   // the stack reads it again behind it
    answers["/api/behind"] = async () => ({ as_of: "t2", reading: false, says: "new" });
    await act(() => client.invalidateQueries());
    await waitFor(() => expect(screen.getByText("new")).toBeTruthy());
    expect(box.getAttribute("aria-busy")).toBeNull();
  });
});

describe("patched", () => {
  it("replaces an issue's items where they stood, drops them, takes the rest whole, and reads a newcomer whole", () => {
    const was = { now: [{ issue: "A", id: 1 }, { issue: "B", id: 2 }, { issue: "C", id: 3 }], counts: { now: 3 }, as_of: "t1" };
    expect(patched(was, { now: [{ issue: "B", id: 4 }], counts: { now: 3 }, as_of: "t2" }, "B"))
      .toEqual({ now: [{ issue: "A", id: 1 }, { issue: "B", id: 4 }, { issue: "C", id: 3 }], counts: { now: 3 }, as_of: "t2" });
    expect(patched(was, { now: [], counts: { now: 2 } }, "A")).toEqual({ ...was, now: [was.now[1], was.now[2]], counts: { now: 2 } });
    expect(patched(was, { now: [{ issue: "D", id: 5 }] }, "D")).toBeUndefined();
  });
});

describe("Section", () => {
  it("draws nothing new under 0.3 s, its skeleton after, and Still working after 4 s", async () => {
    vi.useFakeTimers();
    answers["/api/slow"] = () => new Promise(() => {});
    draw(<Says route="/api/slow" />);
    const shape = screen.getByText("shape").parentElement!;
    expect(shape.className).toContain("invisible");
    expect(screen.queryByRole("status")).toBeNull();
    act(() => { vi.advanceTimersByTime(300); });
    expect(shape.className).not.toContain("invisible");
    expect(screen.queryByRole("status")).toBeNull();
    act(() => { vi.advanceTimersByTime(3700); });
    expect(screen.getByRole("status").textContent).toBe("Still working");
  });

  it("keeps the last data under Updating while a new query reads, then draws the new", async () => {
    const week2 = held<Data>();
    answers["/api/w?week=1"] = async () => ({ says: "week 1" });
    answers["/api/w?week=2"] = () => week2.p;
    const { rerender } = draw(<Says route="/api/w" query={{ week: "1" }} keep />);
    await screen.findByText("week 1");
    rerender(wrap(<Says route="/api/w" query={{ week: "2" }} keep />));
    await new Promise((r) => setTimeout(r, 350));
    expect(screen.getByText("week 1")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("Updating");
    expect(screen.queryByText("shape")).toBeNull();
    await act(async () => week2.done({ says: "week 2" }));
    await screen.findByText("week 2");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("never draws an answer of an older version over a newer one", async () => {
    let n = 0;
    answers["/api/v"] = async () => [{ version: 5, says: "five" }, { version: 4, says: "four" }, { version: 6, says: "six" }][n++];
    draw(<Says route="/api/v" />);
    await screen.findByText("five");
    await act(async () => { await client.refetchQueries({ queryKey: ["/api/v"] }); });
    expect(screen.getByText("five")).toBeTruthy();
    await act(async () => { await client.refetchQueries({ queryKey: ["/api/v"] }); });
    await screen.findByText("six");
  });

  it("reads a version that is words as data, never as an order", async () => {
    let n = 0;
    answers["/api/s"] = async () => [{ version: "0.9.0", says: "nine" }, { version: "0.10.0", says: "ten" }][n++];
    draw(<Says route="/api/s" />);
    await screen.findByText("nine");
    await act(async () => { await client.refetchQueries({ queryKey: ["/api/s"] }); });
    await screen.findByText("ten");
  });

  it("says its own refusal with Read again, which reads it again", async () => {
    let n = 0;
    vi.stubGlobal("fetch", async () => (n++ ? { ok: true, status: 200, json: async () => ({ says: "back" }) }
      : { ok: false, status: 503, json: async () => ({ error: "Your stack answered 503: the ledger is busy with a restart." }) }));
    draw(<Says route="/api/x" />);
    expect((await screen.findByRole("alert")).textContent).toBe("Your stack answered 503: the ledger is busy with a restart.");
    fireEvent.click(screen.getByRole("button", { name: "Read again" }));
    await screen.findByText("back");
  });
});

describe("ReadFold", () => {
  it("reads nothing until it opens, then draws what it read at once and reads again behind it", async () => {
    answers["/api/files"] = async () => ({ says: "4 files" });
    draw(<ReadFold<Data> id="t-fold" title="Rule files" count={4} route="/api/files">{(d) => <p>{d.says}</p>}</ReadFold>);
    const head = screen.getByRole("button", { name: "Rule files 4" });
    expect(asked).toEqual([]);
    fireEvent.click(head);
    await screen.findByText("4 files");
    expect(asked).toEqual(["/api/files"]);
    fireEvent.click(head);
    fireEvent.click(head);
    expect(screen.getByText("4 files")).toBeTruthy();       // at once, from what it read
    await waitFor(() => expect(asked).toEqual(["/api/files", "/api/files"]));
  });
});

type Line = { id: string };
const pageOf = (page: number, n = 50): PageOf<Line> => ({ total: 120, rows: Array.from({ length: n }, (_, i) => ({ id: `p${page}-${i}` })) });

function Lines({ onOpen, open }: { onOpen?: (r: Line) => void; open?: string | null }) {
  const [page, setPage] = React.useState(1);
  const read = useQuery<PageOf<Line>, Error>({ queryKey: ["lines", page], placeholderData: keepPreviousData,
    queryFn: async () => pageOf(page, page === 3 ? 20 : 50) });
  return <PagedList read={read} page={page} onPage={setPage} rowKey={(r) => r.id} label="Lines" empty="None." open={open} onOpen={onOpen}
    row={(r) => <span>{r.id}</span>} />;
}
const at = () => document.querySelector("[data-at]")?.textContent;
const key = (k: string) => fireEvent.keyDown(document.body, { key: k });

describe("PagedList", () => {
  it("moves the keyboard's row with J and K, past a page's end to the next page's first row, and back to the last", async () => {
    const opened: string[] = [];
    draw(<Lines onOpen={(r) => opened.push(r.id)} />);
    await screen.findByText("p1-0");
    key("j");
    expect(at()).toBe("p1-0");
    key("j"); key("k");
    expect(at()).toBe("p1-0");
    key("Enter");
    expect(opened).toEqual(["p1-0"]);
    for (let i = 0; i < 49; i++) key("j");
    expect(at()).toBe("p1-49");
    key("j");
    await waitFor(() => expect(at()).toBe("p2-0"));
    expect(screen.getByText("51 to 100 of 120")).toBeTruthy();
    key("k");
    await waitFor(() => expect(at()).toBe("p1-49"));
  });

  it("opens the row after the open one in place while an item is open beside it, and takes no key while a field has the keyboard", async () => {
    const opened: string[] = [];
    draw(<><Lines open="p1-0" onOpen={(r) => opened.push(r.id)} /><input aria-label="Search" /></>);
    await screen.findByText("p1-0");
    expect(at()).toBe("p1-0");                              // the keyboard's row on the open item
    key("j"); key("j");
    expect(opened).toEqual(["p1-1", "p1-2"]);
    fireEvent.keyDown(screen.getByLabelText("Search"), { key: "j" });
    expect(at()).toBe("p1-2");
  });

  it("draws only the rows in view, keeping the rest as space", async () => {
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ height: 40, top: 0 } as DOMRect);
    vi.stubGlobal("innerHeight", 400);
    draw(<Lines />);
    await screen.findByText("p1-0");
    await waitFor(() => expect(document.querySelectorAll("[data-row-at]").length).toBe(22));      // 10 in view and 6 over each side
    expect(document.querySelector("li[aria-hidden]")?.getAttribute("style")).toContain(`${28 * 40}px`);
  });
});

describe("Words", () => {
  const ask = (say: () => Promise<unknown>, onSaying?: (on: boolean) => void) => (
    <Words keys>
      <Word word="release" n={1} target="WX-45" issue="WX-45" text="release" atOnce say={say} onSaying={onSaying} does="It starts the work." />
      <Word word="hold" n={2} target="WX-45" issue="WX-45" text="hold" atOnce say={say} />
    </Words>
  );

  it("opens a word's question by its number key, shows the word at once, and undoes it when the stack refuses", async () => {
    const answer = held<never>(), saying: boolean[] = [];
    let no!: (e: Error) => void;
    const say = () => new Promise((_, n) => { no = n; void answer; });
    draw(ask(say, (on) => saying.push(on)));
    fireEvent.keyDown(document.body, { key: "1" });
    await screen.findByText("Say release on WX-45? It starts the work.");
    const yes = screen.getAllByRole("button", { name: /^release/ }).find((b) => b.closest(".confirm"))!;
    fireEvent.click(yes);
    await screen.findByText(/^You said release at \d\d:\d\d\.$/);
    expect((screen.getByRole("button", { name: "hold" }) as HTMLButtonElement).disabled).toBe(true);
    expect(saying).toEqual([true]);
    await act(async () => no(new Error("people.yml gives release on money (B) work to the owner only.")));
    expect((await screen.findByRole("alert")).textContent)
      .toBe("Your release was undone: people.yml gives release on money (B) work to the owner only.");
    expect(screen.queryByText(/^You said/)).toBeNull();
    expect((screen.getByRole("button", { name: "hold" }) as HTMLButtonElement).disabled).toBe(false);
    expect(saying).toEqual([true, false]);
  });

  it("keeps the word the stack took, and says what follows", async () => {
    draw(ask(async () => ({ at: "2026-12-11T12:05:00Z" })));
    fireEvent.keyDown(document.body, { key: "1" });
    const yes = (await screen.findAllByRole("button", { name: /^release/ })).find((b) => b.closest(".confirm"))!;
    fireEvent.click(yes);
    await screen.findByText(/^You said release at \d\d:\d\d\. Mandately records it on its next pass\.$/);
  });
});

function Ahead() {
  return <a href="/x" {...useReadAhead(["/api/project"])}>Growth</a>;
}

describe("useReadAhead", () => {
  it("reads what a link opens once the pointer rests on it, at once on focus, and never a read it holds", async () => {
    answers["/api/project"] = async () => ({ says: "growth" });
    draw(<Ahead />);
    const link = screen.getByText("Growth");
    fireEvent.pointerEnter(link);
    fireEvent.pointerLeave(link);
    await new Promise((r) => setTimeout(r, 60));
    expect(asked).toEqual([]);                              // passed over, not rested on
    fireEvent.pointerEnter(link);
    await waitFor(() => expect(asked).toEqual(["/api/project"]));
    fireEvent.focus(link);
    await new Promise((r) => setTimeout(r, 20));
    expect(asked).toEqual(["/api/project"]);                // held already
    expect(client.getQueryData(["/api/project", {}])).toEqual({ says: "growth" });
  });
});

describe("Beside", () => {
  it("closes on Escape and on Close, and draws no panel while nothing is open", () => {
    vi.stubGlobal("scrollTo", () => undefined);
    const closed: number[] = [];
    const { rerender } = draw(<Beside list={<p>the list</p>} open="WX-49" onClose={() => closed.push(1)} back="Starting" label="WX-49"><p>its detail</p></Beside>);
    expect(screen.getByRole("complementary", { name: "WX-49" }).textContent).toContain("its detail");
    fireEvent.keyDown(document.body, { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: "Close WX-49" }));
    expect(closed).toEqual([1, 1]);
    rerender(wrap(<Beside list={<p>the list</p>} open={null} onClose={() => undefined} back="Starting" label="">{null}</Beside>));
    expect(screen.queryByRole("complementary")).toBeNull();
    expect(screen.getByText("the list")).toBeTruthy();
  });
});
