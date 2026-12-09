import { describe, expect, it } from "vitest";
import { oldAddress, pathOf, viewAt } from "./paths";
import { PATHS } from "@/shell/screens";

describe("each view's address", () => {
  it("goes both ways, a part of an address standing for the same value in the view", () => {
    for (const [view, path] of [["area:inbox", "/inbox"], ["issue:page:WX-3", "/issues/WX-3"],
      ["lib:roles:roles/builder.md", "/agents/roles/builder.md"], ["lib:agents:agents/b.md", "/agents/b.md"],
      ["file:roles/planner.md", "/settings/files/roles/planner.md"], ["area:company:zones", "/settings/company/zones"]]) {
      expect(pathOf(view, PATHS)).toBe(path);
      expect(viewAt(path, PATHS)).toBe(view);
    }
    expect(viewAt("/agents/roles", PATHS)).toBe("area:roles");            // an address with no part first
    expect(viewAt("/settings/company/nope", PATHS)).toBeNull();
    expect(pathOf("flow:change", PATHS)).toBeNull();                       // today's editors have none
  });
  it("sends an old address to its new one, the token left where it is", () => {
    expect(oldAddress("#view=area%3Ainbox", PATHS)).toBe("/inbox");
    expect(oldAddress("#token=t0ken&view=issue:page:WX-3", PATHS)).toBe("/issues/WX-3");
    expect(oldAddress("#token=t0ken&file=lifecycle.yml", PATHS)).toBe("/settings/files/lifecycle.yml");
    expect(oldAddress("#list=roles", PATHS)).toBe("/agents/roles");
    expect(oldAddress("#token=t0ken", PATHS)).toBeNull();
  });
});
