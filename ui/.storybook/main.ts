// Storybook for the kit's parts (the UI kit's plan, STK-4284, "Parts"): each part's stories beside it (src/kit/*.stories.tsx). It
// reuses the app's Vite plugins; the page's own files (fonts, json-editor) are served from src/mandately/admin/.
import type { StorybookConfig } from "@storybook/react-vite";

const config: StorybookConfig = {
  framework: { name: "@storybook/react-vite", options: {} },
  stories: ["../src/**/*.stories.tsx"],
  staticDirs: [{ from: "../../src/mandately/admin/fonts", to: "/fonts" },
    { from: "../../src/mandately/admin/vendor", to: "/vendor" }],
  core: { disableTelemetry: true },
  // the app's build writes src/mandately/admin/app/ and empties it first: Storybook writes its own folder, and its
  // preview build must not empty what its manager wrote there
  viteFinal: async (vite) => ({ ...vite, base: "./", build: { ...vite.build, outDir: undefined, emptyOutDir: false } }),
};
export default config;
