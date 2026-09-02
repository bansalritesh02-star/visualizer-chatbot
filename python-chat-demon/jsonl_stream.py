"""Unbounded newline-delimited JSON reads for the CLI provider subprocesses.

``asyncio.create_subprocess_exec`` attaches a ``StreamReader`` with a 64 KiB
limit to each pipe, and ``StreamReader.readline()`` raises ``ValueError`` *and
discards the buffered bytes* as soon as a line passes that limit.  Copilot ACP
and Claude Code both emit single-line JSON well past 64 KiB whenever an MCP
tool returns a large payload, or when a permission request carries the content
of a file the model wants to write, so the providers have to read lines without
that ceiling.
"""

from __future__ import annotations

import asyncio

# Buffer size handed to each subprocess pipe. ``read_line`` reassembles lines
# beyond this, so it only bounds how much is buffered per underlying read.
STREAM_LIMIT = 8 * 1024 * 1024

# Refuse to accumulate a single line past this, so a runaway provider surfaces
# an error instead of exhausting memory.
MAX_LINE_BYTES = 256 * 1024 * 1024


async def read_line(
    stream: asyncio.StreamReader, *, max_bytes: int = MAX_LINE_BYTES
) -> bytes:
    """Read one newline-terminated line of any length.

    Returns ``b""`` at EOF, and the trailing newline when the line has one.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        try:
            chunks.append(await stream.readuntil(b"\n"))
            break
        except asyncio.IncompleteReadError as exc:
            chunks.append(exc.partial)
            break
        except asyncio.LimitOverrunError as exc:
            # No newline within the limit. Unlike readline(), readuntil() leaves
            # the scanned bytes in the buffer, so they can be drained and the
            # search continued instead of losing the line.
            chunk = await stream.readexactly(exc.consumed)
            chunks.append(chunk)
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(
                    f"Provider sent a single line larger than {max_bytes} bytes "
                    "without a newline"
                ) from exc
    return b"".join(chunks)
