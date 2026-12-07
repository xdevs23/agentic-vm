# SPDX-License-Identifier: MIT
import hashlib
import json
import math
import os
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from pathlib import Path
from typing import Protocol, Self, TextIO

STATE_DIR_VARIABLE = "ISOLATED_VM_AGY_REPORT_STATE_DIR"
DEFAULT_STATE_DIR = Path("/run/isolated-vm/agy-reports-seen")
RESUMED_CONVERSATION_LOOKBACK_MS = 60_000
GIB = 1024**3
MOUNT_NAMED_FROM_BYTES = 0.05 * GIB


def to_fixed(value: float, places: int) -> str:
    return str(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def gib(size: float) -> str:
    return to_fixed(size / GIB, 1)


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


class MalformedReport(ValueError):
    pass


@dataclass(frozen=True)
class WireObject:
    fields: dict[str, object]

    @classmethod
    def of(cls, value: object) -> Self:
        if not isinstance(value, dict):
            raise MalformedReport(f"expected an object, got {type(value).__name__}")
        return cls(value)

    def field(self, key: str) -> object:
        if key not in self.fields:
            raise MalformedReport(f"{key} is missing")
        return self.fields[key]

    def integer(self, key: str) -> int:
        value = self.field(key)
        if isinstance(value, bool) or not isinstance(value, int):
            raise MalformedReport(f"{key} is not an integer")
        return value

    def number(self, key: str) -> float:
        value = self.field(key)
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            raise MalformedReport(f"{key} is not a finite number")
        return float(value)

    def text(self, key: str) -> str:
        value = self.field(key)
        if not isinstance(value, str):
            raise MalformedReport(f"{key} is not a string")
        return value

    def nested(self, key: str) -> "WireObject":
        return WireObject.of(self.field(key))

    def nested_list(self, key: str) -> list["WireObject"]:
        value = self.field(key)
        if not isinstance(value, list):
            raise MalformedReport(f"{key} is not a list")
        return [WireObject.of(item) for item in value]

    def member[E: Enum](self, key: str, closed_set: type[E]) -> E:
        try:
            return closed_set(self.text(key))
        except ValueError as unknown:
            raise MalformedReport(f"{key} is not a known {closed_set.__name__}") from unknown

    def optional[T](self, key: str, read: Callable[["WireObject", str], T]) -> T | None:
        return None if self.field(key) is None else read(self, key)


@dataclass(frozen=True)
class Resident:
    pid: int
    binary: str | None
    name: str | None
    resident: int

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(
            pid=wire.integer("pid"),
            binary=wire.optional("binary", WireObject.text),
            name=wire.optional("name", WireObject.text),
            resident=wire.integer("resident"),
        )

    def label(self, unnamed: str) -> str:
        if self.binary is not None:
            return self.binary
        return unnamed if self.name is None else self.name


@dataclass(frozen=True)
class MemoryMount:
    path: str
    used: int

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(path=wire.text("path"), used=wire.integer("used"))


def read_memory_mounts(wire: WireObject, key: str) -> list[MemoryMount]:
    return [MemoryMount.read(mount) for mount in wire.nested_list(key)]


def read_residents(wire: WireObject, key: str) -> list[Resident]:
    return [Resident.read(process) for process in wire.nested_list(key)]


def describe_files_in_memory(mounts: list[MemoryMount] | None) -> str:
    if mounts is None:
        return "Files kept in memory on tmpfs and ramfs in this VM: not read."
    named = [f"{mount.path} {gib(mount.used)} GiB" for mount in mounts if mount.used >= MOUNT_NAMED_FROM_BYTES]
    where = f" ({', '.join(named)})" if named else ""
    total = sum(mount.used for mount in mounts)
    return f"Files kept in memory on tmpfs and ramfs in this VM: {gib(total)} GiB{where}."


@dataclass(frozen=True)
class MemoryUse:
    memory_mounts: list[MemoryMount] | None
    largest: list[Resident] | None

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(
            memory_mounts=wire.optional("memoryMounts", read_memory_mounts),
            largest=wire.optional("largest", read_residents),
        )

    def describe(self) -> list[str]:
        if self.largest is None:
            largest = ["Largest processes in this VM: not read."]
        else:
            largest = [
                "Largest processes in this VM by resident memory:",
                *(f"- PID {p.pid}, {p.label('exited since')}: {gib(p.resident)} GiB" for p in self.largest),
            ]
        return [describe_files_in_memory(self.memory_mounts), *largest]


class Condition(Enum):
    PRESSURE = "pressure"
    HIGH = "high"
    FULL = "full"


MEMORY_ASK = (
    "If processes you started are still running in the background and are no "
    "longer needed (dev servers, watchers, finished builds or test runs), "
    "please stop them. Do not stop anything the current task still needs."
)


@dataclass(frozen=True)
class MemoryReport:
    condition: Condition
    host_total: int
    host_used: int
    host_available: int
    host_free: int
    stalled_pct: float
    vm_resident: int | None
    pressure_secs: int
    guest: MemoryUse

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        if wire.integer("hostTotal") <= 0:
            raise MalformedReport("hostTotal is not positive")
        return cls(
            condition=wire.member("condition", Condition),
            host_total=wire.integer("hostTotal"),
            host_used=wire.integer("hostUsed"),
            host_available=wire.integer("hostAvailable"),
            host_free=wire.integer("hostFree"),
            stalled_pct=wire.number("stalledPct"),
            vm_resident=wire.optional("vmResident", WireObject.integer),
            pressure_secs=wire.integer("pressureSecs"),
            guest=MemoryUse.read(wire.nested("guest")),
        )

    def situation(self) -> str:
        percent = round_half_up(self.host_used / self.host_total * 100)
        used = f"{percent}% used ({gib(self.host_used)} of {gib(self.host_total)} GiB)"
        held = None if self.vm_resident is None else gib(self.vm_resident)
        match self.condition:
            case Condition.HIGH:
                if held is None:
                    return f"Host memory is {used}, and this VM holds the most of it."
                return f"Host memory is {used}, and this VM holds the most of it ({held} GiB)."
            case Condition.FULL:
                return " ".join(
                    [
                        f"Host memory is {used}, shared by every VM on this host.",
                        *([] if held is None else [f"This VM holds {held} GiB of it."]),
                    ]
                )
            case Condition.PRESSURE:
                minutes = round_half_up(self.pressure_secs / 60)
                return " ".join(
                    [
                        f"The host has been under memory pressure for {minutes} minutes: processes are waiting on memory.",
                        *([] if held is None else [f"This VM holds {held} GiB of host memory."]),
                    ]
                )

    def describe(self) -> str:
        psi = Decimal(to_fixed(self.stalled_pct, 2)).normalize()
        figures = (
            f"Host Available {gib(self.host_available)}G, Used {gib(self.host_used)}G, "
            f"Free {gib(self.host_free)}G, PSI {psi:f}"
        )
        return "\n".join([f"{self.situation()} {MEMORY_ASK}", "", figures, *self.guest.describe()])


CPU_ASK = (
    "Look inside the VM at what keeps them busy: a process stuck in a loop, the same work "
    "started more than once, more parallel jobs than the task needs, or anything you started "
    "that breaks a rule you were given. Busy cores are no problem in themselves, and work the "
    "task needs keeps running at full speed. Stop only what should not be running."
)


@dataclass(frozen=True)
class CpuReport:
    vm_cores: float
    window_secs: int

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(vm_cores=wire.number("vmCores"), window_secs=wire.integer("windowSecs"))

    def describe(self) -> str:
        minutes = round_half_up(self.window_secs / 60)
        return (
            f"Over the last {minutes} minutes, processes in this VM have kept "
            f"{to_fixed(self.vm_cores, 1)} cores busy. {CPU_ASK}"
        )


@dataclass(frozen=True)
class RescueReport:
    stopped: list[Resident]
    returned: int
    took_secs: float

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(
            stopped=read_residents(wire, "stopped"),
            returned=wire.integer("returned"),
            took_secs=wire.number("tookSecs"),
        )

    def describe(self) -> str:
        processes = ", ".join(
            f"{p.label('a process')} (PID {p.pid}, {gib(p.resident)} GiB resident)" for p in self.stopped
        )
        return (
            f"The host was about to run out of memory, so this VM stopped {processes}. "
            f"It worked: the host got {gib(self.returned)} GiB back within {round_half_up(self.took_secs)} s. "
            "A stopped process ends without finishing its work."
        )


@dataclass(frozen=True)
class Volume:
    path: str
    size: int
    available: int

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(path=wire.text("path"), size=wire.integer("size"), available=wire.integer("available"))


def read_volume(wire: WireObject, key: str) -> Volume:
    return Volume.read(wire.nested(key))


class Space(Enum):
    VM = "vm"
    IMAGE = "image"
    PROJECT = "project"
    IMAGE_AND_PROJECT = "imageAndProject"

    def describe(self, volume: Volume) -> str:
        match self:
            case Space.VM:
                return f"The disk of this VM ({volume.path}, with the Nix store, /tmp and /root)"
            case Space.IMAGE:
                return "The host disk with the disk image of this VM"
            case Space.PROJECT:
                return f"The host disk with the project share ({volume.path})"
            case Space.IMAGE_AND_PROJECT:
                return f"The host disk with both the disk image of this VM and the project share ({volume.path})"


class Urgency(Enum):
    WARN = "warn"
    ASK_TO_CLEAN = "askToClean"


class WarningKind(Enum):
    DISK = "disk"
    FILES_IN_MEMORY = "filesInMemory"


@dataclass(frozen=True)
class DiskWarning:
    space: Space
    urgency: Urgency
    volume: Volume

    def describe(self) -> str:
        return (
            f"{self.space.describe(self.volume)} is almost full: "
            f"{gib(self.volume.available)} of {gib(self.volume.size)} GiB left. "
            "This session may run into problems if the space left shrinks further."
        )


@dataclass(frozen=True)
class FilesInMemoryWarning:
    urgency: Urgency
    used: int
    memory: int

    def describe(self) -> str:
        return (
            f"Files kept in memory on tmpfs and ramfs in this VM take {gib(self.used)} GiB of the "
            f"{gib(self.memory)} GiB of memory this VM was started with. "
            "This session may run into problems if they grow further."
        )


def read_storage_warning(wire: WireObject) -> DiskWarning | FilesInMemoryWarning:
    match wire.member("kind", WarningKind):
        case WarningKind.DISK:
            return DiskWarning(
                space=wire.member("space", Space),
                urgency=wire.member("urgency", Urgency),
                volume=read_volume(wire, "volume"),
            )
        case WarningKind.FILES_IN_MEMORY:
            return FilesInMemoryWarning(
                urgency=wire.member("urgency", Urgency),
                used=wire.integer("used"),
                memory=wire.integer("memory"),
            )


STORAGE_ASK = "\n".join(
    [
        "Clean up inside this VM what is no longer needed:",
        "- worktrees that are already merged",
        "- build results",
        "- log files and temporary scratch files",
    ]
)


@dataclass(frozen=True)
class StorageReport:
    warnings: list[DiskWarning | FilesInMemoryWarning]
    memory_mounts: list[MemoryMount] | None

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(
            warnings=[read_storage_warning(warning) for warning in wire.nested_list("warnings")],
            memory_mounts=wire.optional("memoryMounts", read_memory_mounts),
        )

    def describe(self) -> str:
        asks = any(warning.urgency is Urgency.ASK_TO_CLEAN for warning in self.warnings)
        in_memory = any(isinstance(warning, FilesInMemoryWarning) for warning in self.warnings)
        return "\n".join(
            [
                *(warning.describe() for warning in self.warnings),
                *([describe_files_in_memory(self.memory_mounts)] if in_memory else []),
                *(["", STORAGE_ASK] if asks else []),
            ]
        )


class CleanupKind(Enum):
    COLLECT_GARBAGE = "collectGarbage"
    DELETE_FILES_IN_MEMORY = "deleteFilesInMemory"


@dataclass(frozen=True)
class CollectGarbage:
    space: Space
    volume: Volume
    max: int | None

    def describe(self) -> str:
        limit = "" if self.max is None else f" of at most {gib(self.max)} GiB"
        return (
            f"{self.space.describe(self.volume)} had only {gib(self.volume.available)} of "
            f"{gib(self.volume.size)} GiB left, so this VM ran a garbage collection{limit} of its "
            "Nix store (nix store gc, then nix store optimise)"
        )


@dataclass(frozen=True)
class DeleteFilesInMemory:
    used: int
    memory: int
    down_to: int

    def describe(self) -> str:
        return (
            f"Files kept in memory on tmpfs and ramfs in this VM took {gib(self.used)} GiB of the "
            f"{gib(self.memory)} GiB of memory this VM was started with, so this VM deleted its "
            f"largest files there until they take at most {gib(self.down_to)} GiB"
        )


def read_cleanup(wire: WireObject) -> CollectGarbage | DeleteFilesInMemory:
    match wire.member("kind", CleanupKind):
        case CleanupKind.COLLECT_GARBAGE:
            return CollectGarbage(
                space=wire.member("space", Space),
                volume=read_volume(wire, "volume"),
                max=wire.optional("max", WireObject.integer),
            )
        case CleanupKind.DELETE_FILES_IN_MEMORY:
            return DeleteFilesInMemory(
                used=wire.integer("used"),
                memory=wire.integer("memory"),
                down_to=wire.integer("downTo"),
            )


class FailureKind(Enum):
    START = "start"
    EXITED = "exited"
    MOUNTS_UNREADABLE = "mountsUnreadable"


@dataclass(frozen=True)
class StartFailure:
    program: str
    reason: str

    def describe(self) -> str:
        return f"{self.program} could not be started: {self.reason}"


@dataclass(frozen=True)
class ExitFailure:
    program: str
    code: int | None
    said: str

    def describe(self) -> str:
        code = "was killed" if self.code is None else f"exited with code {self.code}"
        said = "" if self.said == "" else f": {self.said}"
        return f"{self.program} {code}{said}"


@dataclass(frozen=True)
class MountsUnreadable:
    def describe(self) -> str:
        return "the mounts of this VM could not be read"


CleanupFailure = StartFailure | ExitFailure | MountsUnreadable


def read_failure(wire: WireObject) -> CleanupFailure:
    match wire.member("kind", FailureKind):
        case FailureKind.START:
            return StartFailure(program=wire.text("program"), reason=wire.text("reason"))
        case FailureKind.EXITED:
            return ExitFailure(
                program=wire.text("program"),
                code=wire.optional("code", WireObject.integer),
                said=wire.text("said"),
            )
        case FailureKind.MOUNTS_UNREADABLE:
            return MountsUnreadable()


class OutcomeKind(Enum):
    COLLECTED = "collected"
    DELETED = "deleted"
    FAILED = "failed"


@dataclass(frozen=True)
class Collected:
    before: Volume | None
    after: Volume | None
    failed: list[CleanupFailure]

    def describe(self) -> list[str]:
        if self.before is None or self.after is None:
            measured = "It finished. The disk of this VM could not be measured afterwards."
        else:
            measured = (
                f"It finished: the disk of this VM had {gib(self.before.available)} GiB left before "
                f"and has {gib(self.after.available)} GiB left now."
            )
        return [measured, *(f"A later step failed: {failure.describe()}." for failure in self.failed)]


@dataclass(frozen=True)
class DeletedFile:
    path: str
    size: int


@dataclass(frozen=True)
class Deleted:
    files: list[DeletedFile]
    after: int | None

    def describe(self) -> list[str]:
        if self.after is None:
            left = "What they take now could not be measured."
        else:
            left = f"They take {gib(self.after)} GiB now."
        if not self.files:
            return [f"It found no file it could delete. {left}"]
        return [f"It deleted these files. {left}", *(f"- {file.path} ({gib(file.size)} GiB)" for file in self.files)]


@dataclass(frozen=True)
class Failed:
    failure: CleanupFailure

    def describe(self) -> list[str]:
        return [f"It failed: {self.failure.describe()}."]


def read_outcome(wire: WireObject) -> Collected | Deleted | Failed:
    match wire.member("kind", OutcomeKind):
        case OutcomeKind.COLLECTED:
            return Collected(
                before=wire.optional("before", read_volume),
                after=wire.optional("after", read_volume),
                failed=[read_failure(failure) for failure in wire.nested_list("failed")],
            )
        case OutcomeKind.DELETED:
            return Deleted(
                files=[DeletedFile(path=f.text("path"), size=f.integer("size")) for f in wire.nested_list("files")],
                after=wire.optional("after", WireObject.integer),
            )
        case OutcomeKind.FAILED:
            return Failed(failure=read_failure(wire.nested("failure")))


@dataclass(frozen=True)
class CleanupReport:
    cleanup: CollectGarbage | DeleteFilesInMemory
    outcome: Collected | Deleted | Failed

    @classmethod
    def read(cls, wire: WireObject) -> Self:
        return cls(cleanup=read_cleanup(wire.nested("cleanup")), outcome=read_outcome(wire.nested("outcome")))

    def describe(self) -> str:
        return "\n".join([f"{self.cleanup.describe()}.", *self.outcome.describe()])


class Report(Protocol):
    @classmethod
    def read(cls, wire: WireObject) -> Self: ...

    def describe(self) -> str: ...


class ReportFeed(Enum):
    MEMORY = "ISOLATED_VM_MEMORY_REPORT"
    CPU = "ISOLATED_VM_CPU_REPORT"
    RESCUE = "ISOLATED_VM_RESCUE_REPORT"
    STORAGE = "ISOLATED_VM_STORAGE_REPORT"
    CLEANUP = "ISOLATED_VM_CLEANUP_REPORT"

    @property
    def report_type(self) -> type[Report]:
        match self:
            case ReportFeed.MEMORY:
                return MemoryReport
            case ReportFeed.CPU:
                return CpuReport
            case ReportFeed.RESCUE:
                return RescueReport
            case ReportFeed.STORAGE:
                return StorageReport
            case ReportFeed.CLEANUP:
                return CleanupReport

    def entries(self, document: object) -> list[WireObject]:
        match self:
            case ReportFeed.CLEANUP:
                return WireObject.of(document).nested_list("reports")
            case _:
                return [WireObject.of(document)]


def log_problem(problem: str) -> None:
    print(f"agentic-vm host-reports: {problem}", file=sys.stderr)


@dataclass(frozen=True)
class DeliveredReport:
    id: int
    message: str | None


def read_feed(feed: ReportFeed, path: Path) -> list[DeliveredReport]:
    try:
        document = json.loads(path.read_text())
        entries = feed.entries(document)
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, MalformedReport) as unreadable:
        log_problem(f"{path} is skipped: {unreadable}")
        return []
    delivered = []
    for entry in entries:
        try:
            report_id = entry.integer("id")
        except MalformedReport as no_id:
            log_problem(f"a report in {path} is skipped: {no_id}")
            continue
        try:
            message = feed.report_type.read(entry).describe()
        except MalformedReport as malformed:
            log_problem(f"report {report_id} in {path} is skipped: {malformed}")
            message = None
        delivered.append(DeliveredReport(id=report_id, message=message))
    return sorted(delivered, key=lambda report: report.id)


