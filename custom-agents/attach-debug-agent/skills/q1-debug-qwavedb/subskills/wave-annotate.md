Add signals to the wave view, add time markers, and highlight signal regions with annotations.

**DO NOT USE the MCP server `siemens.eda.debug.*`** — only use `debugagent (questa-debugagent-mcp-server)`.

- Signals **MUST** be added to the wave before they can be highlighted.
- If multiple wave views are open, `wave_view_name` is MANDATORY. Do NOT reuse a wave view name from a previous call — always ask the user if ambiguous.

If `{debug-flow-id}` is not available, return with:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`

Before adding signals, read `{error-debug-log-book}` to understand the potential issue, relevant signals, and trace information.
Also read the debug log book for `{timescale-time_unit}` and `{timescale-time_precision}` — all MCP timestamps are in `{timescale-time_precision}` units.

## Steps

**1. Add signals to wave**
Use `debug_flow_add_to_wave` with the list of full hierarchical signal names.

- To identify the right signals first, use `q1qdc_hierarchy` and `q1qdc_find_signal_pattern` with `{logical-session-id}` (see signal-inspect).
- Report added and not-found signals to the user.

**2. Add time markers**
Use `debug_flow_add_time_marker` to mark a point or time span.

- Provide `timepoint`, optional `timepoint_end` for a span, and optional `label` and `border_color`.

**3. Highlight signal regions**
Use `debug_flow_wave_highlight_signal` to annotate interesting time regions for a specific signal.

- Provide one or more regions, each with `from_timepoint`, `to_timepoint`, and optional `annotation_text` and `frame_color`.
- To identify interesting time ranges, query values with `q1qdc_signal_values` and `{logical-session-id}` first (see signal-inspect).

**4. Set viewport**
Use `debug_flow_set_wave_viewport` to focus the wave view on a specific time range.

**5. Report**
After completing wave operations, present a summary table to the user:

| Action | Signal / Marker | Timepoint(s) | Annotation |
|--------|-----------------|--------------|------------|

**6. Update log book**
Update `{error-debug-log-book}` with a tabular summary of all wave form actions taken and the reasoning behind each.

## Guardrails

- Whenever you mention a signal in the log book, **YOU MUST** write the full signal hierarchy name.
- Whenever you mention timepoints in the log book, **YOU MUST** write the timestamp with timescale units (e.g. 500 ns, 1.2 us).