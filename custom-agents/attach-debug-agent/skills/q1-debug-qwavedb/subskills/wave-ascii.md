Fetch signal values from the active debug session and render them as a Unicode waveform in the terminal.

The latest MCP API supports marker overlays in `debug_flow_render_ascii_wave` via the optional `markers` input.

**DO NOT USE the MCP server `siemens.eda.debug.*`** — only use `debugagent (questa-debugagent-mcp-server)`.

If `{debug-flow-id}` is not available, return with:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`

## Steps

**1. Resolve signal paths**
For each signal the user names, determine its full hierarchical path (e.g. `dsp_tb.dut.u_counter.clk`).

- If the path is already known from a previous SIGNAL INSPECT step, reuse it.
- Otherwise call `q1qdc_find_signal_pattern` with `{logical-session-id}` to locate it first.

**2. Render waveform**
Call `debug_flow_render_ascii_wave` with all resolved signal paths in a single tool call.

Parameters:

- `debug_flow_id`: the active debug flow ID.
- `signal_names`: list of full hierarchical signal paths resolved in the previous step.
- `title`: use the top-level instance path as the title (optional).
- `from_time` / `to_time`: set if the user specified a time window; omit otherwise to use the full simulation range.
- `width`: number of rendering columns (default 100). Increase for more detail, decrease for a narrower view.
- `markers` (optional): list of marker specs to overlay on the ASCII wave.
  - Use this when the user asks to annotate key times in the terminal waveform.
  - Marker shape:
    - `timepoint` (required): absolute timepoint of the marker.
    - `label` (optional): short marker label.
    - `border_color` is accepted by the shared marker spec but is not rendered in terminal ASCII output.

The tool fetches transitions and renders the waveform in a single step — no separate fetch call is needed.

**3. Output format**
The tool returns a dict with:

- `waveform`: list of rendered Unicode lines — print each line verbatim (or join with newline for display).
- `signals_not_found`: list of signal names that could not be resolved; report these to the user.
- `warnings`: list of rendering warnings (e.g. compressed-clock notices); display each with a ⚠ prefix.

The waveform contains:

- A title line and time axis with `┬` tick marks.
- Optional marker lane with `▲` at marker positions and label text.
- Each **single-bit** signal as **two rows** using Unicode box-drawing characters:
  - Top row: high rail (`─`, `┌`, `┐`)
  - Bottom row: low rail (`─`, `└`, `┘`) — signal name printed here
- Each **bus** signal as a single row with `╪` at transitions and `═` for stable regions; hex value printed inline after each `╪`.
- A `─` divider between every signal.

**4. Notes**
- Bus values are displayed in hexadecimal.
- If a signal has no transitions before a given timepoint, `?` is displayed.
- For compressed clocks, suggest the user either omit `clk` or narrow the time window.