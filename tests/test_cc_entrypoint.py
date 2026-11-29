# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENTRYPOINT = Path(__file__).parents[1] / "harnesses" / "cc" / "entrypoint.sh"


class EntrypointTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.claude = self.dir / "claude"
        self.claude.write_text(
            f"#!{sys.executable}\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n"
        )
        self.claude.chmod(0o755)
        self.vm_prompt = self.dir / "vm-prompt.md"
        self.vm_prompt.write_text("vm text\n")

    def claude_arguments(self, *arguments, vm_prompt=None):
        finished = subprocess.run(
            ["bash", "-euo", "pipefail", str(ENTRYPOINT), str(self.claude),
             str(vm_prompt or self.vm_prompt), *arguments],
            capture_output=True, text=True, check=True,
        )
        return json.loads(finished.stdout), finished.stderr

    def test_the_vm_prompt_goes_first_and_other_arguments_pass_through(self):
        arguments, _ = self.claude_arguments("--resume", "-p", "hi")
        self.assertEqual(
            arguments,
            ["--append-system-prompt-file", str(self.vm_prompt), "--resume", "-p", "hi"],
        )

    def test_appended_text_and_file_of_the_caller_merge_into_one_text(self):
        user_file = self.dir / "user.md"
        user_file.write_text("from file\n")
        arguments, _ = self.claude_arguments(
            "--append-system-prompt", "from text", f"--append-system-prompt-file={user_file}", "-c"
        )
        self.assertEqual(
            arguments,
            ["--append-system-prompt-file", str(self.vm_prompt),
             "--append-system-prompt", "from file\n\nfrom text", "-c"],
        )

    def test_an_unreadable_file_of_the_caller_is_left_out_with_a_warning(self):
        arguments, warning = self.claude_arguments(
            "--append-system-prompt-file", str(self.dir / "missing.md")
        )
        self.assertEqual(arguments, ["--append-system-prompt-file", str(self.vm_prompt)])
        self.assertIn("missing.md", warning)

    def test_a_missing_vm_prompt_is_left_out(self):
        arguments, _ = self.claude_arguments("-c", vm_prompt=self.dir / "absent.md")
        self.assertEqual(arguments, ["-c"])


if __name__ == "__main__":
    unittest.main()
