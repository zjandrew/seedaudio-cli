# tests/integration/test_dialogue.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from seedaudio_cli.__main__ import root
from tests.conftest import DEFAULT_AUDIO, FakeStream

V1 = "multi_male_m191_v3_uranus_bigtts"
V2 = "multi_female_tuanzi_v3_uranus_bigtts"
V3 = "multi_male_taocheng_v3_uranus_bigtts"

SCRIPT = "旁白: 夜深了。\n小美: 你回来啦？\n阿强: 嗯，堵车了。"


def _envelope(output: str) -> dict[str, Any]:
    return json.loads(output[output.index("{") :])


def _data(output: str) -> dict[str, Any]:
    payload = _envelope(output)
    assert payload["ok"] is True, payload
    return payload["data"]


def _run(args: list[str], **kw: Any):  # type: ignore[no-untyped-def]
    return CliRunner().invoke(root, args, **kw)


def test_dry_run_lists_lines_and_roles(tmp_config: Path) -> None:
    res = _run(
        [
            "--dry-run",
            "dialogue",
            "-p",
            SCRIPT,
            "--voice",
            f"旁白={V1}",
            "--voice",
            f"小美={V2}",
            "--voice",
            f"阿强={V3}",
        ]
    )
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert data["lines"] == 3
    assert set(data["roles"]) == {"旁白", "小美", "阿强"}


def test_missing_voice_for_role(tmp_config: Path) -> None:
    res = _run(["--dry-run", "dialogue", "-p", SCRIPT, "--voice", "旁白=v1"])
    assert res.exit_code == 2
    assert _envelope(res.output)["error"]["code"] == "INVALID_INPUT"


def test_dialogue_concats_in_order(
    tmp_config: Path, tmp_path: Path, fake_tts: FakeStream, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("seedaudio_cli.core.concat.have_ffmpeg", lambda: False)
    out = tmp_path / "dlg.pcm"
    res = _run(
        [
            "dialogue",
            "-p",
            SCRIPT,
            "--encoding",
            "pcm",
            "--out",
            str(out),
            "--voice",
            f"旁白={V1}",
            "--voice",
            f"小美={V2}",
            "--voice",
            f"阿强={V3}",
        ]
    )
    assert res.exit_code == 0, res.output
    data = _data(res.output)
    assert data["lines"] == 3
    assert out.read_bytes() == DEFAULT_AUDIO * 3
    # One request per line, voice in the URL path.
    assert [c["url"].split("/")[-2] for c in fake_tts.calls] == [V1, V2, V3]
    assert [c["body"]["text"] for c in fake_tts.calls] == ["夜深了。", "你回来啦？", "嗯，堵车了。"]


def test_dialogue_wav_concat_without_ffmpeg(
    tmp_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wave

    from tests.conftest import tts_events

    monkeypatch.setattr("seedaudio_cli.core.concat.have_ffmpeg", lambda: False)
    fake = FakeStream(chunks=tts_events(b"\x01\x00" * 10))
    monkeypatch.setattr("seedaudio_cli.core.synth._stream_chunks", fake)
    out = tmp_path / "dlg.wav"
    res = _run(
        [
            "dialogue",
            "-p",
            SCRIPT,
            "--encoding",
            "wav",
            "--language",
            "zh",
            "--pronounce",
            "堵车/(du3)(che1)",
            "--out",
            str(out),
            "--voice",
            f"旁白={V1}",
            "--voice",
            f"小美={V2}",
            "--voice",
            f"阿强={V3}",
        ]
    )
    assert res.exit_code == 0, res.output
    assert _data(res.output)["concat"] == "wav"
    with wave.open(str(out), "rb") as w:
        assert w.getnframes() == 30  # 3 lines x 10 frames
    body = fake.calls[2]["body"]
    assert body["output_format"]["format"] == "pcm"
    assert body["language_code"] == "zh"
    assert body["pronunciation_dictionary"] == {"tone": ["堵车/(du3)(che1)"]}


def test_dialogue_per_role_instruct(
    tmp_config: Path, tmp_path: Path, fake_tts: FakeStream, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("seedaudio_cli.core.concat.have_ffmpeg", lambda: False)
    res = _run(
        [
            "dialogue",
            "-p",
            "小美: 你好。",
            "--encoding",
            "pcm",
            "--out",
            str(tmp_path / "a.pcm"),
            "--voice",
            f"小美={V2}",
            "--instruct",
            "小美=用温柔的语气说",
        ]
    )
    assert res.exit_code == 0, res.output
    body = fake_tts.calls[0]["body"]
    assert body["voice_settings"] == {"instructions": ["用温柔的语气说"]}
