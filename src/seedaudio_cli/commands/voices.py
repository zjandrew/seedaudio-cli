# src/seedaudio_cli/commands/voices.py
from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

import click

from seedaudio_cli.__main__ import emit
from seedaudio_cli.framework.envelope import Success


@lru_cache(maxsize=1)
def _load_catalog() -> dict[str, Any]:
    raw = resources.files("seedaudio_cli.data").joinpath("voices.json").read_text(encoding="utf-8")
    return json.loads(raw)


def _language_matches(voice_lang: str, wanted: str) -> bool:
    """`en` matches en and en-GB; `zh` matches zh and zh-CN-x-* dialects."""
    v, w = voice_lang.lower(), wanted.lower()
    return v == w or v.startswith(w + "-")


@click.command("voices")
@click.option(
    "--language", default=None, help="filter by language/accent, e.g. zh / en / en-GB / yue"
)
@click.option("--gender", type=click.Choice(["female", "male"]), default=None)
@click.option("--search", default=None, help="substring match on id / name / accent / tags")
@click.pass_context
def voices(
    ctx: click.Context, language: str | None, gender: str | None, search: str | None
) -> None:
    """List Seed TTS 3.0 voice ids (transcribed from the official list)."""
    catalog = _load_catalog()
    items: list[dict[str, Any]] = list(catalog.get("voices", []))

    if language:
        items = [v for v in items if _language_matches(v.get("language", ""), language)]
    if gender:
        items = [v for v in items if v.get("gender") == gender]
    if search:
        needle = search.lower()
        items = [
            v
            for v in items
            if needle in v.get("id", "").lower()
            or needle in v.get("name", "").lower()
            or needle in v.get("accent", "").lower()
            or any(needle in t.lower() for t in v.get("tags", []))
        ]

    emit(ctx, Success(data={"voices": items, "count": len(items), "note": catalog.get("_note")}))
