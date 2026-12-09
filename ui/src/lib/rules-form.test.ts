// lib/rules-form.ts: a rules file's value in its form and back, the edits a change makes and what each says.
import { describe, expect, it } from "vitest";
import { editWords, foldsTop, formOf, fromForm, opsFor, rawFrom, toForm, typesInWords, withOptIn } from "./rules-form";

const MODELS = { type: "object", properties: { models: { type: "array", "x-map": "model",
  items: { type: "object", properties: { model: { type: "string", title: "Model" }, output: { type: "number", title: "Output" } } } },
  note: { type: "string", title: "Note" }, format: { type: "integer" } } };

describe("rules form", () => {
  it("shows a map as rows and keeps the file's shape, a filler and an untouched value never reaching the file", () => {
    const doc = { models: { opus: { output: 50 } }, format: 3 };
    const form = formOf(MODELS, doc);
    expect(form.startval).toEqual({ models: [{ model: "opus", output: 50 }] });            // `format` is never shown
    expect((form.schema.properties as Record<string, unknown>).format).toBeUndefined();
    const start = rawFrom(form.startval, form.schema);
    expect(fromForm({ models: [{ model: "opus", output: 50 }], note: "" }, MODELS, doc, start)).toEqual(doc);
    expect(fromForm({ models: [{ model: "opus", output: 99 }] }, MODELS, doc, start)).toEqual({ models: { opus: { output: 99 } }, format: 3 });
  });
  it("keeps a number shown as text while its text is unchanged", () => {
    const sch = { type: "object", properties: { build: { type: "string" } } };
    expect(toForm({ build: 3 }, sch)).toEqual({ build: "3" });
    expect(fromForm({ build: "3" }, sch, { build: 3 }, undefined)).toEqual({ build: 3 });
  });
  it("makes a mapping's change key by key and a list of mappings item by item", () => {
    expect(opsFor({ a: { x: { n: 1 } }, b: 1 }, { a: { x: { n: 2 } }, c: 2 })).toEqual([
      { op: "remove", key: ["b"] }, { op: "set", key: ["a", "x"], value: { n: 2 } }, { op: "put", key: ["c"], value: 2, after: "a" }]);
    expect(opsFor({ l: [{ k: 1 }, { k: 2 }] }, { l: [{ k: 1 }, { k: 3 }] })).toEqual([{ op: "set", key: ["l", "1", "k"], value: 3 }]);
  });
  it("says each change by its titles", () => {
    expect(editWords([{ op: "set", key: ["models", "opus", "output"], value: 99 }], MODELS, { models: { opus: { output: 50 } } }))
      .toEqual(["models › opus › Output: 50 becomes 99."]);        // a key with no title by its name
    expect(editWords([{ op: "remove", key: ["note"] }], MODELS, { note: "hi" })).toEqual(["Note: taken out (it was hi)."]);
  });
  it("offers each key a box and names each kind of value in words", () => {
    expect((withOptIn(MODELS) as { options: { show_opt_in: boolean } }).options.show_opt_in).toBe(true);
    expect(typesInWords({ type: ["string", "boolean"], title: "Mark" })).toEqual({ title: "Mark",
      oneOf: [{ type: "string", title: "Text" }, { type: "boolean", title: "Yes or no" }] });
  });
  it("folds each top-level mapping and list at rest, one of several shapes too, a key of one value left open", () => {
    const sch = { type: "object", properties: { models: MODELS.properties.models, note: { type: "string" },
      who: { type: ["object", "string"], properties: { a: { type: "string" } } },
      alerts: { oneOf: [{ type: "object", properties: { kind: { type: "string" } } }, { type: "array", items: { type: "object" } }] } } };
    const props = foldsTop(sch, { models: [] }).properties as Record<string, { options?: Record<string, unknown> }>;
    for (const k of ["models", "who", "alerts"]) expect(props[k].options).toEqual({ disable_collapse: false, collapsed: true });
    expect(props.note.options).toBeUndefined();
  });
  it("shows a list of five mappings or more one entry at a time, each tab by its name, and keeps every shape", () => {
    const rows = (n: number) => Array.from({ length: n }, (_, i) => ({ model: `m${i}`, output: i }));
    const models = (n: number) => (foldsTop(MODELS, { models: rows(n) }).properties as Record<string, Record<string, unknown>>).models;
    expect(models(4).format).toBeUndefined();
    expect(models(5).format).toBe("tabs-top");
    expect((models(5).items as Record<string, unknown>).headerTemplate).toBe("{{ self.model }}");
    // an entry of either shape (one workflow, or a list of them): every branch stays, the list's walked with its value
    const flows = { type: "object", properties: { git: { type: "object", properties: { deploy: { type: "array", items: {
      type: "object", properties: { repo: { type: "string" }, value: { oneOf: [{ type: "string" },
        { type: "array", items: { type: "object", properties: { workflow: { type: "string" } } } }] } } } } } } } };
    const deploy = (foldsTop(flows, { git: { deploy: [{ repo: "a", value: rows(5).map((r) => ({ workflow: r.model })) },
      { repo: "b", value: "site.yml" }] } }).properties as Record<string, Record<string, Record<string, Record<string, unknown>>>>)
      .git.properties.deploy;
    const shapes = ((deploy.items as Record<string, Record<string, Record<string, unknown>>>).properties.value.oneOf) as Record<string, unknown>[];
    expect(shapes.map((s) => s.type)).toEqual(["string", "array"]);
    expect(shapes[1].format).toBe("tabs-top");
  });
});
