import { gib } from "./report/figures";
import {
  type MemoryMount,
  type Space,
  type Volume,
  describeSpace,
} from "./report/storage";
import { filesInMemory } from "./report/usage";

const Urgency = { Warn: "warn", AskToClean: "askToClean" } as const;

type Urgency = (typeof Urgency)[keyof typeof Urgency];

const WarningKind = { Disk: "disk", FilesInMemory: "filesInMemory" } as const;

type StorageWarning =
  | {
      kind: typeof WarningKind.Disk;
      space: Space;
      urgency: Urgency;
      volume: Volume;
    }
  | {
      kind: typeof WarningKind.FilesInMemory;
      urgency: Urgency;
      used: number;
      memory: number;
    };

export interface StorageReport {
  warnings: StorageWarning[];
  memoryMounts: MemoryMount[] | null;
}

const ASK = [
  "Clean up inside this VM what is no longer needed:",
  "- worktrees that are already merged",
  "- build results",
  "- log files and temporary scratch files",
].join("\n");

function describeWarning(warning: StorageWarning): string {
  switch (warning.kind) {
    case WarningKind.Disk: {
      const { space, volume } = warning;
      return (
        `${describeSpace(space, volume)} is almost full: ${gib(volume.available)} of ${gib(volume.size)} GiB left. ` +
        "This session may run into problems if the space left shrinks further."
      );
    }
    case WarningKind.FilesInMemory:
      return (
        `Files kept in memory on tmpfs and ramfs in this VM take ${gib(warning.used)} GiB of the ${gib(warning.memory)} GiB of memory this VM was started with. ` +
        "This session may run into problems if they grow further."
      );
  }
}

export function describeStorageReport({
  warnings,
  memoryMounts,
}: StorageReport): string {
  const asks = warnings.some(({ urgency }) => urgency === Urgency.AskToClean);
  const inMemory = warnings.some(
    ({ kind }) => kind === WarningKind.FilesInMemory,
  );
  return [
    ...warnings.map(describeWarning),
    ...(inMemory ? [filesInMemory(memoryMounts)] : []),
    ...(asks ? ["", ASK] : []),
  ].join("\n");
}
