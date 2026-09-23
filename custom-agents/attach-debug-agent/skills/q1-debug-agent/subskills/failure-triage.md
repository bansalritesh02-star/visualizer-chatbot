Detect and classify errors from the failing run, create individual error debug log books, and build an initial debug recipe for a selected error.
Each error requires its own debug log book and recipe, as errors may involve different design or testbench scopes.

## Steps

**1. Query relevant context documents (optional)**
Query the context using the `q1context_document` MCP tool with a query string relevant
to failure triage (e.g. "verification plan test scenario expected behavior error conditions").
The `query` parameter is **mandatory** — always provide a specific, descriptive query string.

- If the tool call fails or returns no results:
  - Check `{debug-session-relevant-documents-and-information}` (populated in ADD RELEVANT CONTEXT)
    for any user-provided documents. If found, read those files directly using their full
    absolute path on disk via the internal file-reading tool.

  - If neither source yields content: add a one-line note to the "Failure detection and scope
    reduction" section of `{debug-log-book}`: "No context documents available — step executed
    without context documents." Then **proceed immediately.**

- If results are returned, the content is found in the log file path returned in the
  MCP tool call response. Use the retrieved content as-is to inform error classification
  and scope reduction in the steps below.
Do NOT ask about context setup or search for contexts by name.

**2. Detect and describe errors**
Read [failure-triage-reduce-scope](../steps/failure-triage-reduce-scope.md) and follow all instructions in that file to detect and classify each error, describe its observed vs expected behavior, and propose next steps.

While writing each error summary, do a **best-effort** structured field extraction from the
error/log text (`signal_name`, `scope_name`, `instance_name`, `simulation_time`,
`expected_value`, `actual_value`, `file_path`, `line_number`) as described in that file.
Include only fields clearly present in the text; omit the rest. `simulation_time` later
bounds the [WAVE ANALYTICS] time window, and `signal_name` + `scope_name` seed
[TRACE CONNECTIVITY] DRIVERS tracing during root-cause analysis.

**For UVM-SV simulation runs:** before classifying the error as design-side or TB-side, explicitly evaluate all three sources from log evidence:

1. **Testbench** — could a TB component (driver, agent, sequence, monitor, scoreboard, env, test class) produce the observed failure?
2. **DUT Design** — does the log show design-internal behavior that explains the failure?
3. **TB-Design Interface** — could the failure be a protocol mismatch, incorrect stimulus timing, or synchronisation error at the DUT boundary?

Do not pre-classify as design-side when log evidence is ambiguous. Record which sources were considered and the rationale for the chosen classification.

For each returned error:

- Assign an `{error-id}` (max 10 characters, unique per error).
- Create an individual error debug log book `{error-id}`-debug.md at `{debug-flow-work-dir}`/`{error-id}`-debug.md.
- Add the error information to the corresponding `{error-id}`-debug.md.

Update `{debug-log-book}` with results in a section "Failure detection and scope reduction" before continuing.

**3. Create initial debug recipe**
Check for available error debug log books (`{error-id}`-debug.md files in `{debug-flow-work-dir}`).
If none are found, return with:
`❌ ERROR: no detected error found. Offer to run the error detection step on the provided input data.`

Otherwise, present a table summary of all found errors to the user and ask which `{error-id}` they want to create an initial debug flow for.

For the selected `{error-id}`:

- Read [debug-recipe](../steps/debug-recipe.md) and follow all instructions to create an error debug recipe.
- The recipe must include the detected error information, interesting signals, debug start timestamp, fan-in/fan-out/value-change queries, and waveform marker definitions.
  - **Primary flow (`{questa-data-available}` = true):** To identify design/TB instances or signals, use privileged Gateway tools `q1qdc_hierarchy` and `q1qdc_find_signal_pattern` with `{logical-session-id}`.
  - **Questa-less flow (`{questa-data-available}` = false):** `q1qdc_hierarchy` and `q1qdc_find_signal_pattern` are unavailable. Build the recipe from log evidence only — identify signal candidates from log messages, error timestamps, and error descriptions. Do NOT call any questa-service MCP tools.

Update `{debug-log-book}` with results in a section "Debug recipe" before continuing.

**4. Three-source hypothesis formation (UVM-SV simulation only)**
**Skip this step if the run is NOT a UVM-SV simulation.**

Using the recipe and error scope recorded in `{error-id}`-debug.md, form candidate hypotheses from all three sources simultaneously. No source is evaluated before another — all three must produce at least one candidate hypothesis before any is elevated or prioritised.

**Source 1 — UVM-SV Testbench**
Extract UVM component instance paths from the trace file: they appear as signal path prefixes in wave data and log messages (e.g. `tb.env.agent0.driver`). Use these as topology anchors to identify which TB components are present.
Call `debug_agent_get_all_source_files` (Flow 2 — see SKILL guardrails; omit optional `questa_home` and use `work_lib_dir` inferred from compile/sim logs) to obtain all TB-internal source files. Read the returned files to infer the component hierarchy (driver, agent, sequence, monitor, scoreboard, env, test class) and locate candidate bug sites.
**Questa-less flow (`{questa-data-available}` = false):** Skip trace-based path extraction. Ask the user directly for TB source file locations and read them from disk (log paths under "Questa-less source access" in `{debug-log-book}`).
Form at least one TB-side hypothesis: which component or component interaction could produce the observed failure?

