# tests/unit/core/test_synth.py
from __future__ import annotations

import base64
import json
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from seedaudio_cli.core.client import Auth
from seedaudio_cli.core.synth import (
    _stream_chunks,  # pyright: ignore[reportPrivateUsage]
    pcm_to_wav,
    synthesize,
)
from seedaudio_cli.framework.errors import CliError
from tests.conftest import TTS3_VOICE, tts_events

AUTH = Auth(api_key="k", endpoint="https://h")
URL = f"https://h/api/v3/text-to-speech/{TTS3_VOICE}/streaming"


def _stream_of(chunks: list[dict[str, Any]], calls: list[dict[str, Any]] | None = None):  # type: ignore[no-untyped-def]
    def _s(
        *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> Iterator[dict[str, Any]]:
        if calls is not None:
            calls.append({"url": url, "headers": headers, "body": body})
        yield from chunks

    return _s


def _run(tmp_path: Path, chunks: list[dict[str, Any]], **kw: Any):  # type: ignore[no-untyped-def]
    return synthesize(
        auth=AUTH,
        voice=TTS3_VOICE,
        request_id="rid",
        body={"text": "hi"},
        out_path=tmp_path / "a.mp3",
        stream=_stream_of(chunks),
        **kw,
    )


def test_concatenates_audio_events_in_order(tmp_path: Path) -> None:
    calls: list[dict[str, Any]] = []
    chunks = [
        {"event": "ready", "session_id": "s1"},
        {"event": "audio", "audio": base64.b64encode(b"HELLO").decode()},
        {"event": "audio", "audio": base64.b64encode(b"WORLD").decode()},
        {"event": "final", "is_final": True, "reason": "TTS_STREAM_FINAL_REASON_CLOSED"},
    ]
    result = synthesize(
        auth=AUTH,
        voice=TTS3_VOICE,
        request_id="rid",
        body={"text": "hi"},
        out_path=tmp_path / "a.mp3",
        stream=_stream_of(chunks, calls),
    )
    assert (tmp_path / "a.mp3").read_bytes() == b"HELLOWORLD"
    assert result.audio_bytes == 10
    assert result.session_id == "s1"
    assert calls[0]["url"] == URL
    assert calls[0]["headers"] == {"X-Api-Key": "k", "X-Request-Id": "rid"}
    assert not (tmp_path / "a.mp3.part").exists()


def test_collects_alignment_words(tmp_path: Path) -> None:
    words = [{"word": "你", "startTime": 0.06, "endTime": 0.19}]
    result = _run(tmp_path, tts_events(b"X", words=words))
    assert result.words == words


def test_wraps_pcm_as_wav(tmp_path: Path) -> None:
    pcm = b"\x01\x00\x02\x00" * 100
    out = tmp_path / "a.wav"
    synthesize(
        auth=AUTH,
        voice=TTS3_VOICE,
        request_id="rid",
        body={},
        out_path=out,
        wav_sample_rate=24000,
        stream=_stream_of(tts_events(pcm)),
    )
    with wave.open(str(out), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 24000)
        assert w.readframes(w.getnframes()) == pcm


def test_pcm_to_wav_header() -> None:
    data = pcm_to_wav(b"\x00\x00" * 10, 16000)
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def test_error_event_raises_api_error(tmp_path: Path) -> None:
    chunks = [{"event": "error", "error": {"type": "validation_error", "message": "bad text"}}]
    with pytest.raises(CliError) as ei:
        _run(tmp_path, chunks)
    assert ei.value.code == "API_ERROR"
    assert "bad text" in ei.value.message


def test_no_audio_raises(tmp_path: Path) -> None:
    with pytest.raises(CliError) as ei:
        _run(tmp_path, [{"event": "final", "is_final": True}])
    assert ei.value.code == "API_ERROR"
    assert not (tmp_path / "a.mp3").exists()


def test_http_401_has_key_hint(tmp_path: Path) -> None:
    chunks = [
        {
            "event": "http_error",
            "status": 401,
            "error": {"type": "authentication_error", "message": "Invalid X-Api-Key"},
        }
    ]
    with pytest.raises(CliError) as ei:
        _run(tmp_path, chunks)
    assert ei.value.details is not None
    assert ei.value.details["status"] == 401
    assert "speech console" in ei.value.details["hint"]


def test_legacy_voice_403_has_voice_hint(tmp_path: Path) -> None:
    chunks = [
        {
            "event": "http_error",
            "status": 403,
            "error": {
                "type": "authorization_error",
                "message": "resource ID is mismatched with speaker related resource",
            },
        }
    ]
    with pytest.raises(CliError) as ei:
        synthesize(
            auth=AUTH,
            voice="zh_female_vv_uranus_bigtts",
            request_id="rid",
            body={},
            out_path=tmp_path / "a.mp3",
            stream=_stream_of(chunks),
        )
    assert ei.value.details is not None
    assert "not usable as a Seed TTS 3.0 voice" in ei.value.details["hint"]


@respx.mock
def test_stream_chunks_parses_jsonl() -> None:
    lines = [{"event": "ready", "session_id": "s"}, {"event": "audio", "audio": "QQ=="}]
    body = "\n".join(json.dumps(x) for x in lines) + "\n\n"
    seen: list[httpx.Request] = []

    def _respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text=body)

    respx.post(URL).mock(side_effect=_respond)
    got = list(_stream_chunks(url=URL, headers={"X-Api-Key": "k"}, body={"a": 1}, timeout=5))
    assert got == lines
    assert json.loads(seen[0].content) == {"a": 1}


@respx.mock
def test_stream_chunks_turns_http_error_into_event() -> None:
    err = {"event": "error", "error": {"type": "authentication_error", "message": "Invalid"}}
    respx.post(URL).mock(return_value=httpx.Response(401, json=err))
    got = list(_stream_chunks(url=URL, headers={}, body={}, timeout=5))
    assert got == [{"event": "http_error", "status": 401, "error": err["error"]}]


@respx.mock
def test_stream_chunks_flat_error_body() -> None:
    respx.post(URL).mock(
        return_value=httpx.Response(401, json={"code": 45000010, "message": "Invalid X-Api-Key"})
    )
    got = list(_stream_chunks(url=URL, headers={}, body={}, timeout=5))
    assert got[0]["error"] == {"code": 45000010, "message": "Invalid X-Api-Key"}


def _no_sleep(_seconds: float) -> None:
    return None


@respx.mock
def test_stream_chunks_retries_connect_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("seedaudio_cli.core.http.time.sleep", _no_sleep)
    route = respx.post(URL)
    route.side_effect = [
        httpx.ConnectError("tls eof"),
        httpx.Response(200, text=json.dumps({"event": "final"}) + "\n"),
    ]
    got = list(_stream_chunks(url=URL, headers={}, body={}, timeout=5))
    assert got == [{"event": "final"}]
    assert route.call_count == 2
