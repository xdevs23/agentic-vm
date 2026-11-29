import type { EngineInterface } from "claude-code";
import type { Delivery } from "./delivery";

type Delivered<R> = R & {
  id: number;
};

interface DescribedReport {
  id: number;
  message: string;
}

export interface ReportWatch {
  path: string;
  delivered: number;
  read: (text: string) => DescribedReport[];
}

export function watchReports<R>(
  path: string,
  since: number,
  describe: (report: R) => string,
): ReportWatch {
  return {
    path,
    delivered: since,
    read: (text) => {
      const report = JSON.parse(text) as Delivered<R>;
      return [{ id: report.id, message: describe(report) }];
    },
  };
}

export function watchReportLists<R>(
  path: string,
  since: number,
  describe: (report: R) => string,
): ReportWatch {
  return {
    path,
    delivered: since,
    read: (text) => {
      const { reports } = JSON.parse(text) as { reports: Delivered<R>[] };
      return reports.map((report) => ({
        id: report.id,
        message: describe(report),
      }));
    },
  };
}

export async function checkReports(
  $: EngineInterface,
  watch: ReportWatch,
  delivery: Delivery,
): Promise<void> {
  const text = await $.fs.read(watch.path).catch(() => undefined);
  if (text === undefined) {
    return;
  }
  for (const { id, message } of watch.read(text)) {
    if (id > watch.delivered) {
      watch.delivered = id;
      delivery.hold(message);
    }
  }
}
