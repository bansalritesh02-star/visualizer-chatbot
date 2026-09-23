**IMPORTANT:** This step is ONLY supported for QuestaSim simulation run debug. It is NOT supported for formal run debug.

If `{questa-data-available}` = false (questa-less mode), do NOT start debug services or attempt waveform creation. Inform the user:
> ⚠️ Running in questa-less mode — the following sub-steps are unavailable:
> • Start debug services (requires qwave.db + design.bin)
> • Waveform creation and trace inspection (requires active questa session)
>
> Proceeding with source-based design/testbench analysis only.

Then skip directly to the source-based analysis sub-path in "Create waveform for selected error" below.

Check for available error debug log books (`{error-id}`-debug.md files in `{debug-flow-work-dir}`).
If none are found, return with:
`❌ ERROR: no detected error found. Offer to run the FAILURE TRIAGE & SCOPE REDUCTION step first.`

Read the full `{debug-log-book}` to understand the complete debug session context before proceeding.

## Steps

**1. Query relevant context documents (optional)**
Query the context using the `q1context_document` MCP tool with a query string relevant
to the current error under analysis (e.g. "design specification interface protocol signals
for {error-id}"). The `query` parameter is **mandatory** — always provide a specific,
descriptive query string derived from the known error type and design scope.

- If the tool call fails or returns no results:
  - Check `{debug-session-relevant-documents-and-information}` (populated in ADD RELEVANT CONTEXT)
    for any user-provided documents. If found, read those files directly using their full
    absolute path on disk via the internal file-reading tool.

  - If neither source yields content: add a one-line note to the "Debug session" section of
    `{debug-log-book}`: "No context documents available — step executed without context
    documents." Then **proceed immediately.**

- If results are returned, the content is found in the log file path returned in the
  MCP tool call response. Use the retrieved content as-is to guide signal selection
  and waveform annotation in the steps below.
Do NOT ask about context setup or search for contexts by name.

**2. Start debug services**
Use the `q1-debug-qwavedb` skill — [INIT SESSION] subskill — to start or reuse a debug session context.
Collect and record:

- `{debug-flow-id}` for local Debug Agent workflow tools.
- `{logical-session-id}` for privileged canonical Gateway queries.
- `{debug-registry-address}`, `{debug-server-address}`, and backend `{debug-session-id}` for GUI connection workflows.

ALWAYS update `{debug-log-book}` with the collected debug service access information in a section "Debug session". This data may change between executions.

**3. Validate the plan before tracing (cheap pre-flight)**
The `{error-id}`-debug.md 8-field table is the plan. Before any tracing or waveform
building, run a cheap pre-flight to catch dead-end traces early:

1. **Confirm suspect signals exist.** For each `signal_name` / `scope_name` /
   `instance_name` in the plan, use the `q1-debug-qwavedb` skill — [SIGNAL INSPECT]
   subskill — `q1qdc_find_signal_pattern` with `{logical-session-id}` to confirm it resolves in the design. Mark each as
   **resolved** or **NOT FOUND**. Drop NOT FOUND signals from the trace plan (or correct the
   name) instead of tracing them.

2. **Confirm the time window is in range.** Use the `q1-debug-qwavedb` skill —
   [WAVE ANALYTICS] subskill — `q1qdc_time_range` with `{logical-session-id}` and check that the
   `simulation_time` from the plan falls within `[start, end]`. If it does not (or is
   unknown), fall back to `q1qdc_signal_first_activity_time` with `{logical-session-id}` on a
   resolved suspect signal to pick a valid window, and note the substitution.

3. **If queries fail or hang**, use the `q1-debug-qwavedb` skill — [SESSION HEALTH]
   subskill — to confirm the backend is alive / the database finished loading before retrying.

Record a "Pre-flight validation" note in `{error-id}`-debug.md (signals resolved / NOT FOUND,
validated time window). Only proceed to the next step with resolved signals and a validated
time window.

**4. Create waveform for selected error**
If `{error-id}` is not known, return with:
`❌ ERROR: no error ID provided for waveform creation.`

Verify that `{debug-flow-work-dir}`/`{error-id}`-debug.md exists and is accessible. If not, return with:
`❌ ERROR: error debug log book {error-id}-debug.md cannot be found or accessed.`

**Primary flow (`{questa-data-available}` = true):**
Read the **"Hypothesis grading"** section of `{error-id}`-debug.md to obtain `{primary-hypothesis}` and the confidence tiers from step 4. Signal selection follows that grading:

- **PRIMARY hypothesis signals**: added first; highlighted with a primary annotation label.
- **MEDIUM-confidence hypothesis signals**: added for falsification; annotated with "falsification: <hypothesis label>".
- **LOW-confidence hypothesis signals**: omitted unless the user explicitly requests them.

**Establish the time window first.** Before adding signals, use the `q1-debug-qwavedb` skill —
[WAVE ANALYTICS] subskill — to call `q1qdc_time_range` with `{logical-session-id}` and learn the full simulation
span. Bound the window of interest around the failure: prefer the `simulation_time` captured
during FAILURE TRIAGE (best-effort field extraction) as the center, and keep the window small
(roughly ≤ 1/6 of the total span). A bounded window keeps waveform queries fast on large
databases and focuses annotation on the failure neighborhood.

**Trace connectivity for suspect signals.** For each PRIMARY (and any MEDIUM falsification)
signal, use the `q1-debug-qwavedb` skill — [TRACE CONNECTIVITY] subskill — to identify its
drivers and loads. For a wrong-value symptom, trace **DRIVERS** (`trace_type` 0) to reach the
logic that produced the value; this expands the set of relevant signals to add to the wave view.

Use the `q1-debug-qwavedb` skill — [SIGNAL INSPECT] and [WAVE ANNOTATE] subskills — to identify the signals, add them to the wave view, add time markers via `debug_flow_add_time_marker`, and apply signal highlights via `debug_flow_wave_highlight_signal`.

Add the waveform creation summary (signals added per hypothesis tier, the bounded time window used, any signals not found) to the "Debug session" section of `{debug-log-book}`.

**5. Record the identified root cause**
Synthesize the trace work above into an explicit, stated conclusion — this is the concluded
root cause that the ROOT CAUSE UNDERSTANDING AND FIXING step consumes.

Promote the `{primary-hypothesis}` from the "Hypothesis grading" table to a conclusion **only
if** the driver trace (DRIVERS, `trace_type` 0) and the signal values at the failure time
support it. If the trace evidence contradicts the primary hypothesis, promote the
best-supported MEDIUM-confidence hypothesis instead, and note why the primary was dropped.

Write an **"Identified Root Cause"** section (heading: `## Identified Root Cause`) in
`{error-id}`-debug.md containing:

- The concluded root cause as a single falsifiable statement: "signal `<X>` holds value `<V>`
  at time `<T>` because `<driver/logic D>` in scope/instance `<S>` does `<mechanism>`."

- The trace evidence that supports it (driver chain reached, values-at-fault-time observed).
- The instances / scopes referenced by the conclusion — these guide source browsing in the
  ROOT CAUSE step.

This is a **trace-level** conclusion — do NOT read source code here (source analysis happens
in the ROOT CAUSE step). If the trace evidence is insufficient to conclude a root cause,
state that explicitly in the section rather than guessing, and record which evidence is
still missing.

Add a one-line pointer to the "Debug session" section of `{debug-log-book}` noting that the
"Identified Root Cause" section was recorded in `{error-id}`-debug.md.

**Questa-less flow (`{questa-data-available}` = false):**
Waveform creation via MCP tools is not available. Instead:

1. Ask the user for design and testbench source file locations (directories or specific files).
2. Read the provided files directly from disk. Log paths used in `{debug-log-book}` under "Questa-less source access".
3. Perform source-based analysis: identify relevant signals, instances, and code regions from source code using the hypothesis grading in `{error-id}`-debug.md.
4. Document source-derived findings in the "Debug session" section of `{debug-log-book}` and in `{error-id}`-debug.md.

**6. Inform user of available next steps**
After completing the waveform creation, inform the user of the available optional next step — this is a separate operation and must only be executed when explicitly requested:

- **Open VS-Code interactive debugger** — opens the Q1DB debugger GUI inside VS-Code, connected to this debug session. The user should say: *"open the interactive debugger"* or *"open Q1DB"*.

> ⚠️ **Do NOT execute this step automatically.** Wait for an explicit user request before proceeding.

## Guardrails

- DO NOT USE any siemens.eda.debug.* MCP server — only use debugagent (questa-debugagent-mcp-server) server tools
- This step is not supported for formal verification runs — abort with a clear message if the run is a formal run
- When {questa-data-available} = false - do NOT call get_debug_session for design/trace, do NOT call q1qdc_hierarchy, q1qdc_find_signal_pattern, or any wave MCP tools; use the questa-less source access path only
- Always update {debug-log-book} with debug service access information after starting debug services
- Do not start tracing or waveform building until the pre-flight validation (suspect signals resolved + time window in range) has been recorded in {error-id}-debug.md
- To identify signals for the waveform, follow the strict two-phase signal/hierarchy resolution protocol in the q1-debug-qwavedb skill's signal-inspect.yaml (static design.bin hierarchy vs. dynamic UVM-SV TB hierarchy) — if the same signal/hierarchy fails to resolve 3 times in a row, stop and ask the user, explaining clearly what kind of signal is being sought
- Before any Flow 2 (debug_agent_get_all_source_files) call, check {debug-log-book} for {work-lib-dir} — if missing, follow the two-tiered work-library fallback in source-browse.yaml (first ask the user for the work library path and use it for a normal call; only if that fails, ask the user for TB directory/file paths) instead of guessing a path
- SOURCE FILE ACCESS — use the same two permitted flows as defined in the top-level SKILL guardrails. Flow 1 (session-based): use `debug_flow_get_files` + `debug_flow_get_file_content` for design-unit and top-level UVM-SV package files. Flow 2 (sessionless): use `debug_agent_get_all_source_files` when testbench-internal files (driver, agent, sequence, monitor, scoreboard, etc.) are needed or Flow 1 did not return the required file; omit optional `questa_home` so the configured trusted installation is used, and infer `work_lib_dir` from compile/sim logs; on success, returned paths may be read directly from disk. For any other source file access, NEVER read from disk — report the limitation. **Questa-less exception:** when {questa-data-available} = false, ask the user for source file paths and read them directly from disk; log paths used under "Questa-less source access" in {debug-log-book}.