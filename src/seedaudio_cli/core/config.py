# src/seedaudio_cli/core/config.py
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, cast

from seedaudio_cli.framework.errors import CliError

# Seed TTS 3.0 (Doubao speech) — X-Api-Key from the speech console.
DEFAULT_ENDPOINT = "https://voice.cn-beijing.volces.com"
# Seed Audio 1.5 (Volcengine Ark) — Bearer Ark API key, used by `create`.
DEFAULT_ARK_ENDPOINT = "https://ark.cn-beijing.volces.com"
DEFAULT_CONFIG_PATH = Path.home() / ".seedaudio-cli" / "config.json"
CONFIG_VERSION = 2

# Pre-2.0 configs pinned the openspeech host (TTS 2.0 / seed-audio-1.0), which
# Seed TTS 3.0 doesn't serve. Treat it as "use the default".
_LEGACY_ENDPOINTS = {"https://openspeech.bytedance.com"}
# 2.0-only model names are meaningless as a 3.0 model_id; drop them on load.
_LEGACY_MODEL_PREFIX = "seed-tts-2.0"


@dataclass
class Profile:
    api_key: str | None = None
    endpoint: str = DEFAULT_ENDPOINT
    ark_api_key: str | None = None
    ark_endpoint: str = DEFAULT_ARK_ENDPOINT
    default_voice: str | None = None
    default_model: str | None = None


@dataclass
class Config:
    version: int = CONFIG_VERSION
    active: str = "default"
    profiles: dict[str, Profile] = field(default_factory=lambda: {"default": Profile()})


def _endpoint(raw: Any, default: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        return default
    if raw.strip().rstrip("/") in _LEGACY_ENDPOINTS:
        return default
    return raw.strip()


def _model(raw: Any) -> str | None:
    if not isinstance(raw, str) or not raw or raw.startswith(_LEGACY_MODEL_PREFIX):
        return None
    return raw


def _profile_from(p: dict[str, Any]) -> Profile:
    # Unknown keys (e.g. the 1.x `resource_id`) are ignored on purpose.
    return Profile(
        api_key=p.get("api_key"),
        endpoint=_endpoint(p.get("endpoint"), DEFAULT_ENDPOINT),
        ark_api_key=p.get("ark_api_key"),
        ark_endpoint=_endpoint(p.get("ark_endpoint"), DEFAULT_ARK_ENDPOINT),
        default_voice=p.get("default_voice"),
        default_model=_model(p.get("default_model")),
    )


def load(path: Path = DEFAULT_CONFIG_PATH) -> Config:
    if not path.exists():
        return Config()
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise CliError("IO_ERROR", f"config file is not valid JSON: {path} ({e})") from e
    except OSError as e:
        raise CliError("IO_ERROR", f"cannot read config: {path} ({e})") from e

    if not isinstance(raw, dict):
        raise CliError("IO_ERROR", f"config file root must be a JSON object: {path}")

    raw_dict: dict[str, Any] = cast("dict[str, Any]", raw)

    try:
        profiles_raw_obj: Any = raw_dict.get("profiles") or {}
        if not isinstance(profiles_raw_obj, dict):
            raise TypeError(f"'profiles' must be an object, got {type(profiles_raw_obj).__name__}")
        profiles_raw: dict[str, Any] = cast("dict[str, Any]", profiles_raw_obj)
        profiles: dict[str, Profile] = {}
        for name, p in profiles_raw.items():
            if not isinstance(p, dict):
                raise TypeError(f"profile {name!r} must be an object")
            profiles[name] = _profile_from(cast("dict[str, Any]", p))
    except (TypeError, AttributeError, KeyError) as e:
        raise CliError("IO_ERROR", f"config file has malformed structure: {path} ({e})") from e

    if not profiles:
        profiles = {"default": Profile()}
    return Config(
        version=CONFIG_VERSION,
        active=raw_dict.get("active", "default"),
        profiles=profiles,
    )


def save(cfg: Config, path: Path = DEFAULT_CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = {
        "version": CONFIG_VERSION,
        "active": cfg.active,
        "profiles": {name: asdict(p) for name, p in cfg.profiles.items()},
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(serialized, indent=2, ensure_ascii=False))
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def mask_api_key(key: str | None) -> str:
    if not key:
        return ""
    if len(key) <= 6:
        return "***" + key[-2:]
    return f"{key[:3]}***{key[-4:]}"


def resolve_profile(*, cli: str | None, env: dict[str, str], config: Config) -> str:
    name = cli or env.get("SEEDAUDIO_PROFILE") or config.active
    if name not in config.profiles:
        raise CliError(
            "INVALID_INPUT",
            f"unknown profile {name!r}",
            details={"available": list(config.profiles.keys())},
        )
    return name
