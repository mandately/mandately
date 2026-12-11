// Markdown as rules files and agents' instructions write it (admin.js `prose`, `inline`): headings, paragraphs, lists
// (a wrapped line continues its item), tables, fenced code, `code`, **bold** and links. Built as elements, so the text is
// never read as markup, and its own backticks stay its own: only Markdown's `code` is code. Used by a rules file's page
// and an agent's instructions.
import * as React from "react";
import { Table } from "./parts";
import { OutLink } from "./link";

const PROSE = "prose grid min-w-0 max-w-reading gap-stack [overflow-wrap:anywhere] [&>*]:m-0 [&_h2]:text-heading [&_h3]:text-subheading [&_h4]:font-text "
  + "[&_h4]:text-body [&_h4]:font-semibold [&_ul]:grid [&_ul]:gap-inline [&_ul]:pl-card [&_ol]:grid [&_ol]:gap-inline [&_ol]:pl-card "
  + "[&_li::marker]:text-muted";
const CODE = "rounded-control border border-solid border-border bg-page px-inline font-code text-code";

/** One line's inline marks: `code`, **bold** and links; only a web link links, any other names its target. */
function inline(text: string): React.ReactNode[] {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)\s]+\))/).filter(Boolean).map((part, i) => {
    if (part.startsWith("`")) return <code key={i} className={CODE}>{part.slice(1, -1)}</code>;
    if (part.startsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
    const link = part.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
    if (link) {
      return /^https?:\/\//.test(link[2]) ? <OutLink key={i} href={link[2]}>{link[1]}</OutLink>
        : <span key={i} title={link[2]}>{link[1]}</span>;
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

type Block = { kind: "p"; text: string } | { kind: "code"; text: string } | { kind: "h"; level: number; text: string }
  | { kind: "table"; head: string[]; rows: string[][] } | { kind: "list"; ordered: boolean; start: string | null; items: string[] };

/** Markdown, as rules files write it: headings, paragraphs, lists (a wrapped line continues its item), tables, fenced
 *  code, `code`, **bold** and links. */
export function Prose({ text }: { text: string }) {
  const blocks: Block[] = [];
  const lines = text.replace(/\r/g, "").split("\n");
  let para: string[] = [], list: Extract<Block, { kind: "list" }> | null = null, i = 0;
  const flush = () => { if (para.length) blocks.push({ kind: "p", text: para.join(" ") }); para = []; };
  const cells = (line: string) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  while (i < lines.length) {
    const line = lines[i];
    let m: RegExpMatchArray | null;
    if (/^\s*```/.test(line)) {
      flush(); list = null;
      const code: string[] = [];
      for (i++; i < lines.length && !/^\s*```/.test(lines[i]); i++) code.push(lines[i]);
      blocks.push({ kind: "code", text: code.join("\n") });
      i++;
    } else if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      flush(); list = null;
      blocks.push({ kind: "h", level: Math.min(m[1].length + 1, 6), text: m[2] });
      i++;
    } else if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
      flush(); list = null;
      const head = cells(line), rows: string[][] = [];
      for (i += 2; i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i]); i++) rows.push(cells(lines[i]));
      blocks.push({ kind: "table", head, rows });
    } else if ((m = line.match(/^\s*([-*]|(\d+)\.)\s+(.*)$/))) {
      flush();
      const ordered = !!m[2];
      if (!list || list.ordered !== ordered) {
        list = { kind: "list", ordered, start: m[2] && m[2] !== "1" ? m[2] : null, items: [] };
        blocks.push(list);
      }
      list.items.push(m[3]);
      i++;
    } else if (!line.trim()) {
      flush(); list = null; i++;
    } else if (list && /^\s+\S/.test(line)) {
      list.items[list.items.length - 1] += ` ${line.trim()}`; i++;
    } else {
      list = null; para.push(line.trim()); i++;
    }
  }
  flush();
  return (
    <div className={PROSE}>
      {blocks.map((b, n) => {
        if (b.kind === "p") return <p key={n}>{inline(b.text)}</p>;
        if (b.kind === "code") {
          return <pre key={n} className="code overflow-x-auto rounded-control border border-solid border-border bg-page p-gap font-code text-code"><code>{b.text}</code></pre>;
        }
        if (b.kind === "h") return React.createElement(`h${b.level}`, { key: n }, inline(b.text));
        if (b.kind === "table") {
          return (
            <Table key={n} head={b.head.map((c, j) => <React.Fragment key={j}>{inline(c)}</React.Fragment>)}>
              {b.rows.map((r, j) => <tr key={j}>{b.head.map((_, c) => <td key={c}>{inline(r[c] || "")}</td>)}</tr>)}
            </Table>
          );
        }
        const items = b.items.map((t, j) => <li key={j}>{inline(t)}</li>);
        return b.ordered ? <ol key={n} start={b.start ? Number(b.start) : undefined}>{items}</ol> : <ul key={n}>{items}</ul>;
      })}
    </div>
  );
}
