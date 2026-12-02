# src/seedaudio_cli/core/client.py
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from seedaudio_cli.core.config import DEFAULT_ARK_ENDPOINT, DEFAULT_ENDPOINT
from seedaudio_cli.framework.errors import CliError

# Seed TTS 3.0 unidirectional streaming (HTTP POST, JSONL response). The voice
# id is a path segment; there is no resource id any more.
TTS_STREAM_PATH = "/api/v3/text-to-speech/{voice}/streaming"
# Seed Audio 1.5 on Volcengine Ark: synchronous content generation.
ARK_GENERATIONS_PATH = "/api/v3/contents/generations"

TTS_KEY_CONSOLE = "https://console.volcengine.com/speech/new/setting/apikeys"
ARK_KEY_CONSOLE = "https://ark.volcengine.com/region:cn-beijing/apikey"


def tts_url(endpoint: str, voice: str) -> str:
    return endpoint.rstrip("/") + TTS_STREAM_PATH.format(voice=quote(voice, safe=""))


def ark_generations_url(endpoint: str) -> str:
    return endpoint.rstrip("/") + ARK_GENERATIONS_PATH


@dataclass(frozen=True)
class Auth:
    """Seed TTS 3.0 credentials (X-Api-Key)."""

    api_key: str
    endpoint: str

    def tts_url(self, voice: str) -> str:
        return tts_url(self.endpoint, voice)


@dataclass(frozen=True)
class ArkAuth:
    """Volcengine Ark credentials (Authorization: Bearer) for Seed Audio 1.5."""

    api_key: str
    endpoint: str

    @property
    def generations_url(self) -> str:
        return ark_generations_url(self.endpoint)


def resolve_endpoint(
    *, cli: str | None, env: dict[str, str], profile: str | None, ark: bool = False
) -> str:
    env_name = "SEEDAUDIO_ARK_ENDPOINT" if ark else "SEEDAUDIO_ENDPOINT"
    default = DEFAULT_ARK_ENDPOINT if ark else DEFAULT_ENDPOINT
    return cli or env.get(env_name) or profile or default


def resolve_auth(
    *,
    cli_api_key: str | None,
    cli_endpoint: str | None,
    env: dict[str, str],
    profile_api_key: str | None,
    profile_endpoint: str | None,
) -> Auth:
    api_key = cli_api_key or env.get("SEEDAUDIO_API_KEY") or profile_api_key
    if not api_key:
        raise CliError(
            "CONFIG_MISSING",
            "no Seed TTS 3.0 API key. create one in the Doubao speech console "
            f"({TTS_KEY_CONSOLE}) and run: seedaudio-cli config set api_key",
        )
    endpoint = resolve_endpoint(cli=cli_endpoint, env=env, profile=profile_endpoint)
    return Auth(api_key=api_key, endpoint=endpoint)


def resolve_ark_auth(
    *,
    cli_api_key: str | None,
    cli_endpoint: str | None,
    env: dict[str, str],
    profile_api_key: str | None,
    profile_endpoint: str | None,
) -> ArkAuth:
    api_key = cli_api_key or env.get("SEEDAUDIO_ARK_API_KEY") or profile_api_key
    if not api_key:
        raise CliError(
            "CONFIG_MISSING",
            "no Ark API key (create uses Seed Audio 1.5 on Volcengine Ark, which needs its own "
            f"key, not the TTS key). create one at {ARK_KEY_CONSOLE} and run: "
            "seedaudio-cli config set ark_api_key",
        )
    endpoint = resolve_endpoint(cli=cli_endpoint, env=env, profile=profile_endpoint, ark=True)
    return ArkAuth(api_key=api_key, endpoint=endpoint)
