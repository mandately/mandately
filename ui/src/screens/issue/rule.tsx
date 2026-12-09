// The rule a row reads, with its file (issue.js `ipRule`, UI31): `people.yml roles.release`, `sensitive.yml go_paths`,
// and the engine's own name for it before the file where it has one (`command.release · people.yml roles.release`).
import { RuleRef } from "@/kit/parts";
import type { RuleAt } from "./data";

export function IpRule({ r, className }: { r: RuleAt; className?: string }) {
  return <RuleRef rule={r} name={r && r.rule && r.rule !== r.key ? r.rule : undefined} className={className} />;
}
