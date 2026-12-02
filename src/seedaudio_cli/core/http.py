# src/seedaudio_cli/core/http.py
from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

import httpx

T = TypeVar("T")

# TLS handshakes to the volces.com endpoints fail intermittently behind some
# proxies/VPNs. A ConnectError means the request never reached the server, so
# retrying it is safe even for POST.
CONNECT_ATTEMPTS = 3
CONNECT_BACKOFF_S = 1.0


def with_connect_retry(
    fn: Callable[[], T],
    *,
    attempts: int = CONNECT_ATTEMPTS,
    backoff: float = CONNECT_BACKOFF_S,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call fn(), retrying only on httpx.ConnectError (linear backoff)."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except httpx.ConnectError:
            if attempt == attempts:
                raise
            sleep(backoff * attempt)
    raise AssertionError("unreachable")  # pragma: no cover
