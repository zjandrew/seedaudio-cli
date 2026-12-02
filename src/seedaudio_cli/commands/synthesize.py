# src/seedaudio_cli/commands/synthesize.py
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import click

import seedaudio_cli.core.synth as _synth_mod
from seedaudio_cli.__main__ import emit
from seedaudio_cli.core.client import resolve_auth, resolve_endpoint, tts_url
from seedaudio_cli.core.config import load, resolve_profile
from seedaudio_cli.core.naming import make_stem, resolve_out_path
from seedaudio_cli.core.request import (
    ENCODINGS,
    RequestParams,
    build_tts_body,
    deep_merge,
    effective_sample_rate,
    ext_for,
)
from seedaudio_cli.framework.envelope import Success
from seedaudio_cli.framework.errors import CliError


def _config_path() -> Path:
    # Lazy import so tmp_config fixture's monkeypatch on DEFAULT_CONFIG_PATH wins.
    from seedaudio_cli.core.config import DEFAULT_CONFIG_PATH

    return DEFAULT_CONFIG_PATH


def _read_text(prompt_text: str | None, text_file: str | None) -> str:
    if text_file:
        return Path(text_file).expanduser().read_text(encoding="utf-8")
    return prompt_text or ""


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


@click.command("synthesize")
@click.option(
    "-p", "--text", "prompt_text", default=None, help="text to synthesize (inline [tags] ok)"
)
@click.option("--text-file", "text_file", type=click.Path(exists=True), default=None)
@click.option("--voice", "--speaker", "voice", default=None, help="Seed TTS 3.0 voice id")
@click.option("-m", "--model", default=None, help="model_id (default doubao-seed-tts-3.0)")
@click.option("--ssml", is_flag=True, default=False, help="treat text as SSML markup")
@click.option(
    "--encoding",
    type=click.Choice(list(ENCODINGS)),
    default="mp3",
    help="mp3 | wav | pcm | ogg_opus (wav = pcm + local RIFF header)",
)
@click.option("--sample-rate", "sample_rate", type=int, default=None, help="Hz (default 24000)")
@click.option(
    "--bit-rate", "bit_rate", type=int, default=None, help="64000 | 160000 (mp3/ogg_opus)"
)
@click.option("--speed", type=float, default=None, help="speech speed multiplier [0.5, 2.0]")
@click.option("--volume", type=float, default=None, help="volume multiplier [0.5, 2.0]")
@click.option("--pitch", type=int, default=None, help="pitch shift in semitones [-12, 12]")
@click.option("--instruct", "instruct", multiple=True, help="expression instruction, repeatable")
@click.option("--language", default=None, help="language_code, e.g. zh / en / zh-CN-x-sichuan")
@click.option("--dialect-boost", "dialect_boost", is_flag=True, default=False)
@click.option("--similarity-boost", "similarity_boost", is_flag=True, default=False)
@click.option(
    "--pronounce",
    "pronounce",
    multiple=True,
    help="WORD/(pin1)(yin1) or WORD/REPLACEMENT, repeatable",
)
@click.option("--markdown", is_flag=True, default=False, help="enable_markdown_filter")
@click.option("--silence-ms", "silence_ms", type=int, default=None, help="trailing silence, ms")
@click.option("--subtitle", "subtitle", is_flag=True, default=False, help="request word timestamps")
@click.option("--out", default=None, help="output audio path (trailing / treats as dir)")
@click.option("--out-subtitle", "out_subtitle", default=None, help="word-timestamps json path")
@click.option(
    "--from-json",
    "from_json",
    type=click.Path(exists=True),
    default=None,
    help="load a base 3.0 request body from JSON; flags are merged on top",
)
@click.option("--timeout", type=float, default=60.0)
@click.pass_context
def synthesize(
    ctx: click.Context,
    prompt_text: str | None,
    text_file: str | None,
    voice: str | None,
    model: str | None,
    ssml: bool,
    encoding: str,
    sample_rate: int | None,
    bit_rate: int | None,
    speed: float | None,
    volume: float | None,
    pitch: int | None,
    instruct: tuple[str, ...],
    language: str | None,
    dialect_boost: bool,
    similarity_boost: bool,
    pronounce: tuple[str, ...],
    markdown: bool,
    silence_ms: int | None,
    subtitle: bool,
    out: str | None,
    out_subtitle: str | None,
    from_json: str | None,
    timeout: float,
) -> None:
    """Synthesize speech from text (Seed TTS 3.0)."""
    g = ctx.obj
    env = dict(os.environ)

    cfg = load(_config_path())
    profile_name = resolve_profile(cli=g.get("profile"), env=env, config=cfg)
    profile = cfg.profiles[profile_name]

    base_body = _load_base_body(from_json)
    text = _read_text(prompt_text, text_file)
    chosen_voice = voice or profile.default_voice
    chosen_model = model or base_body.get("model_id") or profile.default_model

    params = RequestParams(
        voice=chosen_voice,
        model=chosen_model,
        ssml=ssml,
        encoding=encoding,
        sample_rate=sample_rate,
        bit_rate=bit_rate,
        speed=speed,
        volume=volume,
        pitch=pitch,
        instructions=list(instruct),
        language=language,
        dialect_boost=dialect_boost,
        similarity_boost=similarity_boost,
        pronounce=list(pronounce),
        markdown=markdown,
        subtitle=subtitle,
        silence_ms=silence_ms,
    )
    body = deep_merge(base_body, build_tts_body(text=text, params=params))
    assert chosen_voice  # build_tts_body validated it
    rate = effective_sample_rate(params)

    if g.get("dry_run"):
        endpoint = resolve_endpoint(cli=g.get("endpoint"), env=env, profile=profile.endpoint)
        data: dict[str, Any] = {
            "would_call": f"POST {tts_url(endpoint, chosen_voice)}",
            "request": body,
        }
        if encoding == "wav":
            data["note"] = "wav: requests pcm (s16le mono) and wraps a RIFF header locally"
        emit(ctx, Success(data=data))
        return

    auth = resolve_auth(
        cli_api_key=g.get("api_key"),
        cli_endpoint=g.get("endpoint"),
        env=env,
        profile_api_key=profile.api_key,
        profile_endpoint=profile.endpoint,
    )

    request_id = str(uuid.uuid4())
    out_path = resolve_out_path(
        out=out, stem=make_stem(request_id, int(time.time())), ext=ext_for(encoding)
    )

    result = _synth_mod.synthesize(
        auth=auth,
        voice=chosen_voice,
        request_id=request_id,
        body=body,
        out_path=out_path,
        wav_sample_rate=rate if encoding == "wav" else None,
        timeout=timeout,
    )

    out_data: dict[str, Any] = {
        "audio_path": str(result.audio_path),
        "bytes": result.audio_bytes,
        "voice": chosen_voice,
        "model": body.get("model_id"),
        "encoding": encoding,
        "sample_rate": rate,
        "request_id": request_id,
    }
    if result.session_id:
        out_data["session_id"] = result.session_id
    if subtitle and result.words:
        sub_path = (
            resolve_out_path(
                out=out_subtitle,
                stem=make_stem(request_id, int(time.time())),
                ext="words.json",
            )
            if out_subtitle
            else out_path.with_suffix(out_path.suffix + ".words.json")
        )
        sub_path.write_text(json.dumps(result.words, ensure_ascii=False, indent=2))
        out_data["subtitle_path"] = str(sub_path)

    emit(ctx, Success(data=out_data))
