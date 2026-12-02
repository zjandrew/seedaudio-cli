# tests/integration/test_create.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from seedaudio_cli.__main__ import root
from tests.conftest import DEFAULT_AUDIO, FakeArk


def _data(output: str) -> dict[str, Any]:
    payload = json.loads(output)
    assert payload["ok"] is True, payload
    return payload["data"]


def test_dry_run_redacts_data_uris(tmp_config: Path, tmp_path: Path) -> None:
    f = tmp_path / "ref.wav"
    f.write_bytes(b"RIFF" + b"\x00" * 4096)
    res = CliRunner().invoke(
        root,
        ["--dry-run", "create", "-p", "用 @音频1 的音色说：晚安", "--ref", f"audio:{f}"],
    )
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert (
        data["would_call"] == "POST https://ark.cn-beijing.volces.com/api/v3/contents/generations"
    )
    item = data["request"]["content"][1]
    assert item["role"] == "reference_audio"
    assert item["audio_url"]["url"].startswith("<data:audio/wav;base64 ")  # redacted


def test_dry_run_needs_no_ark_key(tmp_config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEEDAUDIO_ARK_API_KEY")
    res = CliRunner().invoke(root, ["--dry-run", "create", "-p", "说：你好"])
    assert res.exit_code == 0, res.output


def test_create_downloads_result(tmp_config: Path, tmp_path: Path, fake_ark: FakeArk) -> None:
    out = tmp_path / "line.mp3"
    res = CliRunner().invoke(root, ["create", "-p", "用温柔的女声说：你好。", "--out", str(out)])
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert out.read_bytes() == DEFAULT_AUDIO
    assert data["bytes"] == len(DEFAULT_AUDIO)
    assert data["duration_ms"] == 880
    assert data["final_duration_ms"] == 798
    assert data["url"] == "https://tos.example/a.mp3"
    assert data["references"] == 0
    call = fake_ark.calls[0]
    assert call["headers"] == {"Authorization": "Bearer ark-test-1234567890"}
    assert call["body"]["model"] == "doubao-seed-audio-1-5-261128"
    assert call["body"]["content"] == [{"type": "text", "text": "用温柔的女声说：你好。"}]
    assert call["timeout"] == 300.0


def test_create_uses_profile_ark_key(
    tmp_config: Path, tmp_path: Path, fake_ark: FakeArk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SEEDAUDIO_ARK_API_KEY")
    runner = CliRunner()
    assert runner.invoke(root, ["config", "set", "ark_api_key", "ark-from-config"]).exit_code == 0
    res = runner.invoke(root, ["create", "-p", "说：你好", "--out", str(tmp_path / "a.mp3")])
    assert res.exit_code == 0, res.output
    assert fake_ark.calls[0]["headers"]["Authorization"] == "Bearer ark-from-config"


def test_create_without_ark_key_is_config_missing(
    tmp_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SEEDAUDIO_ARK_API_KEY")
    monkeypatch.setenv("ARK_API_KEY", "ark-generic")  # deliberately not read
    res = CliRunner().invoke(root, ["create", "-p", "说：你好", "--out", str(tmp_path / "a.mp3")])
    assert res.exit_code == 2
    assert json.loads(res.output)["error"]["code"] == "CONFIG_MISSING"


def test_create_voice_ref_and_subtitle(tmp_config: Path, tmp_path: Path, fake_ark: FakeArk) -> None:
    fake_ark.subtitles = [{"format": "jsonl", "url": "https://tos.example/s.jsonl"}]
    out = tmp_path / "a.mp3"
    res = CliRunner().invoke(
        root,
        [
            "create",
            "-p",
            "用 @音频1 的音色说：你好",
            "--ref",
            "voice:multi_female_tuanzi_v3_uranus_bigtts",
            "--subtitle",
            "jsonl",
            "--watermark",
            "--out",
            str(out),
        ],
    )
    assert res.exit_code == 0, res.output
    body = fake_ark.calls[0]["body"]
    assert body["content"][1]["audio_url"] == {
        "url": "speaker://multi_female_tuanzi_v3_uranus_bigtts"
    }
    assert body["include"] == ["subtitles.jsonl"]
    assert body["watermark"] is True
    data = _data(res.output)
    assert data["references"] == 1
    assert data["subtitle_paths"] == [str(tmp_path / "a.jsonl")]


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
