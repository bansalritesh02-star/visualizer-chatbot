---
name: wavewin-tcl-commands
description: >-
  Wave window Tcl commands for Questa/Siemens Visualizer (waveFormWinCmd).
  Use when the user asks about wave window operations: wave add, zoom, cursor,
  marker, find, radix, group, export, save layout, seetime, compare, filter,
  expand/collapse, tags, or any command with the wave prefix.
---

# Wave Window Tcl Commands

## When to use

Apply this skill for **deeper wave-window operations** beyond generic Visualizer Tcl (`view wave`, dock/undock). Commands documented here are **top-level `wave` subcommands**, not handle-based like schematic.

## Execution path (project2-sse MCP)

1. **Ensure a waveform is loaded** (check with `_get_loaded_waveforms`).
2. **Open or activate the wave window** via `_execute_tcl`:
   ```tcl
   view wave
   wave activate
   ```
3. **Run wave sub-commands** via `_execute_tcl`:
   ```tcl
   wave add -radix hexadecimal /top/dut/clk
   wave zoomfull
   wave find top.dut.clk
   ```
4. **Window chrome** (dock, undock, close, collapse, state) uses dedicated MCP tools with `window_type: "wave"`.
5. **Waveform data queries** (values, statistics, time range) use MCP tools: `_get_wave_values`, `_get_wave_statistics`, `_get_time_range`.
6. **Load/unload databases** use `_load_waveform` / `_unload_waveform` (or `wave remove` / `wave tags` for tag management).

## Standard workflow

```
- [ ] Confirm waveform loaded (_get_loaded_waveforms)
- [ ] Open/activate wave window: view wave; wave activate
- [ ] Optionally set scope: environment / cd <path>
- [ ] Run wave command(s)
- [ ] Verify with wave find / wave get / _get_wave_values as needed
```

## Command syntax

All commands use the `wave` prefix. Switches can often be abbreviated (e.g. `-r` for `-recursive`).

```tcl
wave <subcommand> [switches] [args...]
```

Examples:
```tcl
wave add -radix hexadecimal Specification_Architecture_Structure.clk
wave add -recursive -depth 2 -radix hex *
wave zoomfull
wave seetime 1000ns
wave cursor add -name POI -time "500 ns"
wave find -exact top.dut.clk
wave export -format csv -file /tmp/wave.csv -signals all
wave save my_layout.do
```

Runtime help: `wave <subcommand> -help`

## Quick command map

| Goal | Command |
|------|---------|
| Add signals | `wave add [-radix hex\|bin\|dec] [-recursive] {sig...}` |
| Remove all signals | `wave clear` |
| Find row by name | `wave find <name>` or `wave find -exact <path>` |
| Get name/value | `wave get <index> both` |
| Set radix | `wave radix <index> Hexadecimal` |
| Zoom in/out/full | `wave zoomin`, `wave zoomout`, `wave zoomfull` |
| Zoom time range | `wave zoomrange <t1> <t2>` |
| Pan to time | `wave seetime <time>` |
| Move cursor | `wave positioncursor primary <time>` |
| Add cursor | `wave cursor add -name <n> -time <t>` |
| Add marker | `wave marker add <name> <time> <color>` |
| Group signals | `wave group <name>`; `wave add -group <name> ...` |
| Expand/collapse bus | `wave expand <idx>` / `wave collapse <idx>` |
| Compare signals | `wave compare <name1> <name2>` |
| Filter list | `wave filter on <pattern>` |
| Export data | `wave export -format csv -file <f> -signals all` |
| Save layout | `wave save <file.do>` |
| Manage tags | `wave tags` / `wave tags F0 F1` |
| Undo/redo | `wave undo` / `wave redo` |
| List wave windows | `wave list` |
| Activate window | `wave activate [name]` |

## Batch add pattern

```tcl
wave update off
wave add -group "MyGroup" -radix hex sig1 sig2
wave add -recursive -depth 2 sig3
wave update on
wave refresh
```

## Constraints

- `wave blank` — deprecated no-op.
- `wave pane` — not fully implemented (TBD).
- `wave annotate`, `wave see`, `wave loadfullwave` — hidden (HID) but usable.
- Signal names resolve against current `environment`; use tag prefix (`F0.`) when multiple wavefiles loaded.
- `_unload_waveform` may fail if only one waveform is loaded.

## Full reference

For complete syntax, all subcommands, and agentic patterns, read [wave_window_tcl_commands.md](wave_window_tcl_commands.md).
