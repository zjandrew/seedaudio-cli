# tests/conftest.py
from __future__ import annotations

import base64
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

DEFAULT_AUDIO = b"FAKEAUDIOBYTES"


@dataclass
class FakeStream:
    """Stand-in for synth._stream_chunks. Yields scripted NDJSON chunks."""

    chunks: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]
    calls: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]

    def __call__(
        self, *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> Iterator[dict[str, Any]]:
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        yield from self.chunks


@pytest.fixture
def fake_tts(monkeypatch: pytest.MonkeyPatch) -> FakeStream:
    fake = FakeStream(
        chunks=[
            {"code": 0, "data": base64.b64encode(DEFAULT_AUDIO).decode("ascii")},
            {"code": 20000000, "usage": {"text_words": 4}},
        ]
    )
    monkeypatch.setattr("seedaudio_cli.core.synth._stream_chunks", fake)
    return fake


@dataclass
class FakeCreatePost:
    """Stand-in for create._post_create. Returns a canned JSON response."""

    audio: bytes = DEFAULT_AUDIO
    response_extra: dict[str, Any] = field(default_factory=dict)  # pyright: ignore[reportUnknownVariableType]
    calls: list[dict[str, Any]] = field(default_factory=list)  # pyright: ignore[reportUnknownVariableType]

    def __call__(
        self, *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        return {
            "code": 0,
            "audio": base64.b64encode(self.audio).decode("ascii"),
            "original_duration": 3.2,
            "duration": 3.2,
            "url": "https://fake/a.mp3",
            **self.response_extra,
        }


@pytest.fixture
def fake_create(monkeypatch: pytest.MonkeyPatch) -> FakeCreatePost:
    fake = FakeCreatePost()
    monkeypatch.setattr("seedaudio_cli.core.create._post_create", fake)
    return fake


@pytest.fixture
def tmp_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr("seedaudio_cli.core.config.DEFAULT_CONFIG_PATH", cfg_path)
    # Provide a fake API key by default so the auth resolver doesn't blow up
    # unless a test explicitly clears the env.
    monkeypatch.setenv("SEEDAUDIO_API_KEY", "sk-test-1234567890")
    monkeypatch.delenv("SEEDAUDIO_PROFILE", raising=False)
    monkeypatch.delenv("SEEDAUDIO_ENDPOINT", raising=False)
    return cfg_path
