# SPDX-License-Identifier: MIT
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

CC_DIR = Path(__file__).parents[1] / "harnesses" / "cc"
LAUNCH = CC_DIR / "launch.sh"
SLUG_TOOL = CC_DIR / "project-slug.py"


class CcLaunchTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.script = self.root / "launch.sh"
        self.script.write_text(LAUNCH.read_text().replace("@slugTool@", str(SLUG_TOOL)))

    def run_launch(self, project, environment, vm_dir=None):
        vm = Path(vm_dir) if vm_dir is not None else self.root / "vm"
        data = vm / "data"
        data.mkdir(parents=True, exist_ok=True)
        return subprocess.run(
            ["bash", "-euo", "pipefail", str(self.script), project, str(vm), str(data)],
            capture_output=True, text=True,
            env={"PATH": os.environ["PATH"], **environment},
        )

    def emitted(self, project, environment, vm_dir=None):
        finished = self.run_launch(project, environment, vm_dir=vm_dir)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return [line.split("\t") for line in finished.stdout.splitlines()]

    def test_project_slug_is_mounted_at_both_namespaces_when_project_is_mounted(self):
        home = self.root / "home-mounted"
        vm = self.root / "vm-mounted"
        claude = f"{home}/.claude"
        at_host = f"{vm}/claude-dir-at-host-path"
        session = f"{claude}/projects/-work-my-app"
        self.assertEqual(
            self.emitted(
                "/work/my-app",
                {"HOME": str(home), "ISOLATED_VM_GUEST_CWD": "/work/my-app"},
                vm_dir=vm,
            ),
            [
                ["share", claude, "/root/.claude", "rw"],
                ["share", claude, claude, "rw", at_host],
                ["rule", "hidden", f"{claude}/projects/*"],
                ["rule", "rw", f"{claude}/projects/-work-my-app", session],
                ["rule", "hidden", f"{at_host}/projects/*"],
                ["rule", "rw", f"{at_host}/projects/-work-my-app", session],
                ["rule", "hidden", f"{at_host}/CLAUDE.md"],
            ],
        )
        self.assertTrue(Path(session).is_dir())

    def test_root_guest_slug_maps_to_host_session_dir_when_mount_project_is_disabled(self):
        for project, host_slug in (("/work/my-app", "-work-my-app"), ("/", "-")):
            with self.subTest(project=project):
                home = self.root / f"home-unmounted-{host_slug}"
                vm = self.root / f"vm-unmounted-{host_slug}"
                claude = f"{home}/.claude"
                at_host = f"{vm}/claude-dir-at-host-path"
                session = f"{claude}/projects/{host_slug}"
                self.assertEqual(
                    self.emitted(
                        project,
                        {"HOME": str(home), "ISOLATED_VM_GUEST_CWD": "/root"},
                        vm_dir=vm,
                    ),
                    [
                        ["share", claude, "/root/.claude", "rw"],
                        ["share", claude, claude, "rw", at_host],
                        ["rule", "hidden", f"{claude}/projects/*"],
                        ["rule", "rw", f"{claude}/projects/-root", session],
                        ["rule", "hidden", f"{at_host}/projects/*"],
                        ["rule", "rw", f"{at_host}/projects/-root", session],
                        ["rule", "hidden", f"{at_host}/CLAUDE.md"],
                    ],
                )
                self.assertTrue(Path(session).is_dir())

    def test_missing_guest_cwd_fails(self):
        home = self.root / "home-missing-cwd"
        vm = self.root / "vm-missing-cwd"
        finished = self.run_launch("/work/my-app", {"HOME": str(home)}, vm_dir=vm)
        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("ISOLATED_VM_GUEST_CWD", finished.stderr)


if __name__ == "__main__":
    unittest.main()
