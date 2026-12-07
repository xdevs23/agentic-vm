# SPDX-License-Identifier: MIT
import contextlib
import importlib.util
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AGY = Path(__file__).parents[1] / "harnesses" / "agy"
SCRIPT = AGY / "hooks" / "host-reports.py"
GIB = 1024**3
NOW = 1_800_000_000_000

spec = importlib.util.spec_from_file_location("host_reports", SCRIPT)
host_reports = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = host_reports
spec.loader.exec_module(host_reports)
ReportFeed = host_reports.ReportFeed


def memory_report(report_id, condition, vm_resident=6 * GIB, guest=None):
    return {
        "id": report_id,
        "condition": condition,
        "hostTotal": 16 * GIB,
        "hostUsed": 12 * GIB,
        "hostAvailable": 4 * GIB,
        "hostFree": GIB,
        "stalledPct": 12.345,
        "vmResident": vm_resident,
        "pressureSecs": 270,
        "guest": {"memoryMounts": None, "largest": None} if guest is None else guest,
    }


def cpu_report(report_id):
    return {"id": report_id, "vmCores": 3.25, "windowSecs": 600}


def volume(path, size, available):
    return {"path": path, "size": size, "available": available}


class HookTestCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.state_dir = self.dir / "seen"
        self.feeds = {feed: self.dir / f"{feed.name.lower()}.json" for feed in ReportFeed}
        self.log = io.StringIO()
        self.enterContext(contextlib.redirect_stderr(self.log))

    def publish(self, feed, document):
        self.feeds[feed].write_text(json.dumps(document))

    def call(self, event, conversation="c1", now=NOW, state_dir=None):
        hook_call = host_reports.HookCall(event=event, conversation_id=conversation)
        return host_reports.respond(hook_call, self.feeds, self.state_dir if state_dir is None else state_dir, now)

    def start(self, **arguments):
        return self.call(host_reports.HookEvent.SESSION_START, **arguments)

    def invoke(self, **arguments):
        return self.call(host_reports.HookEvent.PRE_INVOCATION, **arguments)

    def delivered_once(self, feed, document):
        self.publish(feed, document)
        message = self.invoke()
        self.assertIsNone(self.invoke())
        return message


