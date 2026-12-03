# tests/integration/test_synthesize.py
from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from seedaudio_cli.__main__ import root
from tests.conftest import DEFAULT_AUDIO, TTS3_VOICE, FakeStream, tts_events


def _data(result_output: str) -> dict[str, Any]:
    payload = json.loads(result_output)
    assert payload["ok"] is True, payload
    return payload["data"]


def test_dry_run_prints_3_0_request(tmp_config: Path) -> None:
    res = CliRunner().invoke(
        root,
        ["--dry-run", "synthesize", "-p", "你好", "--voice", TTS3_VOICE, "--instruct", "温柔"],
    )
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert data["would_call"] == (
        f"POST https://voice.cn-beijing.volces.com/api/v3/text-to-speech/{TTS3_VOICE}/streaming"
    )
    assert data["request"]["text"] == "你好"
    assert data["request"]["model_id"] == "doubao-seed-tts-3.0"
    assert data["request"]["voice_settings"] == {"instructions": ["温柔"]}


def test_dry_run_needs_no_key(tmp_config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEEDAUDIO_API_KEY")
    res = CliRunner().invoke(root, ["--dry-run", "synthesize", "-p", "hi", "--voice", TTS3_VOICE])
    assert res.exit_code == 0, res.output


def test_synthesize_writes_file(tmp_config: Path, tmp_path: Path, fake_tts: FakeStream) -> None:
    out = tmp_path / "hello.mp3"
    res = CliRunner().invoke(
        root, ["synthesize", "-p", "你好", "--voice", TTS3_VOICE, "--out", str(out)]
    )
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert data["audio_path"] == str(out)
    assert data["bytes"] == len(DEFAULT_AUDIO)
    assert data["voice"] == TTS3_VOICE
    assert data["model"] == "doubao-seed-tts-3.0"
    assert data["session_id"] == "sess-1"
    assert out.read_bytes() == DEFAULT_AUDIO
    call = fake_tts.calls[0]
    assert call["url"].endswith(f"/text-to-speech/{TTS3_VOICE}/streaming")
    assert call["headers"]["X-Api-Key"] == "sk-test-1234567890"
    assert "X-Api-Resource-Id" not in call["headers"]


def test_wav_is_pcm_on_the_wire_and_riff_on_disk(
    tmp_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pcm = b"\x10\x00" * 64
    fake = FakeStream(chunks=tts_events(pcm))
    monkeypatch.setattr("seedaudio_cli.core.synth._stream_chunks", fake)
    out = tmp_path / "a.wav"
    res = CliRunner().invoke(
        root,
        ["synthesize", "-p", "hi", "--voice", TTS3_VOICE, "--encoding", "wav", "--out", str(out)],
    )
    assert res.exit_code == 0, res.output
    assert fake.calls[0]["body"]["output_format"]["format"] == "pcm"
    with wave.open(str(out), "rb") as w:
        assert w.getframerate() == 24000
        assert w.readframes(w.getnframes()) == pcm


def test_new_flags_reach_the_body(tmp_config: Path, tmp_path: Path, fake_tts: FakeStream) -> None:
    res = CliRunner().invoke(
        root,
        [
            "synthesize",
            "-p",
            "[happy] 北京欢迎你",
            "--voice",
            TTS3_VOICE,
            "--speed",
            "1.25",
            "--volume",
            "0.9",
            "--pitch",
            "2",
            "--language",
            "zh-CN-x-sichuan",
            "--dialect-boost",
            "--pronounce",
            "北京/(bei3)(jing1)",
            "--markdown",
            "--silence-ms",
            "300",
            "--out",
            str(tmp_path / "a.mp3"),
        ],
    )
    assert res.exit_code == 0, res.output
    body = fake_tts.calls[0]["body"]
    assert body["voice_settings"] == {
        "speed": 1.25,
        "volume": 0.9,
        "pitch": 2,
        "dialect_boost": True,
    }
    assert body["language_code"] == "zh-CN-x-sichuan"
    assert body["pronunciation_dictionary"] == {"tone": ["北京/(bei3)(jing1)"]}
    assert body["enable_markdown_filter"] is True
    assert body["silence_duration"] == 300


def test_from_json_is_deep_merged(tmp_config: Path, tmp_path: Path, fake_tts: FakeStream) -> None:
    base = tmp_path / "base.json"
    base.write_text(
        json.dumps(
            {
                "model_id": "doubao-seed-tts-3.0-custom",
                "session_id": "conv-1",
                "watermark": {"aigc_watermark": True},
                "voice_settings": {"instructions": ["沉稳"]},
            }
        )
    )
    res = CliRunner().invoke(
        root,
        [
            "synthesize",
            "-p",
            "hi",
            "--voice",
            TTS3_VOICE,
            "--speed",
            "1.1",
            "--from-json",
            str(base),
            "--out",
            str(tmp_path / "a.mp3"),
        ],
    )
    assert res.exit_code == 0, res.output
    body = fake_tts.calls[0]["body"]
    assert body["model_id"] == "doubao-seed-tts-3.0-custom"
    assert body["session_id"] == "conv-1"
    assert body["watermark"] == {"aigc_watermark": True}
    assert body["voice_settings"] == {"instructions": ["沉稳"], "speed": 1.1}


def test_missing_voice_is_invalid_input(tmp_config: Path) -> None:
    res = CliRunner().invoke(root, ["synthesize", "-p", "你好"])
    assert res.exit_code == 2
    assert json.loads(res.output)["error"]["code"] == "INVALID_INPUT"


def test_out_of_range_speed_is_invalid(tmp_config: Path) -> None:
    res = CliRunner().invoke(
        root, ["synthesize", "-p", "hi", "--voice", TTS3_VOICE, "--speed", "3"]
    )
    assert res.exit_code == 2


def test_missing_key_is_config_missing(
    tmp_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SEEDAUDIO_API_KEY", raising=False)
    res = CliRunner().invoke(
        root, ["synthesize", "-p", "你好", "--voice", TTS3_VOICE, "--out", str(tmp_path / "x.mp3")]
    )
    assert res.exit_code == 2
    assert json.loads(res.output)["error"]["code"] == "CONFIG_MISSING"


def test_api_error_exit_code_and_hint(
    tmp_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeStream(
        chunks=[
            {
                "event": "http_error",
                "status": 403,
                "error": {"message": "resource ID is mismatched with speaker related resource"},
            }
        ]
    )
    monkeypatch.setattr("seedaudio_cli.core.synth._stream_chunks", fake)
    res = CliRunner().invoke(
        root,
        [
            "synthesize",
            "-p",
            "hi",
            "--voice",
            "zh_female_vv_uranus_bigtts",
            "--out",
            str(tmp_path / "a.mp3"),
        ],
    )
    assert res.exit_code == 4
    err = json.loads(res.output)["error"]
    assert err["code"] == "API_ERROR"
    assert "seedaudio-cli voices" in err["details"]["hint"]


def test_subtitle_writes_native_words(
    tmp_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    words = [{"word": "你", "startTime": 0.06, "endTime": 0.19, "confidence": 0.7}]
    fake = FakeStream(chunks=tts_events(b"AUD", words=words))
    monkeypatch.setattr("seedaudio_cli.core.synth._stream_chunks", fake)
    out = tmp_path / "clip.mp3"
    res = CliRunner().invoke(
        root,
        ["synthesize", "-p", "你好", "--voice", TTS3_VOICE, "--subtitle", "--out", str(out)],
    )
    assert res.exit_code == 0, res.output
    assert fake.calls[0]["body"]["enable_subtitle"] is True
    sub = Path(_data(res.output)["subtitle_path"])
    assert sub.name == "clip.mp3.words.json"
    assert json.loads(sub.read_text()) == words


def test_default_voice_from_profile(tmp_config: Path, tmp_path: Path, fake_tts: FakeStream) -> None:
    runner = CliRunner()
    assert runner.invoke(root, ["config", "set", "default_voice", TTS3_VOICE]).exit_code == 0
    res = runner.invoke(root, ["synthesize", "-p", "hi", "--out", str(tmp_path / "a.mp3")])
    assert res.exit_code == 0, res.output
    assert _data(res.output)["voice"] == TTS3_VOICE


def test_resource_id_flag_is_gone(tmp_config: Path) -> None:
    res = CliRunner().invoke(root, ["--resource-id", "x", "voices"])
    assert res.exit_code == 2


def test_jq_selects_field(tmp_config: Path, tmp_path: Path, fake_tts: FakeStream) -> None:
    out = tmp_path / "a.mp3"
    res = CliRunner().invoke(
        root, ["--jq", ".bytes", "synthesize", "-p", "hi", "--voice", TTS3_VOICE, "--out", str(out)]
    )
    assert res.exit_code == 0, res.output
    assert json.loads(res.output) == {"ok": True, "data": len(DEFAULT_AUDIO)}


def test_bad_jq_fails_before_any_request(
    tmp_config: Path, tmp_path: Path, fake_tts: FakeStream
) -> None:
    out = tmp_path / "a.mp3"
    res = CliRunner().invoke(
        root,
        ["--jq", "{bytes}", "synthesize", "-p", "hi", "--voice", TTS3_VOICE, "--out", str(out)],
    )
    assert res.exit_code == 2, res.output
    err = json.loads(res.output)["error"]
    assert err["code"] == "INVALID_INPUT"
    assert "{bytes}" in err["message"]
    assert fake_tts.calls == []
    assert not out.exists()
