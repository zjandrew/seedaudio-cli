# src/seedaudio_cli/framework/jq.py
"""The global --jq filter: a dotted-path / array-index selector on envelope.data.

It is NOT real jq. The whole expression must be a path (`.`, `.a.b`, `.a[0].b`,
`.[1]`); anything else is rejected as INVALID_INPUT. The root command validates
it before any subcommand runs, so a typo never costs an API call.
"""

from __future__ import annotations

import re
from typing import Any

from seedaudio_cli.framework.envelope import Success
from seedaudio_cli.framework.errors import CliError

_KEY = r"\.[A-Za-z_][A-Za-z0-9_]*"
_PATH_RE = re.compile(rf"\.|(?:{_KEY}|\.\[\d+\])(?:{_KEY}|\[\d+\])*")
_TOKEN_RE = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]")

JqPath = tuple[str | int, ...]


def parse_jq(expr: str) -> JqPath:
    """Parse a --jq path into keys and indexes, or raise INVALID_INPUT."""
    if not _PATH_RE.fullmatch(expr):
        raise CliError(
            "INVALID_INPUT",
            f"unsupported --jq expression {expr!r}: only paths like .audio_path, "
            ".voices[0].id or . are supported (this is not full jq; pipe the JSON "
            "output to jq for anything else)",
            details={"jq": expr},
        )
    return tuple(key or int(idx) for key, idx in _TOKEN_RE.findall(expr))


def apply_jq(env: Success, expr: str) -> Success:
    """Select the value at `expr` in env.data; a missing key or index gives None."""
    cur: Any = env.data
    for step in parse_jq(expr):
        if isinstance(step, str):
            cur = cur.get(step) if isinstance(cur, dict) else None  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]
        elif isinstance(cur, list) and step < len(cur):  # pyright: ignore[reportUnknownArgumentType]
            cur = cur[step]  # pyright: ignore[reportUnknownVariableType]
        else:
            cur = None
        if cur is None:
            break
    return Success(data=cur)
