# src/seedaudio_cli/framework/envelope.py
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class Success:
    data: Any
    ok: Literal[True] = field(default=True, init=False)


@dataclass(frozen=True)
class Failure:
    code: str
    message: str
    details: dict[str, Any] | None = None
    ok: Literal[False] = field(default=False, init=False)


Envelope = Success | Failure


def _to_dict(env: Envelope) -> dict[str, Any]:
    if isinstance(env, Success):
        return {"ok": True, "data": env.data}
    out: dict[str, Any] = {"ok": False, "error": {"code": env.code, "message": env.message}}
    if env.details is not None:
        out["error"]["details"] = env.details
    return out


def render(env: Envelope, fmt: Literal["json", "table"] = "json") -> str:
    if fmt == "json" or isinstance(env, Failure):
        return json.dumps(_to_dict(env), ensure_ascii=False, indent=2)
    return _render_table(env)


def _render_table(env: Success) -> str:
    data = env.data
    if isinstance(data, dict):
        console = Console(record=True, width=120)
        tbl = Table(show_header=False, box=None)
        tbl.add_column("key", style="cyan")
        tbl.add_column("value")
        for k, v in data.items():  # pyright: ignore[reportUnknownVariableType]
            tbl.add_row(str(k), json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)  # pyright: ignore[reportUnknownArgumentType]
        console.print(tbl)
        return console.export_text().rstrip()
    return json.dumps(_to_dict(env), ensure_ascii=False, indent=2)
