Browse the design hierarchy, find signals by name pattern, query signal properties, and retrieve signal values over a time range.

**DO NOT USE the MCP server `siemens.eda.debug.*`.** Use privileged canonical `q1qdc_*` tools through Gateway.
**YOU MUST** retrieve the hierarchy (`q1qdc_hierarchy`) for any instance before searching for signals under it.

**THESE TOOLS ARE FOR DESIGN AND TESTBENCH HIERARCHY/SIGNAL ACCESS ONLY.** They operate on `design.bin` and
the loaded wave trace. NEVER use them to read simulation log files, transcripts, or VIP tracker output — those
are accessed with framework/internal file-reading tools, not with these MCP tools.

**⚙️ HIGH FREEDOM — adapt the approach.** The steps below are a toolkit, not a fixed script: choose which tools to use, in what order, and iterate based on what the data shows. Stay within the listed tools and the time-window / cost caps.

If `{logical-session-id}` is not available, return with:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`

Before querying signal values, read the debug log book to determine `{timescale-time_unit}` and `{timescale-time_precision}`.
All MCP API timestamps are expressed in `{timescale-time_precision}` units.
Example: if `{timescale-time_precision}` is 1ns, then timepoint 500 means 500 ns.

**TIME-WINDOW DISCIPLINE:** Before pulling signal values, establish the simulation
time span via the [WAVE ANALYTICS] subskill (`q1qdc_time_range`). For wide
spans, bound `from_time`/`to_time` to a focused window around the time of interest
(roughly ≤ 1/6 of the total span) rather than dumping every transition. This keeps
results small and relevant.

## CRITICAL — static vs. dynamic hierarchy

`q1qdc_hierarchy` and `q1qdc_find_signal_pattern` **only** resolve the **static** Verilog/VHDL instance
hierarchy elaborated into `design.bin`. They can **never** resolve the **dynamic** UVM-SV class-based testbench
hierarchy (agents, drivers, sequences, monitors, scoreboards, env, test) — that hierarchy is built at simulation
runtime from SystemVerilog classes and has no representation in `design.bin`.

- If the instance/signal you need belongs to the **static** design or testbench (module/interface instances):
  resolve it directly with `q1qdc_hierarchy` / `q1qdc_find_signal_pattern`.

- If the instance/signal you need belongs to the **dynamic** UVM-SV testbench (component classes): these two
  tools **will not find it** — do not retry them expecting a different result. Use the resolution protocol below instead.

## Strict signal/hierarchy resolution protocol

Always resolve in two ordered phases. Do not skip to phase 2 before phase 1 has produced a hierarchy/instance to search within.

**Phase 1 — Identify the testbench/DUT hierarchy in which the signal exists**

- Static hierarchy: call `q1qdc_hierarchy` on the relevant top/parent instance.
- Dynamic UVM-SV TB hierarchy: there is no MCP tool that enumerates it directly.
  1. Use `debug_agent_get_all_source_files` (Flow B / Flow 2, see `source-browse.yaml`) to obtain the UVM-SV TB-internal source files (driver, agent, sequence, monitor, scoreboard, env, test class).
     **Before calling it, check `{debug-log-book}` for `{work-lib-dir}`** (recorded during TEST CHARACTERIZATION).
     If it was logged as missing, follow the two-tiered Flow B work-library fallback in `source-browse.yaml`
     instead of guessing a path: Fallback #1 — ask the user for the work library's absolute path and use it for
     a normal Flow B call; only if that fails or the user cannot provide it, Fallback #2 — ask the user for TB
     directory/file paths and, if provided, read them directly as an explicitly logged rule deviation.

  2. Read the relevant source files and reconstruct the component hierarchy from source semantics: `uvm_component_utils` macros, `uvm_component` base-class inheritance, and instantiation calls in `build_phase`/`connect_phase`.
  3. **There is no way to confirm that a hypothesized UVM-SV TB hierarchy actually exists at runtime** — the only confirmation available is successfully finding a signal within it in Phase 2. Treat the reconstructed hierarchy as a hypothesis until a signal lookup succeeds.

**Phase 2 — Identify the signal name, construct its full path, and prove it exists**

- Static signal: call `q1qdc_find_signal_pattern` under the instance identified in Phase 1, then confirm the full path with `q1qdc_signal_properties`.
- Dynamic UVM-SV TB signal: `q1qdc_find_signal_pattern` **cannot** find it (static-only tool).
  1. Identify the candidate signal/variable name from the UVM-SV TB source read in Phase 1.
  2. Construct the full candidate hierarchical path (component path + signal/variable name), following the signal name convention (`.` separator, no `[top]/` prefix).
  3. Use `q1qdc_signal_values` on that candidate path as a **workaround existence proof** — if it returns transitions, the path is confirmed valid and traced; if it returns nothing / not-found, the hypothesis is wrong and must be revised (wrong path, wrong component, or the signal isn't traced).

## Escalation — 3 failed attempts

If you fail to resolve the **same** signal or hierarchy target 3 times in a row (any combination of failed
`q1qdc_hierarchy`, `q1qdc_find_signal_pattern`, source-derived hypotheses, or failed
`q1qdc_signal_values` confirmations), **stop retrying** and ask the user directly.
Clearly explain:

- What kind of hierarchy/signal you are looking for (static design/TB instance vs. dynamic UVM-SV TB component/signal)
- Its semantic meaning / role in the debug analysis (e.g. "the driver's rsp queue handle inside the UVM agent responsible for X")
- What you already tried and why it did not resolve

## Steps

**1. Browse hierarchy**
Use `q1qdc_hierarchy` with `logical_session_id={logical-session-id}`, `top`, and `max_level`.

- Depth 0 = the specified instance only; increase to explore children.
- Instance name must NOT include the `[top]/` prefix.
- Only resolves the STATIC design/TB hierarchy from `design.bin`. For dynamic UVM-SV TB hierarchies, follow the
  "Strict signal/hierarchy resolution protocol" above instead.

**2. List scope variables**
To enumerate the signals declared directly inside a specific scope (before tracing or
sampling them), use `q1qdc_variables` with:

- `logical_session_id` = `{logical-session-id}`
- `scope_path`    = full hierarchical scope name (no `[top]/` prefix, `.` separators)

This is the most direct way to discover what signals exist under a module instance.

**3. Find all instances of a module**
To locate every place a module (design unit) is instantiated — e.g. all `fifo` or
`alu` instances — use `q1qdc_du_instances` with:

- `logical_session_id` = `{logical-session-id}`
- `module_name`   = the module name
- `start_index`   = zero-based index of the first instance (pagination)
- `max_count`     = max instances to return (0 = no limit)

Page through large result sets by advancing `start_index`.

**4. Find signals**
Use `q1qdc_find_signal_pattern` with `logical_session_id={logical-session-id}`, `parent_name`, and `signal_pattern`.

- Pattern examples: `data*`, `clk`, `*valid*`
- Returns only direct children of the specified instance — not recursive.
- Only finds signals within the STATIC design/TB hierarchy. For dynamic UVM-SV TB signals, follow the
  "Strict signal/hierarchy resolution protocol" above instead (source read + `debug_flow_find_signal_values_in_time_range` as existence proof).

**5. Expand compound signals**
To break a bus, packed/unpacked array, struct, or record into its individual child
elements, use `q1qdc_signal_expansion` with:

- `logical_session_id` = `{logical-session-id}`
- `full_signal_name` = the compound signal's full name (no `[top]/` prefix)
- `start_index`      = zero-based index of the first child element (pagination)
- `max_count`        = max child elements to return (0 = no limit)

Use this when a single signal is actually a vector/aggregate and you need a specific bit
or field. Page through wide buses by advancing `start_index`.

**6. Signal properties**
Use `q1qdc_signal_properties` with `logical_session_id={logical-session-id}` and `signal_names` to retrieve type, width, and source location.

- Full name uses `.` as separator and does NOT include the `[top]/` prefix.

To jump from a hierarchy node to the RTL that instantiates it, use
`q1qdc_instance_source` with `logical_session_id` = `{logical-session-id}` and
`scope_name` = the instance scope name; it returns the source file path and line number.

**7. Query signal values**
Use `q1qdc_signal_values` with `logical_session_id={logical-session-id}`, `signal_names`, and the requested time bounds.

- `from_time` and `to_time` are optional; omit either to use the earliest or latest available timepoint.
- Prefer a bounded window (see TIME-WINDOW DISCIPLINE above) over the full span.
- Returns a list of (timepoint, value) pairs representing all transitions in the range.
- Also serves as the resolution workaround for candidate UVM-SV TB signal paths that cannot be looked up
  statically: a non-empty result confirms the path exists and was traced.

Present value results in a table: `Timepoint | Value`.

For a single point-in-time value, a per-signal toggle/activity summary, or a two-signal
comparison, use the [WAVE ANALYTICS] subskill instead.

## Guardrails

- These tools access design/testbench hierarchy and signal data ONLY — NEVER use them to read simulation logs, transcripts, or VIP tracker files
- Both `q1qdc_hierarchy` and `q1qdc_find_signal_pattern` resolve the STATIC Verilog/VHDL hierarchy from `design.bin` only — they never resolve the dynamic UVM-SV class-based testbench hierarchy
- For dynamic UVM-SV TB hierarchy/signal resolution, follow the two-phase protocol (source read + hierarchy inference, then `q1qdc_signal_values` as existence proof) — never fabricate a signal path without this confirmation
- Before using `debug_agent_get_all_source_files` to read UVM-SV TB source, check `{debug-log-book}` for `{work-lib-dir}` — if missing, follow the two-tiered Flow B work-library fallback in source-browse.yaml (first ask the user for the work library path and use it for a normal call; only if that fails, ask the user for TB directory/file paths) rather than guessing a path
- If the same signal or hierarchy target fails to resolve 3 times in a row, stop and ask the user, clearly explaining the kind and semantic meaning of what is being sought