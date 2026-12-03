"""Per-platform defaults: where the card keeps its files, which git and t3 commands it runs, and how it treats a
T3 Code scan cache too old to read. Everything that differs between macOS and Windows is in this one table."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, Mapping, NamedTuple, Optional


class Defaults(NamedTuple):
    data_dir: Path  # history.json and the profile clone
    log_file: Path
    git: str
    git_path: Optional[str]  # PATH given to git, None to keep the inherited one
    gh_credential_helper: str
    t3_cli_name: str  # the command in T3 Code's `bin` folder
    # True: a scan cache older than version 5 (or with no version in its name) means "no usable T3 cache" and the card
    # reads Claude Code from its transcripts and skips the other tools. False: such a cache refuses the run.
    old_cache_fallback: bool


def _macos(home: Path, environ: Mapping[str, str]) -> Defaults:
    return Defaults(
        data_dir=home / "Library" / "Application Support" / "ai-usage-card",
        log_file=home / "Library" / "Logs" / "ai-usage-card.log",
        git="/usr/bin/git",
        git_path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",  # launchd gives jobs a bare PATH
        gh_credential_helper="!/opt/homebrew/bin/gh auth git-credential",
        t3_cli_name="t3",
        old_cache_fallback=False,
    )


def _windows(home: Path, environ: Mapping[str, str]) -> Defaults:
    data = Path(environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "ai-usage-card"
    return Defaults(
        data_dir=data,
        log_file=data / "ai-usage-card.log",
        git="git",
        git_path=None,
        gh_credential_helper="!gh auth git-credential",
        t3_cli_name="t3.cmd",  # T3 Code installs a batch shim on Windows
        old_cache_fallback=True,
    )


TABLE = {"darwin": _macos, "win32": _windows}  # type: Dict[str, Callable[[Path, Mapping[str, str]], Defaults]]


def defaults(platform: str = sys.platform, home: Optional[Path] = None,
             environ: Optional[Mapping[str, str]] = None) -> Defaults:
    """The defaults for `platform`; any platform not in the table gets the macOS ones, as before this table existed."""
    return TABLE.get(platform, _macos)(home or Path.home(), os.environ if environ is None else environ)


def subprocess_options(platform: str = sys.platform) -> Dict[str, object]:
    """Keyword arguments for every subprocess the card starts. On Windows no console window opens for it (the daily
    task runs under pythonw.exe, which has no console of its own to give it), and its stdin is closed because
    pythonw has none to pass on; elsewhere nothing is added."""
    if platform != "win32":
        return {}
    return {"creationflags": subprocess.CREATE_NO_WINDOW, "stdin": subprocess.DEVNULL}


CURRENT = defaults()
