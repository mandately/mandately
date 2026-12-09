// What a change to a list of rows says (STK-4068's look): only what changed, as
// its diff does, for a trigger's rows and `known_red` (`rows`), and a list's row Flows > Ships draws on its own (`row`).
// A plain key's change names the old value Mandately's own default gives, and "not set" says what it means (STK-4103).
import { describe, expect, it } from "vitest";
import type { Where } from "@/kit/setting";
import { settingChange, settingNotSet } from "./setting-words";

const RULES = [{ when: ["incident", "resolved"], then: "end", why: "the incident is resolved" },
  { when: ["incident", "severity=sev1"], then: "raise", why: "the incident {name}" },
  { when: [], then: "none", why: "any other incident or item raises nothing" }];
const NEW = { when: ["incident", "severity=sev2"], then: "raise", why: "a sev2" };
const w = (title: string, key: string[], value: unknown, control: Where["control"]) =>
  ({ title, key, value, control, file: "x.yml", at: key.join("."), help: "", counts: "team", own_default: null, layers: [], docs: null, hash: "0", in_folder: true }) as Where;
const rows = w("Rows", ["triggers", "sev1", "rows"], RULES, { kind: "rows", row: "Row",
  columns: [{ key: "when", title: "When these hold" }, { key: "then", title: "Then" }, { key: "why", title: "Why" }] });

describe("a change to a list of rows says only what changed", () => {
  it.each([
    ["a row's column", [RULES[0], RULES[1], { ...RULES[2], why: "nothing else" }], "Row 3's why: nothing else, was any other incident or item raises nothing."],
    ["two columns of two rows", [{ ...RULES[0], then: "none" }, RULES[1], { ...RULES[2], why: "nothing else" }],
      "Row 1's then: none, was end. Row 3's why: nothing else, was any other incident or item raises nothing."],
    ["a row added", [RULES[0], NEW, RULES[1], RULES[2]], "Row 2 is added: when these hold incident, severity=sev2, then raise, why a sev2."],
    ["a row taken out", [RULES[0], RULES[2]], "Row 2 is taken out."],
    ["a row moved", [RULES[1], RULES[0], RULES[2]], "Row 1 moves to place 2."],
    ["a row moved to the end", [RULES[1], RULES[2], RULES[0]], "Row 1 moves to place 3."],
    ["a change and a row added at once", [RULES[0], { ...RULES[1], then: "none" }, RULES[2], NEW],
      "Row 2's then: none, was raise. Row 4 is added: when these hold incident, severity=sev2, then raise, why a sev2."],
  ])("%s", (_, now, says) => expect(settingChange(rows, now)).toBe(says));

  it("names a row of a list by its place, and a named row as it was", () => {
    const known = w("Checks known red", ["known_red"], [{ repo: "api", check: "e2e", issue: "WX-1" }], { kind: "rows", row: "Check",
      columns: [{ key: "repo", title: "Repository" }, { key: "check", title: "Check" }, { key: "issue", title: "Issue" }] });
    expect(settingChange(known, [{ repo: "api", check: "e2e", issue: "WX-2" }])).toBe("Check 1's issue: WX-2, was WX-1.");
    const smoke = w("Check", ["smoke", "0"], { url: "https://a.test/health" }, { kind: "row", columns: [{ key: "url", title: "Address" }] });
    expect(settingChange(smoke, { url: "https://a.test/live" })).toBe("Check 1's address: https://a.test/live, was https://a.test/health.");
    const plane = w("Plane", ["planes", "web"], { deploy: "a.yml" }, { kind: "row", columns: [{ key: "deploy", title: "Deploy workflow" }] });
    expect(settingChange(plane, { deploy: "b.yml" })).toBe("Deploy workflow: b.yml, was a.yml.");
  });
});

describe("a plain key names the value it replaces, and not set what it means", () => {
  const rounds = (value: unknown) => ({ ...w("Rounds of changes a review may ask for", ["review_rounds"], null, { kind: "integer" }),
    counts: null, own_default: { file: "core/policy.py", key: "ROUNDS", value } }) as Where;

  it.each([
    ["a constant's value", 2, "Rounds of changes a review may ask for: 0, was 2, Mandately's own default."],
    ["a function's, by name alone", null, "Rounds of changes a review may ask for: 0, was Mandately's own default."],
  ])("%s", (_, value, says) => expect(settingChange(rounds(value), 0)).toBe(says));

  it("says the file's value where the file sets it", () => {
    expect(settingChange({ ...rounds(2), value: 3, counts: "team" }, 0)).toBe("Rounds of changes a review may ask for: 0, was 3.");
  });

  it.each([
    ["the screen's own words first", "Asked once.", "Nobody else is asked.", "not set: asked once."],
    ["else the schema's", null, "Nobody else is asked.", "not set: nobody else is asked."],
    ["else bare", null, null, "not set"],
  ])("%s", (_, mine, unset, says) => expect(settingNotSet({ unset }, mine)).toBe(says));
});
