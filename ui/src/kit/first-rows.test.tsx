// @vitest-environment jsdom
// kit/first-rows.tsx `FirstRows`: the first rows at rest, "Show all N <noun>" for the rest, "Show less" to go back, and
// no button when every row fits.
import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FirstRows } from "./first-rows";

const list = (rows: string[], first: number) => (
  <FirstRows rows={rows} first={first} noun="asks">
    {(shown, more) => <><ol>{shown.map((r) => <li key={r}>{r}</li>)}</ol>{more}</>}
  </FirstRows>
);

describe("FirstRows", () => {
  afterEach(cleanup);
  it("shows the first rows, then all of them on Show all, and the first again on Show less", () => {
    const { container, getByRole } = render(list(["a", "b", "c", "d"], 2));
    expect([...container.querySelectorAll("li")].map((li) => li.textContent)).toEqual(["a", "b"]);
    const more = getByRole("button", { name: "Show all 4 asks" });
    expect(more.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(more);
    expect([...container.querySelectorAll("li")].map((li) => li.textContent)).toEqual(["a", "b", "c", "d"]);
    expect(getByRole("button", { name: "Show less" }).getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(getByRole("button", { name: "Show less" }));
    expect(container.querySelectorAll("li").length).toBe(2);
  });
  it("says the count alone where no one word names the rows", () => {
    const { getByRole } = render(<FirstRows rows={["a", "b", "c"]} first={1}>{(shown, more) => <>{shown.join()}{more}</>}</FirstRows>);
    expect(getByRole("button", { name: "Show all 3" })).toBeTruthy();
  });
  it("draws no button when every row fits", () => {
    const { container } = render(list(["a", "b"], 2));
    expect(container.querySelectorAll("li").length).toBe(2);
    expect(container.querySelector("button")).toBeNull();
  });
});