class WatermarkTests(HookTestCase):
    def test_session_start_skips_older_reports_and_delivers_newer_ones_once(self):
        self.publish(ReportFeed.CPU, cpu_report(NOW - 1))
        self.assertIsNone(self.start())
        self.assertIsNone(self.invoke(now=NOW + 10))

        self.publish(ReportFeed.CPU, cpu_report(NOW + 20))
        self.assertIn("3.3 cores busy", self.invoke(now=NOW + 30))
        self.assertIsNone(self.invoke(now=NOW + 40))

    def test_a_resumed_session_start_skips_reports_from_before_the_resume(self):
        self.start()
        self.publish(ReportFeed.CPU, cpu_report(NOW + 50))
        self.start(now=NOW + 100)
        self.assertIsNone(self.invoke(now=NOW + 150))

        self.publish(ReportFeed.CPU, cpu_report(NOW + 120))
        self.assertIn("cores busy", self.invoke(now=NOW + 200))

    def test_a_resumed_session_start_does_not_redeliver_a_report_newer_than_the_resume(self):
        self.start()
        self.publish(ReportFeed.CPU, cpu_report(NOW + 500))
        self.assertIsNotNone(self.invoke(now=NOW + 10))
        self.start(now=NOW + 100)
        self.assertIsNone(self.invoke(now=NOW + 150))

    def test_a_resumed_conversation_gets_reports_of_the_last_minute_only(self):
        self.publish(ReportFeed.CPU, cpu_report(NOW - 59_000))
        self.publish(ReportFeed.RESCUE, {"id": NOW - 61_000, "stopped": [], "returned": GIB, "tookSecs": 1.0})
        message = self.invoke()
        self.assertIn("cores busy", message)
        self.assertNotIn("run out of memory", message)
        self.assertIsNone(self.invoke(now=NOW + 1))

    def test_each_conversation_has_its_own_watermark(self):
        self.start(conversation="a")
        self.start(conversation="b")
        self.publish(ReportFeed.CPU, cpu_report(NOW + 1))
        self.assertIsNotNone(self.invoke(conversation="a", now=NOW + 2))
        self.assertIsNotNone(self.invoke(conversation="b", now=NOW + 2))
        self.assertEqual(len(list(self.state_dir.iterdir())), 2)

    def test_each_feed_keeps_its_own_watermark(self):
        self.start()
        self.publish(ReportFeed.CPU, cpu_report(NOW + 50))
        self.invoke(now=NOW + 60)
        self.publish(ReportFeed.MEMORY, memory_report(NOW + 40, "full"))
        self.assertIn("shared by every VM", self.invoke(now=NOW + 70))

    def test_reports_of_several_feeds_are_joined_by_a_blank_line(self):
        self.publish(ReportFeed.CPU, cpu_report(NOW))
        self.publish(ReportFeed.RESCUE, {"id": NOW, "stopped": [], "returned": GIB, "tookSecs": 1.0})
        cpu, rescue = self.invoke().split("\n\n")
        self.assertTrue(cpu.startswith("Over the last"))
        self.assertTrue(rescue.startswith("The host was about to run out of memory"))

    def test_cleanup_entries_newer_than_the_watermark_are_delivered_in_id_order(self):
        def deleted(report_id, path):
            return {
                "id": report_id,
                "cleanup": {"kind": "deleteFilesInMemory", "used": 4 * GIB, "memory": 8 * GIB, "downTo": 2 * GIB},
                "outcome": {"kind": "deleted", "files": [{"path": path, "size": GIB}], "after": 2 * GIB},
            }

        self.start()
        self.publish(ReportFeed.CLEANUP, {"reports": [deleted(NOW - 5, "/tmp/old")]})
        self.assertIsNone(self.invoke(now=NOW + 1))
        self.publish(
            ReportFeed.CLEANUP,
            {"reports": [deleted(NOW + 30, "/tmp/b"), deleted(NOW - 5, "/tmp/old"), deleted(NOW + 20, "/tmp/a")]},
        )
        message = self.invoke(now=NOW + 40)
        self.assertNotIn("/tmp/old", message)
        self.assertLess(message.index("/tmp/a"), message.index("/tmp/b"))
        self.publish(
            ReportFeed.CLEANUP,
            {"reports": [deleted(NOW + 20, "/tmp/a"), deleted(NOW + 30, "/tmp/b"), deleted(NOW + 50, "/tmp/c")]},
        )
        message = self.invoke(now=NOW + 60)
        self.assertIn("/tmp/c", message)
        self.assertNotIn("/tmp/a", message)
        self.assertNotIn("/tmp/b", message)

    def test_reports_are_held_back_while_the_watermark_cannot_be_saved(self):
        blocked = self.dir / "a-file"
        blocked.write_text("")
        self.publish(ReportFeed.CPU, cpu_report(NOW))
        self.assertIsNone(self.invoke(state_dir=blocked / "seen"))
        self.assertIsNotNone(self.invoke())

    def test_an_unreadable_watermark_counts_as_a_resumed_conversation(self):
        self.start()
        for state in self.state_dir.iterdir():
            state.write_text("{not json")
        self.publish(ReportFeed.CPU, cpu_report(NOW - 30_000))
        self.assertIsNotNone(self.invoke(now=NOW))

    def test_the_watermark_file_is_named_by_the_hashed_conversation_id(self):
        self.start(conversation="ec33ebf9/../x")
        (state,) = self.state_dir.iterdir()
        self.assertRegex(state.name, r"^[0-9a-f]{64}\.json$")


