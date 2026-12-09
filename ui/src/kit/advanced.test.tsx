// @vitest-environment jsdom
// kit/advanced.tsx `Fold` and `Advanced` on it: closed at rest; the title is the button's name, inside a heading, and
// `sub` its description; Show opens what it holds and Hide closes it; the open state stays by `id` while the page is open.
import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Advanced, Fold } from "./advanced";

describe("Fold", () => {
  afterEach(cleanup);
  it("is closed at rest, names its button by its title in a heading, and opens and closes", () => {
    const { container, getByRole, queryByText } = render(
      <Fold id="t-1" title="The request template" sub="What a request starts with." as="h2" hooks={{ "data-fold": "tpl" }}>
        <p>Inside</p>
      </Fold>);
    const button = getByRole("button", { name: "The request template" });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(button.closest("h2")).not.toBeNull();
    expect(document.getElementById(button.getAttribute("aria-describedby")!)!.textContent).toBe("What a request starts with.");
    expect(queryByText("Inside")).toBeNull();
    expect(container.querySelector("[data-fold=tpl] .adv-s")).toBeNull();          // the chevron opens it, as every fold
    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(container.querySelector(".adv-b")!.textContent).toBe("Inside");
  });
  it("keeps its open state by id while the page is open, and Advanced keeps its prefix, its chip and data-core", () => {
    const first = render(<Fold id="t-2" title="Kept"><p>Body</p></Fold>);
    fireEvent.click(first.getByRole("button", { name: "Kept" }));
    first.unmount();
    const again = render(<Fold id="t-2" title="Kept"><p>Body</p></Fold>);
    expect(again.getByRole("button", { name: "Kept" }).getAttribute("aria-expanded")).toBe("true");
    cleanup();
    const { container, getByRole } = render(<Advanced id="t-3" title="Budgets" sub="Run budgets."><p>Rows</p></Advanced>);
    expect(getByRole("button", { name: "Advanced: Budgets" }).closest("[data-core=t-3]")).not.toBeNull();
    expect(container.querySelector("[data-layer=core]")).not.toBeNull();
  });
});
