# src/seedaudio_cli/core/create.py
"""Seed Audio 1.5 (Volcengine Ark Content Generation API).

Synchronous: POST /api/v3/contents/generations returns download URLs (valid
24h, max 100 downloads) — never base64 audio — so results are downloaded here."""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import httpx

from seedaudio_cli.core.client import ARK_KEY_CONSOLE, ArkAuth
from seedaudio_cli.core.http import with_connect_retry
from seedaudio_cli.framework.errors import CliError

MODEL = "doubao-seed-audio-1-5-261128"
MAX_PROMPT_CHARS = 10000
MAX_AUDIO_REFS = 6  # audio clips + voice ids share this quota
MAX_AUDIO_REF_BYTES = 15 * 1024 * 1024
MAX_IMAGE_REF_BYTES = 10 * 1024 * 1024
OUTPUT_FORMATS = ("mp3", "wav", "pcm", "ogg_opus")
SAMPLE_RATES = {8000, 16000, 24000, 32000, 44100, 48000}
SUBTITLE_FORMATS = ("srt", "jsonl")
AUDIO_REF_EXTS = {"wav", "mp3"}
# file extension → data-URI image subtype (lowercase, per the API docs)
IMAGE_REF_TYPES = {
    "jpg": "jpeg",
    "jpeg": "jpeg",
    "png": "png",
    "webp": "webp",
    "bmp": "bmp",
    "tif": "tiff",
    "tiff": "tiff",
    "gif": "gif",
    "heic": "heic",
    "heif": "heif",
}
REF_KINDS = ("audio", "voice", "image", "video")
_URL_PREFIXES = ("http://", "https://")
_VIDEO_URL_PREFIXES = ("http://", "https://", "tos://")
_ROLE = {
    "audio": "reference_audio",
    "voice": "reference_audio",
    "image": "reference_image",
    "video": "reference_video",
}

PostFn = Callable[..., dict[str, Any]]
DownloadFn = Callable[..., int]


@dataclass
class Reference:
    kind: str  # audio | voice | image | video
    value: str
    is_url: bool


@dataclass
class CreateParams:
    model: str = MODEL
    output_format: str = "mp3"
    sample_rate: int | None = None  # None → server default (44100)
    speech_rate: int | None = None
    loudness_rate: int | None = None
    pitch_rate: int | None = None
    subtitle: str | None = None  # srt | jsonl
    watermark: bool = False


@dataclass
class CreateResult:
    audio_path: Path
    audio_bytes: int
    url: str
    extra_audio_paths: list[Path] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    subtitle_paths: list[Path] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    response_id: str | None = None
    model: str | None = None
    duration_ms: int | None = None
    final_duration_ms: int | None = None


def parse_ref(arg: str) -> Reference:
    """Parse a `--ref kind:value` argument (kind ∈ audio|voice|image|video)."""
    kind, sep, value = arg.partition(":")
    if not sep or kind not in REF_KINDS or not value:
        raise CliError(
            "INVALID_INPUT",
            "--ref must be 'audio:PATH_OR_URL' / 'voice:ID' / 'image:PATH_OR_URL' / "
            f"'video:URL'; got {arg!r}",
        )
    prefixes = _VIDEO_URL_PREFIXES if kind == "video" else _URL_PREFIXES
    return Reference(kind=kind, value=value, is_url=value.startswith(prefixes))


def voice_url(voice_id: str) -> str:
    """voice:ID → speaker://ID (preset voice) or file://ID (Ark voice file, id `file-...`)."""
    if voice_id.startswith(("speaker://", "file://")):
        return voice_id
    if voice_id.startswith("file-"):
        return f"file://{voice_id}"
    return f"speaker://{voice_id}"


def _check_range(name: str, value: int | None, lo: int, hi: int) -> None:
    if value is not None and not (lo <= value <= hi):
        raise CliError("INVALID_INPUT", f"{name} must be in [{lo}, {hi}]; got {value}")


