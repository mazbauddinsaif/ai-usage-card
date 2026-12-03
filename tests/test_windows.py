"""The Windows port: the platform table, the fallback for an old T3 Code scan cache, and the Windows privacy patterns.
These run on every platform: nothing here needs Windows itself."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ai_usage_card import cli, platform_defaults, publish, refresh
from ai_usage_card.load import OldCacheError
from ai_usage_card.platform_defaults import Defaults, defaults
from ai_usage_card.privacy import PrivacyError, check_privacy, safe_label, username_patterns
from tests import fixtures as fx


class PlatformTableTests(unittest.TestCase):
    def test_windows_keeps_everything_under_local_app_data_and_runs_git_gh_and_t3_cmd_from_path(self):
        self.assertEqual(defaults("win32", home=Path("/home/someone"), environ={"LOCALAPPDATA": "/local"}), Defaults(
            data_dir=Path("/local/ai-usage-card"),
            log_file=Path("/local/ai-usage-card/ai-usage-card.log"),
            git="git",
            git_path=None,
            gh_credential_helper="!gh auth git-credential",
            t3_cli_name="t3.cmd",
            old_cache_fallback=True,
        ))

    def test_windows_without_local_app_data_uses_the_home_folder(self):
        found = defaults("win32", home=Path("/home/someone"), environ={})
        self.assertEqual(found.data_dir, Path("/home/someone/AppData/Local/ai-usage-card"))
        self.assertEqual(found.log_file, Path("/home/someone/AppData/Local/ai-usage-card/ai-usage-card.log"))

    def test_macos_is_unchanged(self):
        self.assertEqual(defaults("darwin", home=Path("/Users/someone"), environ={}), Defaults(
            data_dir=Path("/Users/someone/Library/Application Support/ai-usage-card"),
            log_file=Path("/Users/someone/Library/Logs/ai-usage-card.log"),
            git="/usr/bin/git",
            git_path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            gh_credential_helper="!/opt/homebrew/bin/gh auth git-credential",
            t3_cli_name="t3",
            old_cache_fallback=False,
        ))

    def test_a_platform_not_in_the_table_gets_the_macos_defaults(self):
        self.assertEqual(defaults("linux", home=Path("/home/someone"), environ={}),
                         defaults("darwin", home=Path("/home/someone"), environ={}))

    def test_the_card_publishes_to_the_forks_own_profile_repo(self):
        self.assertEqual(cli.DEFAULT_REPO, "https://github.com/mazbauddinsaif/mazbauddinsaif.git")


class OldCacheFallbackTests(unittest.TestCase):
    """T3 Code 0.1.7 and older wrote `usage-scan-cache.json` (version 3) or caches below version 5."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.userdata = self.tmp / "userdata"
        self.userdata.mkdir()
        (self.userdata / "usage-model-rates.json").write_text(json.dumps(fx.rates()))
        self.projects = fx.write_projects(self.tmp / "projects")
        patch = mock.patch.object(cli, "DEFAULT_HISTORY", self.tmp / "default-history.json")
        patch.start()
        self.addCleanup(patch.stop)

    def old_cache(self, name):
        (self.userdata / name).write_text(json.dumps({"version": 3, "models": [], "sessions": [], "files": {}}))

    def test_an_unversioned_cache_reads_claude_code_from_its_transcripts_and_skips_the_rest(self):
        self.old_cache("usage-scan-cache.json")
        with self.assertLogs("ai-usage-card", "INFO") as logs:
            records, t3_newest = cli.gather(self.userdata, self.projects, fx.NOW, old_cache_fallback=True)
        self.assertEqual(sorted(r.tokens.total for r in records), [2, 170, 300, 5100])  # 1 Aug (inside the six months), Y, F, X
        self.assertEqual({r.provider for r in records}, {"claude"})
        self.assertIsNone(t3_newest)
        self.assertIn("WARNING:ai-usage-card:no usable T3 Code cache (cache file is missing: usage-scan-cache-v17.json"
                      " (only an unversioned usage-scan-cache.json is there)): Claude Code is read from its transcripts"
                      " and other tools are left out", logs.output)

    def test_a_cache_below_version_5_falls_back_the_same_way(self):
        self.old_cache("usage-scan-cache-v4.json")
        with self.assertLogs("ai-usage-card", "WARNING") as logs:
            records, _ = cli.gather(self.userdata, self.projects, fx.NOW, old_cache_fallback=True)
        self.assertEqual(sorted(r.tokens.total for r in records), [2, 170, 300, 5100])
        self.assertIn("only an older usage-scan-cache-v4.json is there", logs.output[0])

    def test_without_the_fallback_an_old_cache_still_refuses_as_on_macos(self):
        self.old_cache("usage-scan-cache.json")
        with self.assertRaises(OldCacheError):
            cli.gather(self.userdata, self.projects, fx.NOW, old_cache_fallback=False)

    def test_the_fallback_also_reads_every_claude_profile_folder_once_without_double_counting(self):
        self.old_cache("usage-scan-cache.json")
        home = self.tmp / "home"
        proxy = home / ".claude-proxy" / "projects"
        fx.write_lines(proxy / "-proj-p" / "chat.jsonl", [
            fx.reply("claude-opus-5-5", (10, 17, 8), fx.usage(40, 60), msg="msg_p", req="req_p"),  # only in the proxy: 100 tokens
            fx.reply("claude-opus-5-5", (10, 17, 6), fx.usage(100, 3000, read=1000, five=400, hour=600)),  # X again: not counted twice
        ])
        (home / ".claude-empty").mkdir(parents=True)  # no projects folder inside
        fx.link_dir(home / ".claude-proxy", home / ".claude-alias")  # the same folder under a second name
        with mock.patch.object(Path, "home", return_value=home):
            records, _ = cli.gather(self.userdata, self.projects, fx.NOW, old_cache_fallback=True)
        self.assertEqual(sorted(r.tokens.total for r in records), [2, 100, 170, 300, 5100])

    def test_without_a_profile_folder_the_fallback_reads_only_the_given_projects(self):
        self.old_cache("usage-scan-cache.json")
        home = self.tmp / "empty-home"
        home.mkdir()
        with mock.patch.object(Path, "home", return_value=home):
            records, _ = cli.gather(self.userdata, self.projects, fx.NOW, old_cache_fallback=True)
        self.assertEqual(sorted(r.tokens.total for r in records), [2, 170, 300, 5100])

    def test_a_trial_run_with_only_an_old_cache_writes_the_four_cards(self):
        self.old_cache("usage-scan-cache.json")
        windows = platform_defaults.defaults("win32", environ={"LOCALAPPDATA": str(self.tmp)})
        out = self.tmp / "out"
        with mock.patch.object(cli, "PLATFORM", windows):
            code = cli.main(["--userdata", str(self.userdata), "--claude-projects", str(self.projects), "--out", str(out),
                             "--log", str(self.tmp / "card.log"), "--no-t3-refresh"], now=fx.NOW)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["ai-usage-dark.svg", "ai-usage-light.svg", "ai-usage-phone-dark.svg", "ai-usage-phone-light.svg"])
        self.assertNotIn(b"\r\n", (out / "ai-usage-dark.svg").read_bytes())  # LF on Windows too, as on macOS