**Source 2 — DUT Design**
**Primary flow:** Using the hierarchy already queried in the debug recipe step (call `q1qdc_hierarchy` with `{logical-session-id}` again if needed), identify design-side candidates near `{failure-observation-logic-scope}`.
**Questa-less flow (`{questa-data-available}` = false):** `q1qdc_hierarchy` is unavailable. Ask the user for RTL source file locations and read them from disk. Infer design structure from source code.
Form at least one design-side hypothesis: which design instance or signal behaviour could explain the observed failure?

**Source 3 — TB-Design Interface**
Examine the DUT boundary: top-level DUT ports, the protocol contracts between TB drivers/monitors and DUT inputs/outputs, and the timing of stimulus application relative to DUT clock/reset.
This source is unaffected by questa-less mode — interface analysis is log- and source-based.
Form at least one interface-side hypothesis: could the failure result from a protocol mismatch, incorrect stimulus timing, or a synchronisation error at the DUT boundary?

Record all three hypothesis sets in `{error-id}`-debug.md under a new section **"Three-source hypotheses"** before continuing.

**5. Hypothesis grading and prioritisation (UVM-SV simulation only)**
**Skip this step if the run is NOT a UVM-SV simulation** (applies only when the three-source hypothesis formation step above was executed).

Read the "Three-source hypotheses" section in `{error-id}`-debug.md. Grade each hypothesis against three criteria, scoring 0–2 for each:

| Criterion | 2 — Strong | 1 — Partial | 0 — Absent |
|---|---|---|---|
| **Direct evidence** | A specific log message, UVM_ERROR, assertion failure, or trace event directly names this source or component | Indirect evidence only (e.g. symptom timing is consistent with this source) | No log or trace evidence supports this source |
| **Symptom coverage** | Hypothesis explains ALL observed failure symptoms | Explains some symptoms but not all | Explains none or is inconsistent with observed symptoms |
| **Mechanism specificity** | A concrete, identifiable failure mechanism can be described from the available log/trace data | A plausible mechanism exists but is not confirmed by the data | Fully speculative — no mechanism identifiable from available data |

Sum the three scores (range 0–6) for each hypothesis. Assign a confidence label:

- **HIGH confidence** (5–6): primary investigation target
- **MEDIUM confidence** (3–4): secondary — falsification signals included in waveform
- **LOW confidence** (0–2): noted and deprioritised; added to waveform only if the user explicitly requests it

Record the full grading table in `{error-id}`-debug.md under a new section **"Hypothesis grading"**, with each hypothesis's score breakdown, confidence label, and one-sentence rationale.

Designate the highest-graded hypothesis as `{primary-hypothesis}`. If two or more hypotheses are tied at HIGH confidence, designate both as co-primary. Record `{primary-hypothesis}` in `{error-id}`-debug.md.

Update `{debug-log-book}` with a brief "Hypothesis grading" section naming the primary hypothesis and the selection rationale.

**6. VIP Protocol Debug (when Avery VIP detected))**
Read the `{detected-vip-protocols}` entry from `{debug-log-book}` (populated during TEST CHARACTERIZATION).

- If `{detected-vip-protocols}` is "none" or empty: skip this step entirely.
- If one or more Avery VIP protocols are recorded: read and execute the [vip-protocol-debug](vip-protocol-debug.md) subskill in full before completing this step.

> ⚠️ **MUST NOT use** `q1-protocols-<protocol>-stimulus` skills in this or any other debug step — stimulus skills are for testbench development only. `q1-protocols-<protocol>-knowledge` skills are permitted as read-only protocol context (read before the debug skill inside vip-protocol-debug). Only `q1-protocols-<protocol>-debug` skills drive VIP protocol analysis.

## Guardrails

- Each error must have its own {error-id}-debug.md — do not combine multiple errors in one file
- Update {debug-log-book} before proceeding to the next step
- To identify design/TB instances or signals via debug_flow_get_hierarchy / debug_flow_find_signal, follow the strict two-phase signal/hierarchy resolution protocol in the q1-debug-qwavedb skill's signal-inspect.yaml (static design.bin hierarchy vs. dynamic UVM-SV TB hierarchy) — if the same signal/hierarchy fails to resolve 3 times in a row, stop and ask the user, explaining clearly what kind of signal is being sought
- Do not perform root-cause analysis in this step — only describe the error and propose investigation scope
- For UVM-SV simulation runs: do not pre-classify the error as design-side without first explicitly checking whether log evidence supports a TB-side (driver, agent, sequence, monitor, scoreboard) or interface-side (protocol/timing mismatch at DUT boundary) explanation
- For UVM-SV simulation runs: three-source hypotheses and grading must be recorded in {error-id}-debug.md before this step is complete
- Before calling debug_agent_get_all_source_files (Flow 2) for Source 1, check {debug-log-book} for {work-lib-dir} — if missing, follow the two-tiered work-library fallback in source-browse.yaml (first ask the user for the work library path; only if that fails, ask the user for TB directory/file paths) instead of guessing a path
- When Avery VIP protocols are detected -> vip-protocol-debug subskill MUST be invoked before this step is considered complete