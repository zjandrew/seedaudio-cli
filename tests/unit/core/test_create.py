# tests/unit/core/test_create.py
from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import pytest

from seedaudio_cli.core.client import Auth
from seedaudio_cli.core.create import (
    CreateParams,
    Reference,
    build_create_body,
    create_audio,
    parse_ref,
)
from seedaudio_cli.framework.errors import CliError

AUTH = Auth(api_key="k", endpoint="https://h", resource_id="seed-tts-2.0")


def test_parse_ref_kinds() -> None:
    assert parse_ref("voice:zh_female_vv") == Reference("voice", "zh_female_vv", False)
    assert parse_ref("audio:./a.wav") == Reference("audio", "./a.wav", False)
    assert parse_ref("audio:https://h/x.wav") == Reference("audio", "https://h/x.wav", True)
    assert parse_ref("image:c.png") == Reference("image", "c.png", False)


def test_parse_ref_bad() -> None:
    with pytest.raises(CliError):
        parse_ref("bogus:x")
    with pytest.raises(CliError):
        parse_ref("voice:")


def test_body_pure_text() -> None:
    body = build_create_body(text_prompt="下雨的声音", refs=[], params=CreateParams())
    assert body["model"] == "seed-audio-1.0"
    assert body["text_prompt"] == "下雨的声音"
    assert body["audio_config"] == {"format": "mp3", "sample_rate": 24000}
    assert "references" not in body


def test_body_voice_ref() -> None:
    refs = [parse_ref("voice:zh_male_x")]
    body = build_create_body(text_prompt="用 @音频1 说", refs=refs, params=CreateParams())
    assert body["references"] == [{"speaker": "zh_male_x"}]


def test_body_audio_url_ref() -> None:
    refs = [parse_ref("audio:https://h/a.wav")]
    body = build_create_body(text_prompt="t", refs=refs, params=CreateParams())
    assert body["references"] == [{"audio_url": "https://h/a.wav"}]


def test_body_audio_file_ref(tmp_path: Path) -> None:
    f = tmp_path / "s.wav"
    f.write_bytes(b"RIFFfake")
    refs = [parse_ref(f"audio:{f}")]
    body = build_create_body(text_prompt="t", refs=refs, params=CreateParams())
    item: dict[str, Any] = body["references"][0]
    assert base64.b64decode(item["audio_data"]) == b"RIFFfake"


def test_body_image_audio_conflict() -> None:
    refs = [parse_ref("image:https://h/c.png"), parse_ref("voice:v")]
    with pytest.raises(CliError) as ei:
        build_create_body(text_prompt="t", refs=refs, params=CreateParams())
    assert ei.value.code == "INVALID_INPUT"


def test_body_too_many_audio() -> None:
    refs = [parse_ref(f"voice:v{i}") for i in range(4)]
    with pytest.raises(CliError):
        build_create_body(text_prompt="t", refs=refs, params=CreateParams())


def test_body_too_many_images() -> None:
    refs = [parse_ref("image:https://h/a.png"), parse_ref("image:https://h/b.png")]
    with pytest.raises(CliError):
        build_create_body(text_prompt="t", refs=refs, params=CreateParams())


def test_body_prompt_required_and_capped() -> None:
    with pytest.raises(CliError):
        build_create_body(text_prompt="", refs=[], params=CreateParams())
    with pytest.raises(CliError):
        build_create_body(text_prompt="x" * 2049, refs=[], params=CreateParams())


def test_body_ranges_and_watermark() -> None:
    with pytest.raises(CliError):
        build_create_body(text_prompt="t", refs=[], params=CreateParams(pitch_rate=20))
    body = build_create_body(
        text_prompt="t", refs=[], params=CreateParams(speech_rate=10, pitch_rate=3, watermark=True)
    )
    assert body["audio_config"]["speech_rate"] == 10
    assert body["audio_config"]["pitch_rate"] == 3
    assert body["watermark"] == {"aigc_watermark": True}


def test_unsupported_audio_format(tmp_path: Path) -> None:
    f = tmp_path / "s.flac"
    f.write_bytes(b"x")
    with pytest.raises(CliError):
        build_create_body(text_prompt="t", refs=[parse_ref(f"audio:{f}")], params=CreateParams())


def _post_ok(audio: bytes):  # type: ignore[no-untyped-def]
    def _p(
        *, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        return {
            "code": 0,
            "audio": base64.b64encode(audio).decode("ascii"),
            "original_duration": 5.5,
            "url": "https://h/out.mp3",
        }

    return _p


def test_create_audio_writes_and_returns(tmp_path: Path) -> None:
    out = tmp_path / "a.mp3"
    result = create_audio(
        auth=AUTH,
        request_id="rid",
        body={"model": "seed-audio-1.0"},
        out_path=out,
        post=_post_ok(b"AUDIOBYTES"),
    )
    assert out.read_bytes() == b"AUDIOBYTES"
    assert result.audio_bytes == 10
    assert result.original_duration == 5.5
    assert result.url == "https://h/out.mp3"


def test_create_audio_no_audio_raises(tmp_path: Path) -> None:
    def _post_err(**_: Any) -> dict[str, Any]:
        return {"code": 40000001, "message": "bad reference"}

    with pytest.raises(CliError) as ei:
        create_audio(
            auth=AUTH, request_id="r", body={}, out_path=tmp_path / "a.mp3", post=_post_err
        )
    assert ei.value.code == "API_ERROR"
    assert "bad reference" in ei.value.message
