# tests/integration/test_config.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner

from seedaudio_cli.__main__ import root


def _data(output: str) -> dict[str, Any]:
    payload = json.loads(output[output.index("{") :])
    assert payload["ok"] is True, payload
    return payload["data"]


def test_set_show_use_list(tmp_config: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(root, ["config", "set", "api_key", "sk-abc123456"]).exit_code == 0
    assert runner.invoke(root, ["config", "set", "ark_api_key", "ark-xyz98765"]).exit_code == 0
    assert runner.invoke(root, ["config", "set", "default_voice", "vv"]).exit_code == 0

    shown = _data(runner.invoke(root, ["config", "show"]).output)
    assert shown["default_voice"] == "vv"
    assert shown["api_key"] == "sk-***3456"  # masked
    assert shown["ark_api_key"] == "ark***8765"  # masked
    assert shown["endpoint"] == "https://voice.cn-beijing.volces.com"
    assert shown["ark_endpoint"] == "https://ark.cn-beijing.volces.com"
    assert "resource_id" not in shown

    listed = _data(runner.invoke(root, ["config", "list"]).output)
    assert listed["active"] == "default"


def test_set_secret_without_value_prompts_hidden(tmp_config: Path) -> None:
    runner = CliRunner()
    res = runner.invoke(root, ["config", "set", "ark_api_key"], input="ark-hidden-1234\n")
    assert res.exit_code == 0, res.output
    assert "ark-hidden-1234" not in res.output  # hidden input is not echoed
    saved = json.loads(tmp_config.read_text())["profiles"]["default"]
    assert saved["ark_api_key"] == "ark-hidden-1234"


def test_set_non_secret_without_value_rejected(tmp_config: Path) -> None:
    res = CliRunner().invoke(root, ["config", "set", "default_voice"])
    assert res.exit_code == 2


def test_add_and_use_profile(tmp_config: Path) -> None:
    runner = CliRunner()
    add = runner.invoke(root, ["config", "add", "prod"], input="sk-prodkey\nark-prodkey\nmyvoice\n")
    assert add.exit_code == 0, add.output
    used = _data(runner.invoke(root, ["config", "use", "prod"]).output)
    assert used["active"] == "prod"
    shown = _data(runner.invoke(root, ["config", "show", "prod"]).output)
    assert shown["default_voice"] == "myvoice"
    assert shown["ark_api_key"] == "ark***dkey"


def test_unset_endpoints_reset_to_default(tmp_config: Path) -> None:
    runner = CliRunner()
    runner.invoke(root, ["config", "set", "endpoint", "https://custom.example"])
    runner.invoke(root, ["config", "set", "ark_endpoint", "https://ark.custom"])
    out = _data(runner.invoke(root, ["config", "unset", "endpoint"]).output)
    assert out["endpoint"] == "https://voice.cn-beijing.volces.com"
    out = _data(runner.invoke(root, ["config", "unset", "ark_endpoint"]).output)
    assert out["ark_endpoint"] == "https://ark.cn-beijing.volces.com"


def test_set_unknown_key_rejected(tmp_config: Path) -> None:
    runner = CliRunner()
    for key in ("bogus", "resource_id"):
        res = runner.invoke(root, ["config", "set", key, "x"])
        assert res.exit_code == 2
        assert json.loads(res.output)["error"]["code"] == "INVALID_INPUT"


def test_init_wizard(tmp_config: Path) -> None:
    runner = CliRunner()
    res = runner.invoke(
        root,
        ["config", "init"],
        input="sk-init12345\nark-init6789\nmulti_female_tuanzi_v3_uranus_bigtts\n",
    )
    assert res.exit_code == 0, res.output
    data = _data(runner.invoke(root, ["config", "show"]).output)
    assert data["api_key"] == "sk-***2345"
    assert data["ark_api_key"] == "ark***6789"
    assert data["default_voice"] == "multi_female_tuanzi_v3_uranus_bigtts"


def test_init_requires_tts_key(tmp_config: Path) -> None:
    res = CliRunner().invoke(root, ["config", "init"], input="\nsk-second-try\n\n\n")
    assert res.exit_code == 0, res.output
    saved = json.loads(tmp_config.read_text())["profiles"]["default"]
    assert saved["api_key"] == "sk-second-try"
    assert saved["ark_api_key"] is None


def test_init_yes_keeps_current_values_on_blank(tmp_config: Path) -> None:
    runner = CliRunner()
    runner.invoke(root, ["config", "set", "api_key", "sk-keep-1234"])
    runner.invoke(root, ["config", "set", "default_voice", "v1"])
    # Re-run init only to add the Ark key: blank TTS key and blank voice keep current values.
    res = runner.invoke(root, ["config", "init", "--yes"], input="\nark-new-5678\n\n")
    assert res.exit_code == 0, res.output
    saved = json.loads(tmp_config.read_text())["profiles"]["default"]
    assert saved["api_key"] == "sk-keep-1234"
    assert saved["ark_api_key"] == "ark-new-5678"
    assert saved["default_voice"] == "v1"


def test_init_refuses_overwrite_without_yes(tmp_config: Path) -> None:
    runner = CliRunner()
    runner.invoke(root, ["config", "set", "api_key", "sk-exists-1"])
    res = runner.invoke(root, ["config", "init"], input="x\n\n\n")
    assert res.exit_code == 2
