// Make the control issue (shell.js `makeControl`): what it does first, then one issue on your board, found again by its
// tag (POST /api/control/make, through the one mutation handler). A refusal shows under its button in the stack's words;
// once made, the screen reads again (`onMade`). Drawn on Overview and on Integrations' Control card.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useRights } from "@/lib/rights";
import { Confirm } from "./confirm";
import { Status } from "./parts";

export const MAKE_CONTROL = "Mandately files one issue on your board, Mandately control, and finds it again by its tag. Hold, pause, capacity and shifts are said there.";

export function MakeControl({ onMade, make }: {
  onMade?: () => void;
  /** the call in place of POST /api/control/make (the states page, a story) */
  make?: () => Promise<unknown>;
}) {
  const client = useQueryClient();
  const off = useRights().starts().disabled;
  const [open, setOpen] = React.useState(false);
  const mutation = useMutation({
    mutationFn: () => (make ? make() : api("/api/control/make", {})),
    meta: { inPlace: true },
    onSuccess: () => { setOpen(false); void client.invalidateQueries(); onMade?.(); },
  });
  return (
    <div className="row grid min-w-0 justify-items-start gap-inline" data-make-control="">
      <Confirm label="Make the control issue" tone="primary" question={MAKE_CONTROL} title="Make the control issue"
        yes={mutation.isPending ? "Making it…" : "Make the control issue"} busy={mutation.isPending} disabled={off}
        open={open} onOpenChange={(o) => { setOpen(o); if (o) mutation.reset(); }} onYes={() => mutation.mutate()}
        buttonHooks={{ "data-make-control-ask": "", "data-starts-change": "" }} yesHooks={{ "data-make-control-yes": "" }} />
      {mutation.isError ? <Status tone="bad" data-control-said="">{mutation.error.message}</Status> : null}
    </div>
  );
}
