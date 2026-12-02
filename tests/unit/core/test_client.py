# tests/unit/core/test_client.py
from __future__ import annotations

from typing import Any

import pytest

from seedaudio_cli.core.client import (
    ark_generations_url,
    resolve_ark_auth,
    resolve_auth,
    tts_url,
)
from seedaudio_cli.core.config import DEFAULT_ARK_ENDPOINT, DEFAULT_ENDPOINT
from seedaudio_cli.framework.errors import CliError


def test_tts_url_puts_voice_in_path_url_encoded() -> None:
    assert tts_url("https://voice.example/", "multi_female_tuanzi_v3_uranus_bigtts") == (
        "https://voice.example/api/v3/text-to-speech/multi_female_tuanzi_v3_uranus_bigtts/streaming"
    )
    assert tts_url("https://v", "a b/c") == "https://v/api/v3/text-to-speech/a%20b%2Fc/streaming"


def test_ark_generations_url() -> None:
    assert ark_generations_url("https://ark.example/") == (
        "https://ark.example/api/v3/contents/generations"
    )


def _auth(**kw: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "cli_api_key": None,
        "cli_endpoint": None,
        "env": {},
        "profile_api_key": None,
        "profile_endpoint": None,
    }
    args.update(kw)
    return args


def test_resolve_auth_precedence_cli_env_profile() -> None:
    a = resolve_auth(
        **_auth(cli_api_key="cli", env={"SEEDAUDIO_API_KEY": "env"}, profile_api_key="prof")
    )
    assert a.api_key == "cli"
    a = resolve_auth(**_auth(env={"SEEDAUDIO_API_KEY": "env"}, profile_api_key="prof"))
    assert a.api_key == "env"
    a = resolve_auth(**_auth(profile_api_key="prof"))
    assert a.api_key == "prof"
    assert a.endpoint == DEFAULT_ENDPOINT


def test_resolve_auth_endpoint_env_override() -> None:
    a = resolve_auth(
        **_auth(profile_api_key="k", env={"SEEDAUDIO_ENDPOINT": "https://e"}, profile_endpoint="p")
    )
    assert a.endpoint == "https://e"


def test_resolve_auth_missing_key() -> None:
    with pytest.raises(CliError) as ei:
        resolve_auth(**_auth())
    assert ei.value.code == "CONFIG_MISSING"
    assert "speech/new/setting/apikeys" in ei.value.message


def test_resolve_ark_auth_uses_its_own_key_and_env() -> None:
    a = resolve_ark_auth(**_auth(profile_api_key="ark-prof"))
    assert a.api_key == "ark-prof"
    assert a.endpoint == DEFAULT_ARK_ENDPOINT
    a = resolve_ark_auth(
        **_auth(env={"SEEDAUDIO_ARK_API_KEY": "ark-env"}, profile_api_key="ark-prof")
    )
    assert a.api_key == "ark-env"
    assert a.generations_url.endswith("/api/v3/contents/generations")


def test_resolve_ark_auth_ignores_tts_and_generic_env_keys() -> None:
    env = {"SEEDAUDIO_API_KEY": "tts-key", "ARK_API_KEY": "generic"}
    with pytest.raises(CliError) as ei:
        resolve_ark_auth(**_auth(env=env))
    assert ei.value.code == "CONFIG_MISSING"
    assert "ark_api_key" in ei.value.message
