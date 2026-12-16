# SPDX-License-Identifier: MIT
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCH = Path(__file__).parents[1] / "harnesses" / "codex" / "launch.sh"
SHARED_FILES = ("AGENTS.md", "auth.json", "config.toml", "installation_id")


def project_state(state_home, project):
    digest = hashlib.sha256(project.encode()).hexdigest()
    return (
        Path(state_home)
        / "agentic-vm"
        / "codex"
        / f"{project.removeprefix('/').replace('/', '-')}-{digest[:16]}"
    )


class CodexLaunchTests(unittest.TestCase):
    def run_launch(self, project, environment, cwd=None):
        return subprocess.run(
            ["bash", "-euo", "pipefail", str(LAUNCH), project, "/vm", "/vm/data"],
            capture_output=True,
            text=True,
            cwd=cwd,
            env={"PATH": os.environ["PATH"], **environment},
        )

    def emitted(self, project, environment, cwd=None):
        finished = self.run_launch(project, environment, cwd=cwd)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return [line.split("\t") for line in finished.stdout.splitlines()]

    def test_state_directory_is_per_project_and_only_existing_host_files_are_shared(self):
        with tempfile.TemporaryDirectory() as home:
            codex_dir = Path(home) / ".codex"
            codex_dir.mkdir(parents=True)
            (codex_dir / "auth.json").write_text('{"tokens": {}}')
            (codex_dir / "config.toml").write_text('model = "o3"\n')
            per_project = project_state(f"{home}/.local/state", "/work/my-app")
            self.assertEqual(
                self.emitted("/work/my-app", {"HOME": home}),
                [
                    ["share", str(per_project), "/root/.codex", "rw"],
                    ["rule", "rw", f"{per_project}/skills", f"{codex_dir}/skills"],
                    ["rule", "rw", f"{per_project}/auth.json", f"{codex_dir}/auth.json"],
                    ["rule", "rw", f"{per_project}/config.toml", f"{codex_dir}/config.toml"],
                ],
            )
            self.assertTrue((codex_dir / "skills").is_dir())
            self.assertTrue(per_project.is_dir())
            self.assertFalse((codex_dir / "AGENTS.md").exists())
            self.assertFalse((codex_dir / "installation_id").exists())

    def test_every_existing_host_file_is_shared_in_place(self):
        with tempfile.TemporaryDirectory() as home:
            codex_dir = Path(home) / ".codex"
            codex_dir.mkdir(parents=True)
            for name in SHARED_FILES:
                (codex_dir / name).write_text(name)
            per_project = project_state(f"{home}/.local/state", "/p")
            self.assertEqual(
                self.emitted("/p", {"HOME": home})[2:],
                [
                    ["rule", "rw", f"{per_project}/{name}", f"{codex_dir}/{name}"]
                    for name in SHARED_FILES
                ],
            )

    def test_no_host_file_is_shared_or_created_when_none_exists(self):
        with tempfile.TemporaryDirectory() as home:
            codex_dir = Path(home) / ".codex"
            per_project = project_state(f"{home}/.local/state", "/p")
            self.assertEqual(
                self.emitted("/p", {"HOME": home}),
                [
                    ["share", str(per_project), "/root/.codex", "rw"],
                    ["rule", "rw", f"{per_project}/skills", f"{codex_dir}/skills"],
                ],
            )
            for name in SHARED_FILES:
                self.assertFalse((codex_dir / name).exists())
                self.assertFalse((per_project / name).exists())

    def test_empty_xdg_state_home_falls_back_to_home_state_directory(self):
        with tempfile.TemporaryDirectory() as home:
            per_project = project_state(f"{home}/.local/state", "/p")
            self.assertEqual(
                self.emitted("/p", {"HOME": home, "XDG_STATE_HOME": ""})[0],
                ["share", str(per_project), "/root/.codex", "rw"],
            )
            self.assertTrue(per_project.is_dir())

    def test_project_state_follows_xdg_state_home_with_slug_and_hash_prefix(self):
        with tempfile.TemporaryDirectory() as root:
            emitted = self.emitted(
                "/work/my app/v2",
                {"HOME": f"{root}/home", "XDG_STATE_HOME": f"{root}/state"},
            )
            digest = hashlib.sha256(b"/work/my app/v2").hexdigest()
            expected = f"{root}/state/agentic-vm/codex/work-my app-v2-{digest[:16]}"
            self.assertEqual(emitted[0], ["share", expected, "/root/.codex", "rw"])
            self.assertTrue(Path(expected).is_dir())

    def test_root_project_path_creates_valid_state_directory(self):
        with tempfile.TemporaryDirectory() as home:
            per_project = project_state(f"{home}/.local/state", "/")
            self.assertEqual(
                self.emitted("/", {"HOME": home})[0],
                ["share", str(per_project), "/root/.codex", "rw"],
            )
            self.assertTrue(per_project.is_dir())

    def test_symbolic_link_at_project_state_is_refused_without_writing_through_it(self):
        with tempfile.TemporaryDirectory() as home:
            elsewhere = Path(home) / "elsewhere"
            elsewhere.mkdir()
            per_project = project_state(f"{home}/.local/state", "/p")
            per_project.parent.mkdir(parents=True)
            per_project.symlink_to(elsewhere)

            finished = self.run_launch("/p", {"HOME": home})
            self.assertNotEqual(finished.returncode, 0)
            self.assertIn("symbolic link", finished.stderr)
            self.assertEqual(finished.stdout, "")
            self.assertEqual(list(elsewhere.iterdir()), [])

    def test_codex_home_overrides_default_and_resolves_empty_or_relative_paths(self):
        with tempfile.TemporaryDirectory() as root:
            custom_dir = f"{root}/custom-codex"
            per_project = project_state(f"{root}/.local/state", "/work/app")
            self.assertEqual(
                self.emitted("/work/app", {"HOME": root, "CODEX_HOME": custom_dir}),
                [
                    ["share", str(per_project), "/root/.codex", "rw"],
                    ["rule", "rw", f"{per_project}/skills", f"{custom_dir}/skills"],
                ],
            )
            self.assertTrue(Path(f"{custom_dir}/skills").is_dir())
            self.assertFalse(Path(f"{root}/.codex").exists())

            self.assertEqual(
                self.emitted("/work/app", {"HOME": root, "CODEX_HOME": ""})[1],
                ["rule", "rw", f"{per_project}/skills", f"{root}/.codex/skills"],
            )

            resolved_relative = str((Path(root) / "rel-codex").resolve())
            self.assertEqual(
                self.emitted(
                    "/work/app",
                    {"HOME": root, "CODEX_HOME": "./rel-codex"},
                    cwd=root,
                )[1],
                ["rule", "rw", f"{per_project}/skills", f"{resolved_relative}/skills"],
            )
            self.assertTrue(Path(f"{resolved_relative}/skills").is_dir())


if __name__ == "__main__":
    unittest.main()
