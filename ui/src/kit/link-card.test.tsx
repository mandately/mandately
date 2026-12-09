// @vitest-environment jsdom
// kit/link-card.tsx: one look, four ways to go. A link out opens a new tab, a drawer's link carries the drawer's
// address and marks the open one, a card with nowhere to go is no link (`off` says it is disabled).
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DrawerAt } from "./drawer";
import { LinkCard } from "./link-card";

const drawer: DrawerAt = { item: "b", href: (i) => `/integrations/${i}`, open: () => {}, close: () => {}, back: () => null };

describe("LinkCard", () => {
  afterEach(cleanup);
  it("is a link out in a new tab, a drawer's link, a card that does its own thing, or off", () => {
    const { container } = render(<>
      <LinkCard href="https://board.example" data-x="out">The board</LinkCard>
      <LinkCard drawer={drawer} item="a" data-x="a">A</LinkCard>
      <LinkCard drawer={drawer} item="b" on data-x="b">B</LinkCard>
      <LinkCard data-x="plain">The record</LinkCard>
      <LinkCard href="https://board.example" off data-x="off">The clock</LinkCard>
    </>);
    const at = (x: string) => container.querySelector(`[data-x=${x}]`)!;
    expect([at("out").tagName, at("out").getAttribute("target"), at("out").getAttribute("rel")]).toEqual(["A", "_blank", "noopener noreferrer"]);
    expect([at("a").getAttribute("href"), at("a").getAttribute("aria-current"), at("b").getAttribute("aria-current")]).toEqual(
      ["/integrations/a", null, "true"]);
    expect(at("b").classList.contains("on")).toBe(true);
    expect([at("plain").tagName, at("plain").getAttribute("aria-disabled")]).toEqual(["DIV", null]);
    expect([at("off").tagName, at("off").getAttribute("aria-disabled"), at("off").getAttribute("href")]).toEqual(["DIV", "true", null]);
    for (const x of ["out", "a", "plain", "off"]) expect(at(x).classList.contains("link-card")).toBe(true);
  });
});
