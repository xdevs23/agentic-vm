import type { EngineInterface } from "claude-code";
import { type StatusRead, judgeStatus } from "./report/status";

export async function readStatus(
  $: EngineInterface,
  path: string,
): Promise<StatusRead> {
  const text = await $.fs.read(path).catch(() => undefined);
  return judgeStatus(text, await $.clock.now());
}
