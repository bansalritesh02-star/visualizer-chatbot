Analyze waveform data: discover the simulation time range, compute per-signal activity statistics, sample a signal at a point in time, compare two signals, and manage additional loaded waveforms (e.g. golden vs. failing run).

**DO NOT USE the MCP server `siemens.eda.debug.*`.** Use privileged canonical `q1qdc_*` tools through Gateway.

**⚙️ HIGH FREEDOM — adapt the approach.** The steps below are a toolkit, not a fixed script: choose which tools to use, in what order, and iterate based on what the data shows. Stay within the listed tools and the time-window / cost caps.

If `{logical-session-id}` is not available, return with:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`

Before interpreting any timestamp, read the debug log book to determine
`{timescale-time_unit}` and `{timescale-time_precision}`. All MCP API timestamps are
expressed in `{timescale-time_precision}` units (e.g. precision 1ns → timepoint 500 = 500 ns).

**TIME-WINDOW CAP (cost control):** Full-history queries over a large trace are expensive
and noisy. ALWAYS call `q1qdc_time_range` first to learn the total span, then bound
every value/comparison query to a window centered on the time of interest (e.g. the failure
time). Keep the window no larger than ~1/6 of the total simulation span unless the user
explicitly asks for the full range. If you do not yet know the time of interest, use
`q1qdc_signal_first_activity_time` or `q1qdc_wave_statistics` to locate the active
window before fetching values.

## Steps

**1. Discover the time range**
Call `q1qdc_time_range` with `logical_session_id` = `{logical-session-id}` (leave `tag`
empty to use the first/only loaded waveform). This returns the start time, end time, and
time unit. Use this span to compute a bounded query window for every later step.

**2. Activity statistics and stuck-signal detection**
- Call `q1qdc_wave_statistics` (`logical_session_id` = `{logical-session-id}`, `signal_names` = list of dotted signal paths) to get
  first-activity time, last-activity time, and toggle count per signal. A toggle count of
  0 means a stuck/tied signal — a common root-cause signal.

- Call `q1qdc_signal_first_activity_time` with `{logical-session-id}` to jump straight to the earliest transition
  of each signal.

- Call `q1qdc_signal_activity_summary` with `{logical-session-id}` for a single-call overview that combines the
  waveform time range with per-signal statistics — prefer this before deep analysis.

**3. Point sampling**
To answer "what is the value of this signal at time T?", call `q1qdc_signal_value_at_time` with `{logical-session-id}`
with `signal_name`, `time_value` = T (in `{timescale-time_precision}` units), and an
`epsilon` half-window (default 1.0) to capture the value active at that timepoint. Prefer
this over fetching the full transition history for point questions.

**4. Compare two signals**
Call `q1qdc_compare_wave_signals` with `{logical-session-id}`, `signal1`, `signal2`, and a bounded
`from_time`/`to_time` window (apply the TIME-WINDOW CAP). It returns the timepoints where
the two values differ. Use this to diff a DUT output against an expected/reference signal,
or to diff the same signal across two loaded waveforms (golden vs. failing). Present
differences in a table: `Time | signal1 | signal2`.

**5. Manage additional waveforms (golden vs. failing)**
To compare across runs:

- `q1qdc_loaded_waveforms` with `{logical-session-id}` — list currently loaded waveforms (tag + filename).
- After the user confirms the session mutation, call `q1qdc_load_waveform`
  (`filename` = ABSOLUTE path, `confirm_mutation=true`) to load a second waveform (e.g. a
  golden run) so its signals become queryable; note the returned `tag`.

- After the user confirms the session mutation, call `q1qdc_unload_waveform` with
  `confirm_mutation=true` and exactly one of `tag` OR `filename` when done.
After loading, use `q1qdc_compare_wave_signals` to diff the same signal across the two
waveforms.

## Guardrails

- Always call `q1qdc_time_range` before value/comparison queries and bound the window (≤ ~1/6 of total span) around the time of interest.
- Interpret every timestamp in `{timescale-time_precision}` units from the debug log book.
- Use an ABSOLUTE waveform path inside the verification run, debug-flow workspace, or a server-configured `allowed_database_roots` entry; strip `[top]/` and use `.` separators in signal names.
- NEVER pass `confirm_mutation=true` for load or unload until the user has explicitly confirmed that session mutation.