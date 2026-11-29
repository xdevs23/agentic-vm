import type { EngineInterface } from "claude-code";
import type { Delivery } from "./delivery";
import { gib } from "./report/figures";
import type { Published, Released } from "./report/status";

const NOTHING_BELOW = 64 * 1024 ** 2;

function outcome(released: Released): string {
  const returned = released.before - released.after;
  if (returned < NOTHING_BELOW) {
    return `The VM dropped its caches, but the host could take back no memory: this VM holds ${gib(released.after)} GiB of host memory.`;
  }
  return `The host took back ${gib(returned)} GiB of memory this VM was not using: this VM now holds ${gib(released.after)} GiB of host memory (${gib(released.before)} GiB before).`;
}

export interface Releases {
  requestPath: string;
  awaited: number | undefined;
}

export async function requestRelease(
  $: EngineInterface,
  releases: Releases,
  { host }: Published,
): Promise<string> {
  if (host.release.pending !== null) {
    return "A release is already running. Its result arrives as a message.";
  }
  const id = await $.clock.now();
  await $.fs.write(releases.requestPath, JSON.stringify({ id }));
  releases.awaited = id;
  return "Asked the host to take back the memory this VM is not using. The result arrives as a message within about a minute.";
}

export function checkRelease(
  releases: Releases,
  { host }: Published,
  delivery: Delivery,
): void {
  const last = host.release.last;
  if (
    releases.awaited === undefined ||
    last === null ||
    last.id < releases.awaited
  ) {
    return;
  }
  releases.awaited = undefined;
  delivery.hold(outcome(last));
}
