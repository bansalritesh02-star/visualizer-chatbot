# Visualizer MCP Test Suites

Two live suites against the Visualizer MCP SSE server, plus a runner that does both:

| Suite | Command | Purpose |
|-------|---------|---------|
| **Smoke** | `uv run mcp-smoke` | Fast pre-debug check — one light call per tool |
| **Heavy** | `uv run mcp-heavy` | Deeper exercise — batches, pagination, multi-scope, multi-radix |
| **Both** | `uv run mcp-all` | Smoke then heavy in one shot, with a combined verdict |

Both discover fixtures from the **active design** (top scope, signals, waveform) and print response evidence (`chars/lines` + preview).

## Prerequisites

1. **Visualizer** is running with a design loaded (waveform recommended).
2. **MCP SSE server** is up and reachable (default: `http://localhost:8080/sse`).
3. **[uv](https://docs.astral.sh/uv/)** is installed.
4. Python **3.11+** available (uv will pick it up).

Confirm MCP config in `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "visualizer_project_sse": {
      "url": "http://localhost:8080/sse"
    }
  }
}
```

## One-time setup

From this directory (`mcp_tools_tests`, the project root that holds `pyproject.toml`):

```bash
cd /path/to/smoke_tests/mcp_tools_tests
uv sync
```

## Smoke suite (fast)

```bash
uv run mcp-smoke
# or
./scripts/run_mcp_smoke.sh
# or
uv run python -m tests.smoke
```

## Heavy suite (deeper)

Runs larger workloads against the same tools:

- paginated hierarchy walks
- multi-scope variable dumps
- recursive multi-pattern signal finds
- batch property / expansion / DI queries
- full-range and multi-radix wave value fetches
- compare matrix across several signal pairs
- window state matrix + lifecycle mutations

```bash
uv run mcp-heavy
# or
./scripts/run_mcp_heavy.sh
# or
uv run python -m tests.heavy
```

## Both suites in one shot

Runs smoke first, then heavy, then prints a combined verdict. Each suite prints
exactly what it would print on its own, so nothing is lost by batching them:

```bash
uv run mcp-all
# or
./scripts/run_mcp_all.sh
# or
uv run python -m tests.combined
```

Typical full-evidence run, archiving both payloads:

```bash
./scripts/run_mcp_all.sh -v --json-out report.json
```

That writes **two** files — `report.smoke.json` and `report.heavy.json` — so the
suites never overwrite each other.

The tail of the output is the part to read:

```text
== COMBINED SUMMARY
  smoke  : exit 0 (OK)  in 9.7s
  heavy  : exit 0 (OK)  in 10.6s
  overall: exit 0 (OK)
```

### `mcp-all` options

| Option | Effect |
|--------|--------|
| `--url URL` | MCP SSE URL for both suites |
| `-v` | Full tool responses in both suites |
| `--no-window-mutations` | Skip window-changing cases in both suites |
| `--json-out BASE` | Per-suite reports at `BASE.smoke.json` / `BASE.heavy.json` |
| `--stop-on-fail` | Don't run heavy if smoke reported failures |
| `--heavy-first` | Run heavy before smoke |
| `--max-signals N` / `--max-children N` | Heavy-only fixture harvest size |
| `--list` | List case names for both suites and exit |

If the first suite exits `2` (no connection / no design) the second is skipped
automatically, since it could only repeat the same error.

`mcp-all` deliberately has no `--only`; smoke and heavy use different case names,
so filter with `mcp-smoke` / `mcp-heavy` instead.

## Useful options (individual suites)

```bash
# Show full tool response bodies
uv run mcp-smoke -v
uv run mcp-heavy -v

# Point at a non-default MCP URL
uv run mcp-heavy --url http://localhost:8080/sse

# Skip window mutation cases
uv run mcp-smoke --no-window-mutations
uv run mcp-heavy --no-window-mutations

# Run selected cases only
uv run mcp-smoke --only _get_top_modules,_get_wave_values
uv run mcp-heavy --only _get_wave_values[full],_di_get_drivers_receivers[batch]

# Write JSON report (includes full response_text)
uv run mcp-heavy --json-out heavy_report.json

# List case names
uv run mcp-smoke --list
uv run mcp-heavy --list

# Heavy-only: control fixture harvest size
uv run mcp-heavy --max-signals 32 --max-children 50
```

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | All exercised cases passed (FAIL count is 0) |
| `1` | One or more tools/cases failed |
| `2` | Could not connect, or no active design discovered |

`mcp-all` reports the worst code of the suites it ran, so `0` means both were clean.

## How to read the output

```text
[PASS] _di_get_version   61c/5L   { "major": 1, "minor": 0, "build_info": "Aug 23 2026" }
```

- **`61c/5L`** — response size (characters / lines); proves the tool returned data
- **Trailing text** — truncated snippet of the actual tool return value
- Use **`-v`** for full bodies; **`--json-out`** to archive payloads

| Status | Meaning |
|--------|---------|
| `PASS` | Call succeeded with usable evidence |
| `FAIL` | Call errored or returned unexpected failure |
| `WARN` | Reachable, but soft/expected-empty (e.g. no X to trace) |
| `SKIP` | Missing fixture or intentionally skipped |

## Typical pre-debug checklist

1. Start Visualizer and load your design + waveform.
2. Start / confirm the MCP SSE server on port `8080`.
3. Run both suites and check the combined verdict:

   ```bash
   ./scripts/run_mcp_all.sh
   ```

   For a fast check only, `uv run mcp-smoke -v` is enough.

4. If anything fails, confirm Visualizer has an application context (design loaded) and the MCP URL matches `.cursor/mcp.json`.

## Layout

| Path | Role |
|------|------|
| `tests/smoke/` | Fast one-call-per-tool suite |
| `tests/heavy/` | Heavier batch / pagination / multi-mode suite |
| `tests/combined/` | Drives both suites and aggregates their exit codes |
| `tests/smoke/client.py` | Shared MCP SSE client |
| `tests/smoke/fixtures.py` | Base fixture discovery |
| `tests/heavy/fixtures.py` | Extended multi-signal / deep-scope harvest |
| `scripts/run_mcp_smoke.sh` | Smoke wrapper |
| `scripts/run_mcp_heavy.sh` | Heavy wrapper |
| `scripts/run_mcp_all.sh` | Both-suites wrapper |
| `pyproject.toml` | Deps + `mcp-smoke` / `mcp-heavy` / `mcp-all` entry points |

`pyproject.toml` must stay beside the `tests/` package it exports; moving it to a
parent directory breaks the console scripts.
