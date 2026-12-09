import type { Preview } from "@storybook/react-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "../../src/mandately/admin/tokens.css";
import "../src/theme.css";
import { Toasts } from "../src/kit/overlays";
import { applyTheme, type Theme } from "../src/lib/theme";

const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

const preview: Preview = {
  globalTypes: {
    theme: { description: "Light or dark", toolbar: { title: "Theme", items: ["light", "dark"], dynamicTitle: true } },
  },
  initialGlobals: { theme: "light" },
  decorators: [
    (Story, ctx) => {
      applyTheme(ctx.globals.theme as Theme);
      return (
        <QueryClientProvider client={client}>
          <Toasts><div className="bg-page p-card text-text"><Story /></div></Toasts>
        </QueryClientProvider>
      );
    },
  ],
  parameters: { layout: "fullscreen", controls: { expanded: true } },
};
export default preview;
