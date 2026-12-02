# tests/conftest.py
from __future__ import annotations

import base64
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

DEFAULT_AUDIO = b"FAKEAUDIOBYTES"
TTS3_VOICE = "multi_female_tuanzi_v3_uranus_bigtts"


def tts_events(audio: bytes = DEFAULT_AUDIO, *, words: list[dict[str, Any]] | None = None):  # type: ignore[no-untyped-def]
    """A scripted Seed TTS 3.0 JSONL event sequence."""
    events: list[dict[str, Any]] = [
        {"event": "ready", "session_id": "sess-1"},
        {"event": "audio", "audio": base64.b64encode(audio).decode("ascii")},
    ]
    if words is not None:
        events.append({"event": "alignment", "text": "你好", "words": words, "phonemes": []})
    events.append({"event": "final", "is_final": True, "reason": "TTS_STREAM_FINAL_REASON_CLOSED"})
    return events


@dataclass
class FakeStream:
    """Stand-in for synth._stream_chunks. Yields scripted JSONL events."""

    chunks: list[dict[str, Any]] = field(default_factory=tts_events)  # pyright: ignore[reportUnknownVariableType]
    calls: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]

    def __call__(
        self, *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> Iterator[dict[str, Any]]:
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        yield from self.chunks


@pytest.fixture
def fake_tts(monkeypatch: pytest.MonkeyPatch) -> FakeStream:
    fake = FakeStream()
    monkeypatch.setattr("seedaudio_cli.core.synth._stream_chunks", fake)
    return fake


@dataclass
class FakeArk:
    """Stand-in for create._post_create + create._download (Seed Audio 1.5)."""

    audio: bytes = DEFAULT_AUDIO
    response_extra: dict[str, Any] = field(default_factory=dict)  # pyright: ignore[reportUnknownVariableType]
    subtitles: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    calls: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    downloads: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]

    def post(
        self, *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        content: dict[str, Any] = {"audios": [{"url": "https://tos.example/a.mp3"}]}
        if self.subtitles:
            content["subtitles"] = self.subtitles
        return {
            "id": "0217-req",
            "model": "doubao-seed-audio-1-5-261128",
            "created": 1796222570,
            "content": content,
            "output_format": body.get("output_format"),
            "usage": {"duration_ms": 880, "final_duration_ms": 798},
            **self.response_extra,
        }

    def download(self, *, url: str, out_path: Path, timeout: float) -> int:
        self.downloads.append({"url": url, "out_path": out_path})
        data = self.audio if url.endswith(".mp3") else b"SUBTITLE"
        out_path.write_bytes(data)
        return len(data)


@pytest.fixture
def fake_ark(monkeypatch: pytest.MonkeyPatch) -> FakeArk:
    fake = FakeArk()
    monkeypatch.setattr("seedaudio_cli.core.create._post_create", fake.post)
    monkeypatch.setattr("seedaudio_cli.core.create._download", fake.download)
    return fake


@pytest.fixture
def tmp_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr("seedaudio_cli.core.config.DEFAULT_CONFIG_PATH", cfg_path)
    # Provide fake keys by default so the auth resolvers don't blow up
    # unless a test explicitly clears the env.
    monkeypatch.setenv("SEEDAUDIO_API_KEY", "sk-test-1234567890")
    monkeypatch.setenv("SEEDAUDIO_ARK_API_KEY", "ark-test-1234567890")
    for name in ("SEEDAUDIO_PROFILE", "SEEDAUDIO_ENDPOINT", "SEEDAUDIO_ARK_ENDPOINT"):
        monkeypatch.delenv(name, raising=False)
    return cfg_path
