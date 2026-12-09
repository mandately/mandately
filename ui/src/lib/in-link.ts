// Whether a part is drawn inside a link or a button: a link inside one is no valid page (an `a` in an `a`, Overview's
// word cards hold a RuleRef), so a part that links of its own (the kit's DocsLink) draws nothing there. AppLink,
// LinkButton, LinkCard, DrawerLink and Button say so to what they hold.
import * as React from "react";

export const InLink = React.createContext(false);
