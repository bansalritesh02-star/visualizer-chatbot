Trace the structural drivers or receivers (loads) of a signal/net through the design. This is the primary tool for answering "what drives this signal?" or "what does this signal feed into?" during root-cause analysis.

**DO NOT USE the MCP server `siemens.eda.debug.*`.** Use privileged canonical `q1qdc_*` tools through Gateway.

**⚙️ HIGH FREEDOM — adapt the approach.** The steps below are a toolkit, not a fixed script: choose which tools to use, in what order, and iterate based on what the data shows. Stay within the listed tools and the time-window / cost caps.

If `{logical-session-id}` is not available, return with:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`

**DRIVERS-FIRST DISCIPLINE:** When investigating a wrong/unexpected signal value
(value mismatch, X/Z, stuck signal), ALWAYS trace DRIVERS first (`trace_type = 0`).
The driver of an incorrect value is the most direct path to the root cause. Only trace
RECEIVERS (`trace_type = 1`) when you need to understand fan-out / impact, not when
hunting the source of a bad value.

## Steps

**1. Resolve the scope first**
Identify the signal you want to trace and the scope it lives in.

- Prefer a fully-qualified `signal_name` (dotted hierarchical path, WITHOUT the `[top]/`
  prefix, using `.` as the separator) and leave `current_scope` empty.

- If you only have a local/relative name, set `current_scope` to the enclosing instance
  (also without `[top]/`) so the backend can resolve it.

- If you are unsure of the exact path, use the SIGNAL INSPECT subskill
  (`q1qdc_find_signal_pattern` / `q1qdc_hierarchy`) to resolve it before tracing.

**2. Trace drivers (default for value bugs)**
Call `q1qdc_trace_drivers_receivers` with:

- `logical_session_id` = `{logical-session-id}`
- `signal_name`   = the dotted signal path (no `[top]/` prefix)
- `current_scope` = enclosing scope, or empty if `signal_name` is fully qualified
- `trace_type`    = `0` (DRIVERS)

Use `trace_type = 2` (DRIVERS_ACTIVE) to restrict to drivers that are actually active
(toggled) in the trace — useful to skip tied-off or unused drivers.

Each result includes the driver's scope, local name, module, source location, and
active-time info. Present results in a table:
`Scope | Local name | Module | Source (file:line) | Active`.

**3. Trace receivers (fan-out / impact)**
To understand where a signal feeds (impact analysis, not root cause), call the same tool
with `trace_type = 1` (RECEIVERS) or `trace_type = 3` (RECEIVERS_ACTIVE for active loads
only). Use this after you have established the driver, to map downstream effects.

**4. Follow the chain**
Root-cause tracing is iterative: take the most relevant driver from the result (e.g. the
one whose active time aligns with the failure time), then re-run a DRIVERS trace on THAT
signal. Repeat until you reach a primary input, a constant/tie, or the logic that produces
the wrong value. Correlate each hop's source location with the design to explain the path.

## Guardrails

- For a wrong-value investigation, trace DRIVERS (type 0/2) first; only trace RECEIVERS for fan-out/impact.
- Always strip the `[top]/` prefix and use `.` as the hierarchy separator in signal names.
- If a signal name does not resolve, re-resolve it via SIGNAL INSPECT before retrying — do not guess paths.