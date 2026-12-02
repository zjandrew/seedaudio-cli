# src/seedaudio_cli/core/request.py
"""Seed TTS 3.0 request body (unidirectional HTTP streaming)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, cast

from seedaudio_cli.framework.errors import CliError

DEFAULT_MODEL = "doubao-seed-tts-3.0"
MAX_TEXT_CHARS = 10000

# CLI encodings. The API itself only emits mp3 / pcm / ogg_opus; `wav` is served
# by requesting pcm (s16le mono) and adding a RIFF header locally.
ENCODINGS = ("mp3", "wav", "pcm", "ogg_opus")
ENCODING_EXT = {"mp3": "mp3", "wav": "wav", "pcm": "pcm", "ogg_opus": "ogg"}
SAMPLE_RATES = {8000, 16000, 22050, 24000, 32000, 44100, 48000}
BIT_RATES = {64000, 160000}
DEFAULT_ENCODING = "mp3"
DEFAULT_SAMPLE_RATE = 24000
OGG_OPUS_SAMPLE_RATE = 48000  # ogg_opus is fixed at 48 kHz


@dataclass
class RequestParams:
    voice: str | None = None
    model: str | None = None
    ssml: bool = False
    encoding: str = DEFAULT_ENCODING
    sample_rate: int | None = None
    bit_rate: int | None = None
    speed: float | None = None
    volume: float | None = None
    pitch: int | None = None
    instructions: list[str] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    language: str | None = None
    dialect_boost: bool = False
    similarity_boost: bool = False
    pronounce: list[str] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    markdown: bool = False
    subtitle: bool = False
    silence_ms: int | None = None


def ext_for(encoding: str) -> str:
    return ENCODING_EXT.get(encoding, encoding)


def wire_format(encoding: str) -> str:
    """The output_format.format actually sent to the API."""
    return "pcm" if encoding == "wav" else encoding


def effective_sample_rate(params: RequestParams) -> int:
    if params.sample_rate is not None:
        return params.sample_rate
    return OGG_OPUS_SAMPLE_RATE if params.encoding == "ogg_opus" else DEFAULT_SAMPLE_RATE


def _check_range(name: str, value: float | None, lo: float, hi: float) -> None:
    if value is not None and not (lo <= value <= hi):
        raise CliError("INVALID_INPUT", f"{name} must be in [{lo}, {hi}]; got {value}")


def _validate(text: str, params: RequestParams) -> None:
    if not text:
        raise CliError("INVALID_INPUT", "no text: pass -p/--text TEXT (or --text-file PATH)")
    if len(text) > MAX_TEXT_CHARS:
        raise CliError(
            "INVALID_INPUT",
            f"text is {len(text)} chars; Seed TTS 3.0 accepts at most {MAX_TEXT_CHARS} per request",
        )
    if not params.voice:
        raise CliError(
            "INVALID_INPUT",
            "no voice: pass --voice ID, set a profile default_voice, "
            "or discover ids with: seedaudio-cli voices",
        )
    if params.encoding not in ENCODINGS:
        raise CliError(
            "INVALID_INPUT", f"--encoding must be one of {list(ENCODINGS)}; got {params.encoding!r}"
        )
    rate = effective_sample_rate(params)
    if rate not in SAMPLE_RATES:
        raise CliError(
            "INVALID_INPUT", f"--sample-rate must be one of {sorted(SAMPLE_RATES)}; got {rate}"
        )
    if params.encoding == "ogg_opus" and rate != OGG_OPUS_SAMPLE_RATE:
        raise CliError("INVALID_INPUT", "ogg_opus output is fixed at --sample-rate 48000")
    if params.bit_rate is not None:
        if params.encoding not in ("mp3", "ogg_opus"):
            raise CliError("INVALID_INPUT", "--bit-rate only applies to --encoding mp3 / ogg_opus")
        if params.bit_rate not in BIT_RATES:
            raise CliError(
                "INVALID_INPUT",
                f"--bit-rate must be one of {sorted(BIT_RATES)}; got {params.bit_rate}",
            )
        if params.encoding == "mp3" and rate == 8000 and params.bit_rate != 64000:
            raise CliError("INVALID_INPUT", "mp3 at 8000 Hz only supports --bit-rate 64000")
    _check_range("--speed", params.speed, 0.5, 2.0)
    _check_range("--volume", params.volume, 0.5, 2.0)
    _check_range("--pitch", params.pitch, -12, 12)
    _check_range("--silence-ms", params.silence_ms, 0, 30000)
    for rule in params.pronounce:
        word, sep, target = rule.partition("/")
        if not sep or not word.strip() or not target.strip():
            raise CliError(
                "INVALID_INPUT",
                f"--pronounce expects WORD/(pin1)(yin1) or WORD/REPLACEMENT; got {rule!r}",
            )
    if any(not s.strip() for s in params.instructions):
        raise CliError("INVALID_INPUT", "--instruct must not be empty")


def build_tts_body(*, text: str, params: RequestParams) -> dict[str, Any]:
    """Build the Seed TTS 3.0 request body (the voice goes in the URL, not here).

    Raises INVALID_INPUT on bad flags."""
    _validate(text, params)

    output_format: dict[str, Any] = {
        "format": wire_format(params.encoding),
        "sample_rate": effective_sample_rate(params),
    }
    if params.bit_rate is not None:
        output_format["bit_rate"] = params.bit_rate

    body: dict[str, Any] = {"model_id": params.model or DEFAULT_MODEL}
    body["ssml" if params.ssml else "text"] = text
    if params.language:
        body["language_code"] = params.language
    body["output_format"] = output_format

    voice_settings: dict[str, Any] = {}
    if params.speed is not None:
        voice_settings["speed"] = params.speed
    if params.volume is not None:
        voice_settings["volume"] = params.volume
    if params.pitch is not None:
        voice_settings["pitch"] = params.pitch
    if params.instructions:
        voice_settings["instructions"] = list(params.instructions)
    if params.dialect_boost:
        voice_settings["dialect_boost"] = True
    if params.similarity_boost:
        voice_settings["similarity_boost"] = True
    if voice_settings:
        body["voice_settings"] = voice_settings

    if params.pronounce:
        body["pronunciation_dictionary"] = {"tone": list(params.pronounce)}
    if params.subtitle:
        body["enable_subtitle"] = True
    if params.markdown:
        body["enable_markdown_filter"] = True
    if params.silence_ms is not None:
        body["silence_duration"] = params.silence_ms
    return body


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge override into a copy of base (override wins on leaves)."""
    out: dict[str, Any] = dict(base)
    for key, value in override.items():
        current = out.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            out[key] = deep_merge(cast("dict[str, Any]", current), cast("dict[str, Any]", value))
        else:
            out[key] = value
    return out


def looks_like_legacy_voice(voice: str) -> bool:
    """2.0/1.0 preset ids (e.g. zh_female_vv_uranus_bigtts, BV001_streaming) lack `_v3_`."""
    v = voice.lower()
    if v.startswith(("s_", "icl_")):
        return False  # cloned voice: can't tell from the id
    return "_v3_" not in v and (v.endswith(("_bigtts", "_streaming", "_tob")) or v.startswith("bv"))
