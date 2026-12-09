import { describe, expect, it } from "vitest";
import { cn } from "./cn";

describe("class names", () => {
  it("keeps the Table box's `table` hook beside a display (src/theme.css)", () => {
    expect(cn("table relative overflow-x-auto", "grid").split(" ")).toEqual(["table", "relative", "overflow-x-auto", "grid"]);
    expect(cn("flex", "grid")).toBe("grid");                    // any other display still gives way to the later one
  });
});
