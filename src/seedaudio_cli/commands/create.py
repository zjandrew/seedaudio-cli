# src/seedaudio_cli/commands/create.py
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import click

import seedaudio_cli.core.create as _create_mod
from seedaudio_cli.__main__ import emit
from seedaudio_cli.core.client import resolve_auth
from seedaudio_cli.core.config import load, resolve_profile
from seedaudio_cli.core.create import CreateParams, build_create_body, parse_ref
from seedaudio_cli.core.naming import make_stem, resolve_out_path
from seedaudio_cli.core.request import ext_for
from seedaudio_cli.framework.envelope import Success


def _config_path() -> Path:
    from seedaudio_cli.core.config import DEFAULT_CONFIG_PATH

    return DEFAULT_CONFIG_PATH


def _redact_base64(body: dict[str, Any]) -> dict[str, Any]:
    """Replace reference base64 blobs with <base64 NNKB> for safe stdout printing."""

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: (  # pyright: ignore[reportUnknownVariableType]
                    f"<base64 {len(v) * 3 // 4 // 1024}KB>"
                    if k in ("audio_data", "image_data") and isinstance(v, str)
                    else walk(v)
                )
                for k, v in node.items()  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
            }
        if isinstance(node, list):
            return [walk(x) for x in node]  # pyright: ignore[reportUnknownVariableType]
        return node

    return walk(body)


@click.command("create")
@click.option("-p", "--prompt", "text_prompt", default=None, help="prompt / text (max 2048 chars)")
@click.option(
    "--ref",
    "refs",
    multiple=True,
    help="reference, repeatable: audio:PATH_OR_URL | voice:ID | image:PATH_OR_URL",
)
@click.option("--encoding", type=click.Choice(["mp3", "wav", "pcm", "ogg_opus"]), default="mp3")
@click.option("--sample-rate", "sample_rate", type=int, default=24000)
@click.option("--speech-rate", "speech_rate", type=int, default=None, help="[-50,100]")
@click.option("--loudness-rate", "loudness_rate", type=int, default=None, help="[-50,100]")
@click.option("--pitch", "pitch_rate", type=int, default=None, help="[-12,12]")
@click.option("--watermark", is_flag=True, default=False, help="add AIGC rhythm watermark")
@click.option(
    "--from-json",
    "from_json",
    type=click.Path(exists=True),
    default=None,
    help="load base request body from JSON; other flags still override",
)
@click.option("--out", default=None, help="output audio path")
@click.option("--timeout", type=float, default=120.0)
@click.pass_context
def create(
    ctx: click.Context,
    text_prompt: str | None,
    refs: tuple[str, ...],
    encoding: str,
    sample_rate: int,
    speech_rate: int | None,
    loudness_rate: int | None,
    pitch_rate: int | None,
    watermark: bool,
    from_json: str | None,
    out: str | None,
    timeout: float,
) -> None:
    """Creative audio generation (seed-audio-1.0): prompt + reference audio/image, <=120s."""
    g = ctx.obj

    cfg = load(_config_path())
    profile_name = resolve_profile(cli=g.get("profile"), env=dict(os.environ), config=cfg)
    profile = cfg.profiles[profile_name]

    references = [parse_ref(a) for a in refs]
    params = CreateParams(
        encoding=encoding,
        sample_rate=sample_rate,
        speech_rate=speech_rate,
        loudness_rate=loudness_rate,
        pitch_rate=pitch_rate,
        watermark=watermark,
    )

    base_body: dict[str, Any] = {}
    if from_json:
        base_body = json.loads(Path(from_json).read_text())
    built = build_create_body(text_prompt=text_prompt or "", refs=references, params=params)
    body: dict[str, Any] = {**base_body, **built}

    if g.get("dry_run"):
        endpoint = (g.get("endpoint") or profile.endpoint).rstrip("/")
        emit(
            ctx,
            Success(
                data={
                    "would_call": f"POST {endpoint}/api/v3/tts/create",
                    "request": _redact_base64(body),
                }
            ),
        )
        return

    auth = resolve_auth(
        cli_api_key=g.get("api_key"),
        cli_endpoint=g.get("endpoint"),
        cli_resource_id=g.get("resource_id"),
        env=dict(os.environ),
        profile_api_key=profile.api_key,
        profile_endpoint=profile.endpoint,
        profile_resource_id=profile.resource_id,
    )

    request_id = str(uuid.uuid4())
    ext = ext_for(encoding)
    out_path = resolve_out_path(out=out, stem=make_stem(request_id, int(time.time())), ext=ext)

    result = _create_mod.create_audio(
        auth=auth, request_id=request_id, body=body, out_path=out_path, timeout=timeout
    )

    data: dict[str, Any] = {
        "audio_path": str(result.audio_path),
        "bytes": result.audio_bytes,
        "encoding": encoding,
        "sample_rate": sample_rate,
        "references": len(references),
        "request_id": request_id,
    }
    if result.original_duration is not None:
        data["original_duration"] = result.original_duration
    if result.duration is not None:
        data["duration"] = result.duration
    if result.url is not None:
        data["url"] = result.url
    emit(ctx, Success(data=data))