class MemoryReportTests(HookTestCase):
    ASK = (
        "If processes you started are still running in the background and are no longer needed "
        "(dev servers, watchers, finished builds or test runs), please stop them. Do not stop "
        "anything the current task still needs."
    )
    FIGURES = "Host Available 4.0G, Used 12.0G, Free 1.0G, PSI 12.35"
    NOT_READ = [
        "Files kept in memory on tmpfs and ramfs in this VM: not read.",
        "Largest processes in this VM: not read.",
    ]

    def described(self, situation, *guest_lines):
        return "\n".join([f"{situation} {self.ASK}", "", self.FIGURES, *guest_lines])

    def test_high_names_what_this_vm_holds(self):
        self.assertEqual(
            self.delivered_once(ReportFeed.MEMORY, memory_report(NOW, "high")),
            self.described(
                "Host memory is 75% used (12.0 of 16.0 GiB), and this VM holds the most of it (6.0 GiB).",
                *self.NOT_READ,
            ),
        )

    def test_high_without_a_measured_vm_leaves_the_amount_out(self):
        self.assertEqual(
            self.delivered_once(ReportFeed.MEMORY, memory_report(NOW, "high", vm_resident=None)),
            self.described("Host memory is 75% used (12.0 of 16.0 GiB), and this VM holds the most of it.", *self.NOT_READ),
        )

    def test_full_says_the_memory_is_shared(self):
        self.assertEqual(
            self.delivered_once(ReportFeed.MEMORY, memory_report(NOW, "full")),
            self.described(
                "Host memory is 75% used (12.0 of 16.0 GiB), shared by every VM on this host. "
                "This VM holds 6.0 GiB of it.",
                *self.NOT_READ,
            ),
        )

    def test_pressure_gives_the_duration_in_minutes(self):
        self.assertEqual(
            self.delivered_once(ReportFeed.MEMORY, memory_report(NOW, "pressure", vm_resident=None)),
            self.described(
                "The host has been under memory pressure for 5 minutes: processes are waiting on memory.",
                *self.NOT_READ,
            ),
        )

    def test_the_guest_lists_mounts_from_a_twentieth_gib_and_the_largest_processes(self):
        guest = {
            "memoryMounts": [{"path": "/tmp", "used": GIB}, {"path": "/run", "used": 1024}],
            "largest": [
                {"pid": 7, "binary": "/bin/node", "name": "node", "resident": 2 * GIB},
                {"pid": 8, "binary": None, "name": "cargo", "resident": GIB},
                {"pid": 9, "binary": None, "name": None, "resident": GIB // 2},
            ],
        }
        message = self.delivered_once(ReportFeed.MEMORY, memory_report(NOW, "high", guest=guest))
        self.assertEqual(
            message.splitlines()[3:],
            [
                "Files kept in memory on tmpfs and ramfs in this VM: 1.0 GiB (/tmp 1.0 GiB).",
                "Largest processes in this VM by resident memory:",
                "- PID 7, /bin/node: 2.0 GiB",
                "- PID 8, cargo: 1.0 GiB",
                "- PID 9, exited since: 0.5 GiB",
            ],
        )

    def test_figures_round_half_up_like_the_claude_harness(self):
        report = memory_report(NOW, "high") | {"hostAvailable": GIB // 4, "stalledPct": 2.0}
        figures = self.delivered_once(ReportFeed.MEMORY, report).splitlines()[2]
        self.assertEqual(figures, "Host Available 0.3G, Used 12.0G, Free 1.0G, PSI 2")


class RescueReportTests(HookTestCase):
    def test_every_stopped_process_is_named(self):
        report = {
            "id": NOW,
            "stopped": [
                {"pid": 11, "binary": "/usr/bin/rustc", "name": "rustc", "resident": 3 * GIB},
                {"pid": 12, "binary": None, "name": "java", "resident": 2 * GIB},
                {"pid": 13, "binary": None, "name": None, "resident": GIB},
            ],
            "returned": 5 * GIB,
            "tookSecs": 2.5,
        }
        self.assertEqual(
            self.delivered_once(ReportFeed.RESCUE, report),
            "The host was about to run out of memory, so this VM stopped /usr/bin/rustc (PID 11, 3.0 GiB "
            "resident), java (PID 12, 2.0 GiB resident), a process (PID 13, 1.0 GiB resident). It worked: "
            "the host got 5.0 GiB back within 3 s. A stopped process ends without finishing its work.",
        )


class CpuReportTests(HookTestCase):
    def test_the_busy_cores_and_window_are_given(self):
        self.assertEqual(
            self.delivered_once(ReportFeed.CPU, cpu_report(NOW)),
            "Over the last 10 minutes, processes in this VM have kept 3.3 cores busy. Look inside the VM at "
            "what keeps them busy: a process stuck in a loop, the same work started more than once, more "
            "parallel jobs than the task needs, or anything you started that breaks a rule you were given. "
            "Busy cores are no problem in themselves, and work the task needs keeps running at full speed. "
            "Stop only what should not be running.",
        )


class StorageReportTests(HookTestCase):
    ASK = [
        "",
        "Clean up inside this VM what is no longer needed:",
        "- worktrees that are already merged",
        "- build results",
        "- log files and temporary scratch files",
    ]

    def test_a_disk_warning_names_the_space_without_asking_to_clean(self):
        report = {
            "id": NOW,
            "warnings": [
                {"kind": "disk", "space": "vm", "urgency": "warn", "volume": volume("/nix/.rw-store", 40 * GIB, 2 * GIB)},
                {"kind": "disk", "space": "image", "urgency": "warn", "volume": volume("/img", 100 * GIB, 5 * GIB)},
                {"kind": "disk", "space": "project", "urgency": "warn", "volume": volume("/work", 50 * GIB, GIB)},
                {
                    "kind": "disk",
                    "space": "imageAndProject",
                    "urgency": "warn",
                    "volume": volume("/home", 10 * GIB, GIB),
                },
            ],
            "memoryMounts": None,
        }
        tail = "This session may run into problems if the space left shrinks further."
        self.assertEqual(
            self.delivered_once(ReportFeed.STORAGE, report).splitlines(),
            [
                "The disk of this VM (/nix/.rw-store, with the Nix store, /tmp and /root) is almost full: "
                f"2.0 of 40.0 GiB left. {tail}",
                f"The host disk with the disk image of this VM is almost full: 5.0 of 100.0 GiB left. {tail}",
                f"The host disk with the project share (/work) is almost full: 1.0 of 50.0 GiB left. {tail}",
                "The host disk with both the disk image of this VM and the project share (/home) is almost "
                f"full: 1.0 of 10.0 GiB left. {tail}",
            ],
        )

    def test_files_in_memory_add_the_mounts_and_ask_to_clean(self):
        report = {
            "id": NOW,
            "warnings": [{"kind": "filesInMemory", "urgency": "askToClean", "used": 3 * GIB, "memory": 8 * GIB}],
            "memoryMounts": [{"path": "/tmp", "used": 3 * GIB}],
        }
        self.assertEqual(
            self.delivered_once(ReportFeed.STORAGE, report).splitlines(),
            [
                "Files kept in memory on tmpfs and ramfs in this VM take 3.0 GiB of the 8.0 GiB of memory this "
                "VM was started with. This session may run into problems if they grow further.",
                "Files kept in memory on tmpfs and ramfs in this VM: 3.0 GiB (/tmp 3.0 GiB).",
                *self.ASK,
            ],
        )


class CleanupReportTests(HookTestCase):
    COLLECT = {"kind": "collectGarbage", "space": "vm", "volume": volume("/nix/.rw-store", 40 * GIB, 2 * GIB)}
    DELETE = {"kind": "deleteFilesInMemory", "used": 6 * GIB, "memory": 8 * GIB, "downTo": 2 * GIB}
    COLLECTING = (
        "The disk of this VM (/nix/.rw-store, with the Nix store, /tmp and /root) had only 2.0 of 40.0 GiB "
        "left, so this VM ran a garbage collection{limit} of its Nix store (nix store gc, then nix store optimise)."
    )
    DELETING = (
        "Files kept in memory on tmpfs and ramfs in this VM took 6.0 GiB of the 8.0 GiB of memory this VM was "
        "started with, so this VM deleted its largest files there until they take at most 2.0 GiB."
    )

    def described(self, cleanup, outcome):
        report = {"id": NOW, "cleanup": cleanup, "outcome": outcome}
        return self.delivered_once(ReportFeed.CLEANUP, {"reports": [report]}).splitlines()

    def test_a_collection_reports_the_space_before_and_after_and_later_failures(self):
        outcome = {
            "kind": "collected",
            "before": volume("/nix/.rw-store", 40 * GIB, 2 * GIB),
            "after": volume("/nix/.rw-store", 40 * GIB, 12 * GIB),
            "failed": [
                {"kind": "exited", "program": "/bin/nix", "code": 1, "said": "store is busy"},
                {"kind": "exited", "program": "/bin/nix", "code": None, "said": ""},
            ],
        }
        self.assertEqual(
            self.described(self.COLLECT | {"max": 10 * GIB}, outcome),
            [
                self.COLLECTING.format(limit=" of at most 10.0 GiB"),
                "It finished: the disk of this VM had 2.0 GiB left before and has 12.0 GiB left now.",
                "A later step failed: /bin/nix exited with code 1: store is busy.",
                "A later step failed: /bin/nix was killed.",
            ],
        )

    def test_an_unmeasured_collection_says_so(self):
        outcome = {"kind": "collected", "before": None, "after": None, "failed": []}
        self.assertEqual(
            self.described(self.COLLECT | {"max": None}, outcome),
            [
                self.COLLECTING.format(limit=""),
                "It finished. The disk of this VM could not be measured afterwards.",
            ],
        )

    def test_a_deletion_lists_the_deleted_files(self):
        outcome = {"kind": "deleted", "files": [{"path": "/tmp/big.bin", "size": 4 * GIB}], "after": 2 * GIB}
        self.assertEqual(
            self.described(self.DELETE, outcome),
            [self.DELETING, "It deleted these files. They take 2.0 GiB now.", "- /tmp/big.bin (4.0 GiB)"],
        )

    def test_a_deletion_without_files_says_nothing_could_be_deleted(self):
        outcome = {"kind": "deleted", "files": [], "after": None}
        self.assertEqual(
            self.described(self.DELETE, outcome),
            [self.DELETING, "It found no file it could delete. What they take now could not be measured."],
        )

    def test_a_failed_cleanup_names_the_failure(self):
        failures = {
            "start": (
                {"kind": "start", "program": "/bin/nix", "reason": "No such file"},
                "It failed: /bin/nix could not be started: No such file.",
            ),
            "mountsUnreadable": (
                {"kind": "mountsUnreadable"},
                "It failed: the mounts of this VM could not be read.",
            ),
        }
        for kind, (failure, sentence) in failures.items():
            with self.subTest(kind):
                self.state_dir = self.dir / kind
                self.assertEqual(
                    self.described(self.DELETE, {"kind": "failed", "failure": failure}), [self.DELETING, sentence]
                )


class MalformedReportTests(HookTestCase):
    def test_a_report_of_unknown_shape_is_skipped_and_the_others_are_delivered(self):
        self.publish(ReportFeed.MEMORY, memory_report(NOW, "sideways"))
        self.publish(ReportFeed.CPU, cpu_report(NOW))
        self.feeds[ReportFeed.STORAGE].write_text("[1, 2")
        self.assertTrue(self.invoke().startswith("Over the last"))
        self.assertIn("condition is not a known Condition", self.log.getvalue())
        self.assertIn("storage.json is skipped", self.log.getvalue())

    def test_a_broken_cleanup_entry_is_skipped_and_its_neighbours_are_delivered(self):
        good = {
            "id": NOW,
            "cleanup": {"kind": "deleteFilesInMemory", "used": GIB, "memory": 8 * GIB, "downTo": 0},
            "outcome": {"kind": "deleted", "files": [], "after": 0},
        }
        broken = {"id": NOW + 1, "cleanup": {"kind": "defragment"}, "outcome": {}}
        self.publish(ReportFeed.CLEANUP, {"reports": [good, broken, {"cleanup": None}]})
        self.assertEqual(self.invoke(now=NOW + 2).count("Files kept in memory"), 1)
        self.assertIsNone(self.invoke(now=NOW + 3))

    def test_a_boolean_or_non_finite_figure_is_malformed(self):
        for name, feed, report, reason in [
            ("boolean id", ReportFeed.CPU, cpu_report(True), "id is not an integer"),
            ("infinite cores", ReportFeed.CPU, cpu_report(NOW) | {"vmCores": float("inf")}, "vmCores is not a finite"),
            ("zero host total", ReportFeed.MEMORY, memory_report(NOW, "high") | {"hostTotal": 0}, "hostTotal is not"),
        ]:
            with self.subTest(name):
                self.state_dir = self.dir / name
                self.feeds = {feed: self.dir / f"{name}.json"}
                self.publish(feed, report)
                self.assertIsNone(self.invoke())
                self.assertIn(reason, self.log.getvalue())


class EntryPointTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.report = self.dir / "cpu-report.json"
        self.environment = {
            "PATH": os.environ["PATH"],
            "ISOLATED_VM_AGY_REPORT_STATE_DIR": str(self.dir / "seen"),
            "ISOLATED_VM_CPU_REPORT": str(self.report),
        }

    def run_hook(self, stdin, environment=None):
        finished = subprocess.run(
            [sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True,
            env=self.environment if environment is None else environment,
        )
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return json.loads(finished.stdout)

    def event(self, name):
        return json.dumps({"conversationId": "ec33ebf9", "hookEventName": name, "invocationNum": 1})

    def test_a_report_newer_than_the_session_start_is_injected_as_a_system_message_once(self):
        self.report.write_text(json.dumps(cpu_report(1)))
        self.assertEqual(self.run_hook(self.event("SessionStart")), {})
        self.assertEqual(self.run_hook(self.event("PreInvocation")), {})
        self.report.write_text(json.dumps(cpu_report(2**62)))
        (step,) = self.run_hook(self.event("PreInvocation"))["injectSteps"]
        self.assertEqual(list(step), ["systemMessage"])
        self.assertTrue(step["systemMessage"]["systemMessage"].startswith("Over the last 10 minutes"))
        self.assertEqual(self.run_hook(self.event("PreInvocation")), {})

    def test_without_report_variables_nothing_is_read_or_written(self):
        environment = {"PATH": os.environ["PATH"], "ISOLATED_VM_AGY_REPORT_STATE_DIR": str(self.dir / "seen")}
        self.assertEqual(self.run_hook(self.event("PreInvocation"), environment), {})
        self.assertFalse((self.dir / "seen").exists())

    def test_a_missing_report_file_gives_an_empty_answer(self):
        self.assertEqual(self.run_hook(self.event("PreInvocation")), {})

    def test_hook_inputs_it_cannot_use_give_an_empty_answer_and_save_no_watermark(self):
        rescue = self.dir / "rescue-report.json"
        rescue.write_text(json.dumps({"id": 2**62, "stopped": [], "returned": GIB, "tookSecs": 1.0}))
        environment = self.environment | {"ISOLATED_VM_RESCUE_REPORT": str(rescue)}
        for name, stdin in {
            "malformed hook input": "{conversationId",
            "hook input that is no object": "[]",
            "unknown event": self.event("PostToolUse"),
            "no conversation id": json.dumps({"hookEventName": "PreInvocation"}),
            "empty conversation id": json.dumps({"conversationId": "", "hookEventName": "PreInvocation"}),
            "conversation id that is no string": json.dumps({"conversationId": 7, "hookEventName": "PreInvocation"}),
        }.items():
            with self.subTest(name):
                self.assertEqual(self.run_hook(stdin, environment), {})
        self.assertFalse((self.dir / "seen").exists())
        self.assertIn("injectSteps", self.run_hook(self.event("PreInvocation"), environment))

    def test_a_malformed_report_file_gives_an_empty_answer(self):
        self.report.write_text("{\"id\": ")
        self.assertEqual(self.run_hook(self.event("PreInvocation")), {})

    def test_an_unwritable_state_directory_gives_an_empty_answer(self):
        (self.dir / "a-file").write_text("")
        self.report.write_text(json.dumps(cpu_report(2**62)))
        environment = self.environment | {"ISOLATED_VM_AGY_REPORT_STATE_DIR": str(self.dir / "a-file" / "seen")}
        self.assertEqual(self.run_hook(self.event("PreInvocation"), environment), {})


class HooksJsonTests(unittest.TestCase):
    FLAT_EVENTS = {"SessionStart", "PreInvocation"}

    def setUp(self):
        self.hooks = json.loads((AGY / "hooks.json").read_text())

    def handlers(self):
        for name, spec in self.hooks.items():
            for event in self.FLAT_EVENTS & spec.keys():
                for handler in spec[event]:
                    yield name, event, handler

    def test_both_events_have_a_flat_list_of_command_handlers(self):
        events = set()
        for name, spec in self.hooks.items():
            self.assertTrue(spec.get("enabled", True), name)
            for event in spec.keys() - {"enabled"}:
                self.assertIn(event, self.FLAT_EVENTS)
                self.assertIsInstance(spec[event], list)
                self.assertTrue(spec[event])
                events.add(event)
        self.assertEqual(events, self.FLAT_EVENTS)
        for name, event, handler in self.handlers():
            with self.subTest(hook=name, event=event):
                self.assertEqual(handler.keys() - {"type", "command", "timeout"}, set())
                self.assertEqual(handler.get("type", "command"), "command")
                self.assertIsInstance(handler["timeout"], int)

    def test_each_command_is_a_bare_program_with_a_script_inside_the_plugin(self):
        for name, event, handler in self.handlers():
            with self.subTest(hook=name, event=event):
                program, script = shlex.split(handler["command"])
                self.assertNotIn("/", program)
                self.assertTrue(script.startswith("./"))
                self.assertTrue((AGY / script).resolve().is_relative_to(AGY))
                self.assertTrue((AGY / script).is_file())

    def test_each_command_answers_its_event_with_json_when_run_from_the_plugin_root(self):
        with tempfile.TemporaryDirectory() as scratch:
            environment = {
                "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}",
                "ISOLATED_VM_AGY_REPORT_STATE_DIR": f"{scratch}/seen",
                "ISOLATED_VM_CPU_REPORT": f"{scratch}/cpu-report.json",
            }
            for name, event, handler in self.handlers():
                with self.subTest(hook=name, event=event):
                    finished = subprocess.run(
                        ["sh", "-c", handler["command"]], cwd=AGY, env=environment, capture_output=True, text=True,
                        input=json.dumps({"conversationId": "c", "hookEventName": event}),
                    )
                    self.assertEqual(finished.returncode, 0, finished.stderr)
                    self.assertEqual(json.loads(finished.stdout), {})


if __name__ == "__main__":
    unittest.main()
