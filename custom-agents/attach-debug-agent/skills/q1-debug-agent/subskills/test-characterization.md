The user must provide `{failing-run-directory}`. If not provided, ask for it before proceeding.

## Steps

**1. Collect run data**
Read [understand-run-data](../steps/understand-run-data.md) and follow all instructions in that file to collect run-related information from `{failing-run-directory}`.
Record the returned information in a section "Run data" of `{debug-log-book}`.

Inform the user explicitly if you did not find:

- Any log files in `{failing-run-directory}`
- The location of `{debug-trace-file}` and `{debug-design-file}` (e.g. qwave.db and <design>.bin)
- `{work-lib-dir}` (the QuestaSim work library absolute path) — if missing, explicitly log this and note
  that the Flow 2 source-file fallback (`debug_agent_get_all_source_files`) will not be usable later
  without it (see `q1-debug-qwavedb` skill's `source-browse.yaml`)

**`{questa-data-available}` gate:** this flag was already determined and confirmed with the user during SELECT DEBUG FLOW, before `initialize_new_debug_flow` was called. `understand-run-data.md` reads the recorded value from `{debug-log-book}` and cross-checks it against the detailed file search performed here — it does not re-decide or re-confirm the flag.

**2. Describe test scenario and error**
Read [test-characterization](../steps/test-characterization.md) and follow all instructions in that file to collect test scenario and error information.
Update `{debug-log-book}` with the returned information in a section "Test scenario and error" before continuing the flow.

If you cannot identify an ERROR condition or event, inform the user and ask them to describe the error in their own words. Add that description to `{debug-log-book}`.

## Guardrails

- Do not perform root-cause analysis or hypothesis in this step — that is done later in FAILURE TRIAGE & SCOPE REDUCTION
- Update {debug-log-book} before proceeding to the next step
- Always record {work-lib-dir} in {debug-log-book}, explicitly noting its absence if it cannot be found — later steps that need Flow 2 (debug_agent_get_all_source_files) rely on this record
- Always record {questa-data-available} in {debug-log-book} Run data section; never skip questa data detection