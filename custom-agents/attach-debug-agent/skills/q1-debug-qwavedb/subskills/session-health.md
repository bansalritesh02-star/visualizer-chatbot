Probe the health and status of the QDC server backing the debug session, list known sessions and advertised services, and collect a one-shot diagnostic snapshot for triage.

**DO NOT USE the MCP server `siemens.eda.debug.*`.** Use privileged canonical `q1qdc_*` tools through Gateway.

If `{logical-session-id}` is not available, return with:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`

Use this subskill when other subskills fail or hang, before starting a long
investigation, or whenever you need to confirm the backend is alive and responsive.

**LARGE-DATABASE NOTE:** Loading a large trace/design (100 GB-class qwave databases)
can take many minutes. A timeout or "not ready" response does NOT necessarily mean
the session is broken — it may still be loading. Re-run `q1qdc_health` (and, if
needed, `q1qdc_qdc_status`) with `{logical-session-id}` before declaring the session dead, and tell the user
the load may still be in progress.

## Steps

**1. Quick health probe**
Call `q1qdc_health` with `logical_session_id` = `{logical-session-id}` to confirm the
QDC server is alive and responsive before running any other tool against it.

- A healthy response means subsequent subskills can proceed.
- On error or timeout for a large database, wait and retry once before reporting the
  session as unhealthy (see the LARGE-DATABASE NOTE above).

**2. Combined status**
Call `q1qdc_qdc_status` with `logical_session_id` = `{logical-session-id}` for a combined
view of server health plus active-session info — a quick "is everything OK?" probe.
Present the result as `Health` and `Session` sections.

**3. List sessions and services**
- Call `q1qdc_qdc_sessions` (`logical_session_id` = `{logical-session-id}`) to list every
  session the backing QDC server is hosting. Use this to confirm the expected session
  is present.

- Call `q1qdc_available_services` (`logical_session_id` = `{logical-session-id}`) to
  list the gRPC services advertised by the active session (design service, wave service,
  etc.). Use this to confirm which capabilities are available before calling design- or
  wave-specific tools.

**4. Full diagnostic snapshot**
When triaging a failure, call `q1qdc_diagnostic_session_info` with
`logical_session_id` = `{logical-session-id}` to collect a one-shot snapshot: server health,
active session, loaded waveforms, advertised services, and the design/wave files backing
the session. Each part is best-effort and reported independently, so partial results are
expected and still useful. Summarize which parts succeeded and which failed.

## Guardrails

- Do not declare a session dead on a single failed health probe for a large (100 GB-class) database — retry first and tell the user the load may still be in progress.
- These tools are diagnostic only; never use them to mutate session state.