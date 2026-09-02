# Running python-chat-demon tests

These are pytest files in this directory. They do **not** need Visualizer, hdlclient, Copilot CLI, or Claude CLI running.

## Setup

From this directory:

```bash
cd visualizer-chatbot/python-chat-demon
uv sync
```

`pytest` and `pytest-asyncio` are already listed in `pyproject.toml`.

If you normally start the chatbot with a custom venv instead of `uv`, use that interpreter with `-m pytest` (same commands as below).

## Hang-fix tests (oversized MCP / ACP JSON lines)

These cover the 64 KiB asyncio `StreamReader` hang: a single JSON line larger than 64 KiB used to drop the payload and leave the GUI turn waiting forever.

```bash
uv run pytest -q \
  test_jsonl_stream.py \
  test_cli_persistent_large_payload.py \
  test_githubcopilot_cli_persistent.py \
  test_claude_cli_persistent.py
```

All of those should pass.

### What each file does

| File | What it checks |
|---|---|
| `test_jsonl_stream.py` | `read_line()` reassembles lines past the 64 KiB pipe limit; `readline()` would fail and lose the buffer |
| `test_cli_persistent_large_payload.py` | Persistent Copilot ACP and Claude CLI agents complete a ~1 MB JSON line over real pipes (stub CLI, not the real binaries) |
| `test_githubcopilot_cli_persistent.py` | Copilot ACP helpers, plus: a reader failure ends the turn instead of blocking on `process.wait()` |
| `test_claude_cli_persistent.py` | Same reader-failure check for Claude, plus the rest of the Claude persistent CLI unit tests |

### One test

```bash
uv run pytest -q test_cli_persistent_large_payload.py::test_copilot_acp_turn_completes_with_oversized_json_line -v
uv run pytest -q test_cli_persistent_large_payload.py::test_claude_stream_json_turn_completes_with_oversized_json_line -v
```

### See stub / agent logs

```bash
uv run pytest -s -v test_cli_persistent_large_payload.py
```

`test_cli_persistent_large_payload.py` writes a temporary stub executable and talks to it over stdin/stdout. Expect it to finish in well under a second. If it sits for minutes, the hang is back.

## Broader suite

```bash
uv run pytest -q
```

A full run currently also fails for **unrelated** older tests (`test_permission_approval.py`, collection of `test_githubcopilot.py`). Ignore those when checking this hang fix. To skip them:

```bash
uv run pytest -q --ignore=test_githubcopilot.py --ignore=test_permission_approval.py
```

## Interpreter used by Visualizer

If `uv run` is not the process Visualizer launches:

```bash
/path/to/your/venv/bin/python3 -m pytest -q \
  test_jsonl_stream.py \
  test_cli_persistent_large_payload.py \
  test_githubcopilot_cli_persistent.py \
  test_claude_cli_persistent.py
```
