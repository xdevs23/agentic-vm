# SPDX-License-Identifier: MIT
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COMMON = Path(__file__).parents[1] / "common"


def run_script(script, *arguments):
    return subprocess.run(
        ["bash", "-euo", "pipefail", str(COMMON / script), *map(str, arguments)],
        capture_output=True, text=True, env={"PATH": os.environ["PATH"]},
    )


class EntrypointTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.table = self.dir / "harnesses.json"
        self.table.write_text(json.dumps({"cc": self.stub("cc"), "pi": self.stub("pi")}))
        self.login = self.stub("login")

    def stub(self, name):
        path = self.dir / name
        path.write_text(
            f"#!{sys.executable}\nimport json, sys\nprint(json.dumps(['{name}', *sys.argv[1:]]))\n"
        )
        path.chmod(0o755)
        return str(path)

    def started(self, *arguments):
        return run_script("entrypoint.sh", self.table, self.login, *arguments)

    def started_command(self, *arguments):
        finished = self.started(*arguments)
        finished.check_returncode()
        return json.loads(finished.stdout)

    def test_the_named_harness_starts_with_the_remaining_arguments(self):
        self.assertEqual(self.started_command("--entrypoint", "pi", "--continue"), ["pi", "--continue"])
        self.assertEqual(self.started_command("--entrypoint=cc", "-p", "hi"), ["cc", "-p", "hi"])

    def test_without_a_leading_entrypoint_the_login_command_gets_every_argument(self):
        self.assertEqual(
            self.started_command("vim", "--entrypoint", "cc"), ["login", "vim", "--entrypoint", "cc"]
        )
        self.assertEqual(self.started_command(), ["login"])

    def test_an_unknown_harness_names_the_known_ones(self):
        finished = self.started("--entrypoint", "agy")
        self.assertEqual(finished.returncode, 2)
        self.assertIn("cc, pi", finished.stderr)


if __name__ == "__main__":
    unittest.main()
