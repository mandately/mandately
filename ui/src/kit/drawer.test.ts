import { describe, expect, it } from "vitest";
import { drawerAt, drawerItem } from "./drawer";

describe("a drawer's address", () => {
  it("names its item in its last part, and the item gives its address back", () => {
    expect(drawerItem("/projects/<name>", "/projects/mobile-app")).toBe("mobile-app");
    expect(drawerItem("/projects/<name>", "/projects/Mobile%20app")).toBe("Mobile app");
    expect(drawerAt("/projects/<name>", "Mobile app")).toBe("/projects/Mobile%20app");
    expect(drawerItem("/projects/<name>", "/projects")).toBeNull();                 // closed: the page under it
    expect(drawerItem("/projects/<name>", "/projects/a/b")).toBeNull();             // one part only
    expect(drawerAt("/projects/<name>", "a/b")).toBe("/projects/a%2Fb");
  });
  it("takes the rest of the address for a file, slashes and all", () => {
    expect(drawerItem("/agents/roles/<file>", "/agents/roles/reviewers/security.md")).toBe("reviewers/security.md");
    expect(drawerAt("/agents/roles/<file>", "reviewers/security.md")).toBe("/agents/roles/reviewers/security.md");
    expect(drawerItem("/agents/roles/<file>", "/agents/roles")).toBeNull();
  });
  it("refuses an address whose item is not its last part", () => {
    expect(() => drawerItem("/projects/<name>/detail", "/projects/x/detail")).toThrow();
  });
});