def _data_uri(value: str, *, kind: str) -> str:
    path = Path(value).expanduser()
    if not path.is_file():
        raise CliError("IO_ERROR", f"{kind} reference not found: {value}")
    ext = path.suffix.lstrip(".").lower()
    size = path.stat().st_size
    if kind == "audio":
        if ext not in AUDIO_REF_EXTS:
            raise CliError(
                "INVALID_INPUT",
                f"unsupported audio reference .{ext}; "
                f"Seed Audio 1.5 accepts {sorted(AUDIO_REF_EXTS)}",
            )
        limit, mime = MAX_AUDIO_REF_BYTES, f"audio/{ext}"
    else:
        if ext not in IMAGE_REF_TYPES:
            raise CliError(
                "INVALID_INPUT",
                f"unsupported image reference .{ext}; allowed: {sorted(IMAGE_REF_TYPES)}",
            )
        limit, mime = MAX_IMAGE_REF_BYTES, f"image/{IMAGE_REF_TYPES[ext]}"
    if size > limit:
        raise CliError(
            "INVALID_INPUT",
            f"{kind} reference {path.name} is {size / 1024 / 1024:.1f} MB; "
            f"limit is {limit // 1024 // 1024} MB",
        )
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _content_item(ref: Reference) -> dict[str, Any]:
    if ref.kind == "voice":
        url = voice_url(ref.value)
    elif ref.kind == "video":
        if not ref.is_url:
            raise CliError(
                "INVALID_INPUT",
                f"video references must be an http(s):// or tos:// URL; got {ref.value!r}",
            )
        url = ref.value
    else:
        url = ref.value if ref.is_url else _data_uri(ref.value, kind=ref.kind)
    item_type = "audio_url" if ref.kind in ("audio", "voice") else f"{ref.kind}_url"
    return {"type": item_type, "role": _ROLE[ref.kind], item_type: {"url": url}}


def build_create_body(
    *, prompt: str, refs: list[Reference], params: CreateParams
) -> dict[str, Any]:
    """Build the Seed Audio 1.5 request body. Raises INVALID_INPUT on bad input."""
    if not prompt:
        raise CliError("INVALID_INPUT", "no prompt: pass -p/--prompt TEXT")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise CliError(
            "INVALID_INPUT", f"--prompt is {len(prompt)} chars; max is {MAX_PROMPT_CHARS}"
        )
    if params.output_format not in OUTPUT_FORMATS:
        raise CliError("INVALID_INPUT", f"--encoding must be one of {list(OUTPUT_FORMATS)}")
    if params.sample_rate is not None:
        if params.sample_rate not in SAMPLE_RATES:
            raise CliError("INVALID_INPUT", f"--sample-rate must be one of {sorted(SAMPLE_RATES)}")
        if params.output_format == "ogg_opus" and params.sample_rate != 48000:
            raise CliError("INVALID_INPUT", "ogg_opus output only supports --sample-rate 48000")
    if params.subtitle is not None and params.subtitle not in SUBTITLE_FORMATS:
        raise CliError("INVALID_INPUT", f"--subtitle must be one of {list(SUBTITLE_FORMATS)}")
    _check_range("--speech-rate", params.speech_rate, -50, 100)
    _check_range("--loudness-rate", params.loudness_rate, -50, 100)
    _check_range("--pitch", params.pitch_rate, -12, 12)

    images = [r for r in refs if r.kind == "image"]
    videos = [r for r in refs if r.kind == "video"]
    audios = [r for r in refs if r.kind in ("audio", "voice")]
    if images and (audios or videos):
        raise CliError(
            "INVALID_INPUT",
            "an image reference cannot be combined with audio/voice/video references",
        )
    if len(images) > 1:
        raise CliError("INVALID_INPUT", "at most 1 image reference")
    if len(videos) > 1:
        raise CliError("INVALID_INPUT", "at most 1 video reference")
    if len(audios) > MAX_AUDIO_REFS:
        raise CliError(
            "INVALID_INPUT",
            f"at most {MAX_AUDIO_REFS} audio/voice references (they share one quota); "
            f"got {len(audios)}",
        )

    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    content.extend(_content_item(r) for r in refs)

    body: dict[str, Any] = {
        "model": params.model or MODEL,
        "content": content,
        "output_format": params.output_format,
    }
    audio_config: dict[str, Any] = {}
    if params.sample_rate is not None:
        audio_config["sample_rate"] = params.sample_rate
    if params.speech_rate is not None:
        audio_config["speech_rate"] = params.speech_rate
    if params.loudness_rate is not None:
        audio_config["loudness_rate"] = params.loudness_rate
    if params.pitch_rate is not None:
        audio_config["pitch_rate"] = params.pitch_rate
    if audio_config:
        body["audio_config"] = audio_config
    if params.subtitle:
        body["include"] = [f"subtitles.{params.subtitle}"]
    if params.watermark:
        body["watermark"] = True
    return body


def _ark_hint(status: int, err: dict[str, Any]) -> str | None:
    code = str(err.get("code") or "")
    message = str(err.get("message") or "")
    if "IP whitelist" in message:
        return (
            "this Ark API key has an IP whitelist and the clientIP in the message is not on it: "
            "add that IP to the key's whitelist, or reach ark.cn-beijing.volces.com through the "
            "whitelisted network"
        )
    if status == 401 or code == "AuthenticationError":
        return (
            "create needs an Ark API key (Seed Audio 1.5 on Volcengine Ark), not the TTS key. "
            f"create one at {ARK_KEY_CONSOLE} and run: seedaudio-cli config set ark_api_key"
        )
    if code == "SpeechContentNotSpecifiedByPrompt":
        return (
            "Seed Audio 1.5 needs the exact words to be spoken written in the prompt, "
            "e.g. 用温柔的女声说：“……”. pure sound-effect prompts are rejected"
        )
    if code == "ResourceNotFound" and "audio_url" in str(err.get("param") or ""):
        return (
            "voice references must be a preset TTS voice id (sent as speaker://ID) or an Ark voice "
            "file id file-... (file://ID). cloned S_ voices from the Doubao speech console are not "
            "visible to Ark"
        )
    if code in ("ModelNotOpen", "OperationDenied.ServiceNotOpen"):
        return "enable Seed Audio 1.5 for this account in the Ark console (开通管理)"
    return None