@dataclass(frozen=True)
class Watermarks:
    since: int
    delivered: Mapping[ReportFeed, int]

    def last_seen(self, feed: ReportFeed) -> int:
        return max(self.since, self.delivered.get(feed, self.since))

    def to_wire(self) -> dict[str, object]:
        return {"since": self.since, "delivered": {feed.name: last for feed, last in self.delivered.items()}}

    @classmethod
    def from_wire(cls, wire: WireObject) -> Self:
        delivered = wire.nested("delivered")
        return cls(
            since=wire.integer("since"),
            delivered={feed: delivered.integer(feed.name) for feed in ReportFeed if feed.name in delivered.fields},
        )


@dataclass(frozen=True)
class WatermarkFile:
    path: Path

    @classmethod
    def for_conversation(cls, state_dir: Path, conversation_id: str) -> Self:
        return cls(state_dir / f"{hashlib.sha256(conversation_id.encode()).hexdigest()}.json")

    def load(self) -> Watermarks | None:
        try:
            return Watermarks.from_wire(WireObject.of(json.loads(self.path.read_text())))
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, MalformedReport) as unreadable:
            log_problem(f"the seen reports in {self.path} are read as none: {unreadable}")
            return None

    def save(self, watermarks: Watermarks) -> bool:
        try:
            self.write_atomically(json.dumps(watermarks.to_wire()))
            return True
        except OSError as unwritable:
            log_problem(f"the seen reports could not be saved to {self.path}, so none are delivered: {unwritable}")
            return False

    def write_atomically(self, text: str) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor, partial = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.")
        try:
            with os.fdopen(descriptor, "w") as file:
                file.write(text)
            os.replace(partial, self.path)
        except BaseException:
            Path(partial).unlink(missing_ok=True)
            raise


