# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ENTRYPOINT = Path(__file__).parents[1] / "harnesses" / "codex" / "entrypoint.sh"
CONFIG_ARGS = [
    "-c",
    'approval_policy="never"',
    "-c",
    'sandbox_mode="danger-full-access"',
    "-c",
    'cli_auth_credentials_store="file"',
]
BASE_ARGS = ["--dangerously-bypass-approvals-and-sandbox", *CONFIG_ARGS]


class CodexEntrypointTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.codex = self.dir / "codex"
        self.codex.write_text(
            f"#!{sys.executable}\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n"
        )
        self.codex.chmod(0o755)
        self.vm_prompt = self.dir / "vm-prompt.md"
        self.prompt_text = (
            'line one with "quotes"\n'
            "line two with \\backslash\\, tab\t, cr\r, bs\x08, ff\x0c, café 🚀\n"
        )
        self.vm_prompt.write_bytes(self.prompt_text.encode())

    def codex_arguments(self, *arguments, vm_prompt=None):
        prompt_path = self.vm_prompt if vm_prompt is None else vm_prompt
        finished = subprocess.run(
            [
                "bash",
                "-euo",
                "pipefail",
                str(ENTRYPOINT),
                str(self.codex),
                str(prompt_path),
                *arguments,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(finished.stdout)

    def test_standard_invocations_bypass_sandbox_and_encode_prompt_as_toml(self):
        for caller_args in ((), ("exec", "fix bug"), ("resume", "--last")):
            with self.subTest(caller_args=caller_args):
                arguments = self.codex_arguments(*caller_args)
                self.assertEqual(arguments[: len(BASE_ARGS)], BASE_ARGS)
                self.assertEqual(arguments[len(BASE_ARGS)], "-c")
                assignment = arguments[len(BASE_ARGS) + 1]
                self.assertTrue(assignment.startswith("developer_instructions="))
                self.assertEqual(
                    tomllib.loads(assignment),
                    {"developer_instructions": self.prompt_text},
                )
                self.assertEqual(arguments[len(BASE_ARGS) + 2 :], list(caller_args))

    def test_missing_or_empty_vm_prompt_omits_developer_instructions(self):
        empty_prompt = self.dir / "empty.md"
        empty_prompt.touch()
        for prompt_path in (self.dir / "absent.md", empty_prompt):
            with self.subTest(prompt_path=prompt_path.name):
                arguments = self.codex_arguments("exec", "hi", vm_prompt=prompt_path)
                self.assertEqual(arguments, [*BASE_ARGS, "exec", "hi"])

    def test_caller_developer_instructions_merge_after_vm_prompt(self):
        cases = (
            (
                ("-c", 'developer_instructions="extra \\"quoted\\"\\nline"', "-c", 'model="o3"', "exec", "hi"),
                'extra "quoted"\nline',
                ["-c", 'model="o3"', "exec", "hi"],
            ),
            (
                ("--config", "developer_instructions=plain unquoted", "exec", "hi"),
                "plain unquoted",
                ["exec", "hi"],
            ),
            (
                ('--config=developer_instructions="via equals"', "--config=model=o3"),
                "via equals",
                ["--config=model=o3"],
            ),
            (
                ('-cdeveloper_instructions="attached short"', "exec", "hi"),
                "attached short",
                ["exec", "hi"],
            ),
        )
        for caller_args, expected_caller, remaining in cases:
            with self.subTest(caller_args=caller_args):
                arguments = self.codex_arguments(*caller_args)
                self.assertEqual(arguments[: len(BASE_ARGS)], BASE_ARGS)
                self.assertEqual(arguments[len(BASE_ARGS)], "-c")
                self.assertEqual(
                    tomllib.loads(arguments[len(BASE_ARGS) + 1]),
                    {"developer_instructions": f"{self.prompt_text}\n\n{expected_caller}"},
                )
                self.assertEqual(arguments[len(BASE_ARGS) + 2 :], remaining)

    def test_options_after_double_dash_pass_through_untouched(self):
        arguments = self.codex_arguments("--", "-c", 'developer_instructions="literal"', "login")
        self.assertEqual(arguments[: len(BASE_ARGS)], BASE_ARGS)
        self.assertEqual(
            tomllib.loads(arguments[len(BASE_ARGS) + 1]),
            {"developer_instructions": self.prompt_text},
        )
        self.assertEqual(
            arguments[len(BASE_ARGS) + 2 :],
            ["--", "-c", 'developer_instructions="literal"', "login"],
        )

    def test_caller_bypass_flag_is_not_duplicated(self):
        for flag in ("--yolo", "--dangerously-bypass-approvals-and-sandbox"):
            with self.subTest(flag=flag):
                arguments = self.codex_arguments(flag, "exec", "hi")
                self.assertEqual(arguments[: len(CONFIG_ARGS)], CONFIG_ARGS)
                self.assertEqual(arguments[len(CONFIG_ARGS)], "-c")
                self.assertEqual(arguments[len(CONFIG_ARGS) + 2 :], [flag, "exec", "hi"])
                self.assertEqual(
                    arguments.count("--dangerously-bypass-approvals-and-sandbox")
                    + arguments.count("--yolo"),
                    1,
                )

    def test_auth_subcommands_set_file_store_without_sandbox_or_prompt_flags(self):
        cases = (
            ("login", "--device-auth"),
            ("login", "status"),
            ("logout",),
            ("-c", "foo=bar", "login", "--device-auth"),
            ("--config=foo=bar", "-m", "o3", "login", "status"),
            ("--no-daemon", "logout"),
        )
        for caller_args in cases:
            with self.subTest(caller_args=caller_args):
                arguments = self.codex_arguments(*caller_args)
                self.assertEqual(
                    arguments,
                    ["-c", 'cli_auth_credentials_store="file"', *caller_args],
                )

    def test_login_as_subcommand_argument_uses_standard_path(self):
        arguments = self.codex_arguments("exec", "login")
        self.assertEqual(arguments[: len(BASE_ARGS)], BASE_ARGS)
        self.assertEqual(arguments[len(BASE_ARGS) + 2 :], ["exec", "login"])


if __name__ == "__main__":
    unittest.main()
