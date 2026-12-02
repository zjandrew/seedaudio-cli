# tests/unit/core/test_http.py
from __future__ import annotations

import httpx
import pytest

from seedaudio_cli.core.http import with_connect_retry


def test_returns_first_success_without_sleeping() -> None:
    sleeps: list[float] = []
    assert with_connect_retry(lambda: 42, sleep=sleeps.append) == 42
    assert sleeps == []


def test_retries_connect_error_then_succeeds() -> None:
    attempts = {"n": 0}
    sleeps: list[float] = []

    def flaky() -> str:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise httpx.ConnectError("eof")
        return "ok"

    assert with_connect_retry(flaky, attempts=3, backoff=0.5, sleep=sleeps.append) == "ok"
    assert sleeps == [0.5, 1.0]


def test_gives_up_after_attempts() -> None:
    def always() -> None:
        raise httpx.ConnectError("eof")

    with pytest.raises(httpx.ConnectError):
        with_connect_retry(always, attempts=2, sleep=lambda _s: None)  # pyright: ignore[reportUnknownLambdaType]


def test_does_not_retry_other_errors() -> None:
    calls = {"n": 0}

    def boom() -> None:
        calls["n"] += 1
        raise httpx.ReadTimeout("slow")

    with pytest.raises(httpx.ReadTimeout):
        with_connect_retry(boom, sleep=lambda _s: None)  # pyright: ignore[reportUnknownLambdaType]
    assert calls["n"] == 1