class WindowsPrivacyTests(unittest.TestCase):
    def test_windows_paths_and_folders_are_refused(self):
        for leak in ("C:\\Users\\someone\\.claude\\projects\\x.jsonl", "d:\\work", "D:/work/a.jsonl",
                     "\\\\?\\C:\\long\\path", "\\\\server\\share", "\\Users\\", "AppData", "appdata\\local",
                     "projects\\chat.jsonl"):
            with self.assertRaises(PrivacyError, msg=leak):
                check_privacy("<text>%s</text>" % leak)

    def test_a_url_a_time_and_a_model_name_still_pass(self):
        check_privacy('<svg xmlns="http://www.w3.org/2000/svg"><text>updated 03:00, claude-opus-5-5</text></svg>')
        self.assertTrue(safe_label("claude-opus-5-5"))
        self.assertFalse(safe_label("C:\\x"))

    def test_the_user_name_is_refused_as_a_whole_word_in_any_case(self):
        (pattern,) = username_patterns(Path("/home/Mazba"))
        self.assertTrue(pattern.search("<text>by mazba</text>"))
        self.assertTrue(pattern.search("<text>MAZBA</text>"))
        self.assertFalse(pattern.search("<text>Mazbauddin</text>"))
        self.assertEqual(username_patterns(Path("/home/ab")), ())

    def test_this_machines_user_name_is_in_the_guard(self):
        name = Path.home().name
        if len(name) < 3:
            self.skipTest("a user name under 3 letters is not guarded")
        with self.assertRaises(PrivacyError):
            check_privacy("<text>%s</text>" % name)


if __name__ == "__main__":
    unittest.main()


class NoConsoleWindowTests(unittest.TestCase):
    def test_windows_subprocesses_get_no_window_and_a_closed_stdin(self):
        with mock.patch.object(subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True):
            self.assertEqual(platform_defaults.subprocess_options("win32"),
                             {"creationflags": 0x08000000, "stdin": subprocess.DEVNULL})

    def test_macos_subprocesses_get_nothing_added(self):
        self.assertEqual(platform_defaults.subprocess_options("darwin"), {})

    def test_every_subprocess_the_card_starts_passes_the_options(self):
        options = {"creationflags": 0x08000000, "stdin": subprocess.DEVNULL}
        done = subprocess.CompletedProcess([], 0, "{}", "")
        with mock.patch.object(publish, "subprocess_options", return_value=options),                 mock.patch.object(refresh, "subprocess_options", return_value=options),                 mock.patch.object(publish.subprocess, "run", return_value=done) as git:
            publish._git(Path("."), "status")
            publish._identity("user.name")
            self.assertEqual([call.kwargs["creationflags"] for call in git.call_args_list], [0x08000000] * 2)
            calls = []
            run = lambda args, **kwargs: calls.append(kwargs) or subprocess.CompletedProcess(args, 0, '{"sessionId": "s", "token": "t"}', "")
            refresh._issue_session(Path("t3.cmd"), run, {})
            refresh._revoke_session(Path("t3.cmd"), run, {}, "s")
        self.assertEqual([k["creationflags"] for k in calls], [0x08000000] * 2)
        self.assertEqual([k["stdin"] for k in calls], [subprocess.DEVNULL] * 2)
