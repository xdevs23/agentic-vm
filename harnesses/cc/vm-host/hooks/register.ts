import type { Register } from "claude-code";
import { Delivery, attachDelivery, submitWhileIdle } from "./delivery";
import { type Releases, checkRelease, requestRelease } from "./release";
import { describeCleanupReport } from "./cleanup-reports";
import { describeCpuReport } from "./cpu-reports";
import { describeMemoryReport } from "./memory-reports";
import { describeRescueReport } from "./rescue-reports";
import {
  type ReportWatch,
  checkReports,
  watchReportLists,
  watchReports,
} from "./reports";
import { readStatus } from "./read-status";
import { describeMissingStatus } from "./report/status";
import { describeStorageReport } from "./storage-reports";
import { TOOLS, toolName } from "./tools";

const POLL_MS = 5000;

interface Guest {
  statusPath: string;
  releases: Releases;
}

export const register: Register = (on) => {
  const delivery = new Delivery();
  attachDelivery(on, delivery);
  let reports: ReportWatch[] = [];
  let guest: Guest | undefined;

  for (const tool of TOOLS) {
    on("tool.call", { tool: toolName(tool.spec.name) }, async ($, e) => {
      if (guest === undefined) {
        return { deny: "This session does not run in an isolated-vm." };
      }
      const read = await readStatus($, guest.statusPath);
      switch (read.outcome) {
        case "absent":
        case "stale":
          return { deny: describeMissingStatus(read) };
        case "current":
          if (tool.kind === "read") {
            return { result: tool.answer(read.published) };
          }
          return {
            result: await requestRelease($, guest.releases, read.published),
          };
      }
    });
  }

  on("session.start", async ($, e, next) => {
    const started = await next(e);
    const [
      memoryReportPath,
      cpuReportPath,
      rescueReportPath,
      storageReportPath,
      cleanupReportPath,
      statusPath,
      requestPath,
    ] = await Promise.all([
      $.env.get("ISOLATED_VM_MEMORY_REPORT"),
      $.env.get("ISOLATED_VM_CPU_REPORT"),
      $.env.get("ISOLATED_VM_RESCUE_REPORT"),
      $.env.get("ISOLATED_VM_STORAGE_REPORT"),
      $.env.get("ISOLATED_VM_CLEANUP_REPORT"),
      $.env.get("ISOLATED_VM_HOST_STATUS"),
      $.env.get("ISOLATED_VM_RELEASE_REQUEST"),
    ]);
    const since = await $.clock.now();
    reports = [
      ...(memoryReportPath === undefined
        ? []
        : [watchReports(memoryReportPath, since, describeMemoryReport)]),
      ...(cpuReportPath === undefined
        ? []
        : [watchReports(cpuReportPath, since, describeCpuReport)]),
      ...(rescueReportPath === undefined
        ? []
        : [watchReports(rescueReportPath, since, describeRescueReport)]),
      ...(storageReportPath === undefined
        ? []
        : [watchReports(storageReportPath, since, describeStorageReport)]),
      ...(cleanupReportPath === undefined
        ? []
        : [watchReportLists(cleanupReportPath, since, describeCleanupReport)]),
    ];
    if (statusPath !== undefined && requestPath !== undefined) {
      guest = { statusPath, releases: { requestPath, awaited: undefined } };
      await Promise.all(TOOLS.map((tool) => $.tool.register(tool.spec)));
    }
    if (reports.length === 0 && guest === undefined) {
      return started;
    }

    $.clock.every(POLL_MS, () => {
      void (async () => {
        for (const report of reports) {
          await checkReports($, report, delivery);
        }
        if (guest !== undefined) {
          const read = await readStatus($, guest.statusPath);
          if (read.outcome === "current") {
            checkRelease(guest.releases, read.published, delivery);
          }
        }
        await submitWhileIdle($, delivery);
      })();
    });

    return started;
  });
};
