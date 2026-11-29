import { gib } from "./report/figures";
import { type MemoryUse, memoryUse } from "./report/usage";

export interface MemoryReport {
  condition: "pressure" | "high" | "full";
  hostTotal: number;
  hostUsed: number;
  hostAvailable: number;
  hostFree: number;
  stalledPct: number;
  vmResident: number | null;
  pressureSecs: number;
  guest: MemoryUse;
}

const ASK =
  "If processes you started are still running in the background and are no " +
  "longer needed (dev servers, watchers, finished builds or test runs), " +
  "please stop them. Do not stop anything the current task still needs.";

function figures(report: MemoryReport): string {
  const psi = Number(report.stalledPct.toFixed(2));
  return `Host Available ${gib(report.hostAvailable)}G, Used ${gib(report.hostUsed)}G, Free ${gib(report.hostFree)}G, PSI ${psi}`;
}

function situation(report: MemoryReport): string {
  const percent = Math.round((report.hostUsed / report.hostTotal) * 100);
  const used = `${percent}% used (${gib(report.hostUsed)} of ${gib(report.hostTotal)} GiB)`;
  const held = report.vmResident === null ? null : gib(report.vmResident);

  switch (report.condition) {
    case "high":
      return held === null
        ? `Host memory is ${used}, and this VM holds the most of it.`
        : `Host memory is ${used}, and this VM holds the most of it (${held} GiB).`;
    case "full":
      return [
        `Host memory is ${used}, shared by every VM on this host.`,
        ...(held === null ? [] : [`This VM holds ${held} GiB of it.`]),
      ].join(" ");
    case "pressure":
      return [
        `The host has been under memory pressure for ${Math.round(report.pressureSecs / 60)} minutes: processes are waiting on memory.`,
        ...(held === null ? [] : [`This VM holds ${held} GiB of host memory.`]),
      ].join(" ");
  }
}

export function describeMemoryReport(report: MemoryReport): string {
  return [
    `${situation(report)} ${ASK}`,
    "",
    figures(report),
    ...memoryUse(report.guest),
  ].join("\n");
}