def ark_error(status: int, text: str) -> CliError:
    err: dict[str, Any] = {}
    try:
        payload: Any = json.loads(text)
        if isinstance(payload, dict):
            maybe: Any = cast("dict[str, Any]", payload).get("error")
            if isinstance(maybe, dict):
                err = cast("dict[str, Any]", maybe)
    except (json.JSONDecodeError, ValueError):
        pass
    if not err:
        err = {"message": text[:500]}
    msg = err.get("message") or err.get("code") or "unknown error"
    details: dict[str, Any] = {"status": status, "error": err}
    if hint := _ark_hint(status, err):
        details["hint"] = hint
    return CliError("API_ERROR", f"create request failed: HTTP {status}: {msg}", details=details)


def _post_create(
    *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    r = with_connect_retry(lambda: httpx.post(url, json=body, headers=headers, timeout=timeout))
    if r.status_code != 200:
        raise ark_error(r.status_code, r.text)
    data: Any = r.json()
    if not isinstance(data, dict):
        raise CliError("API_ERROR", "create returned a non-object JSON response")
    return cast("dict[str, Any]", data)


def _download(*, url: str, out_path: Path, timeout: float) -> int:
    """Download a result URL to out_path (atomic via .part). Returns byte count."""
    r = with_connect_retry(lambda: httpx.get(url, timeout=timeout, follow_redirects=True))
    if r.status_code != 200:
        raise CliError(
            "API_ERROR",
            f"downloading the generated file failed: HTTP {r.status_code}",
            details={"status": r.status_code, "url": url},
        )
    tmp = out_path.with_suffix(out_path.suffix + ".part")
    tmp.write_bytes(r.content)
    tmp.replace(out_path)
    return len(r.content)


def _items(content: dict[str, Any], key: str) -> list[dict[str, Any]]:
    raw: Any = content.get(key)
    if not isinstance(raw, list):
        return []
    return [
        cast("dict[str, Any]", x)
        for x in cast("list[Any]", raw)
        if isinstance(x, dict) and cast("dict[str, Any]", x).get("url")
    ]


def create_audio(
    *,
    auth: ArkAuth,
    body: dict[str, Any],
    out_path: Path,
    timeout: float = 300.0,
    post: PostFn | None = None,
    download: DownloadFn | None = None,
) -> CreateResult:
    headers = {"Authorization": f"Bearer {auth.api_key}"}
    post_fn = post or _post_create
    download_fn = download or _download
    resp = post_fn(url=auth.generations_url, headers=headers, body=body, timeout=timeout)

    content_raw: Any = resp.get("content")
    content = cast("dict[str, Any]", content_raw) if isinstance(content_raw, dict) else {}
    audios = _items(content, "audios")
    if not audios:
        err: Any = resp.get("error")
        raise CliError(
            "API_ERROR",
            "create returned no audio",
            details={"error": err} if err else {"response_keys": sorted(resp)},
        )

    first_url = str(audios[0]["url"])
    nbytes = download_fn(url=first_url, out_path=out_path, timeout=timeout)
    extra: list[Path] = []
    for i, item in enumerate(audios[1:], start=2):
        p = out_path.with_name(f"{out_path.stem}-{i}{out_path.suffix}")
        download_fn(url=str(item["url"]), out_path=p, timeout=timeout)
        extra.append(p)

    subs: list[Path] = []
    for item in _items(content, "subtitles"):
        fmt = str(item.get("format") or "srt")
        p = out_path.with_suffix(f".{fmt}")
        download_fn(url=str(item["url"]), out_path=p, timeout=timeout)
        subs.append(p)

    usage_raw: Any = resp.get("usage")
    usage = cast("dict[str, Any]", usage_raw) if isinstance(usage_raw, dict) else {}
    return CreateResult(
        audio_path=out_path,
        audio_bytes=nbytes,
        url=first_url,
        extra_audio_paths=extra,
        subtitle_paths=subs,
        response_id=resp.get("id"),
        model=resp.get("model"),
        duration_ms=usage.get("duration_ms"),
        final_duration_ms=usage.get("final_duration_ms"),
    )
