// @vitest-environment jsdom
// kit/prose.tsx: Markdown drawn as elements, never read as markup.
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Prose } from "./prose";

describe("Prose", () => {
  afterEach(cleanup);
  it("draws headings, lists, a table and code as elements, and markup in the text as its own words", () => {
    const { container } = render(<Prose text={"## Review\n\n- one `mand ready`\n- two\n\n| A | B |\n|---|---|\n| x | y |\n\n<b>not bold</b>"} />);
    expect(container.querySelector("h3")?.textContent).toBe("Review");
    expect([...container.querySelectorAll("li")].map((l) => l.textContent)).toEqual(["one mand ready", "two"]);
    expect(container.querySelector("li code")?.textContent).toBe("mand ready");
    expect(container.querySelectorAll("td").length).toBe(2);
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain("<b>not bold</b>");
  });
});
