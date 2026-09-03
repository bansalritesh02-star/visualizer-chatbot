# Running python-chat-demon smoke tests

These are pytest files in the `smoke_tests/` directory. They do **not** need Visualizer, hdlclient, Copilot CLI, or Claude CLI running.

## Directory Organization

- **`smoke_tests/`** — Automated pytest test suite (7 tests)
- **`demo/`** — Demo and example scripts (not run as tests)

## Setup

From the python-chat-demon directory:

```bash
cd visualizer-chatbot/python-chat-demon
uv sync
```

`pytest` and `pytest-asyncio` are already listed in `pyproject.toml`.

### How imports work

The `smoke_tests/conftest.py` file automatically adds the parent `python-chat-demon` directory to `sys.path`, allowing all tests to import modules like `config`, `backend`, `ask_*`, `jsonl_stream`, etc. without modification. No additional setup is needed.

If you normally start the chatbot with a custom venv instead of `uv`, use that interpreter with `-m pytest` (same commands as below).

## Hang-fix tests (oversized MCP / ACP JSON lines)

These cover the 64 KiB asyncio `StreamReader` hang: a single JSON line larger than 64 KiB used to drop the payload and leave the GUI turn waiting forever.

```bash
uv run pytest -q \
  smoke_tests/test_jsonl_stream.py \
  smoke_tests/test_cli_persistent_large_payload.py \
  smoke_tests/test_githubcopilot_cli_persistent.py \
  smoke_tests/test_claude_cli_persistent.py
```

All of those should pass.

### What each file does

| File | What it checks |
|---|---|
| `smoke_tests/test_jsonl_stream.py` | `read_line()` reassembles lines past the 64 KiB pipe limit; `readline()` would fail and lose the buffer |
| `smoke_tests/test_cli_persistent_large_payload.py` | Persistent Copilot ACP and Claude CLI agents complete a ~1 MB JSON line over real pipes (stub CLI, not the real binaries) |
| `smoke_tests/test_githubcopilot_cli_persistent.py` | Copilot ACP helpers, plus: a reader failure ends the turn instead of blocking on `process.wait()` |
| `smoke_tests/test_claude_cli_persistent.py` | Same reader-failure check for Claude, plus the rest of the Claude persistent CLI unit tests |

### One test

```bash
uv run pytest -q smoke_tests/test_cli_persistent_large_payload.py::test_copilot_acp_turn_completes_with_oversized_json_line -v
uv run pytest -q smoke_tests/test_cli_persistent_large_payload.py::test_claude_stream_json_turn_completes_with_oversized_json_line -v
```

### See stub / agent logs

```bash
uv run pytest -s -v smoke_tests/test_cli_persistent_large_payload.py
```

`smoke_tests/test_cli_persistent_large_payload.py` writes a temporary stub executable and talks to it over stdin/stdout. Expect it to finish in well under a second. If it sits for minutes, the hang is back.

## Broader suite

```bash
uv run pytest -q smoke_tests/
```

All smoke tests should pass with this command. (Non-test demo scripts have been moved to the `demo/` directory.)

## Using a custom interpreter

If `uv run` is not available or you're using a different venv:

```bash
/path/to/your/venv/bin/python3 -m pytest -q smoke_tests/
```

Or for the hang-fix tests specifically:

```bash
/path/to/your/venv/bin/python3 -m pytest -q \
  smoke_tests/test_jsonl_stream.py \
  smoke_tests/test_cli_persistent_large_payload.py \
  smoke_tests/test_githubcopilot_cli_persistent.py \
  smoke_tests/test_claude_cli_persistent.py
```
