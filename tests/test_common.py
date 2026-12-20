# SPDX-License-Identifier: MIT
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COMMON = Path(__file__).parents[1] / "common"
TEXT = "# microvm sandbox\n\n- a bullet\n"
EXTRA = "# extra\n\n- an extra bullet\n"


def run_script(script, *arguments, env=None):
    script_env = {"PATH": os.environ["PATH"]}
    if env is not None:
        script_env.update(env)
    return subprocess.run(
        ["bash", "-euo", "pipefail", str(COMMON / script), *map(str, arguments)],
        capture_output=True, text=True, env=script_env,
    )


class RenderPromptTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.text = self.dir / "text.md"
        self.text.write_text(TEXT)
        self.out = self.dir / "prompt.md"

    def rendered(self, render_nodes, facts=None, extra=None, env=None, env_file=None):
        render_nodes = self.dir / render_nodes
        render_nodes.mkdir(exist_ok=True)
        run_script(
            "render-prompt.sh",
            self.text,
            facts or self.dir / "absent-facts",
            env_file or self.dir / "absent-env",
            self.out,
            render_nodes,
            *([extra] if extra else []),
            env=env,
        ).check_returncode()
        return self.out.read_text()

    def test_a_render_node_adds_one_gpu_bullet_right_after_the_text(self):
        without_gpu = self.rendered("without")
        (self.dir / "with").mkdir()
        (self.dir / "with" / "renderD128").touch()
        with_gpu = self.rendered("with")

        self.assertTrue(with_gpu.startswith(TEXT))
        added = with_gpu.removeprefix(TEXT).splitlines(keepends=True)[0]
        self.assertTrue(added.startswith("- ") and "GPU" in added)
        self.assertEqual(with_gpu.replace(added, "", 1), without_gpu)

    def test_a_card_without_a_render_node_adds_nothing(self):
        without_gpu = self.rendered("without")
        (self.dir / "card").mkdir()
        (self.dir / "card" / "card0").touch()
        self.assertEqual(self.rendered("card"), without_gpu)

    def test_extra_text_starts_its_own_block_after_the_gpu_bullet(self):
        (self.dir / "with").mkdir()
        (self.dir / "with" / "renderD128").touch()
        without_extra = self.rendered("with")
        gpu_bullet = without_extra.removeprefix(TEXT).splitlines(keepends=True)[0]
        extra = self.dir / "extra.md"
        extra.write_text(EXTRA)

        listed = TEXT + gpu_bullet
        self.assertEqual(
            self.rendered("with", extra=extra),
            listed + "\n" + EXTRA + without_extra.removeprefix(listed),
        )

    def test_an_empty_extra_file_adds_nothing(self):
        extra = self.dir / "extra.md"
        extra.touch()
        self.assertEqual(self.rendered("without", extra=extra), self.rendered("without"))

    def test_the_facts_become_the_vm_section(self):
        facts = self.dir / "facts"
        facts.write_text("ISOLATED_VM_ID='4242'\nISOLATED_VM_VSOCK_CID='7'\n")
        prompt = self.rendered("without", facts)
        self.assertIn("- VM ID: 4242\n", prompt)
        self.assertIn("- vsock context id: 7\n", prompt)

    def test_env_file_supplies_project_path_and_namespace(self):
        facts = self.dir / "facts"
        facts.write_text("ISOLATED_VM_ID='4242'\nISOLATED_VM_VSOCK_CID='7'\n")
        env_file = self.dir / "env"
        env_file.write_text(
            "ISOLATED_VM_PROJECT_DIR='/work/from-env-file'\n"
            "ISOLATED_VM_NAMESPACE='vm-4242-ns'\n"
        )
        prompt = self.rendered("without", facts, env_file=env_file)
        self.assertIn("- Project path: /work/from-env-file\n", prompt)
        self.assertIn("- voidport namespace: vm-4242-ns\n", prompt)

    def test_output_is_world_readable_and_leaves_no_temp_files(self):
        self.rendered("without")
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o644)
        self.assertEqual([p.name for p in self.dir.glob("prompt.md.*")], [])

    def test_without_facts_no_vm_id_is_given(self):
        self.assertNotIn("VM ID", self.rendered("without"))

    def test_project_path_is_printed_when_set_in_environment(self):
        facts = self.dir / "facts"
        facts.write_text("ISOLATED_VM_ID='4242'\n")
        prompt = self.rendered("without", facts, env={"ISOLATED_VM_PROJECT_DIR": "/work/env-demo"})
        self.assertIn("- Project path: /work/env-demo\n", prompt)

    def test_project_path_is_omitted_when_unset_or_empty(self):
        facts = self.dir / "facts"
        facts.write_text("ISOLATED_VM_ID='4242'\n")
        self.assertNotIn("- Project path:", self.rendered("without", facts))
        self.assertNotIn(
            "- Project path:",
            self.rendered("without", facts, env={"ISOLATED_VM_PROJECT_DIR": ""}),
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
