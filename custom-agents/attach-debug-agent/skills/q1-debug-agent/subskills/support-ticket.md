Create a support ticket in plain ASCII text format for a selected `{error-id}` based on debug-session data.

The ticket must include:

- A test run summary sufficient to reproduce the failing run.
- An error summary sourced from the mandatory `{error-id}` debug log file.
- An ASCII waveform section for the relevant viewport.

If `{error-id}` is not provided, return with:
`❌ ERROR: no error ID provided for support ticket creation.`

If `{debug-flow-work-dir}` is not available, return with:
`❌ ERROR: debug flow work directory is unknown.`

## Steps

**1. Validate required debug artifacts**
Verify that both files exist and are readable:

- `{debug-log-book}` at `{debug-flow-work-dir}`/debug-log.md
- Error log book at `{debug-flow-work-dir}`/`{error-id}`-debug.md

The `{error-id}` debug log book is mandatory for this sub-skill.
If `{error-id}`-debug.md is missing or inaccessible, stop with:
`❌ ERROR: mandatory error log file {error-id}-debug.md cannot be found or read.`

**2. Build run and error summaries**
Read `{debug-log-book}` and `{error-id}`-debug.md and extract concise, reproducible ticket sections.

**Run reproduction summary** — all fields are required; use `UNKNOWN` if unavailable:

- Failing run directory (absolute path)
- Simulation invocation command (exact command line)
- Optimize/elaborate invocation command
- Test name and random seed
- Tool version string
- Observed failure signature (exact UVM/error message text with timestamps)

**Error summary** — sourced exclusively from `{error-id}`-debug.md — must include ALL of the following:

- Error ID and error type/classification
- First error timestamp
- Error message text (verbatim)
- Observed behavior (what the design did)
- Expected behavior (what the design should have done)
- Observed vs expected table: one row per error timestamp with signal name, expected value, and actual value
- Primary scope (module, signal, or code region under investigation)
- Any scope-reduction conclusions already reached

If any of these fields cannot be sourced from the log files, use `UNKNOWN` and list all missing items in the `Missing data` section.

**3. Render waveform snippet for ticket**
**If `{questa-data-available}` = false (questa-less mode):**
Skip this step entirely. Add a `[QUESTA-LESS MODE]` section to the ticket in place of the waveform:
```
[QUESTA-LESS MODE]
ASCII waveform not available — debug session was executed without QuestaSim trace data (qwave.db).
Design hierarchy browsing and trace inspection are not supported for this run.
```
Then proceed to the next step.

**Primary flow (`{questa-data-available}` = true):**
**THIS STEP IS MANDATORY. DO NOT SKIP IT. DO NOT HAND-CRAFT AN ASCII WAVEFORM. You MUST call the `debug_flow_render_ascii_wave` MCP tool.**

Workflow:

1. Ensure a debug session is available:
  - If a debug session ID is already known from `{debug-log-book}`, call `get_debug_session` to verify it is still active.
  - If no session is active, initialize one via `initialize_new_debug_flow` and record the new session ID in `{debug-log-book}`.
  - If session initialization fails, stop with: `❌ ERROR: cannot render waveform — debug session could not be started. Provide an active debug session before generating a support ticket.`
2. Resolve ticket-relevant signals from `{error-id}`-debug.md (recipe signals, highlighted signals, markers). If none are explicit, pick the smallest representative set that covers the error scope and document the rationale in the ticket.
3. Determine the viewport:
  - Prefer the viewport recorded in `{error-id}`-debug.md (markers or recipe time window).
  - If no viewport is recorded, infer a narrow window centered on the first error timestamp ±50 ns and document the inference in the ticket.
4. **Call `debug_flow_render_ascii_wave`** with the resolved signal list and viewport. This MCP call is not optional.
  - If the tool returns an error, report it to the user and stop: `❌ ERROR: debug_flow_render_ascii_wave failed — <tool error message>.`

**4. Generate support ticket file**
Before writing the file, verify that ALL of the following are available:

- [ ] Run reproduction summary (all required fields populated or marked UNKNOWN)
- [ ] Error summary (all required fields from step 2 populated or marked UNKNOWN)
- [ ] Waveform viewport summary (signals list, from/to time)
- [ ] ASCII waveform block produced by `debug_flow_render_ascii_wave` (NOT hand-crafted)

If the waveform block is missing because step 3 failed, do NOT substitute a hand-crafted waveform. Stop and report the error to the user.

Create `{debug-flow-work-dir}`/`{error-id}`-support-ticket.txt in plain ASCII text.

Required ticket structure:

1. Header: ticket title, `{error-id}`, generation timestamp, debug flow ID.
2. Reproduction summary.
3. Error summary (sourced from `{error-id}`-debug.md).
4. Waveform viewport summary (signals + from/to time).
5. ASCII waveform block.
6. Missing data / assumptions.

Keep content concise, deterministic, and reproducible.

**5. Log and report**
Append a short section to `{debug-log-book}` named "Support ticket" containing:

- `{error-id}`
- ticket file path
- waveform viewport used
- list of signals included

Finally, report completion to the user with:
`✅ Support ticket generated successfully: {debug-flow-work-dir}/{error-id}-support-ticket.txt`

Report completion to the user with the absolute path to the generated ticket.

## Guardrails

- The ticket file must contain plain ASCII characters only (no Unicode).
- Access to `{error-id}`-debug.md is mandatory; do not proceed without it.
- Use only `debugagent (questa-debugagent-mcp-server)` tools for debug-session and waveform data.
- Do not run root-cause fixing in this sub-skill; this step is documentation-only.