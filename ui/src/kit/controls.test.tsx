// @vitest-environment jsdom
// kit/controls.tsx `Segmented`: an option switched off on its own is drawn and announced as off, is never the group's
// tab stop, and the arrow keys pass over it; the rest of the group stays.
import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Segmented } from "./controls";

describe("Segmented", () => {
  afterEach(cleanup);
  it("switches off one option on its own, and the arrow keys pass over it", () => {
    const pick = vi.fn();
    const { getAllByRole } = render(<Segmented label="Count" value="one" onPick={pick} options={[
      { value: "one", label: "One" }, { value: "two", label: "Two", disabled: true }, ["three", "Three", "The last"]]} />);
    const [one, two, three] = getAllByRole("radio") as HTMLButtonElement[];
    expect([one.disabled, two.disabled, three.disabled]).toEqual([false, true, false]);
    expect(three.title).toBe("The last");
    fireEvent.keyDown(one, { key: "ArrowRight" });
    expect(pick).toHaveBeenLastCalledWith("three");
  });
  it("puts the tab stop on the first option that is on when the chosen one is off", () => {
    const { getAllByRole } = render(<Segmented label="Count" value="one" options={[
      { value: "one", label: "One", disabled: true }, { value: "two", label: "Two" }]} />);
    expect(getAllByRole("radio").map((b) => b.tabIndex)).toEqual([-1, 0]);
  });
});
