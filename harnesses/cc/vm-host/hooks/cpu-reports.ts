export interface CpuReport {
  vmCores: number;
  windowSecs: number;
}

const ASK =
  "Look inside the VM at what keeps them busy: a process stuck in a loop, the same work " +
  "started more than once, more parallel jobs than the task needs, or anything you started " +
  "that breaks a rule you were given. Busy cores are no problem in themselves, and work the " +
  "task needs keeps running at full speed. Stop only what should not be running.";

export function describeCpuReport({ vmCores, windowSecs }: CpuReport): string {
  return `Over the last ${Math.round(windowSecs / 60)} minutes, processes in this VM have kept ${vmCores.toFixed(1)} cores busy. ${ASK}`;
}
