# tests/unit/core/test_request.py
from __future__ import annotations

from typing import Any

import pytest

from seedaudio_cli.core.request import (
    DEFAULT_MODEL,
    RequestParams,
    build_tts_body,
    deep_merge,
    ext_for,
    looks_like_legacy_voice,
)
from seedaudio_cli.framework.errors import CliError

VOICE = "multi_female_tuanzi_v3_uranus_bigtts"


def _p(**kw: Any) -> RequestParams:
    return RequestParams(voice=VOICE, **kw)


def test_minimal_body() -> None:
    body = build_tts_body(text="你好", params=_p())
    assert body == {
        "model_id": DEFAULT_MODEL,
        "text": "你好",
        "output_format": {"format": "mp3", "sample_rate": 24000},
    }
    assert "voice" not in body and "speaker" not in body  # voice goes in the URL


def test_wav_requests_pcm() -> None:
    body = build_tts_body(text="hi", params=_p(encoding="wav", sample_rate=16000))
    assert body["output_format"] == {"format": "pcm", "sample_rate": 16000}
    assert ext_for("wav") == "wav"
    assert ext_for("ogg_opus") == "ogg"


def test_ogg_opus_defaults_to_48k_and_rejects_others() -> None:
    body = build_tts_body(text="hi", params=_p(encoding="ogg_opus"))
    assert body["output_format"]["sample_rate"] == 48000
    with pytest.raises(CliError):
        build_tts_body(text="hi", params=_p(encoding="ogg_opus", sample_rate=24000))


def test_full_body_maps_every_flag() -> None:
    body = build_tts_body(
        text="[happy] 你好",
        params=_p(
            model="doubao-seed-tts-3.0",
            bit_rate=160000,
            speed=1.2,
            volume=0.8,
            pitch=-3,
            instructions=["温柔自然"],
            language="zh-CN-x-sichuan",
            dialect_boost=True,
            similarity_boost=True,
            pronounce=["北京/(bei3)(jing1)"],
            markdown=True,
            subtitle=True,
            silence_ms=500,
        ),
    )
    assert body["language_code"] == "zh-CN-x-sichuan"
    assert body["output_format"] == {"format": "mp3", "sample_rate": 24000, "bit_rate": 160000}
    assert body["voice_settings"] == {
        "speed": 1.2,
        "volume": 0.8,
        "pitch": -3,
        "instructions": ["温柔自然"],
        "dialect_boost": True,
        "similarity_boost": True,
    }
    assert body["pronunciation_dictionary"] == {"tone": ["北京/(bei3)(jing1)"]}
    assert body["enable_subtitle"] is True
    assert body["enable_markdown_filter"] is True
    assert body["silence_duration"] == 500


def test_ssml_uses_ssml_field() -> None:
    body = build_tts_body(text="<speak>hi</speak>", params=_p(ssml=True))
    assert body["ssml"] == "<speak>hi</speak>"
    assert "text" not in body


@pytest.mark.parametrize(
    "kw",
    [
        {"speed": 2.5},
        {"volume": 0.1},
        {"pitch": 13},
        {"silence_ms": 30001},
        {"sample_rate": 12345},
        {"bit_rate": 128000},
        {"bit_rate": 64000, "encoding": "pcm"},
        {"bit_rate": 160000, "sample_rate": 8000},
        {"pronounce": ["北京"]},
        {"pronounce": ["/(bei3)"]},
        {"instructions": ["  "]},
        {"encoding": "flac"},
    ],
)
def test_invalid_params(kw) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(CliError) as ei:
        build_tts_body(text="hi", params=_p(**kw))
    assert ei.value.code == "INVALID_INPUT"


def test_missing_text_voice_and_too_long() -> None:
    with pytest.raises(CliError):
        build_tts_body(text="", params=_p())
    with pytest.raises(CliError):
        build_tts_body(text="hi", params=RequestParams())
    with pytest.raises(CliError) as ei:
        build_tts_body(text="字" * 10001, params=_p())
    assert "10000" in ei.value.message


def test_deep_merge_overrides_leaves_and_keeps_siblings() -> None:
    base = {"watermark": {"aigc_watermark": True}, "output_format": {"bit_rate": 64000}}
    over = {"output_format": {"format": "mp3", "sample_rate": 24000}, "text": "x"}
    assert deep_merge(base, over) == {
        "watermark": {"aigc_watermark": True},
        "output_format": {"bit_rate": 64000, "format": "mp3", "sample_rate": 24000},
        "text": "x",
    }


def test_looks_like_legacy_voice() -> None:
    assert looks_like_legacy_voice("zh_female_vv_uranus_bigtts")
    assert looks_like_legacy_voice("BV001_streaming")
    assert not looks_like_legacy_voice(VOICE)
    assert not looks_like_legacy_voice("S_gReUP2I72")
