// A new row's or file's name, asked first (Company's tables, Agents' new agent, role, skill and seat): its label, the
// name typed, Use this name and Cancel; then what that name adds (`children`), or why it is taken. The screen keeps the
// name taken (`name`, "" until Use this name), so it can outlive a redraw of the part; the text typed is the part's own.
import * as React from "react";
import { useRights } from "@/lib/rights";
import { Button, Input } from "./controls";
import { Card, Hint, Row, type Hooks } from "./parts";

export function NameFirst({ id, label, placeholder, name, onName, onCancel, taken, extra, className, inputClass = "w-auto grow",
  hooks = {}, children }: {
  id: string; label: string; placeholder: string; name: string; onName: (name: string) => void; onCancel: () => void;
  /** why a name cannot be used, or null */
  taken?: (name: string) => string | null;
  /** said under the label, before the name */
  extra?: React.ReactNode; className?: string; inputClass?: string;
  /** the screen's hooks on the card, Use this name, Cancel and the taken line */
  hooks?: { card?: Hooks; name?: Hooks; cancel?: Hooks; taken?: Hooks };
  children: (name: string) => React.ReactNode;
}) {
  const rights = useRights();
  const [typed, setTyped] = React.useState(name);
  const take = () => onName(typed.trim());
  const why = name && taken ? taken(name) : null;
  return (
    <Card className={className} {...hooks.card}>
      <label className="strong font-semibold" htmlFor={id}>{label}</label>
      {extra}
      <Row>
        <Input id={id} className={inputClass} placeholder={placeholder} aria-label={label} value={typed} {...rights.starts()}
          onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); take(); } }} />
        <Button startsChange {...hooks.name} onClick={take}>Use this name</Button>
        <Button tone="ghost" {...hooks.cancel} onClick={onCancel}>Cancel</Button>
      </Row>
      {why ? <Hint {...hooks.taken}>{why}</Hint> : name ? children(name) : null}
    </Card>
  );
}
