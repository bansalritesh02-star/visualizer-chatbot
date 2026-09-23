Attach a new durable QDC logical session to an already-running HDL Office/`hdlserver` process identified by host and port.

**LOW FREEDOM: follow this sequence exactly.** This path is for attaching to a running process. It is not the artifact-backed `get_debug_session` flow and it must not start another HDL Office process.

## 1. Resolve the endpoint

- If the user gives only a port, use host `localhost`. For example, port `50052` becomes `localhost:50052`.
- If the user gives `host:port`, preserve that host and port.
- Do not infer a port from unrelated files, old logs, or a previous session.
- Use the workspace root as the current workspace root, preferably as an absolute path.

## 2. Acquire the attached session

Call Gateway `q1qdc_session` with these values:

```json
{
  "workspace_root": "<absolute workspace root>",
  "action": "acquire",
  "tool_name": "hdlserver",
  "tool_path": null,
  "tool_args": [],
  "design_artifacts": [],
  "wave_artifacts": [],
  "input_artifacts": [],
  "running_tool": {
    "tool_name": "hdlserver",
    "tool_address": ["localhost:<port>"],
    "hints": {}
  },
  "alias": "hdlserver-<port>-session-<unique-suffix>",
  "force_new": true,
  "weak_path_stat": false,
  "allow_waveform_mutation": false,
  "wait_for_active": true,
  "require_existing_qdc": true,
  "refresh": false,
  "confirm": false
}
```

The attach request must have `design_artifacts`, `wave_artifacts`, and `input_artifacts` empty. Do not use `tool_path` to launch a new process; the running endpoint is supplied by `running_tool`.

## 3. Handle QDC readiness

If acquire fails with `QDC_NOT_RUNNING` or `Workspace QDC is not ready`:

1. Call Gateway `q1qdc_qdc` with `workspace_root` and `action="ensure"`.
2. Confirm that the ensure response reports `state="READY"`.
3. Retry the identical `q1qdc_session` acquire once.

Do not retry indefinitely. If the retry fails, report the exact error and stop. Do not claim that the HDL Server was attached.

## 4. Validate and preserve identity

On successful acquire, capture the returned:

- `logical_session_id`: the ID required by later canonical `q1qdc_*` design/wave calls.
- `state`: must be `ACTIVE`.
- `is_attached`: must be `true`.
- `binding.qdc_session_id`: backend diagnostic only; never use it as the logical session ID.
- `aliases`: the durable alias assigned to the session.
- `services_available`: report if useful, but do not treat a nonempty list alone as proof of attachment.

Then call `q1qdc_session` with `action="get"`, the returned `logical_session_id`, the same workspace root, and `refresh=true`. Report success only if the readback still has `state="ACTIVE"` and `is_attached=true`.

Keep these identities distinct:

| Identity                 | Meaning                     | Valid for canonical `q1qdc_*` queries? |
| ------------------------ | --------------------------- | -------------------------------------- |
| `logical_session_id`     | Durable QDC logical session | Yes                                    |
| `binding.qdc_session_id` | Backend QDC session         | No                                     |
| debug flow ID            | Local debug-agent flow      | No                                     |
| host/port                | Running HDL Server endpoint | No                                     |

## 5. Report

Report the endpoint, logical session ID, state, attachment status, alias, and any QDC recovery that was required. If acquire or readback fails, report the error and do not fabricate IDs or status.

## 6. Teardown

If the user later asks to tear down this attached session, explain that the logical session will be destroyed and require explicit confirmation. After confirmation, call `q1qdc_session` with `action="destroy"`, the logical session ID, and `confirm=true`. Verify with `action="get"` that the state is `DESTROYED`.

## Explicit non-goals

- Do not call `initialize_new_debug_flow` for a port-only attach.
- Do not call `get_debug_session` for a port-only attach.
- Do not start `hdloffice`, `hdlserver`, or another process.
- Do not require `debug-log.md`, a debug-flow directory, `design.bin`, or `qwave.db` unless the user asks for the separate artifact-backed debug flow.