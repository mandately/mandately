// A frame beside its frame before (STK-4844, the look kit): two pictures, side by side on a wide screen and one over the
// other on a phone, each under its caption; while one loads, its skeleton; one the board could not give, why; and with
// no frame before, why there is none. What is said of the pair (what was measured, the comparison) comes under it, as
// `children`. Hooks kept: `[data-frame=<name>]`, each `figure[data-shown=now|before]`, its `img`, `[data-no-before]`.
import * as React from "react";
import { cn } from "@/lib/cn";
import { Card, Hint, Skeleton, type Hooks } from "./parts";

/** One picture of the pair: its address once read (a data address), else whether it is still read or why it is not. */
export type Picture = { caption: string; src?: string | null; loading?: boolean; missing?: string | null };

export function FramePair({ name, title, now, before, none, className, children, ...hooks }: Hooks & {
  /** the frame's file name, its hook */
  name: string;
  title: React.ReactNode;
  now: Picture;
  /** the frame before; null: there is none, and `none` says why */
  before: Picture | null;
  none?: React.ReactNode;
  className?: string;
  children?: React.ReactNode;
}) {
  return (
    <Card data-frame={name} className={cn("frame-pair", className)} {...hooks}>
      <h3 className="m-0 break-all text-subheading">{title}</h3>
      <div className="grid min-w-0 gap-card wide:grid-cols-2">
        <Shown which="now" p={now} name={name} />
        {before ? <Shown which="before" p={before} name={name} /> : <Hint data-no-before="">{none}</Hint>}
      </div>
      {children}
    </Card>
  );
}

function Shown({ which, p, name }: { which: string; p: Picture; name: string }) {
  return (
    <figure className="m-0 grid min-w-0 content-start gap-inline" data-shown={which}>
      <figcaption className="lbl m-0 text-label font-semibold uppercase text-muted">{p.caption}</figcaption>
      {p.loading ? <Skeleton lines={6} />
        : p.src ? <img src={p.src} alt={`${p.caption}: ${name}`} className="block h-auto w-full rounded-control border border-solid border-border" />
          : <Hint>{p.missing || "Not read."}</Hint>}
    </figure>
  );
}
