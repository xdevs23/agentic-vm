import { gib } from "./report/figures";

interface Stopped {
  pid: number;
  binary: string | null;
  name: string | null;
  resident: number;
}

export interface RescueReport {
  stopped: Stopped[];
  returned: number;
  tookSecs: number;
}

function describeStopped({ pid, binary, name, resident }: Stopped): string {
  return `${binary ?? name ?? "a process"} (PID ${pid}, ${gib(resident)} GiB resident)`;
}

export function describeRescueReport({
  stopped,
  returned,
  tookSecs,
}: RescueReport): string {
  const processes = stopped.map(describeStopped).join(", ");
  return (
    `The host was about to run out of memory, so this VM stopped ${processes}. ` +
    `It worked: the host got ${gib(returned)} GiB back within ${Math.round(tookSecs)} s. ` +
    "A stopped process ends without finishing its work."
  );
}
