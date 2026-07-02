# tests/integration/test_create.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner

from seedaudio_cli.__main__ import root
from tests.conftest import DEFAULT_AUDIO, FakeCreatePost


def _data(output: str) -> dict[str, Any]:
    payload = json.loads(output)
    assert payload["ok"] is True, payload
    return payload["data"]


def test_dry_run_redacts_base64(tmp_config: Path, tmp_path: Path) -> None:
    f = tmp_path / "ref.wav"
    f.write_bytes(b"RIFF" + b"\x00" * 2048)
    res = CliRunner().invoke(
        root,
        ["--dry-run", "create", "-p", "用 @音频1 的音色说晚安", "--ref", f"audio:{f}"],
    )
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert data["would_call"].endswith("/api/v3/tts/create")
    item = data["request"]["references"][0]
    assert item["audio_data"].startswith("<base64 ")  # redacted, not raw


def test_create_writes_file(tmp_config: Path, tmp_path: Path, fake_create: FakeCreatePost) -> None:
    out = tmp_path / "sfx.mp3"
    res = CliRunner().invoke(root, ["create", "-p", "下雨的环境音", "--out", str(out)])
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert out.read_bytes() == DEFAULT_AUDIO
    assert data["bytes"] == len(DEFAULT_AUDIO)
    assert data["original_duration"] == 3.2
    assert data["references"] == 0
    # no X-Api-Resource-Id header for the create endpoint
    assert "X-Api-Resource-Id" not in fake_create.calls[0]["headers"]
    assert fake_create.calls[0]["body"]["model"] == "seed-audio-1.0"


def test_create_voice_ref_in_body(
    tmp_config: Path, tmp_path: Path, fake_create: FakeCreatePost
) -> None:
    res = CliRunner().invoke(
        root,
        [
            "create",
            "-p",
            "参考 @音频1 播报",
            "--ref",
            "voice:zh_male_x",
            "--out",
            str(tmp_path / "a.mp3"),
        ],
    )
    assert res.exit_code == 0, res.output
    assert fake_create.calls[0]["body"]["references"] == [{"speaker": "zh_male_x"}]
    assert _data(res.output)["references"] == 1


def test_missing_prompt_is_invalid(tmp_config: Path) -> None:
    res = CliRunner().invoke(root, ["create", "--ref", "voice:v"])
    assert res.exit_code == 2
    assert json.loads(res.output)["error"]["code"] == "INVALID_INPUT"


def test_image_audio_conflict(tmp_config: Path, tmp_path: Path) -> None:
    res = CliRunner().invoke(
        root,
        [
            "create",
            "-p",
            "t",
            "--ref",
            "image:https://h/c.png",
            "--ref",
            "voice:v",
            "--out",
            str(tmp_path / "a.mp3"),
        ],
    )
    assert res.exit_code == 2
    assert json.loads(res.output)["error"]["code"] == "INVALID_INPUT"
