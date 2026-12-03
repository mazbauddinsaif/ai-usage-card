"""The privacy guard. Only model names, tool names, dates and numbers may reach the SVG."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Tuple


def username_patterns(home: Path) -> Tuple["re.Pattern[str]", ...]:
    """This machine's user name (the home folder's name) as a whole word, any case; none for a name under 3 letters,
    which would match ordinary text."""
    name = home.name
    return (re.compile(r"(?i)\b" + re.escape(name) + r"\b"),) if len(name) >= 3 else ()


# A home or volume path (macOS, Linux or Windows), a message or request id, a UUID, a long hex id, a tilde path,
# a backslash (no SVG text needs one; every Windows path has one) and this machine's user name.
FORBIDDEN = (
    re.compile(r"/Users/"),
    re.compile(r"/Volumes/"),
    re.compile(r"/private/"),
    re.compile(r"/home/"),
    re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]"),  # C:\ or C:/, but not the "p:/" of "http://"
    re.compile(r"\\\\\?\\"),  # the long-path prefix
    re.compile(r"(?i)\\Users\\"),
    re.compile(r"(?i)AppData"),
    re.compile(r"\\"),
    re.compile(r"[0-9a-fA-F]{20,}"),
    re.compile(r"msg_"),
    re.compile(r"req_"),
    re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"),
    re.compile(r"~"),
) + username_patterns(Path.home())


# Only plain model-name characters pass; anything else, or anything that looks like an id, is not a safe label.
_SAFE_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-\[\] ]{0,63}$")


class PrivacyError(Exception):
    """The output holds something that looks like a path or an id."""


def looks_private(text: str) -> bool:
    return any(pattern.search(text) for pattern in FORBIDDEN)


def check_privacy(text: str) -> None:
    for pattern in FORBIDDEN:
        if pattern.search(text):
            raise PrivacyError("output matches forbidden pattern %s" % pattern.pattern)


def safe_label(label: str) -> bool:
    """True for a plain model or tool name: the only kind that may reach the card or the history file."""
    return bool(_SAFE_LABEL.fullmatch(label)) and not looks_private(label)
