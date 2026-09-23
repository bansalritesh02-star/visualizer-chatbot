**X / UNKNOWN-VALUE ROOT CAUSE — SINGLE-CALL FLOW.**

Use this subskill whenever the symptom is an `X` (or `Z`/unknown) value on a signal at a known
time: "why is `<signal>` X at `<time>`", "find the root cause of X", "trace X back to its origin".

---
## STOP-ON-SUCCESS MANDATE

**ZERO FREEDOM — this flow is ONE MCP call. `debug_flow_trace_x_signal_list` is the
authoritative X root-cause engine. When it returns a non-empty `items` list, the root cause is
FOUND and the analysis is COMPLETE. STOP. Do not "confirm", "corroborate", or "walk the cone".**

**IF `debug_flow_trace_x_signal_list` SUCCEEDS (returns non-empty `items`), YOU MUST:**

- Report the result immediately.
- Stop all further analysis.

**YOU MUST NOT:**

- Call `debug_flow_signal_value_at_time`.
- Call `debug_flow_trace_drivers_receivers`.
- Call `debug_flow_find_signal_values_in_time_range`.
- Read any source files, except for a single targeted read for a fix recommendation if the user explicitly requests one.
- "Verify" or "confirm" the result with additional queries.
- Trace back further to "understand" the propagation.

**WHY NO FURTHER ANALYSIS IS NEEDED.** `debug_flow_trace_x_signal_list` performs the full
backward X-propagation search inside the QDC engine. Its result already contains everything a
manual analysis would rediscover:

| Result field | What it already gives you | Tool you therefore MUST NOT call |
|---|---|---|
| `signal_name` + `instance_name` | the originating signal and its instance | `debug_flow_trace_drivers_receivers` |
| `file_name` + `line_number` / `end_line_number` / `begin_char` / `end_char` | the exact originating RTL statement | `debug_flow_get_files`, `debug_flow_get_file_content` |
| `time` | the time the X was created (vs. the time it was observed) | `debug_flow_signal_value_at_time`, `debug_flow_find_signal_values_in_time_range` |
| `remark` (`Finished Tracing`) | the trace reached a terminal origin — nothing further upstream | `debug_flow_get_scope_variables`, `debug_flow_signal_properties` |
| multiple `items` entries | ALL contributing sources, including multi-driver nets, resolved-net conflicts, and parallel X cones | any manual driver/cone reconstruction |

Multi-driver and multi-source scenarios are handled natively: the engine returns one entry per
contributing driver/statement. A multi-entry result is a COMPLETE answer, not an ambiguous one.

**PROPAGATION DELAY IS EXPECTED AND IS NOT A DISCREPANCY.** The returned `time` is the X
creation time and will normally be EARLIER than the queried observation time. Do not launch a
value-by-value investigation to explain the gap; the engine already established the causal link.
State both times and move on.

## Steps

**1. Ensure a debug session**
Perform this only if a session is not already active.

1. If `{debug-flow-work-dir}` is unknown, call `initialize_new_debug_flow` with the run directory.
2. Call `get_debug_session` with `design_file`, `wave_file`, `verification_run_dir`,
   `debug_flow_id`, and `debug_flow_work_dir`.
   Set `design_trace_load_timeout` to at least 120 seconds. The 20-second default is not
   enough for multi-megabyte `design.bin` / `qwave.db` pairs and produces a spurious failure.
If a session is already active for this `{debug-flow-id}`, skip this step entirely.

Do not call `debug_flow_list_sessions`, `debug_flow_health`, `debug_flow_qdc_status`,
`debug_flow_get_hierarchy`, or `debug_flow_get_time_range` as a warm-up. They are not
preconditions for the X trace.

**2. Run the authoritative X trace**
Call `debug_flow_trace_x_signal_list` exactly once with:

- `debug_flow_id`: the active debug flow ID
- `signal_name`: the FULL hierarchical name of the X signal, `.` (DOT) separated, for example `top.dutA1.chains.leds_last`
- `scope_path`: the full hierarchical path of the owning instance, which is the signal name minus its last component, for example `top.dutA1.chains`
- `time_value`: the observation time as an integer
- `time_unit`: `4` = NS, `5` = PS, `3` = US, `6` = FS; `0` = unspecified, which must not be used

Leave `file_path`, `line_number`, `max_logic_levels`, `max_time_levels`,
`max_parallel_paths`, and `stop_at_first_cell` at their defaults on the first attempt.
Server defaults are tuned; overriding them pre-emptively only slows the trace.

**3. Stop on a successful result**
Inspect the response.

- `error` is false AND `items` is non-empty: the analysis is done. Go directly to the report step and make zero further MCP calls.
- `error` is true, OR `items` is empty/absent: and ONLY then proceed to the escalation ladder.

