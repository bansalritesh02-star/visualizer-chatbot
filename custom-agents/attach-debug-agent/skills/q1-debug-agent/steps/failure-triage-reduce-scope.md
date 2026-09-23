Purpose: Use the information in `{debug-flow-work-dir}`/debug-log.md, `{debug-session-relevant-documents-and-information}`, `{debug-trace-file}` and `{debug-design-file}` to describe the error(s):

# Describe error

Answer the following questions to describe each error you find:

  - Is the error based on a design, testbench or EDA tool (setup) issue
  - If it is a design error:
    - Create a hypothesis about the scope, a scope can be:
      - A feature that is broken
      - A test scenarios that made the run failed
      - A design hierarchy instance or signal on which the failure was observed - **DO NOT DO A ROOT CAUSE ANALYSIS YET**, try to find the logic that caused the error to be observed, the `{failure-observation-logic-scope}`

> ⛔ **DO NOT** open, grep, or read any design or testbench source file from disk to form or confirm a
> scope hypothesis. Use only log file content and MCP-tool-derived waveform data and signal/hierarchy
> information available at this point.

  - If it is a testbench error:
    - Create a hypothesis about the scope, a scope can be:
      - A testbench component (driver, bfm, monitor, scoreboard, sequence, register model, coverage model, checker models)
      - A test scenarios that made the run failed
      - A testbench hierarchy instance or entity on which the failure was observed - **DO NOT DO A ROOT CAUSE ANALYSIS YET**, try to find the logic that caused the error to be observed, the `{failure-observation-logic-scope}`
  - If it is a EDA tool (setup) issue
    - Collect all information about the issue sympthom and create a hypothesis on the reason

For each detected error:
1. Assign `{error-id}` immediately with maximum 10 characters, different for all errors.
2. Create `{debug-flow-work-dir}/{error-id}-debug.md` immediately.
3. Write the initial error summary immediately.

If file creation or update fails, stop and report the error.

* Example output of testbench or design error:

- Error id `{error-id}`
- Observed behavior, either verbally, as a sequence diagram or table
- Expected behavior, either verbally, as a sequence diagram or table
- Source information for expected behavior out of `{debug-session-relevant-documents-and-information}`
  - If available list of failing features with short description
- Hypothesis on the error reason
- Scope that the user should start looking it, with timestamps if possible
- Next steps for the user to confirm or refine the hypothesis

## Best-effort structured field extraction

When you write the initial error summary, also try to extract the following structured
fields **directly from the error/log text** (e.g. UVM_ERROR / UVM_FATAL lines, assertion
failure messages, scoreboard mismatch reports). This is **best-effort**: include a field
only when it is clearly present in the text, and silently omit any field you cannot
determine. **Do not** open design or testbench source files to fill these in, and **do not**
fail or stop if a field is missing.

| Field | Meaning | Typical source in the log |
| --- | --- | --- |
| `signal_name` | The signal / variable involved in the failure | mismatch or assertion message |
| `scope_name` | The scope/path the signal belongs to | hierarchical path in the message |
| `instance_name` | The DU instance reporting or owning the failure | UVM component / instance path |
| `simulation_time` | The time the error was reported | `@ <time>` / `at time` token |
| `expected_value` | The value that was expected | "expected", "exp", golden value |
| `actual_value` | The value that was observed | "got", "actual", "received" |
| `file_path` | Source file referenced by the message | `file=` / `path:` token |
| `line_number` | Line number referenced by the message | `line=` / `:<n>` token |

Record the extracted fields in `{debug-flow-work-dir}/{error-id}-debug.md` (a small key/value
list or table is fine). These fields seed later phases — `simulation_time` bounds the
time window for [WAVE ANALYTICS], and `signal_name` + `scope_name` are the starting point
for [TRACE CONNECTIVITY] DRIVERS tracing during root-cause analysis.
