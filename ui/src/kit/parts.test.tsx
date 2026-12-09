// @vitest-environment jsdom
// kit/parts.tsx `Breaks`: a path or a dotted key offers a break after each slash or dot that a name follows, and adds no
// text, so the copied value stays exact.
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SampleSession } from "@/lib/rights";
import { Breaks, ClassBadge, Diff, RuleRef } from "./parts";
import { docsOf } from "./link";
import { LinkCard } from "./link-card";
import { AS_BO } from "./story-states";

describe("Breaks", () => {
  afterEach(cleanup);
  it("breaks a dotted key at its dots and a path at its slashes, and keeps the text exact", () => {
    for (const [text, parts] of [["params.filing.needs", 3], ["roles/reviewers/security.md", 4], ["../a", 2], ["WX-58", 1]] as const) {
      const { container } = render(<span><Breaks text={text} /></span>);
      expect(container.textContent).toBe(text);
      expect(container.querySelectorAll("wbr").length).toBe(parts - 1);
      cleanup();
    }
  });
  it("names a rule before its file where the engine has a name, and keeps its hook the file and key", () => {
    const { container } = render(<RuleRef rule={{ file: "people.yml", key: "roles.release" }} name="command.release" />);
    const ref = container.querySelector(".from")!;
    expect(ref.textContent).toBe("command.release · people.yml roles.release");
    expect(ref.getAttribute("data-rule")).toBe("people.yml roles.release");
  });
});

// Row 2.118: a rules file links its docs page from /api/session `rules_docs` (cli/admin.py `RULES_DOCS`), as an icon
// that adds no words, so a RuleRef's text and its hook stay the file and the key.
describe("DocsLink", () => {
  afterEach(cleanup);
  const PAGES = AS_BO.rules_docs!;
  it("finds a file's page by its path or its pattern, a skill's included, and none for an engine file", () => {
    expect(docsOf("people.yml", PAGES)).toBe("https://mandately.dev/reference/rules/people");
    expect(docsOf(".mandately/roles/reviewers/security.md", PAGES)).toBe("https://mandately.dev/agents-and-automation/roles/#a-role-s-file");
    expect(docsOf("skills/review/SKILL.md", PAGES)).toBe("https://mandately.dev/agents-and-automation/skills#your-team-s-skills");
    expect(docsOf("skills/review/notes.md", PAGES)).toBeNull();
    expect(docsOf("core/policy.py", PAGES)).toBeNull();
    expect(docsOf("people.yml", undefined)).toBeNull();
  });
  it("links a RuleRef's file to its page after its name, and keeps the text the file and the key", () => {
    const { container } = render(<SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "skills/review/SKILL.md", key: "name" }} /></SampleSession.Provider>);
    const ref = container.querySelector(".from")!;
    expect(ref.textContent).toBe("skills/review/SKILL.md name");
    const a = ref.querySelector("a[data-docs-link]")!;
    expect([a.getAttribute("href"), a.getAttribute("aria-label"), a.getAttribute("target")]).toEqual(
      ["https://mandately.dev/agents-and-automation/skills#your-team-s-skills", "Read about skills/review/SKILL.md", "_blank"]);
  });
  it("draws no link for a file with no page, nor inside a link", () => {
    const { container } = render(
      <SampleSession.Provider value={AS_BO}>
        <RuleRef rule={{ file: "core/metrics.py", key: "deploys" }} />
        <LinkCard to="/inbox"><RuleRef rule={{ file: "people.yml", key: "roles.release" }} /></LinkCard>
      </SampleSession.Provider>);
    expect(container.querySelectorAll("[data-docs-link]").length).toBe(0);
    expect(container.querySelectorAll("a a").length).toBe(0);
  });
  it("draws none in a plain button or tab a screen draws itself (the Issue page's own ask), found in the page", () => {
    const { container } = render(
      <SampleSession.Provider value={AS_BO}>
        <button type="button"><RuleRef rule={{ file: "lifecycle.yml", key: "asks.ask" }} /></button>
        <div role="tab"><RuleRef rule={{ file: "people.yml", key: "roles.release" }} /></div>
        <RuleRef rule={{ file: "people.yml", key: "owner" }} />
      </SampleSession.Provider>);
    expect(container.querySelectorAll("button a, [role=tab] a").length).toBe(0);
    expect([...container.querySelectorAll("[data-docs-link]")].map((a) => a.closest(".from")!.getAttribute("data-rule"))).toEqual(
      ["people.yml owner"]);
  });
});

describe("Diff", () => {
  afterEach(cleanup);
  it("draws a file's headers and each hunk's @@ as headers, never an add or a delete, and keeps an empty line's height", () => {
    const lines = ["--- a/ship.yml", "+++ b/ship.yml", "@@ -1,2 +1,2 @@", "", "-  review: 48", "+  review: 24", " build: 8"];
    const { container } = render(<Diff lines={lines} />);
    const spans = [...container.querySelectorAll("pre.diff > span")];
    expect(spans.map((x) => ["hunk", "add", "del"].find((k) => x.classList.contains(k)) || "")).toEqual(
      ["hunk", "hunk", "hunk", "", "del", "add", ""]);
    expect(spans[3].textContent).toBe(" ");
  });
});

describe("ClassBadge", () => {
  afterEach(cleanup);
  it("names a class as its file does, with its letter, and the letter alone where the file names none", () => {
    const { container } = render(<>
      <ClassBadge name="internal and reversible" letter="D" />
      <ClassBadge name="D" letter="D" />
      <ClassBadge letter="C" />
    </>);
    const badges = [...container.querySelectorAll(".badge.klass")];
    expect(badges.map((b) => [b.textContent, b.getAttribute("data-klass")])).toEqual(
      [["internal and reversible (D)", "D"], ["D", "D"], ["C", "C"]]);
  });
});
