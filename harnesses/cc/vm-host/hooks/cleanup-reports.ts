import { gib } from "./report/figures";
import { type Space, type Volume, describeSpace } from "./report/storage";

const CleanupKind = {
  CollectGarbage: "collectGarbage",
  DeleteFilesInMemory: "deleteFilesInMemory",
} as const;

const FailureKind = {
  Start: "start",
  Exited: "exited",
  MountsUnreadable: "mountsUnreadable",
} as const;

const OutcomeKind = {
  Collected: "collected",
  Deleted: "deleted",
  Failed: "failed",
} as const;

type Cleanup =
  | {
      kind: typeof CleanupKind.CollectGarbage;
      space: Space;
      volume: Volume;
      max: number | null;
    }
  | {
      kind: typeof CleanupKind.DeleteFilesInMemory;
      used: number;
      memory: number;
      downTo: number;
    };

type CleanupFailure =
  | { kind: typeof FailureKind.Start; program: string; reason: string }
  | {
      kind: typeof FailureKind.Exited;
      program: string;
      code: number | null;
      said: string;
    }
  | { kind: typeof FailureKind.MountsUnreadable };

type CleanupOutcome =
  | {
      kind: typeof OutcomeKind.Collected;
      before: Volume | null;
      after: Volume | null;
      failed: CleanupFailure[];
    }
  | {
      kind: typeof OutcomeKind.Deleted;
      files: { path: string; size: number }[];
      after: number | null;
    }
  | { kind: typeof OutcomeKind.Failed; failure: CleanupFailure };

export interface CleanupReport {
  cleanup: Cleanup;
  outcome: CleanupOutcome;
}

function situation(cleanup: Cleanup): string {
  switch (cleanup.kind) {
    case CleanupKind.CollectGarbage: {
      const { space, volume, max } = cleanup;
      const limit = max === null ? "" : ` of at most ${gib(max)} GiB`;
      return (
        `${describeSpace(space, volume)} had only ${gib(volume.available)} of ${gib(volume.size)} GiB left, ` +
        `so this VM ran a garbage collection${limit} of its Nix store (nix store gc, then nix store optimise)`
      );
    }
    case CleanupKind.DeleteFilesInMemory:
      return (
        `Files kept in memory on tmpfs and ramfs in this VM took ${gib(cleanup.used)} GiB of the ${gib(cleanup.memory)} GiB of memory this VM was started with, ` +
        `so this VM deleted its largest files there until they take at most ${gib(cleanup.downTo)} GiB`
      );
  }
}

function describeFailure(failure: CleanupFailure): string {
  switch (failure.kind) {
    case FailureKind.Start:
      return `${failure.program} could not be started: ${failure.reason}`;
    case FailureKind.Exited: {
      const code =
        failure.code === null
          ? "was killed"
          : `exited with code ${failure.code}`;
      const said = failure.said === "" ? "" : `: ${failure.said}`;
      return `${failure.program} ${code}${said}`;
    }
    case FailureKind.MountsUnreadable:
      return "the mounts of this VM could not be read";
  }
}

function result(outcome: CleanupOutcome): string[] {
  switch (outcome.kind) {
    case OutcomeKind.Collected: {
      const { before, after, failed } = outcome;
      const measured =
        before === null || after === null
          ? "It finished. The disk of this VM could not be measured afterwards."
          : `It finished: the disk of this VM had ${gib(before.available)} GiB left before and has ${gib(after.available)} GiB left now.`;
      return [
        measured,
        ...failed.map(
          (failure) => `A later step failed: ${describeFailure(failure)}.`,
        ),
      ];
    }
    case OutcomeKind.Deleted: {
      const left =
        outcome.after === null
          ? "What they take now could not be measured."
          : `They take ${gib(outcome.after)} GiB now.`;
      if (outcome.files.length === 0) {
        return [`It found no file it could delete. ${left}`];
      }
      return [
        `It deleted these files. ${left}`,
        ...outcome.files.map(
          ({ path, size }) => `- ${path} (${gib(size)} GiB)`,
        ),
      ];
    }
    case OutcomeKind.Failed:
      return [`It failed: ${describeFailure(outcome.failure)}.`];
  }
}

export function describeCleanupReport({
  cleanup,
  outcome,
}: CleanupReport): string {
  return [`${situation(cleanup)}.`, ...result(outcome)].join("\n");
}
