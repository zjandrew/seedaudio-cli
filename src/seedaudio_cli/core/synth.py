# src/seedaudio_cli/core/synth.py
"""Seed TTS 3.0 unidirectional streaming: POST, JSONL events back."""

from __future__ import annotations

import base64
import io
import json
import wave
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import httpx

from seedaudio_cli.core.client import TTS_KEY_CONSOLE, Auth
from seedaudio_cli.core.http import with_connect_retry
from seedaudio_cli.core.request import looks_like_legacy_voice
from seedaudio_cli.framework.errors import CliError

# Type of the injectable streaming seam (overridden in tests).
StreamFn = Callable[..., Iterator[dict[str, Any]]]

# PCM from Seed TTS 3.0 is 16-bit signed little-endian, mono (verified live).
PCM_SAMPLE_WIDTH = 2
PCM_CHANNELS = 1


@dataclass
class SynthResult:
    audio_path: Path
    audio_bytes: int
    words: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    session_id: str | None = None


def _parse_error_body(text: str) -> dict[str, Any]:
    """Pull the error object out of a 3.0 error body.

    Shapes seen: {"event":"error","error":{type,code,message,param,request_id,log_id}}
    and (voice-management APIs) {"code":45000010,"message":"..."}."""
    try:
        payload: Any = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return {"message": text[:500]} if text else {}
    if not isinstance(payload, dict):
        return {}
    obj = cast("dict[str, Any]", payload)
    err = obj.get("error")
    if isinstance(err, dict):
        return cast("dict[str, Any]", err)
    return {k: obj[k] for k in ("code", "message") if k in obj}


def _hint(status: int | None, err: dict[str, Any], voice: str) -> str | None:
    message = str(err.get("message") or "").lower()
    kind = str(err.get("type") or "")
    if status == 401 or kind == "authentication_error" or "api-key" in message:
        return (
            "Seed TTS 3.0 needs an API key from the Doubao speech console "
            f"({TTS_KEY_CONSOLE}); old openspeech keys and Ark keys are rejected. "
            "set it with: seedaudio-cli config set api_key"
        )
    # A 2.0 voice on 3.0 → 403 "resource ID is mismatched with speaker related resource".
    speaker_problem = "speaker" in message or "voice" in message or status in (403, 404)
    if speaker_problem and (looks_like_legacy_voice(voice) or "mismatch" in message):
        return (
            f"{voice!r} is not usable as a Seed TTS 3.0 voice. 3.0 only accepts 3.0 voices "
            "(multi_{female|male}_*_v3_uranus_bigtts, e.g. multi_female_tuanzi_v3_uranus_bigtts); "
            "list them with: seedaudio-cli voices"
        )
    return None


def tts_error(*, status: int | None, err: dict[str, Any], voice: str) -> CliError:
    msg = err.get("message") or err.get("code") or "unknown error"
    prefix = f"TTS request failed: HTTP {status}" if status is not None else "TTS stream error"
    details: dict[str, Any] = {"error": err}
    if status is not None:
        details["status"] = status
    if hint := _hint(status, err, voice):
        details["hint"] = hint
    return CliError("API_ERROR", f"{prefix}: {msg}", details=details)


def _stream_chunks(
    *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> Iterator[dict[str, Any]]:
    """POST to the streaming endpoint and yield each JSONL event."""
    with httpx.Client(timeout=timeout) as client:
        request = client.build_request("POST", url, json=body, headers=headers)
        response = with_connect_retry(lambda: client.send(request, stream=True))
        try:
            if response.status_code != 200:
                text = response.read().decode("utf-8", "replace")
                yield {
                    "event": "http_error",
                    "status": response.status_code,
                    "error": _parse_error_body(text),
                }
                return
            for line in response.iter_lines():
                line = line.strip()
                if line:
                    yield json.loads(line)
        finally:
            response.close()


def pcm_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(PCM_CHANNELS)
        w.setsampwidth(PCM_SAMPLE_WIDTH)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def synthesize(
    *,
    auth: Auth,
    voice: str,
    request_id: str,
    body: dict[str, Any],
    out_path: Path,
    wav_sample_rate: int | None = None,
    timeout: float = 60.0,
    stream: StreamFn | None = None,
) -> SynthResult:
    """Run one synthesis and write the audio to out_path.

    wav_sample_rate: when set, the stream is raw PCM and is wrapped as WAV."""
    headers = {"X-Api-Key": auth.api_key, "X-Request-Id": request_id}
    stream_fn = stream or _stream_chunks

    audio = bytearray()
    words: list[dict[str, Any]] = []
    session_id: str | None = None

    for ev in stream_fn(url=auth.tts_url(voice), headers=headers, body=body, timeout=timeout):
        event = ev.get("event")
        if event == "audio":
            if chunk := ev.get("audio"):
                audio.extend(base64.b64decode(chunk))
        elif event == "alignment":
            chunk_words: Any = ev.get("words")
            if isinstance(chunk_words, list):
                words.extend(cast("list[dict[str, Any]]", chunk_words))
        elif event == "ready":
            session_id = ev.get("session_id")
        elif event == "http_error":
            raise tts_error(status=ev.get("status"), err=ev.get("error") or {}, voice=voice)
        elif event == "error":
            err: Any = ev.get("error")
            raise tts_error(
                status=None,
                err=cast("dict[str, Any]", err) if isinstance(err, dict) else {},
                voice=voice,
            )

    if not audio:
        raise CliError("API_ERROR", "TTS returned no audio (stream ended without audio events)")

    data = pcm_to_wav(bytes(audio), wav_sample_rate) if wav_sample_rate else bytes(audio)
    tmp = out_path.with_suffix(out_path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(out_path)
    return SynthResult(
        audio_path=out_path, audio_bytes=len(data), words=words, session_id=session_id
    )
