# SPDX-License-Identifier: MIT
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCH = Path(__file__).parents[1] / "harnesses" / "pi" / "launch.sh"


class PiLaunchTests(unittest.TestCase):
    def run_launch(self, project, environment):
        return subprocess.run(
            ["bash", "-euo", "pipefail", str(LAUNCH), project, "/vm", "/vm/data"],
            capture_output=True, text=True,
            env={"PATH": os.environ["PATH"], **environment},
        )

    def emitted(self, project, environment):
        finished = self.run_launch(project, environment)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return [line.split("\t") for line in finished.stdout.splitlines()]

    def test_only_the_session_directory_of_the_project_is_admitted(self):
        with tempfile.TemporaryDirectory() as home:
            agent = f"{home}/.pi/agent"
            session = f"{agent}/sessions/--work-my-app-v2--"
            self.assertEqual(
                self.emitted(
                    "/work/my:app-v2",
                    {"HOME": home, "ISOLATED_VM_GUEST_CWD": "/work/my:app-v2"},
                ),
                [
                    ["share", agent, "/root/.pi/agent", "rw"],
                    ["rule", "hidden", f"{agent}/sessions/*"],
                    ["rule", "rw", session, session],
                ],
            )
            self.assertTrue(Path(session).is_dir())

    def test_root_guest_slug_maps_to_host_session_dir_when_mount_project_is_disabled(self):
        for project, host_slug in (("/work/my:app-v2", "--work-my-app-v2--"), ("/", "----")):
            with self.subTest(project=project):
                with tempfile.TemporaryDirectory() as home:
                    agent = f"{home}/.pi/agent"
                    session = f"{agent}/sessions/{host_slug}"
                    self.assertEqual(
                        self.emitted(project, {"HOME": home, "ISOLATED_VM_GUEST_CWD": "/root"}),
                        [
                            ["share", agent, "/root/.pi/agent", "rw"],
                            ["rule", "hidden", f"{agent}/sessions/*"],
                            ["rule", "rw", f"{agent}/sessions/--root--", session],
                        ],
                    )
                    self.assertTrue(Path(session).is_dir())

    def test_the_agent_directory_follows_pi_coding_agent_dir(self):
        with tempfile.TemporaryDirectory() as root:
            emitted = self.emitted(
                "/p",
                {
                    "HOME": root,
                    "PI_CODING_AGENT_DIR": f"{root}/elsewhere",
                    "ISOLATED_VM_GUEST_CWD": "/p",
                },
            )
            self.assertEqual(emitted[0], ["share", f"{root}/elsewhere", "/root/.pi/agent", "rw"])

    def test_missing_guest_cwd_fails(self):
        with tempfile.TemporaryDirectory() as home:
            finished = self.run_launch("/work/my:app-v2", {"HOME": home})
            self.assertNotEqual(finished.returncode, 0)
            self.assertIn("ISOLATED_VM_GUEST_CWD", finished.stderr)


if __name__ == "__main__":
    unittest.main()