class HookEvent(Enum):
    SESSION_START = "SessionStart"
    PRE_INVOCATION = "PreInvocation"


@dataclass(frozen=True)
class HookCall:
    event: HookEvent | None
    conversation_id: str

    @classmethod
    def read(cls, stdin: TextIO) -> Self | None:
        try:
            payload = WireObject.of(json.load(stdin))
        except (json.JSONDecodeError, UnicodeDecodeError, MalformedReport) as malformed:
            log_problem(f"the hook input is not a JSON object: {malformed}")
            return None
        try:
            event = payload.member("hookEventName", HookEvent)
        except MalformedReport:
            event = None
        try:
            conversation_id = payload.text("conversationId")
        except MalformedReport as no_conversation:
            log_problem(f"the hook input names no conversation: {no_conversation}")
            return None
        if not conversation_id:
            log_problem("the hook input names no conversation: conversationId is empty")
            return None
        return cls(event=event, conversation_id=conversation_id)


def respond(call: HookCall, feeds: Mapping[ReportFeed, Path], state_dir: Path, now_ms: int) -> str | None:
    state = WatermarkFile.for_conversation(state_dir, call.conversation_id)
    match call.event:
        case HookEvent.SESSION_START:
            stored = state.load()
            if stored is None:
                started = Watermarks(since=now_ms, delivered={})
            else:
                started = Watermarks(since=max(stored.since, now_ms), delivered=stored.delivered)
            if started != stored:
                state.save(started)
            return None
        case HookEvent.PRE_INVOCATION:
            stored = state.load()
            if stored is None:
                watermarks = Watermarks(since=now_ms - RESUMED_CONVERSATION_LOOKBACK_MS, delivered={})
            else:
                watermarks = stored
            delivered = dict(watermarks.delivered)
            messages = []
            for feed, path in feeds.items():
                last_seen = watermarks.last_seen(feed)
                for report in read_feed(feed, path):
                    if report.id > last_seen:
                        last_seen = delivered[feed] = report.id
                        if report.message is not None:
                            messages.append(report.message)
            advanced = Watermarks(since=watermarks.since, delivered=delivered)
            if advanced == stored or state.save(advanced):
                return "\n\n".join(messages) if messages else None
            return None
        case None:
            return None


def injected_system_message(message: str | None) -> dict[str, object]:
    if message is None:
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": message}}]}


def configured_feeds(environ: Mapping[str, str]) -> dict[ReportFeed, Path]:
    return {feed: Path(environ[feed.value]) for feed in ReportFeed if feed.value in environ}


def main() -> None:
    message = None
    try:
        feeds = configured_feeds(os.environ)
        if feeds and (call := HookCall.read(sys.stdin)) is not None:
            state_dir = Path(os.environ[STATE_DIR_VARIABLE]) if STATE_DIR_VARIABLE in os.environ else DEFAULT_STATE_DIR
            message = respond(call, feeds, state_dir, now_ms=time.time_ns() // 1_000_000)
    except Exception as unexpected:
        log_problem(f"no reports are delivered: {unexpected!r}")
        message = None
    print(json.dumps(injected_system_message(message)))


if __name__ == "__main__":
    main()
