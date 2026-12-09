// What floats over the page: a dialog (today's `ask()`, `.modal`), a drawer (today's `openDrawer`, `.drawer`) and toasts.
// Base UI keeps focus inside while open, gives it back on close, and closes on Escape.
import * as React from "react";
import { Dialog as BaseDialog } from "@base-ui/react/dialog";
import { Toast } from "@base-ui/react/toast";
import type { BaseUIEvent } from "@base-ui/react/types";
import { cn } from "@/lib/cn";
import { Button } from "./controls";
import { Label, Status } from "./parts";

const BACKDROP = "fixed inset-0 z-40 bg-scrim transition-opacity data-starting-style:opacity-0 data-ending-style:opacity-0";

/** A question that must be answered before going on: a title, its words, and two buttons. */
export function Dialog({ open, onOpenChange, title, children, ok, cancel = "Cancel", onOk, tone = "primary", busy, refused, trigger }: {
  open?: boolean; onOpenChange?: (open: boolean) => void; title: string; children?: React.ReactNode; ok: string;
  cancel?: string; onOk?: () => void; tone?: "primary" | "danger"; busy?: boolean; refused?: React.ReactNode;
  trigger?: React.ReactElement;
}) {
  return (
    <BaseDialog.Root open={open} onOpenChange={(o) => onOpenChange?.(o)}>
      {trigger ? <BaseDialog.Trigger render={trigger} /> : null}
      <BaseDialog.Portal>
        <BaseDialog.Backdrop className={BACKDROP} />
        <BaseDialog.Popup className={cn("modal fixed left-0 right-0 top-1/4 z-50 mx-auto grid w-[calc(100vw-var(--spacing-section))] max-w-dialog gap-stack",
          "rounded-card border border-solid border-border bg-card p-card-wide text-text shadow-overlay",
          "transition-opacity data-starting-style:opacity-0 data-ending-style:opacity-0")}>
          <BaseDialog.Title className="m-0 text-subheading">{title}</BaseDialog.Title>
          {children ? <BaseDialog.Description render={<div />} className="grid gap-gap text-muted">{children}</BaseDialog.Description> : null}
          {refused ? <Status tone="bad">{refused}</Status> : null}
          <div className="row end flex flex-wrap justify-end gap-gap">
            <BaseDialog.Close render={<Button tone="ghost" disabled={busy} />}>{cancel}</BaseDialog.Close>
            <Button tone={tone} busy={busy} onClick={onOk}>{ok}</Button>
          </div>
        </BaseDialog.Popup>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}

/** A side panel to make something without leaving the screen: its title, its fields, then one button that makes it. */
export function Drawer({ open, onOpenChange, kicker, title, about, children, ok, cancel = "Cancel", onOk, busy, refused, trigger }: {
  open?: boolean; onOpenChange?: (open: boolean) => void; kicker?: string; title: string; about?: React.ReactNode;
  children?: React.ReactNode; ok: string; cancel?: string; onOk?: () => void; busy?: boolean; refused?: React.ReactNode;
  trigger?: React.ReactElement;
}) {
  return (
    <BaseDialog.Root open={open} onOpenChange={(o) => onOpenChange?.(o)}>
      {trigger ? <BaseDialog.Trigger render={trigger} /> : null}
      <BaseDialog.Portal>
        <BaseDialog.Backdrop className={cn("scrim", BACKDROP)} />
        <BaseDialog.Popup className={cn("drawer fixed top-0 right-0 bottom-0 z-50 flex w-full max-w-drawer flex-col",
          "border-0 border-l border-solid border-border bg-card text-text shadow-overlay",
          "transition-transform data-starting-style:translate-x-full data-ending-style:translate-x-full")}>
          <div className="drawer-h grid gap-inline border-0 border-b border-solid border-border p-card wide:p-card-wide">
            {kicker ? <Label>{kicker}</Label> : null}
            <BaseDialog.Title className="m-0 text-heading">{title}</BaseDialog.Title>
            {about ? <BaseDialog.Description className="hint m-0 text-small text-muted">{about}</BaseDialog.Description> : null}
          </div>
          <div className="drawer-b grid content-start gap-card overflow-y-auto p-card wide:p-card-wide">
            {children}
            {refused ? <Status tone="bad">{refused}</Status> : null}
          </div>
          <div className="drawer-f mt-auto flex justify-end gap-gap border-0 border-t border-solid border-border p-card wide:p-card-wide">
            <BaseDialog.Close render={<Button tone="ghost" disabled={busy} />}>{cancel}</BaseDialog.Close>
            <Button tone="primary" busy={busy} onClick={onOk}>{ok}</Button>
          </div>
        </BaseDialog.Popup>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}

// --- toasts --------------------------------------------------------------------------------------------------------
// Each toast sits at the foot of the viewport, the newest in front: the ones behind it shrink a tenth each and peek a
// gap above it, clamped to the front one's height, until the stack spreads out (`data-expanded`); it follows a swipe
// (`--toast-swipe-movement-*`) and leaves the way it was swiped. Base UI's stacked toasts, on the kit's tokens.
const STACKED = [
  "absolute inset-x-0 bottom-0 origin-bottom select-none",
  "[--peek:var(--spacing-gap)] [--scale:calc(max(0,1-(var(--toast-index)*0.1)))] [--shrink:calc(1-var(--scale))]",
  "[--height:var(--toast-frontmost-height,var(--toast-height))]",
  "[--offset-y:calc(var(--toast-offset-y)*-1+(var(--toast-index)*var(--spacing-gap)*-1)+var(--toast-swipe-movement-y))]",
  "z-[calc(1000-var(--toast-index))] h-(--height) data-expanded:h-(--toast-height)",
  "[transform:translateX(var(--toast-swipe-movement-x))_translateY(calc(var(--toast-swipe-movement-y)-(var(--toast-index)*var(--peek))-(var(--shrink)*var(--height))))_scale(var(--scale))]",
  "data-expanded:[transform:translateX(var(--toast-swipe-movement-x))_translateY(var(--offset-y))]",
  "[transition:transform_0.4s_cubic-bezier(0.22,1,0.36,1),opacity_0.4s,height_0.15s]",
  "data-starting-style:[transform:translateY(150%)] data-limited:opacity-0 data-ending-style:opacity-0",
  "[&[data-ending-style]:not([data-swipe-direction])]:[transform:translateY(150%)]",
  "data-ending-style:data-[swipe-direction=down]:[transform:translateY(calc(var(--toast-swipe-movement-y)+150%))]",
  "data-ending-style:data-[swipe-direction=right]:[transform:translateX(calc(var(--toast-swipe-movement-x)+150%))_translateY(var(--offset-y))]",
  "after:absolute after:inset-x-0 after:top-full after:h-gap after:content-['']",
].join(" ");
/** The one queue of toasts: `toast.add({ title, description, type })` from anywhere, the shell drawing them. */
export const toasts = Toast.createToastManager();

// A pointer over the toasts holds them open (Base UI's viewport pauses their timers), which is right with a mouse. A
// device with no hover (a phone) only fakes a mouse after a tap, so there the pause is skipped: a toast closes on its
// own time, as it is not to sit over the foot of the page.
const holdOnHover = (e: BaseUIEvent<React.MouseEvent>) => {
  if (typeof window !== "undefined" && window.matchMedia?.("(hover: none)").matches) e.preventBaseUIHandler();
};
// A finger on a toast marks the stack hovered (Base UI holds it while the finger may swipe it), and on a phone no
// mouse ever leaves it: once the finger lifts, the stack is left as a mouse leaves it, so its timers run again.
const letGo = (e: React.PointerEvent<HTMLDivElement>) => {
  if (e.pointerType !== "touch") return;
  const el = e.currentTarget;
  setTimeout(() => el.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: el.ownerDocument.body })), 0);
};

