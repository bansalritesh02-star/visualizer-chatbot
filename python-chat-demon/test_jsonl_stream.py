"""Tests for reading provider JSON lines that exceed the asyncio pipe limit.

A big MCP result, or a permission request carrying file content, arrives as a
single stdout line far larger than asyncio's default 64 KiB StreamReader limit.
``StreamReader.readline()`` both fails and drops the buffer in that case, which
used to strand the persistent CLI turns with no error and no permission prompt.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from jsonl_stream import MAX_LINE_BYTES, STREAM_LIMIT, read_line


def _feed(payload: bytes, limit: int) -> asyncio.StreamReader:
    stream = asyncio.StreamReader(limit=limit)
    stream.feed_data(payload)
    stream.feed_eof()
    return stream


@pytest.mark.asyncio
async def test_reads_line_far_larger_than_the_stream_limit():
    limit = 1024
    big = json.dumps({"variables": ["sig_%d" % i for i in range(20000)]}).encode()
    assert len(big) > limit * 10

    stream = _feed(big + b"\n" + b'{"next":1}\n', limit=limit)

    assert await read_line(stream) == big + b"\n"
    assert await read_line(stream) == b'{"next":1}\n'
    assert await read_line(stream) == b""


@pytest.mark.asyncio
async def test_oversized_line_survives_json_decoding():
    limit = 256
    payload = {"result": "x" * 5000, "tool": "get_variables"}
    stream = _feed(json.dumps(payload).encode() + b"\n", limit=limit)

    assert json.loads(await read_line(stream)) == payload


@pytest.mark.asyncio
async def test_readline_would_have_lost_the_same_line():
    """Guards the reason read_line exists rather than plain readline()."""
    limit = 1024
    big = b"x" * (limit * 8)
    stream = _feed(big + b"\n", limit=limit)

    with pytest.raises(ValueError, match="limit"):
        await stream.readline()
    # readline() also drops what it buffered, so the payload is unrecoverable.
    assert await stream.readline() != big + b"\n"


@pytest.mark.asyncio
async def test_unterminated_final_line_is_returned_at_eof():
    stream = _feed(b'{"partial":true}', limit=STREAM_LIMIT)

    assert await read_line(stream) == b'{"partial":true}'
    assert await read_line(stream) == b""


@pytest.mark.asyncio
async def test_eof_returns_empty_bytes():
    assert await read_line(_feed(b"", limit=STREAM_LIMIT)) == b""


@pytest.mark.asyncio
async def test_runaway_line_without_newline_raises_instead_of_hanging():
    limit = 256
    stream = _feed(b"y" * 4096, limit=limit)

    with pytest.raises(ValueError, match="larger than"):
        await read_line(stream, max_bytes=1024)


def test_stream_limit_is_well_above_the_asyncio_default():
    assert STREAM_LIMIT > 64 * 1024
    assert MAX_LINE_BYTES > STREAM_LIMIT