On the success path, do not read a source file, query a signal value, render a waveform,
trace drivers, or double-check which of several returned statements fired.

**4. Report the result**
Report the result, and log it to `{error-id}-debug.md` under `## Identified Root Cause`,
using only the trace response:

- Root cause signal: `items[].signal_name` in instance `items[].instance_name`
- Origin time: `items[].time`, including the time unit; note that the queried observation time is later because the X propagated
- Originating statement(s): `items[].file_name` line `items[].line_number`, including `end_line_number`, `begin_char`, and `end_char` when they narrow the expression
- Contributing sources: list every entry. If more than one entry is returned, state that the signal has multiple contributing drivers/statements and list them all; this is the engine's complete multi-driver answer.
- Trace status: `items[].remark` such as `Finished Tracing`, and `wave_tag`

If the user asked for a fix recommendation, derive it from the reported statement location
and signal semantics. If the reported statement text is genuinely required to phrase the
recommendation, one targeted read is permitted: limit it to the exact
`line_number`..`end_line_number` range of one returned item.

**5. Escalate only after failure**
Enter this step ONLY when the trace call errored or returned no items. Work the rungs in
order and stop at the first that resolves the question. Record which rung was needed.

1. Check the premise with `debug_flow_signal_value_at_time`. If the value is not X/Z, report that the premise is wrong and stop.
2. Check the name with `debug_flow_find_signal` and `debug_flow_get_scope_variables` on the parent scope. Confirm the signal and `scope_path`, then retry the trace with the corrected full hierarchical name and owning scope.
3. Check the time window with `debug_flow_get_time_range`. Confirm the time is inside the recorded span and matches the database time unit, then retry with corrected `time_value` and `time_unit`.
4. Widen the search by retrying with `max_logic_levels`, `max_time_levels`, and `max_parallel_paths` raised, for example `50 / 50 / 50`, and `stop_at_first_cell` false.
5. Check session health with `debug_flow_health` and `debug_flow_qdc_status`, confirm the backend is alive and the design/wave load completed, then retry once.
6. As a last resort, use `debug_flow_trace_drivers_receivers` with DRIVERS (`trace_type` 0) plus `debug_flow_find_signal_values_in_time_range` to walk the cone manually, and use the permitted SOURCE FILE ACCESS flows. State explicitly that the automated X trace did not return a result and that the conclusion is manually derived and lower confidence.

## Guardrails

- STOP-ON-SUCCESS IS MANDATORY. A non-empty `items` list from `debug_flow_trace_x_signal_list` is the complete root cause. Make no further MCP call to confirm, corroborate, disambiguate, or visualize it.
- On the success path, the following tools are forbidden , `debug_flow_trace_drivers_receivers`, `debug_flow_find_signal_values_in_time_range`, `debug_flow_signal_value_at_time`, `debug_flow_signal_properties`, `debug_flow_get_scope_variables`, `debug_flow_get_files`, `debug_flow_get_file_content`, `debug_agent_get_all_source_files`, `debug_flow_render_ascii_wave`, `debug_flow_add_to_wave`, `debug_flow_signal_expansion`, `debug_flow_get_module_info`, and `debug_flow_get_instance_src_info`.
- Multi-driver nets need no extra work. The tool enumerates every contributing driver/statement as separate `items` entries. Never run a connectivity trace to find other drivers, and never query values to decide which returned statement fired; report all returned entries.
- Never read a source file on the success path. The only exception is one targeted `debug_flow_get_file_content` call limited to the exact `line_number`..`end_line_number` range of one returned item, and only when the user explicitly asked for a code-level fix recommendation. Never read whole files, additional files, or upstream modules.
- Do not reconcile the origin time against the observation time with value queries. An earlier origin time is the expected signature of X propagation, not a contradiction.
- Do not pre-emptively raise `max_logic_levels`, `max_time_levels`, or `max_parallel_paths`, or set `stop_at_first_cell`. Use defaults first; tune only on the empty-result escalation path.
- Always pass an explicit `time_unit` (`4` = NS) and a `scope_path` that is the owning instance of the signal. Most empty results are caused by an unspecified time unit or wrong scope path, not by a genuine absence of an X source.
- Set `design_trace_load_timeout` to at least 120 seconds on `get_debug_session`; do not treat the 20-second default load failure as a design/wave problem.
- Do not use any `siemens.eda.debug.*` MCP server. Use only debugagent (`questa-debugagent-mcp-server`) server tools.
- If the escalation ladder was entered, the report must say so and state which rung produced the answer, so the lower-confidence manual derivation is visible to the user.