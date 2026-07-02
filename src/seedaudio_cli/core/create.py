# src/seedaudio_cli/core/create.py
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from seedaudio_cli.core.client import CREATE_PATH, Auth
from seedaudio_cli.framework.errors import CliError

# The openspeech /tts/create endpoint expects the short model name `seed-audio-1.0`
# (it maps to resource volc.service_type.10074); the Ark API id `doubao-seed-audio-1-0`
# is a different system and the openspeech endpoint can't convert it.
MODEL = "seed-audio-1.0"
MAX_TEXT_PROMPT = 2048
MAX_REF_BYTES = 10 * 1024 * 1024  # 10 MB per reference file
MAX_AUDIO_REFS = 3
ENCODINGS = {"mp3", "wav", "pcm", "ogg_opus"}
SAMPLE_RATES = {8000, 16000, 24000, 32000, 44100, 48000}
AUDIO_REF_EXTS = {"wav", "mp3", "pcm", "ogg", "ogg_opus"}
IMAGE_REF_EXTS = {"jpeg", "jpg", "png", "webp"}
REF_KINDS = {"audio", "voice", "image"}
_URL_PREFIXES = ("http://", "https://")


@dataclass
class Reference:
    kind: str  # audio | voice | image
    value: str
    is_url: bool


@dataclass
class CreateParams:
    encoding: str = "mp3"
    sample_rate: int = 24000
    speech_rate: int | None = None
    loudness_rate: int | None = None
    pitch_rate: int | None = None
    watermark: bool = False


@dataclass
class CreateResult:
    audio_path: Path
    audio_bytes: int
    original_duration: float | None = None
    duration: float | None = None
    url: str | None = None


def parse_ref(arg: str) -> Reference:
    """Parse a `--ref kind:value` argument (kind ∈ audio|voice|image)."""
    kind, sep, value = arg.partition(":")
    if not sep or kind not in REF_KINDS or not value:
        raise CliError(
            "INVALID_INPUT",
            f"--ref must be 'audio:PATH_OR_URL' / 'voice:ID' / 'image:PATH_OR_URL'; got {arg!r}",
        )
    return Reference(kind=kind, value=value, is_url=value.startswith(_URL_PREFIXES))


def _check_range(name: str, value: int | None, lo: int, hi: int) -> None:
    if value is not None and not (lo <= value <= hi):
        raise CliError("INVALID_INPUT", f"{name} must be in [{lo}, {hi}]; got {value}")


def _encode_file(value: str, *, allowed_exts: set[str], label: str) -> str:
    path = Path(value).expanduser()
    if not path.is_file():
        raise CliError("IO_ERROR", f"{label} not found: {value}")
    ext = path.suffix.lstrip(".").lower()
    if ext not in allowed_exts:
        raise CliError(
            "INVALID_INPUT",
            f"unsupported {label} format .{ext}; allowed: {sorted(allowed_exts)}",
        )
    size = path.stat().st_size
    if size > MAX_REF_BYTES:
        raise CliError(
            "INVALID_INPUT",
            f"{label} {path.name} is {size / 1024 / 1024:.1f} MB; limit is 10 MB",
        )
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _ref_item(ref: Reference) -> dict[str, Any]:
    if ref.kind == "voice":
        return {"speaker": ref.value}
    if ref.kind == "audio":
        if ref.is_url:
            return {"audio_url": ref.value}
        return {"audio_data": _encode_file(ref.value, allowed_exts=AUDIO_REF_EXTS, label="audio")}
    # image
    if ref.is_url:
        return {"image_url": ref.value}
    return {"image_data": _encode_file(ref.value, allowed_exts=IMAGE_REF_EXTS, label="image")}


def build_create_body(
    *, text_prompt: str, refs: list[Reference], params: CreateParams
) -> dict[str, Any]:
    """Build the /tts/create request body. Raises INVALID_INPUT on bad input."""
    if not text_prompt:
        raise CliError("INVALID_INPUT", "no prompt: pass -p/--prompt TEXT")
    if len(text_prompt) > MAX_TEXT_PROMPT:
        raise CliError(
            "INVALID_INPUT",
            f"--prompt is {len(text_prompt)} chars; max is {MAX_TEXT_PROMPT}",
        )
    if params.encoding not in ENCODINGS:
        raise CliError("INVALID_INPUT", f"--encoding must be one of {sorted(ENCODINGS)}")
    if params.sample_rate not in SAMPLE_RATES:
        raise CliError("INVALID_INPUT", f"--sample-rate must be one of {sorted(SAMPLE_RATES)}")
    _check_range("--speech-rate", params.speech_rate, -50, 100)
    _check_range("--loudness-rate", params.loudness_rate, -50, 100)
    _check_range("--pitch", params.pitch_rate, -12, 12)

    images = [r for r in refs if r.kind == "image"]
    audios = [r for r in refs if r.kind in ("audio", "voice")]
    if images and audios:
        raise CliError(
            "INVALID_INPUT", "image references cannot be mixed with audio/voice references"
        )
    if len(images) > 1:
        raise CliError("INVALID_INPUT", "at most 1 image reference")
    if len(audios) > MAX_AUDIO_REFS:
        raise CliError("INVALID_INPUT", f"at most {MAX_AUDIO_REFS} audio/voice references")

    audio_config: dict[str, Any] = {
        "format": params.encoding,
        "sample_rate": params.sample_rate,
    }
    if params.speech_rate is not None:
        audio_config["speech_rate"] = params.speech_rate
    if params.loudness_rate is not None:
        audio_config["loudness_rate"] = params.loudness_rate
    if params.pitch_rate is not None:
        audio_config["pitch_rate"] = params.pitch_rate

    body: dict[str, Any] = {
        "model": MODEL,
        "text_prompt": text_prompt,
        "audio_config": audio_config,
    }
    if refs:
        body["references"] = [_ref_item(r) for r in refs]
    if params.watermark:
        body["watermark"] = {"aigc_watermark": True}
    return body


def _post_create(
    *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    r = httpx.post(url, json=body, headers=headers, timeout=timeout)
    if r.status_code != 200:
        raise CliError(
            "API_ERROR",
            f"create request failed: HTTP {r.status_code}",
            details={"status": r.status_code, "body": r.text[:2000]},
        )
    return r.json()  # type: ignore[no-any-return]


def create_audio(
    *,
    auth: Auth,
    request_id: str,
    body: dict[str, Any],
    out_path: Path,
    timeout: float = 120.0,
    post: Any = None,
) -> CreateResult:
    headers = {"X-Api-Key": auth.api_key, "X-Api-Request-Id": request_id}
    url = auth.endpoint.rstrip("/") + CREATE_PATH
    post_fn = post or _post_create
    resp = post_fn(url=url, headers=headers, body=body, timeout=timeout)

    audio_b64 = resp.get("audio")
    if not audio_b64:
        raise CliError(
            "API_ERROR",
            f"create returned no audio: {resp.get('message') or resp.get('code') or 'empty'}",
            details={"code": resp.get("code"), "message": resp.get("message")},
        )
    data = base64.b64decode(audio_b64)
    tmp = out_path.with_suffix(out_path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(out_path)
    return CreateResult(
        audio_path=out_path,
        audio_bytes=len(data),
        original_duration=resp.get("original_duration"),
        duration=resp.get("duration"),
        url=resp.get("url"),
    )
