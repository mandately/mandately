// lib/rights.ts: the one answer to "may this person use it", as shell.js `mayUse`, `rightOf` and `mayNot` gave it.
import { describe, expect, it } from "vitest";
import { AS_BO, AS_CARA } from "@/kit/story-states";
import { rightsOf } from "./rights";

describe("rightsOf", () => {
  it("lets everyone use everything on mand admin with no stack", () => {
    const r = rightsOf({ mode: "local" });
    expect([r.team, r.may("release"), r.may(null), r.starts().disabled]).toEqual([false, true, true, false]);
  });
  it("gives a person the rights people.yml gives them, and anyone's to a person it names", () => {
    const r = rightsOf(AS_BO);
    expect([r.may("release"), r.may("ship"), r.may("go"), r.may(null), r.may("anyone")]).toEqual([true, true, false, true, true]);
    expect(r.rightOf("release WX-3")).toBe("release");
    expect(r.holders("ship")).toEqual({ who: ["Bo Lind"], rule: "people.yml `roles.ship`" });
    expect(r.holders("nothing")).toEqual({ who: [], rule: "people.yml" });
  });
  it("switches every change off for a person with no right", () => {
    const r = rightsOf(AS_CARA);
    expect([r.may(null), r.starts()]).toEqual([false, { "data-starts-change": "", disabled: true }]);
  });
  it("gives the owner every right but another's session, and nobody signed in none", () => {
    const owner = rightsOf({ ...AS_BO, person: { ...AS_BO.person!, owner: true, rights: [] } });
    expect([owner.may("go"), owner.may(null), owner.may("session")]).toEqual([true, true, false]);
    expect(rightsOf({ ...AS_BO, person: undefined }).may(null)).toBe(false);
  });
});