/** The toasts, at the foot of the page: stacked, the newest in front and the others peeking behind it, spread out
 *  while a pointer is over them or one has the keyboard's focus; a toast swiped down or to the side closes. The
 *  viewport takes no room of its own, so it covers only the toast in front. */
export function Toasts({ children }: { children: React.ReactNode }) {
  return (
    <Toast.Provider toastManager={toasts} timeout={6000}>
      {children}
      <Toast.Portal>
        <Toast.Viewport onMouseEnter={holdOnHover} onMouseMove={holdOnHover} onPointerUp={letGo} onPointerCancel={letGo}
          className="fixed bottom-card right-card left-card z-50 mx-auto max-w-panel wide:left-auto wide:mx-0 wide:w-panel">
          <ToastList />
        </Toast.Viewport>
      </Toast.Portal>
    </Toast.Provider>
  );
}

function ToastList() {
  const { toasts: list } = Toast.useToastManager();
  return list.map((t) => <ToastCard key={t.id} toast={t} />);
}

export function ToastCard({ toast, className }: { toast: Toast.Root.ToastObject; className?: string }) {
  const tone = toast.type === "error" ? "border-danger" : toast.type === "warning" ? "border-warning" : "border-border";
  return (
    <Toast.Root toast={toast} className={cn(STACKED, "toast rounded-card border border-solid bg-card text-text shadow-overlay", tone, className)}>
      <Toast.Content className="flex items-start gap-gap overflow-hidden p-card transition-opacity data-behind:opacity-0 data-expanded:opacity-100">
        <div className="grid min-w-0 grow gap-inline">
          <Toast.Title className={cn("m-0 font-text text-body font-semibold", toast.type === "error" && "text-danger", toast.type === "warning" && "text-warning")} />
          <Toast.Description className="m-0 text-small text-muted" />
        </div>
        <Toast.Close render={<Button tone="ghost" />} aria-label="Close">×</Toast.Close>
      </Toast.Content>
    </Toast.Root>
  );
}
