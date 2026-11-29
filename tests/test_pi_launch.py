# SPDX-License-Identifier: MIT
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCH = Path(__file__).parents[1] / "harnesses" / "pi" / "launch.sh"


class PiLaunchTests(unittest.TestCase):
    def emitted(self, project, environment):
        finished = subprocess.run(
            ["bash", "-euo", "pipefail", str(LAUNCH), project, "/vm", "/vm/data"],
            capture_output=True, text=True, check=True,
            env={"PATH": os.environ["PATH"], **environment},
        )
        return [line.split("\t") for line in finished.stdout.splitlines()]

    def test_only_the_session_directory_of_the_project_is_admitted(self):
        with tempfile.TemporaryDirectory() as home:
            agent = f"{home}/.pi/agent"
            session = f"{agent}/sessions/--work-my-app-v2--"
            self.assertEqual(
                self.emitted("/work/my:app-v2", {"HOME": home}),
                [
                    ["share", agent, "/root/.pi/agent", "rw"],
                    ["rule", "hidden", f"{agent}/sessions/*"],
                    ["rule", "rw", session, session],
                ],
            )
            self.assertTrue(Path(session).is_dir())

    def test_the_agent_directory_follows_pi_coding_agent_dir(self):
        with tempfile.TemporaryDirectory() as root:
            emitted = self.emitted("/p", {"HOME": root, "PI_CODING_AGENT_DIR": f"{root}/elsewhere"})
            self.assertEqual(emitted[0], ["share", f"{root}/elsewhere", "/root/.pi/agent", "rw"])


if __name__ == "__main__":
    unittest.main()
