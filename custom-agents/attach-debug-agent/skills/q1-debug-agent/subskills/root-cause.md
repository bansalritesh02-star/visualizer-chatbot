Validate that `{error-id}` is known before starting root cause analysis.
If not provided, return with:
`❌ ERROR: no error ID for root cause analysis. Ask the user to execute the FAILURE TRIAGE & SCOPE REDUCTION step to find an error and create an error debug log book with an {error-id}.`

Read the full `{debug-log-book}` and `{debug-flow-work-dir}`/`{error-id}`-debug.md to understand the debug session context and the error debug recipe.

- If `{error-id}`-debug.md contains no "Identified Root Cause" section, return with:
  `❌ ERROR: no root cause information found in {error-id}-debug.md. Execute the DESIGN & TRACE ANALYSIS step first to identify a root cause.`

**Questa-less flow (`{questa-data-available}` = false):** the "Identified Root Cause" section may be absent because
DESIGN & TRACE ANALYSIS did not produce trace-based root cause data. In this case, offer to proceed with
log-and-source-based root cause analysis rather than blocking. If the user confirms, continue with the steps below
using user-provided source file paths.

**⚙️ HIGH FREEDOM — adapt the approach.** Root-cause analysis is investigative: choose which
signals to trace and which sources to read based on the evidence. The core pattern is a loop —
**hypothesize → verify against DRIVERS + values at the fault time → if it does not hold, iterate** —
not a fixed script. Stay within the `q1-debug-qwavedb` tools and the time-window caps.

## Steps

