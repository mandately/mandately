// @vitest-environment jsdom
// shell/Menu.tsx (STK-5188's Shell board): the work menu and the settings menu, which a page of the settings menu opens
// by itself and a person's swap opens on this screen only; the top links' icons, the sections and where each item sits;
// Inbox's count a badge with its words read aloud, other counts plain, a zero not drawn; a phone's order; a folded
// section kept in the browser.
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Menu } from "./Menu";

const COUNTS = { "area:inbox": 4, "area:projects": 0, "area:agents": 8, "area:loops": 38, "area:integrations": "1 to fix" };
const draw = (view: string, phone = false) =>
  render(<Menu view={view} counts={COUNTS} phone={phone} go={() => {}} />);
const views = (el: ParentNode, sel: string) => [...el.querySelectorAll<HTMLElement>(sel)].map((e) => e.dataset.view);
const heads = (el: ParentNode) => [...el.querySelectorAll(".sec-h")].map((e) => e.textContent);

describe("Menu", () => {
  afterEach(() => { cleanup(); localStorage.clear(); });

  it("draws the work menu: three top links with icons, Work, Agents and Reports, and Settings and flows at its foot", () => {
    const { container } = draw("area:starting");
    const side = container.querySelector(".side")!;
    expect(side.getAttribute("data-menu-shown")).toBe("work");
    expect(views(side, ".top-l [data-view]")).toEqual(["area:overview", "area:inbox", "area:projects"]);
    expect([...side.querySelectorAll(".top-l [data-view]")].every((a) => a.querySelector("svg.ico"))).toBe(true);
    expect(heads(side)).toEqual(["Work", "Agents", "Reports"]);
    expect(views(side, "[data-area=Work] [data-view]")).toEqual(["area:starting", "area:pull-requests", "area:ships", "area:incidents"]);
    const reports = [...side.querySelectorAll("[data-area=Reports] [data-view] > .name")].map((e) => e.textContent);
    expect(reports).toEqual(["All reports", "Spend", "Record"]);
    expect(side.querySelector("[data-area=Agents] [data-view] > .name")!.textContent).toBe("All agents");
    expect(side.querySelector("[data-view='area:starting']")!.getAttribute("aria-current")).toBe("page");
    expect(side.querySelector(".foot [data-menu-swap=settings]")!.textContent).toBe("Settings and flows");
  });

  it("says Inbox's count as a badge, read aloud whole, other counts plain, and draws no zero", () => {
    const { container } = draw("area:starting");
    const inbox = container.querySelector("[data-view='area:inbox'] .count")!;
    expect(inbox.textContent).toBe("4 need you");
    expect(inbox.classList.contains("bg-accent")).toBe(true);
    expect(inbox.querySelector(".sr-only")!.textContent).toBe(" need you");
    expect(container.querySelector("[data-view='area:agents'] .count")!.textContent).toBe("8");
    expect(container.querySelector("[data-view='area:agents'] .count")!.classList.contains("text-muted")).toBe(true);
    expect(container.querySelector("[data-view='area:projects'] .count")).toBeNull();
  });

  it("opens the settings menu by itself on its pages: Back to work and You, then Setup, Company and Flows", () => {
    const { container } = draw("area:company:zones");
    const side = container.querySelector(".side")!;
    expect(side.getAttribute("data-menu-shown")).toBe("settings");
    expect(side.querySelector(".top-l [data-menu-swap=work]")!.textContent).toBe("Back to work");
    expect(views(side, ".top-l [data-view]")).toEqual(["area:you"]);
    expect([...side.querySelectorAll(".top-l .item")].every((a) => a.querySelector("svg.ico"))).toBe(true);
    expect(heads(side)).toEqual(["Setup", "Company", "Flows"]);
    expect(views(side, "[data-area=Setup] [data-view]")).toEqual(["area:setup-check", "area:integrations", "area:upgrade", "area:files"]);
    expect(views(side, "[data-area=Company] [data-view]")).toHaveLength(8);       // Guides since STK-5766
    expect(side.querySelector("[data-view='area:company:zones']")!.getAttribute("aria-current")).toBe("page");
    expect(side.querySelector("[data-view='area:integrations'] .count")!.textContent).toBe("1 to fix");
    expect(side.querySelector("[data-view='area:loops'] .count")!.textContent).toBe("38");
    expect(side.querySelector(".foot")).toBeNull();
    expect(draw("issue:page:WX-3").container.querySelector("[data-view='flow:request']")!.getAttribute("aria-current")).toBe("page");
  });

  it("swaps on a person's press, the focus on the way back, and forgets the swap on the next screen", () => {
    const { container, rerender } = draw("area:starting");
    const side = () => container.querySelector(".side")!;
    act(() => { fireEvent.click(container.querySelector("[data-menu-swap=settings]")!); });
    expect(side().getAttribute("data-menu-shown")).toBe("settings");
    expect(document.activeElement?.getAttribute("data-menu-swap")).toBe("work");
    act(() => { fireEvent.click(container.querySelector("[data-menu-swap=work]")!); });
    expect(side().getAttribute("data-menu-shown")).toBe("work");
    expect(document.activeElement?.getAttribute("data-menu-swap")).toBe("settings");
    act(() => { fireEvent.click(container.querySelector("[data-menu-swap=settings]")!); });
    rerender(<Menu view="area:ships" counts={COUNTS} phone={false} go={() => {}} />);
    expect(side().getAttribute("data-menu-shown")).toBe("work");
    rerender(<Menu view="area:starting" counts={COUNTS} phone={false} go={() => {}} />);    // back on it: forgotten too
    expect(side().getAttribute("data-menu-shown")).toBe("work");
  });

  it("orders a phone's top links by their own order, Inbox first", () => {
    expect(views(draw("area:starting", true).container, ".top-l [data-view]")).toEqual(["area:inbox", "area:overview", "area:projects"]);
  });

  it("folds a section and keeps it folded in the browser", () => {
    const { container } = draw("area:starting");
    const head = [...container.querySelectorAll(".sec-h")].find((e) => e.textContent === "Agents")!;
    act(() => { fireEvent.click(head); });
    expect(head.getAttribute("aria-expanded")).toBe("false");
    expect((container.querySelector("[data-area=Agents] .sec-l") as HTMLElement).hidden).toBe(true);
    expect(JSON.parse(localStorage.getItem("mand-admin-closed") || "[]")).toEqual(["Agents"]);
    cleanup();
    const again = [...draw("area:starting").container.querySelectorAll(".sec-h")].find((e) => e.textContent === "Agents")!;
    expect(again.getAttribute("aria-expanded")).toBe("false");
  });
});
