// screens/settings `placeOf`: a place of the menu in words, for the Files list's and a file page's "on" lines.
import { describe, expect, it } from "vitest";
import { VIEWS } from "@/shell/screens";
import { placeOf } from "./index";

describe("placeOf", () => {
  it("names a view by its menu item, and a view with none by the item it is drawn under", () => {
    expect(placeOf("area:company:people")).toBe("Settings > Company > People and rights");
    expect(placeOf("area:files")).toBe("Settings > Setup > Files");             // the settings menu's, under Settings
    expect(placeOf("area:you")).toBe("Settings > You");
    expect(placeOf("flow:request")).toBe("Flows > Issues");                     // Flows, its own
    expect(placeOf("area:record")).toBe("Reports > Record");
    expect(VIEWS["area:record:keys"].menu).toBeUndefined();
    expect(placeOf("area:record:keys")).toBe(placeOf("area:record"));
    expect(placeOf("area:record:keys")).not.toContain("area:");
    expect(placeOf("no:such:view")).toBe("no:such:view");
  });
});