**1. Query relevant context documents (optional)**
Query the context using the `q1context_document` MCP tool with a query string relevant
to root cause analysis (e.g. "design specification fix guidelines bug report root cause
for {error-id}"). The `query` parameter is **mandatory** — always provide a specific,
descriptive query string derived from the identified root cause and affected design scope.

- If the tool call fails or returns no results:
  - Check `{debug-session-relevant-documents-and-information}` (populated in ADD RELEVANT CONTEXT)
    for any user-provided documents. If found, read those files directly using their full
    absolute path on disk via the internal file-reading tool.

  - If neither source yields content: add a one-line note to the "Root cause understanding
    and fixing" section of `{debug-log-book}`: "No context documents available — step executed
    without context documents." Then **proceed immediately.**

- If results are returned, the content is found in the log file path returned in the
  MCP tool call response. Use the retrieved content as-is to guide root cause analysis
  and fix recommendations in the steps below.
Do NOT ask about context setup or search for contexts by name.

**2. Analyze root cause**
Use the "Identified Root Cause" section from `{error-id}`-debug.md to understand the root cause of the error and identify a fix.

**DO NOT** fix any source code.
**DO NOT** search for or open any source code files.
Rely solely on the trace-level root cause already recorded in the "Identified Root Cause" section.

Describe the proposed fix clearly and concisely — what should change and why — without applying it.

**3. Analyze source code to identify relevant signal, root cause, and potential fix**
Use the `q1-debug-qwavedb` skill — [SIGNAL INSPECT] and [SOURCE BROWSE] subskills — to browse the design hierarchy and read source files for the instances referenced in the "Identified Root Cause" section.
Source files MUST be accessed only through MCP tools — NEVER directly from disk.

**DRIVERS-first for wrong-value root causes.** When the root cause centers on a signal that
holds an unexpected/wrong value, use the `q1-debug-qwavedb` skill — [TRACE CONNECTIVITY]
subskill — to trace that signal's **DRIVERS** (`trace_type` 0) before reading source. The
driver list points directly at the producing logic / source scope, so you read only the
relevant files instead of guessing. Use the `simulation_time` captured during FAILURE TRIAGE
to focus the inspection on the failure neighborhood. Reserve RECEIVERS (`trace_type` 1) for
symptoms where a correctly-driven signal is consumed incorrectly downstream.

- Add queries for source code and the information derived from it in a "Source code analysis" section of `{error-id}`-debug.md

**Questa-less flow (`{questa-data-available}` = false):**
MCP session-based source access (Flow 1 / Flow 2) is unavailable. Use the questa-less source access path:

- Ask the user for design and testbench source file locations.
- Read files directly from disk. Log all paths used in `{debug-log-book}` under "Questa-less source access".
- Do NOT call `q1qdc_hierarchy`, `q1qdc_find_signal_pattern`, `debug_flow_get_files`, `debug_flow_get_file_content`, or `debug_agent_get_all_source_files`.
- Add source-derived findings to a "Source code analysis" section of `{error-id}`-debug.md.

**4. Verify the root-cause hypothesis against evidence (iterate until it holds)**
Do not accept the first plausible explanation. Run an explicit verify loop:

1. **State a falsifiable claim.** Write it precisely: "signal `<X>` holds wrong value `<V>`
   at time `<T>` because `<driver/logic D>` in scope `<S>` does `<mechanism>`."

2. **Verify against DRIVERS.** Use the `q1-debug-qwavedb` skill — [TRACE CONNECTIVITY]
   subskill — to trace `<X>`'s drivers (`trace_type` 0). Confirm `<D>` / `<S>` actually
   appears in the driver chain. If it does not, the claim is falsified.

3. **Verify values at the fault time.** Use the `q1-debug-qwavedb` skill — [WAVE ANALYTICS]
   subskill — `q1qdc_signal_value_at_time` with `{logical-session-id}` to confirm `<X>` (and the suspect driver
   inputs) actually hold the claimed values at `<T>` (and just before). If the values do not
   match the mechanism, the claim is falsified.

4. **Decide.** If both checks hold → mark the hypothesis **CONFIRMED**. If either fails →
   record the falsification, then iterate: pick the next driver/input in the chain, or the
   next-ranked hypothesis from the "Hypothesis grading" table, widen the time window if
   needed, and repeat from sub-step 1.

5. **Iteration cap.** Stop after at most 3 iterations. If nothing is CONFIRMED, STOP and
   report the candidates tried, what falsified each, and what evidence is still missing —
   do not guess.

Record a "Root-cause verification" section in `{error-id}`-debug.md: the confirmed (or
best-supported) claim, the DRIVERS evidence, the value-at-fault-time evidence, and any
falsified candidates.

**5. Document findings**
Add your findings and a summary in a section "Root cause understanding and fixing" of `{debug-log-book}`.
Update `{debug-flow-work-dir}`/`{error-id}`-debug.md with:

- Detailed root cause analysis
- Proposed fix description
- Any open questions or unknowns that would refine the fix

## Guardrails

- Do NOT use any siemens.eda.debug.* MCP server — only use debugagent (questa-debugagent-mcp-server) server tools
- This step is not supported for formal verification runs — abort with a clear message if the run is a formal run
- When {questa-data-available} = false - do NOT call get_debug_session for design/trace, do NOT call q1qdc_hierarchy, q1qdc_find_signal_pattern, or any wave MCP tools; use the questa-less source access path only
- Do NOT skip any step, always do wave/trace based **and** source file based analysis
- Do NOT report a root cause that has not passed the verify loop (DRIVERS + value-at-fault-time). If nothing is confirmed within the iteration cap, report the candidates tried and the missing evidence instead.
- Do NOT modify any source code files
- SOURCE FILE ACCESS — use the same two permitted flows as defined in the top-level SKILL guardrails. Flow 1 (session-based): use `debug_flow_get_files` + `debug_flow_get_file_content` for design-unit and top-level UVM-SV package files. Flow 2 (sessionless): use `debug_agent_get_all_source_files` when testbench-internal files (driver, agent, sequence, monitor, scoreboard, etc.) are needed or Flow 1 did not return the required file; omit optional `questa_home` so the configured trusted installation is used, and infer `work_lib_dir` from compile/sim logs; on success, returned paths may be read directly from disk. For any other source file access, NEVER read from disk — report the limitation.
- Describe the fix only — do not apply it
- Update both {debug-log-book} and {error-id}-debug.md before completing this step