# tests/integration/test_voices.py
from __future__ import annotations

import json
from typing import Any

from click.testing import CliRunner

from seedaudio_cli.__main__ import root


def _data(output: str) -> dict[str, Any]:
    payload = json.loads(output)
    assert payload["ok"] is True, payload
    return payload["data"]


def test_voices_lists_only_3_0_presets_plus_flagged_clone() -> None:
    data = _data(CliRunner().invoke(root, ["voices"]).output)
    assert data["count"] >= 60
    ids = [v["id"] for v in data["voices"]]
    assert len(ids) == len(set(ids))
    presets = [v for v in data["voices"] if not v["id"].startswith("S_")]
    assert all("_v3_" in v["id"] for v in presets)
    assert all("resource_id" not in v for v in data["voices"])
    clone = next(v for v in data["voices"] if v["id"] == "S_gReUP2I72")
    assert clone["status"] == "pending_verification"


def test_voices_filter_language_prefix() -> None:
    en = _data(CliRunner().invoke(root, ["voices", "--language", "en"]).output)["voices"]
    assert {v["language"] for v in en} == {"en", "en-GB"}
    gb = _data(CliRunner().invoke(root, ["voices", "--language", "en-GB"]).output)["voices"]
    assert gb and all(v["language"] == "en-GB" for v in gb)
    zh = _data(CliRunner().invoke(root, ["voices", "--language", "zh"]).output)["voices"]
    assert any(v["language"] == "zh-CN-x-sichuan" for v in zh)
    assert all(v["language"].startswith("zh") for v in zh)


def test_voices_gender_and_search() -> None:
    data = _data(
        CliRunner().invoke(root, ["voices", "--gender", "female", "--search", "tuanzi"]).output
    )
    assert [v["id"] for v in data["voices"]] == ["multi_female_tuanzi_v3_uranus_bigtts"]
    data = _data(CliRunner().invoke(root, ["voices", "--search", "四川话"]).output)
    assert data["count"] >= 1
