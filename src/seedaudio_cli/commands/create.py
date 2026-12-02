# src/seedaudio_cli/commands/create.py
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

import click

import seedaudio_cli.core.create as _create_mod
from seedaudio_cli.__main__ import emit
from seedaudio_cli.core.client import ark_generations_url, resolve_ark_auth, resolve_endpoint
from seedaudio_cli.core.config import load, resolve_profile
from seedaudio_cli.core.create import (
    MODEL,
    OUTPUT_FORMATS,
    SUBTITLE_FORMATS,
    CreateParams,
    build_create_body,
    parse_ref,
)
from seedaudio_cli.core.naming import make_stem, resolve_out_path
from seedaudio_cli.core.request import deep_merge, ext_for
from seedaudio_cli.framework.envelope import Success
from seedaudio_cli.framework.errors import CliError

_DATA_URI_RE = re.compile(r"^data:([^;,]+);base64,(.*)$", re.S)


def _config_path() -> Path:
    from seedaudio_cli.core.config import DEFAULT_CONFIG_PATH

    return DEFAULT_CONFIG_PATH


def _redact_base64(body: dict[str, Any]) -> dict[str, Any]:
    """Replace data: URIs with <data:MIME;base64 NNKB> for safe stdout printing."""

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}  # pyright: ignore[reportUnknownVariableType]
        if isinstance(node, list):
            return [walk(x) for x in node]  # pyright: ignore[reportUnknownVariableType]
        if isinstance(node, str) and (m := _DATA_URI_RE.match(node)):
            return f"<data:{m.group(1)};base64 {len(m.group(2)) * 3 // 4 // 1024}KB>"
        return node

    return walk(body)


def _load_base_body(from_json: str | None) -> dict[str, Any]:
    if not from_json:
        return {}
    try:
        base: Any = json.loads(Path(from_json).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise CliError("INVALID_INPUT", f"--from-json is not valid JSON: {e}") from e
    if not isinstance(base, dict):
        raise CliError("INVALID_INPUT", "--from-json must contain a JSON object (the request body)")
    return base  # pyright: ignore[reportUnknownVariableType]


@click.command("create")
@click.option(
    "-p", "--prompt", "prompt", default=None, help="prompt incl. the exact words to speak (<=10000)"
)
@click.option(
    "--ref",
    "refs",
    multiple=True,
    help="reference, repeatable: audio:PATH_OR_URL | voice:ID | image:PATH_OR_URL | video:URL",
)
@click.option("-m", "--model", default=None, help=f"Ark model id (default {MODEL})")
@click.option("--encoding", type=click.Choice(list(OUTPUT_FORMATS)), default="mp3")
@click.option(
    "--sample-rate", "sample_rate", type=int, default=None, help="Hz (server default 44100)"
)
@click.option("--speech-rate", "speech_rate", type=int, default=None, help="[-50,100]")
@click.option("--loudness-rate", "loudness_rate", type=int, default=None, help="[-50,100]")
@click.option("--pitch", "pitch_rate", type=int, default=None, help="[-12,12]")
@click.option(
    "--subtitle",
    type=click.Choice(list(SUBTITLE_FORMATS)),
    default=None,
    help="also download subtitles (srt = sentence level, jsonl = word level)",
)
@click.option("--watermark", is_flag=True, default=False, help="add AIGC rhythm watermark")
@click.option(
    "--from-json",
    "from_json",
    type=click.Path(exists=True),
    default=None,
    help="load a base request body from JSON; flags are merged on top",
)
@click.option("--out", default=None, help="output audio path (trailing / treats as dir)")
@click.option("--timeout", type=float, default=300.0)
@click.pass_context
def create(
    ctx: click.Context,
    prompt: str | None,
    refs: tuple[str, ...],
    model: str | None,
    encoding: str,
    sample_rate: int | None,
    speech_rate: int | None,
    loudness_rate: int | None,
    pitch_rate: int | None,
    subtitle: str | None,
    watermark: bool,
    from_json: str | None,
    out: str | None,
    timeout: float,
) -> None:
    """Generative audio (Seed Audio 1.5 on Ark): prompt + references → audio, <=6 min."""
    g = ctx.obj
    env = dict(os.environ)

    cfg = load(_config_path())
    profile_name = resolve_profile(cli=g.get("profile"), env=env, config=cfg)
    profile = cfg.profiles[profile_name]

    base_body = _load_base_body(from_json)
    references = [parse_ref(a) for a in refs]
    params = CreateParams(
        model=model or base_body.get("model") or MODEL,
        output_format=encoding,
        sample_rate=sample_rate,
        speech_rate=speech_rate,
        loudness_rate=loudness_rate,
        pitch_rate=pitch_rate,
        subtitle=subtitle,
        watermark=watermark,
    )
    built = build_create_body(prompt=prompt or "", refs=references, params=params)
    body = deep_merge(base_body, built)

    if g.get("dry_run"):
        endpoint = resolve_endpoint(
            cli=g.get("ark_endpoint"), env=env, profile=profile.ark_endpoint, ark=True
        )
        emit(
            ctx,
            Success(
                data={
                    "would_call": f"POST {ark_generations_url(endpoint)}",
                    "request": _redact_base64(body),
                }
            ),
        )
        return

    auth = resolve_ark_auth(
        cli_api_key=g.get("ark_api_key"),
        cli_endpoint=g.get("ark_endpoint"),
        env=env,
        profile_api_key=profile.ark_api_key,
        profile_endpoint=profile.ark_endpoint,
    )

    stem = make_stem(str(uuid.uuid4()), int(time.time()))
    out_path = resolve_out_path(out=out, stem=stem, ext=ext_for(encoding))

    result = _create_mod.create_audio(auth=auth, body=body, out_path=out_path, timeout=timeout)

    data: dict[str, Any] = {
        "audio_path": str(result.audio_path),
        "bytes": result.audio_bytes,
        "encoding": encoding,
        "references": len(references),
        "url": result.url,
        "id": result.response_id,
        "model": result.model,
    }
    if result.duration_ms is not None:
        data["duration_ms"] = result.duration_ms
    if result.final_duration_ms is not None:
        data["final_duration_ms"] = result.final_duration_ms
    if result.extra_audio_paths:
        data["extra_audio_paths"] = [str(p) for p in result.extra_audio_paths]
    if result.subtitle_paths:
        data["subtitle_paths"] = [str(p) for p in result.subtitle_paths]
    emit(ctx, Success(data=data))
