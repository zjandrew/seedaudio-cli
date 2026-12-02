# src/seedaudio_cli/commands/config.py
from __future__ import annotations

from pathlib import Path
from typing import Any

import click

from seedaudio_cli.__main__ import emit
from seedaudio_cli.core.config import (
    DEFAULT_ARK_ENDPOINT,
    DEFAULT_ENDPOINT,
    Profile,
    load,
    mask_api_key,
    save,
)
from seedaudio_cli.framework.envelope import Success
from seedaudio_cli.framework.errors import CliError

VALID_SET_KEYS = {
    "api_key",
    "endpoint",
    "ark_api_key",
    "ark_endpoint",
    "default_voice",
    "default_model",
}
# Secrets: `config set KEY` without a value prompts with hidden input (keeps the
# key out of shell history).
SECRET_KEYS = {"api_key", "ark_api_key"}
# unset → these fields reset to their default; others reset to None.
_UNSET_DEFAULTS: dict[str, str | None] = {
    "endpoint": DEFAULT_ENDPOINT,
    "ark_endpoint": DEFAULT_ARK_ENDPOINT,
}
_KEY_PROMPTS = {
    "api_key": "Seed TTS 3.0 X-Api-Key (Doubao speech console)",
    "ark_api_key": "Ark API key (Seed Audio 1.5, used by `create`)",
}


@click.group(name="config")
def config() -> None:
    """Manage profiles in ~/.seedaudio-cli/config.json."""


def _profile_dict(name: str, p: Profile) -> dict[str, Any]:
    return {
        "name": name,
        "api_key": mask_api_key(p.api_key),
        "endpoint": p.endpoint,
        "ark_api_key": mask_api_key(p.ark_api_key),
        "ark_endpoint": p.ark_endpoint,
        "default_voice": p.default_voice,
        "default_model": p.default_model,
    }


def _config_path() -> Path:
    # Lazy import so tmp_config fixture's monkeypatch on DEFAULT_CONFIG_PATH wins.
    from seedaudio_cli.core.config import DEFAULT_CONFIG_PATH

    return DEFAULT_CONFIG_PATH


@config.command("list")
@click.pass_context
def config_list(ctx: click.Context) -> None:
    cfg = load(_config_path())
    emit(ctx, Success(data={"active": cfg.active, "profiles": list(cfg.profiles.keys())}))


@config.command("show")
@click.argument("name", required=False)
@click.pass_context
def config_show(ctx: click.Context, name: str | None) -> None:
    cfg = load(_config_path())
    target = name or cfg.active
    if target not in cfg.profiles:
        raise CliError("INVALID_INPUT", f"unknown profile {target!r}")
    emit(ctx, Success(data=_profile_dict(target, cfg.profiles[target])))


@config.command("use")
@click.argument("name")
@click.pass_context
def config_use(ctx: click.Context, name: str) -> None:
    path = _config_path()
    cfg = load(path)
    if name not in cfg.profiles:
        raise CliError("INVALID_INPUT", f"unknown profile {name!r}")
    cfg.active = name
    save(cfg, path)
    emit(ctx, Success(data={"active": name}))


@config.command("set")
@click.argument("key")
@click.argument("value", required=False)
@click.pass_context
def config_set(ctx: click.Context, key: str, value: str | None) -> None:
    """Set KEY to VALUE. For api_key / ark_api_key, omit VALUE to type it hidden."""
    if key not in VALID_SET_KEYS:
        raise CliError("INVALID_INPUT", f"unknown key {key!r}; valid: {sorted(VALID_SET_KEYS)}")
    if value is None:
        if key not in SECRET_KEYS:
            raise CliError("INVALID_INPUT", f"missing VALUE for {key!r}")
        value = click.prompt(_KEY_PROMPTS[key], hide_input=True, err=True)
    if not value:
        raise CliError("INVALID_INPUT", f"empty value for {key!r}; use `config unset {key}`")
    path = _config_path()
    cfg = load(path)
    p = cfg.profiles[cfg.active]
    setattr(p, key, value)
    save(cfg, path)
    emit(ctx, Success(data=_profile_dict(cfg.active, p)))


@config.command("unset")
@click.argument("key")
@click.pass_context
def config_unset(ctx: click.Context, key: str) -> None:
    if key not in VALID_SET_KEYS:
        raise CliError("INVALID_INPUT", f"unknown key {key!r}")
    path = _config_path()
    cfg = load(path)
    p = cfg.profiles[cfg.active]
    setattr(p, key, _UNSET_DEFAULTS.get(key))
    save(cfg, path)
    emit(ctx, Success(data=_profile_dict(cfg.active, p)))


@config.command("add")
@click.argument("name")
@click.option("--yes", is_flag=True, default=False)
@click.pass_context
def config_add(ctx: click.Context, name: str, yes: bool) -> None:
    path = _config_path()
    cfg = load(path)
    if name in cfg.profiles and not yes:
        raise CliError("INVALID_INPUT", f"profile {name!r} already exists; pass --yes to overwrite")
    cfg.profiles[name] = _prompt_profile(existing=None)
    save(cfg, path)
    emit(ctx, Success(data=_profile_dict(name, cfg.profiles[name])))


@config.command("init")
@click.option("--yes", is_flag=True, default=False)
@click.pass_context
def config_init(ctx: click.Context, yes: bool) -> None:
    path = _config_path()
    cfg = load(path)
    existing = cfg.profiles.get("default")
    if existing is not None and existing.api_key and not yes:
        raise CliError(
            "INVALID_INPUT", "default profile already has api_key; pass --yes to overwrite"
        )
    cfg.profiles["default"] = _prompt_profile(existing=existing, require_key=True)
    cfg.active = "default"
    save(cfg, path)
    emit(ctx, Success(data=_profile_dict("default", cfg.profiles["default"])))


def _prompt_secret(label: str, current: str | None, *, required: bool) -> str | None:
    suffix = " (blank = keep current)" if current else (" (blank = skip)" if not required else "")
    while True:
        value: str = click.prompt(
            label + suffix, hide_input=True, default="", show_default=False, err=True
        )
        if value:
            return value
        if current or not required:
            return current
        click.echo("a value is required", err=True)


def _prompt_profile(*, existing: Profile | None, require_key: bool = False) -> Profile:
    # Prompts go to stderr so stdout stays a clean envelope (scripts parse stdout).
    base = existing or Profile()
    api_key = _prompt_secret(_KEY_PROMPTS["api_key"], base.api_key, required=require_key)
    ark_api_key = _prompt_secret(_KEY_PROMPTS["ark_api_key"], base.ark_api_key, required=False)
    voice = click.prompt(
        "Default voice (blank = none)",
        default=base.default_voice or "",
        show_default=bool(base.default_voice),
        err=True,
    )
    return Profile(
        api_key=api_key,
        endpoint=base.endpoint,
        ark_api_key=ark_api_key,
        ark_endpoint=base.ark_endpoint,
        default_voice=voice or None,
        default_model=base.default_model,
    )
