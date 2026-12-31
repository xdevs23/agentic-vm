# SPDX-License-Identifier: MIT
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCH = Path(__file__).parents[1] / "harnesses" / "agy" / "launch.sh"
SEEDED_CACHE_FILES = ("default_project_id.txt", "nux_state.json", "onboarding.json")
AUTH_FILES = (
    "antigravity-oauth-token",
    "antigravity-oauth-token-unified",
    "antigravity-oauth-token-unified-session",
)
SHARED_FILES = ("installation_id", "jetski_state.pbtxt", "settings.json")


def project_state(state_home, project):
    digest = hashlib.sha256(project.encode()).hexdigest()
    return Path(state_home) / "agentic-vm" / "agy" / f"{project.removeprefix('/').replace('/', '-')}-{digest[:16]}"


def seed_host_cache(home):
    host_cache = Path(home) / ".gemini" / "antigravity-cli" / "cache"
    host_cache.mkdir(parents=True)
    for name in SEEDED_CACHE_FILES:
        (host_cache / name).write_text(f"host {name}")
    return host_cache


class AgyLaunchTests(unittest.TestCase):
    def launch(self, project, environment):
        return subprocess.run(
            ["bash", "-euo", "pipefail", str(LAUNCH), project, "/vm", "/vm/data"],
            capture_output=True, text=True,
            env={"PATH": os.environ["PATH"], **environment},
        )

    def emitted(self, project, environment):
        finished = self.launch(project, environment)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return [line.split("\t") for line in finished.stdout.splitlines()]

    def assert_refused(self, project, environment):
        finished = self.launch(project, environment)
        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("symbolic link", finished.stderr)
        self.assertEqual(finished.stdout, "")

    def test_the_state_directory_is_per_project_and_only_existing_host_files_are_shared(self):
        with tempfile.TemporaryDirectory() as home:
            gemini = f"{home}/.gemini"
            state = Path(gemini) / "antigravity-cli"
            state.mkdir(parents=True)
            (state / "antigravity-oauth-token").write_text("token")
            (state / "settings.json").write_text("{}")
            per_project = project_state(f"{home}/.local/state", "/work/my-app")
            marketplaces = f"{state}/cache/marketplaces"
            self.assertEqual(
                self.emitted("/work/my-app", {"HOME": home}),
                [
                    ["share", gemini, "/root/.gemini", "rw"],
                    ["rule", "ro", f"{gemini}/config/plugins/agentic-vm", "@plugin@"],
                    ["rule", "rw", str(state), str(per_project)],
                    ["rule", "rw", marketplaces, marketplaces],
                    ["rule", "rw", f"{state}/antigravity-oauth-token", f"{state}/antigravity-oauth-token"],
                    ["rule", "hidden", f"{state}/antigravity-oauth-token-unified"],
                    ["rule", "hidden", f"{state}/antigravity-oauth-token-unified-session"],
                    ["rule", "rw", f"{state}/settings.json", f"{state}/settings.json"],
                ],
            )
            self.assertTrue(Path(f"{gemini}/config/plugins").is_dir())
            self.assertTrue(Path(marketplaces).is_dir())
            self.assertTrue((per_project / "cache").is_dir())
            self.assertFalse((state / "antigravity-oauth-token-unified").exists())
            self.assertFalse((state / "antigravity-oauth-token-unified-session").exists())
            self.assertFalse((state / "installation_id").exists())
            self.assertFalse((state / "jetski_state.pbtxt").exists())

    def test_every_existing_host_file_is_shared_in_place(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / ".gemini" / "antigravity-cli"
            state.mkdir(parents=True)
            for name in AUTH_FILES + SHARED_FILES:
                (state / name).write_text(name)
            self.assertEqual(
                self.emitted("/p", {"HOME": home})[4:],
                [["rule", "rw", f"{state}/{name}", f"{state}/{name}"] for name in AUTH_FILES + SHARED_FILES],
            )

    def test_missing_host_auth_files_are_hidden_and_no_host_file_is_created(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / ".gemini" / "antigravity-cli"
            self.assertEqual(
                self.emitted("/p", {"HOME": home})[4:],
                [["rule", "hidden", f"{state}/{name}"] for name in AUTH_FILES],
            )
            for name in AUTH_FILES + SHARED_FILES:
                self.assertFalse((state / name).exists())

    def test_variant_host_auth_tokens_are_shared_and_project_only_tokens_are_hidden(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / ".gemini" / "antigravity-cli"
            state.mkdir(parents=True)
            (state / "antigravity-oauth-token-unified").write_text("host unified")
            (state / "antigravity-oauth-token-work").write_text("host work")
            (state / "antigravity-oauth-token-ignored-dir").mkdir()

            per_project = project_state(f"{home}/.local/state", "/p")
            per_project.mkdir(parents=True)
            (per_project / "antigravity-oauth-token-unified").write_text("stale unified")
            (per_project / "antigravity-oauth-token-stale").write_text("stale profile")
            (per_project / "antigravity-oauth-token-dangling").symlink_to(Path(home) / "missing")

            self.assertEqual(
                self.emitted("/p", {"HOME": home})[4:],
                [
                    ["rule", "hidden", f"{state}/antigravity-oauth-token"],
                    ["rule", "rw", f"{state}/antigravity-oauth-token-unified", f"{state}/antigravity-oauth-token-unified"],
                    ["rule", "hidden", f"{state}/antigravity-oauth-token-unified-session"],
                    ["rule", "rw", f"{state}/antigravity-oauth-token-work", f"{state}/antigravity-oauth-token-work"],
                    ["rule", "hidden", f"{state}/antigravity-oauth-token-dangling"],
                    ["rule", "hidden", f"{state}/antigravity-oauth-token-stale"],
                ],
            )

    def test_project_token_names_with_control_or_delimiter_characters_are_not_emitted(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / ".gemini" / "antigravity-cli"
            per_project = project_state(f"{home}/.local/state", "/p")
            per_project.mkdir(parents=True)
            for malicious in (
                "antigravity-oauth-token-a\nenv\tINJECTED\t1",
                "antigravity-oauth-token-trailing\n",
                "antigravity-oauth-token-a\tb",
                "antigravity-oauth-token-a|b",
                "antigravity-oauth-token-*",
            ):
                (per_project / malicious).write_text("bad")

            self.assertEqual(
                self.emitted("/p", {"HOME": home})[4:],
                [["rule", "hidden", f"{state}/{name}"] for name in AUTH_FILES],
            )

    def test_an_empty_xdg_state_home_falls_back_to_the_home_state_directory(self):
        with tempfile.TemporaryDirectory() as home:
            per_project = project_state(f"{home}/.local/state", "/p")
            self.assertEqual(self.emitted("/p", {"HOME": home, "XDG_STATE_HOME": ""})[2][3], str(per_project))
            self.assertTrue((per_project / "cache").is_dir())

    def test_project_state_from_the_old_layout_is_kept_untouched(self):
        with tempfile.TemporaryDirectory() as home:
            seed_host_cache(home)
            per_project = project_state(f"{home}/.local/state", "/p")
            (per_project / "conversations").mkdir(parents=True)
            (per_project / "conversations" / "a.pb").write_bytes(b"conversation")
            (per_project / "conversation_summaries.db").write_bytes(b"summaries")

            self.emitted("/p", {"HOME": home})
            self.assertEqual(sorted(path.name for path in per_project.iterdir()),
                             ["cache", "conversation_summaries.db", "conversations"])
            self.assertEqual(sorted(path.name for path in (per_project / "conversations").iterdir()), ["a.pb"])
            self.assertEqual((per_project / "conversations" / "a.pb").read_bytes(), b"conversation")
            self.assertEqual((per_project / "conversation_summaries.db").read_bytes(), b"summaries")

    def test_a_symbolic_link_at_the_project_cache_is_refused_without_writing_through_it(self):
        with tempfile.TemporaryDirectory() as home:
            seed_host_cache(home)
            elsewhere = Path(home) / "elsewhere"
            elsewhere.mkdir()
            per_project = project_state(f"{home}/.local/state", "/p")
            per_project.mkdir(parents=True)
            (per_project / "cache").symlink_to(elsewhere)

            self.assert_refused("/p", {"HOME": home})
            self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_symbolic_link_at_the_project_state_is_refused_without_writing_through_it(self):
        with tempfile.TemporaryDirectory() as home:
            seed_host_cache(home)
            elsewhere = Path(home) / "elsewhere"
            elsewhere.mkdir()
            per_project = project_state(f"{home}/.local/state", "/p")
            per_project.parent.mkdir(parents=True)
            per_project.symlink_to(elsewhere)

            self.assert_refused("/p", {"HOME": home})
            self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_dangling_symbolic_link_in_the_project_cache_is_not_seeded_through(self):
        with tempfile.TemporaryDirectory() as home:
            seed_host_cache(home)
            outside = Path(home) / "outside.json"
            project_cache = project_state(f"{home}/.local/state", "/p") / "cache"
            project_cache.mkdir(parents=True)
            (project_cache / "onboarding.json").symlink_to(outside)

            self.emitted("/p", {"HOME": home})
            self.assertFalse(outside.exists())
            self.assertEqual((project_cache / "onboarding.json").readlink(), outside)
            self.assertEqual(sorted(path.name for path in project_cache.iterdir()), sorted(SEEDED_CACHE_FILES))

    def test_the_project_state_follows_xdg_state_home_with_a_slug_and_hash_prefix(self):
        with tempfile.TemporaryDirectory() as root:
            emitted = self.emitted("/work/my app/v2", {"HOME": f"{root}/home", "XDG_STATE_HOME": f"{root}/state"})
            digest = hashlib.sha256(b"/work/my app/v2").hexdigest()
            expected = f"{root}/state/agentic-vm/agy/work-my app-v2-{digest[:16]}"
            self.assertEqual(emitted[2], ["rule", "rw", f"{root}/home/.gemini/antigravity-cli", expected])
            self.assertTrue(Path(expected, "cache").is_dir())

    def test_host_cache_files_seed_a_new_project_once_without_overwriting(self):
        with tempfile.TemporaryDirectory() as home:
            host_cache = Path(home) / ".gemini" / "antigravity-cli" / "cache"
            host_cache.mkdir(parents=True)
            for name in SEEDED_CACHE_FILES:
                (host_cache / name).write_text(f"host {name}")
                os.utime(host_cache / name, (1_700_000_000, 1_700_000_000))
            project_cache = project_state(f"{home}/.local/state", "/p") / "cache"

            self.emitted("/p", {"HOME": home})
            self.assertEqual(sorted(path.name for path in project_cache.iterdir()), sorted(SEEDED_CACHE_FILES))
            for name in SEEDED_CACHE_FILES:
                self.assertEqual((project_cache / name).read_text(), f"host {name}")
                self.assertEqual((project_cache / name).stat().st_mtime, 1_700_000_000)

            for name in SEEDED_CACHE_FILES:
                (project_cache / name).write_text(f"project {name}")
                (host_cache / name).write_text(f"changed {name}")
            self.emitted("/p", {"HOME": home})
            for name in SEEDED_CACHE_FILES:
                self.assertEqual((project_cache / name).read_text(), f"project {name}")

    def test_missing_host_cache_files_are_skipped(self):
        with tempfile.TemporaryDirectory() as home:
            host_cache = Path(home) / ".gemini" / "antigravity-cli" / "cache"
            host_cache.mkdir(parents=True)
            (host_cache / "nux_state.json").write_text("{}")
            project_cache = project_state(f"{home}/.local/state", "/p") / "cache"

            self.emitted("/p", {"HOME": home})
            self.assertEqual(sorted(path.name for path in project_cache.iterdir()), ["nux_state.json"])
            self.assertEqual(sorted(path.name for path in host_cache.iterdir()), ["marketplaces", "nux_state.json"])

    def test_root_project_path_creates_valid_state_directory(self):
        with tempfile.TemporaryDirectory() as home:
            per_project = project_state(f"{home}/.local/state", "/")
            emitted = self.emitted("/", {"HOME": home})
            self.assertEqual(
                emitted[2],
                ["rule", "rw", f"{home}/.gemini/antigravity-cli", str(per_project)],
            )
            self.assertTrue((per_project / "cache").is_dir())


if __name__ == "__main__":
    unittest.main()
