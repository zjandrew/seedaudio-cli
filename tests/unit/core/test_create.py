# tests/unit/core/test_create.py
from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from seedaudio_cli.core.client import ArkAuth
from seedaudio_cli.core.create import (
    MODEL,
    CreateParams,
    Reference,
    _post_create,  # pyright: ignore[reportPrivateUsage]
    ark_error,
    build_create_body,
    create_audio,
    parse_ref,
    voice_url,
)
from seedaudio_cli.framework.errors import CliError
from tests.conftest import FakeArk

ARK = ArkAuth(api_key="ark-k", endpoint="https://ark.example")


def test_parse_ref_kinds() -> None:
    assert parse_ref("voice:multi_female_tuanzi_v3_uranus_bigtts") == Reference(
        kind="voice", value="multi_female_tuanzi_v3_uranus_bigtts", is_url=False
    )
    assert parse_ref("audio:https://x/a.mp3").is_url
    assert parse_ref("video:tos://bucket/v.mp4").is_url
    assert not parse_ref("image:./a.png").is_url


@pytest.mark.parametrize("bad", ["voice", "foo:bar", "audio:", ":x"])
def test_parse_ref_rejects(bad: str) -> None:
    with pytest.raises(CliError):
        parse_ref(bad)


def test_voice_url() -> None:
    assert voice_url("zh_female_vv_uranus_bigtts") == "speaker://zh_female_vv_uranus_bigtts"
    assert voice_url("file-v-20261201-abc") == "file://file-v-20261201-abc"
    assert voice_url("speaker://x") == "speaker://x"


def test_text_only_body_has_no_role_and_no_audio_config() -> None:
    body = build_create_body(prompt="用温柔的女声说：你好。", refs=[], params=CreateParams())
    assert body == {
        "model": MODEL,
        "content": [{"type": "text", "text": "用温柔的女声说：你好。"}],
        "output_format": "mp3",
    }


def test_voice_and_audio_refs(tmp_path: Path) -> None:
    wav = tmp_path / "ref.wav"
    wav.write_bytes(b"RIFFfake")
    body = build_create_body(
        prompt="用 @音频1 的音色说：你好",
        refs=[parse_ref("voice:multi_female_tuanzi_v3_uranus_bigtts"), parse_ref(f"audio:{wav}")],
        params=CreateParams(),
    )
    voice_item, audio_item = body["content"][1], body["content"][2]
    assert voice_item == {
        "type": "audio_url",
        "role": "reference_audio",
        "audio_url": {"url": "speaker://multi_female_tuanzi_v3_uranus_bigtts"},
    }
    expected = "data:audio/wav;base64," + base64.b64encode(b"RIFFfake").decode()
    assert audio_item["audio_url"]["url"] == expected
    assert audio_item["role"] == "reference_audio"


def test_image_and_video_items(tmp_path: Path) -> None:
    jpg = tmp_path / "a.JPG"
    jpg.write_bytes(b"\xff\xd8")
    body = build_create_body(prompt="p", refs=[parse_ref(f"image:{jpg}")], params=CreateParams())
    item = body["content"][1]
    assert item["type"] == "image_url" and item["role"] == "reference_image"
    assert item["image_url"]["url"].startswith("data:image/jpeg;base64,")

    body = build_create_body(
        prompt="p", refs=[parse_ref("video:https://x/v.mp4")], params=CreateParams()
    )
    assert body["content"][1] == {
        "type": "video_url",
        "role": "reference_video",
        "video_url": {"url": "https://x/v.mp4"},
    }


def test_all_options_map() -> None:
    body = build_create_body(
        prompt="p",
        refs=[],
        params=CreateParams(
            model="ep-123",
            output_format="wav",
            sample_rate=48000,
            speech_rate=10,
            loudness_rate=-5,
            pitch_rate=2,
            subtitle="jsonl",
            watermark=True,
        ),
    )
    assert body["model"] == "ep-123"
    assert body["output_format"] == "wav"
    assert body["audio_config"] == {
        "sample_rate": 48000,
        "speech_rate": 10,
        "loudness_rate": -5,
        "pitch_rate": 2,
    }
    assert body["include"] == ["subtitles.jsonl"]
    assert body["watermark"] is True


