Collect additional relevant context for the debug session and ensure trace/design data is available.

## Steps

**1. Gather context documents from Q1Context (optional)**
**Q1Context access is optional. Context setup and activation is the user's responsibility
before starting the debug flow. The agent MUST NOT search for contexts, propose context
names, or ask the user to activate a context.**

**This step lists available documents only — do NOT provide a query string and do NOT
retrieve document content here.** Content retrieval happens in later debug flow steps
using the `q1context_document` MCP tool with a query string.

Attempt to list documents using the `q1-context-admin` skill — **documents** subskill —
with `action: info` (no `document_name`, no query). Pass the workspace `directory` on every call.

- If the call fails for any reason (no context root, no active context, MCP error):
  add a one-line note to the "Q1Context documents" section of `{debug-log-book}`:
  "Q1Context not available — step executed without context documents."
  Then **proceed immediately to the next step.**
  Do NOT ask the user about context setup, do NOT search for contexts by name.

- If documents are listed, record their **name and type only** — do NOT read their content.
  Identify which ones are relevant to the current debug session
  (e.g. verification plans, design or testbench specifications, testcase descriptions,
  coverage reports, bug reports).

- Add all relevant document names and types to `{debug-session-relevant-documents-and-information}`
  with a note on their relevance (e.g. "verification plan for DUT", "testbench spec describing
  test environment", "bug report describing observed symptom").

**2. Gather user-provided context**
Ask the user whether they want to provide additional documents or information not already
available in Q1Context, such as:

- Verification plans
- Design or testbench specifications
- Testcase descriptions

Add all user-provided documents and information to `{debug-session-relevant-documents-and-information}`.
If no relevant context was provided via Q1Context or directly, continue without it and explicitly inform the user.

Add the results in a section "Additional debug context" of `{debug-log-book}`.

**3. Obtain trace and design data**
**If `{questa-data-available}` = false (questa-less mode, confirmed during SELECT DEBUG FLOW):**
Skip the trace/design re-run offer entirely. Inform the user:
> The session is running in questa-less mode (confirmed during SELECT DEBUG FLOW). No QuestaSim trace or design artifacts will be sought.
Update `{debug-log-book}` "Get trace and design data" section with: "questa-less mode — no trace/design data available."
Then proceed to the next step.

**If `{questa-data-available}` = true** and `{debug-trace-file}` and `{debug-design-file}` were not found in the TEST CHARACTERIZATION step:
Ask the user whether those files exist and request their full absolute paths.

FALLBACK: if the user cannot point to `{debug-trace-file}` and `{debug-design-file}`, ask whether the debug flow shall rerun the simulation with debug data enabled.

- If the user confirms rerun:
  - Read [rerun-test-with-debug](../steps/rerun-test-with-debug.md) and follow all instructions, providing `{debug-flow-work-dir}`/debug-log.md as context.
  - Validate that the rerun failed with the same symptom as the original. If not, explain the difference to the user and abort the flow.
  - On success, record the new `{debug-trace-file}` and `{debug-design-file}` locations.
- If the user does not confirm rerun, continue without `{debug-trace-file}` and `{debug-design-file}` and inform the user about the impact.

Update `{debug-log-book}` with results in a section "Get trace and design data" before continuing.

## Guardrails

- Q1Context access is OPTIONAL — silently skip and continue if the call fails for any reason (no root, no active context, any error)
- NEVER ask the user about context setup, NEVER search for contexts by name, NEVER propose context names or activation — context management is the user's responsibility before the debug flow starts
- On skip, always add a one-line note to the relevant {debug-log-book} section before continuing
- NEVER block or delay the debug flow due to missing context documents; they are supplementary only
- This step records document names and types ONLY — do NOT read or retrieve document content; content retrieval happens in later steps via q1context_document MCP tool with a query string
- Update {debug-log-book} before proceeding to the next step
- Do not proceed with wave analysis steps if {debug-trace-file} and {debug-design-file} are absent — inform the user