# tests/unit/framework/test_envelope.py
from __future__ import annotations

import json

import pytest

from seedaudio_cli.framework.envelope import Failure, Success, render
from seedaudio_cli.framework.errors import CliError
from seedaudio_cli.framework.jq import apply_jq, parse_jq


def test_success_render_json() -> None:
    out = json.loads(render(Success(data={"a": 1})))
    assert out == {"ok": True, "data": {"a": 1}}


def test_failure_render_json_with_details() -> None:
    out = json.loads(render(Failure(code="X", message="bad", details={"k": "v"})))
    assert out == {"ok": False, "error": {"code": "X", "message": "bad", "details": {"k": "v"}}}


def test_apply_jq_dotted_path() -> None:
    env = Success(data={"audio": {"path": "/tmp/a.mp3"}})
    assert apply_jq(env, ".audio.path").data == "/tmp/a.mp3"


def test_apply_jq_array_index() -> None:
    env = Success(data={"voices": [{"id": "a"}, {"id": "b"}]})
    assert apply_jq(env, ".voices[1].id").data == "b"


def test_apply_jq_missing_returns_none() -> None:
    assert apply_jq(Success(data={"a": 1}), ".nope.deep").data is None


def test_apply_jq_identity_and_leading_index() -> None:
    assert apply_jq(Success(data={"a": 1}), ".").data == {"a": 1}
    assert apply_jq(Success(data=[{"a": 1}, {"a": 2}]), ".[1].a").data == 2
    assert apply_jq(Success(data={"m": [[0, 1], [2, 3]]}), ".m[1][0]").data == 2


def test_parse_jq_returns_path() -> None:
    assert parse_jq(".") == ()
    assert parse_jq(".voices[0].id") == ("voices", 0, "id")


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "bytes",
        "{bytes,subtitle_path}",
        ".bytes,.voice",
        ".a | .b",
        ".a.",
        "..a",
        ".a[",
        ".a[x]",
        ".1a",
        ".a b",
        ".voices[]",
    ],
)
def test_parse_jq_rejects_unsupported(expr: str) -> None:
    with pytest.raises(CliError) as ei:
        parse_jq(expr)
    assert ei.value.code == "INVALID_INPUT"
    assert ei.value.details == {"jq": expr}


def test_failure_always_json_even_in_table_mode() -> None:
    out = json.loads(render(Failure(code="X", message="bad"), fmt="table"))
    assert out["ok"] is False


def test_table_renders_dict() -> None:
    text = render(Success(data={"voice": "vv", "bytes": 10}), fmt="table")
    assert "voice" in text and "vv" in text