@pytest.mark.parametrize(
    ("refs", "params"),
    [
        (["image:https://x/a.png", "voice:v"], {}),
        (["image:https://x/a.png", "video:https://x/v.mp4"], {}),
        (["image:https://x/a.png", "image:https://x/b.png"], {}),
        (["video:https://x/a.mp4", "video:https://x/b.mp4"], {}),
        ([f"voice:v{i}" for i in range(7)], {}),
        (["video:./local.mp4"], {}),
        ([], {"sample_rate": 40000}),
        ([], {"output_format": "ogg_opus", "sample_rate": 24000}),
        ([], {"speech_rate": 101}),
        ([], {"pitch_rate": -13}),
        ([], {"subtitle": "vtt"}),
    ],
)
def test_invalid_inputs(refs: list[str], params: dict[str, Any]) -> None:
    with pytest.raises(CliError) as ei:
        build_create_body(
            prompt="p", refs=[parse_ref(r) for r in refs], params=CreateParams(**params)
        )
    assert ei.value.code == "INVALID_INPUT"


def test_prompt_limits() -> None:
    with pytest.raises(CliError):
        build_create_body(prompt="", refs=[], params=CreateParams())
    build_create_body(prompt="字" * 10000, refs=[], params=CreateParams())
    with pytest.raises(CliError):
        build_create_body(prompt="字" * 10001, refs=[], params=CreateParams())


def test_audio_ref_format_and_size(tmp_path: Path) -> None:
    ogg = tmp_path / "a.ogg"
    ogg.write_bytes(b"x")
    with pytest.raises(CliError) as ei:
        build_create_body(prompt="p", refs=[parse_ref(f"audio:{ogg}")], params=CreateParams())
    assert "wav" in ei.value.message
    with pytest.raises(CliError) as ei:
        build_create_body(prompt="p", refs=[parse_ref("audio:/nope/x.wav")], params=CreateParams())
    assert ei.value.code == "IO_ERROR"


def test_create_audio_downloads_audio_and_subtitles(tmp_path: Path) -> None:
    fake = FakeArk(subtitles=[{"format": "srt", "url": "https://tos.example/s.srt"}])
    out = tmp_path / "clip.mp3"
    result = create_audio(
        auth=ARK,
        body={"model": MODEL, "output_format": "mp3"},
        out_path=out,
        post=fake.post,
        download=fake.download,
    )
    assert fake.calls[0]["url"] == "https://ark.example/api/v3/contents/generations"
    assert fake.calls[0]["headers"] == {"Authorization": "Bearer ark-k"}
    assert out.read_bytes() == b"FAKEAUDIOBYTES"
    assert result.audio_bytes == len(b"FAKEAUDIOBYTES")
    assert result.url == "https://tos.example/a.mp3"
    assert result.subtitle_paths == [tmp_path / "clip.srt"]
    assert (result.duration_ms, result.final_duration_ms) == (880, 798)
    assert result.response_id == "0217-req"


def test_create_audio_without_audios_raises(tmp_path: Path) -> None:
    fake = FakeArk(response_extra={"content": {"audios": []}})
    with pytest.raises(CliError) as ei:
        create_audio(
            auth=ARK, body={}, out_path=tmp_path / "x.mp3", post=fake.post, download=fake.download
        )
    assert ei.value.code == "API_ERROR"


@pytest.mark.parametrize(
    ("status", "error", "hint_part"),
    [
        (
            401,
            {
                "code": "AuthenticationError",
                "message": "The API key is forbidden by IP whitelist setting. clientIP: 1.2.3.4",
            },
            "whitelist",
        ),
        (
            401,
            {"code": "AuthenticationError", "message": "The API key doesn't exist."},
            "Ark API key",
        ),
        (400, {"code": "SpeechContentNotSpecifiedByPrompt", "message": "x"}, "exact words"),
        (
            404,
            {"code": "ResourceNotFound", "message": "S_x", "param": "content[1].audio_url.url"},
            "cloned S_ voices",
        ),
    ],
)
def test_ark_error_hints(status: int, error: dict[str, Any], hint_part: str) -> None:
    err = ark_error(status, json.dumps({"error": error}))
    assert err.code == "API_ERROR"
    assert err.details is not None
    assert err.details["error"] == error
    assert hint_part in err.details["hint"]


def test_ark_error_non_json_body() -> None:
    err = ark_error(502, "<html>bad gateway</html>")
    assert "bad gateway" in err.message


@respx.mock
def test_post_create_raises_on_http_error() -> None:
    respx.post("https://ark.example/x").mock(
        return_value=httpx.Response(
            400, json={"error": {"code": "MissingParameter", "message": "m"}}
        )
    )
    with pytest.raises(CliError) as ei:
        _post_create(url="https://ark.example/x", headers={}, body={}, timeout=5)
    assert ei.value.details is not None
    assert ei.value.details["status"] == 400
