---
name: q1-debug-agent
description: >-
  Semi-autonomous debug session for verification failures — from test characterization through root-cause analysis and fix recommendation. Use for User needs to debug, triage, or analyze a failing verification run (simulation or formal), User wants to create or refine a debug recipe for a specific error, User wants to create a support ticket from debug-session data, User wants to open the VS-Code Q1DB interactive debugger, User wants to tear down debug session resources, User wants to summarize this chat's debug-agent activity into a markdown file. Do NOT use for Running or building a simulation (not debugging a failure), General code review, linting, or CDC analysis. Triggers: debug failing run, debug verification failure, start debug flow, open interactive debugger, create support ticket, tear down debug session, summarize this chat, summarize the debug-agent in this chat, create a debug chat summary.
copyright: Unpublished work. Copyright 2026 Siemens
license: Subject to the terms of the Siemens Universal Customer Agreement (www.sw.siemens.com/en-US/sw-terms/base/uca/) and applicable product-specific terms (www.sw.siemens.com/en-US/sw-terms/supplements/).
---

Execute a semi-autonomous failure debug session following this ordered flow:
[TEST CHARACTERIZATION] -> [ADD RELEVANT CONTEXT] -> [FAILURE TRIAGE & SCOPE REDUCTION] -> [DESIGN & TRACE ANALYSIS] -> [ROOT CAUSE UNDERSTANDING AND FIXING]

**FAILURE-CLASS ROUTING (reconnaissance → action).** Before diving in, do a quick recon pass
(read the failure line, severity, and `simulation_time` from the log) and classify the failure
into ONE class below. The routes are shortcuts INTO the ordered flow above — they tell you which
step and which `q1-debug-qwavedb` subskill to reach for first; they do NOT replace the flow. When
the class is unclear, default to [FAILURE TRIAGE & SCOPE REDUCTION].

| Failure class | Recon signal (how to recognize) | Action route |
|---|---|---|
| Assertion (SVA) failure | log shows assert/property failure, `** Error: Assertion`, an SVA name | [FAILURE TRIAGE & SCOPE REDUCTION] → [DESIGN & TRACE ANALYSIS]; then `q1-debug-qwavedb` [TRACE CONNECTIVITY] DRIVERS on the asserted signals + [SOURCE BROWSE] the assertion expression |
| Wrong value / data mismatch | scoreboard/compare mismatch, expected ≠ actual | [DESIGN & TRACE ANALYSIS] → [ROOT CAUSE UNDERSTANDING AND FIXING]; `q1-debug-qwavedb` [TRACE CONNECTIVITY] DRIVERS-first (`trace_type` 0) on the bad signal at `simulation_time` |
| UVM fatal / UVM error | `UVM_FATAL` / `UVM_ERROR`, a testbench component in scope | [FAILURE TRIAGE & SCOPE REDUCTION] (three-source eval); read TB-internal source via SOURCE FILE ACCESS Flow 2; inspect scoreboard / monitor / driver |
| Timeout / hang / deadlock | objection-drain timeout, no end-of-test, watchdog fired | [DESIGN & TRACE ANALYSIS]; `q1-debug-qwavedb` [WAVE ANALYTICS] stuck-signal detection (toggle count 0); check clock / reset / handshake last-activity time |
| X-propagation / unknown | `X` / `Z` on a control or data signal, unknown compare | `q1-debug-qwavedb` [TRACE CONNECTIVITY] DRIVERS back to the X origin; check reset, uninitialized regs, multi-driver |

**GENERAL RULES:**

- DO NOT USE terminal integration or terminal commands to read files, folders, or to create files or folders. ALWAYS USE internal tools for that purpose.
- ALL STEPS MUST UPDATE THE SAME DEBUG LOG FILE at `{debug-flow-work-dir}`/debug-log.md (`{debug-log-book}`). Every operation, step result, and decision must be recorded there.
- The log book must include a top-level summary of steps taken and, for each step, a dedicated section. Navigation links between steps and back to the top are mandatory.
- Document information short, precise, and structured. Prefer tables. No long sentences.
- After each top-level step: write a short summary of findings, then ask if the flow shall continue, stop, or if the user wants to provide more information.
- Ask questions if the flow cannot proceed for any reason.
- **NEVER use any MCP server with name matching `siemens.eda.debug.*`** Only use the `debugagent (questa-debugagent-mcp-server)` server to manage the debug session and interact with waves or design information.
- **NEVER invoke `q1-protocols-<protocol>-stimulus` skills** from this debug flow or any of its subskills. Stimulus skills are for testbench development only and must not be used during debug. `q1-protocols-<protocol>-knowledge` skills MAY be read (not invoked as a primary driver) before the debug skill in the VIP Protocol Debug step to load protocol domain context. Only `q1-protocols-<protocol>-debug` skills may be used as the primary VIP protocol-specific debug analysis driver.    
- >-
  **SOURCE FILE ACCESS — TWO PERMITTED FLOWS:**

  **These flows access DESIGN and TESTBENCH SOURCE FILES ONLY** (RTL/HDL, UVM-SV package and testbench-internal
  source). **NEVER** use `debug_flow_get_files`, `debug_flow_get_file_content`, or `debug_agent_get_all_source_files`
  to read simulation log files, transcripts, or VIP tracker output — those are read with framework/internal
  file-reading tools, never with these MCP tools.

  **⚙️ LOW FREEDOM — run exactly one of these two flows as written; do not improvise tool names, parameters, or order. If a precondition is missing, stop and report rather than working around it.**

  **Flow 1 — Session-based (`debug_flow_get_files` + `debug_flow_get_file_content`):**
  Use this flow when an active debug session is available.
  Reliably covers design-unit source files and top-level UVM-SV package files.
  File content MUST be read via `debug_flow_get_file_content` using the file ID — NEVER directly from disk.
  Limitation: may NOT enumerate UVM-SV testbench-internal files (driver, agent, sequence, monitor, scoreboard, env, test classes).
  Only files for design entities (signals, modules, instances) already queried in this session are known to this
  tool, since the debug backend lazily loads files on demand. Every response (success or error) includes a hint
  pointing to Flow 2 as the fallback for missing files, or for UVM-SV testbench-internal / compile-time
  (pre-processor) included files, which Flow 1 can never enumerate at all.

  **Flow 2 — Sessionless (`debug_agent_get_all_source_files`):**
  Use this flow when:
  (a) UVM-SV testbench-internal files are needed (driver, agent, sequence, monitor, scoreboard, env, test classes), OR
  (b) `debug_flow_get_files` did not return the required file, OR
  (c) pre-processor included files are needed — their expanded content lands in a Flow-1-accessible source file,
  but their own content is never accessible via Flow 1 (compile-time expansion), OR
  (d) no active debug session is available.
  Reliably covers all of Flow 1 PLUS all UVM-SV testbench-internal files.
  Required input — infer it from compile/optimization/simulation log files:

    - `work_lib_dir`: absolute path to the Questa work library directory (look for `-work <path>` in compile logs).

  Omit the optional `questa_home` compatibility hint so the tool uses the server-configured trusted `qdc.install_dir`.
  On success, the tool response explicitly grants permission to read the returned file paths directly from disk using the internal file-reading tool.

  **Work-library fallback:** `{work-lib-dir}` MUST be recorded (or explicitly noted missing) in `{debug-log-book}`
  during TEST CHARACTERIZATION. Before calling Flow 2, check `{debug-log-book}` for `{work-lib-dir}` — never guess
  or fabricate a path. If it was logged as missing, run the two-tiered fallback in order:
  (1) **Fallback #1** — ask the user directly for the work library's full absolute path; if given, record it as
  `{work-lib-dir}` and proceed with a normal Flow 2 call using it — this is not a rule deviation.
  (2) **Fallback #2** — only if the user cannot provide a work library path, or Flow 2 still fails with it, tell
  the user clearly that dynamic UVM-SV TB source files cannot be identified automatically and ask them to point
  to a directory or specific file(s); reading user-provided paths directly from disk is then an explicitly
  allowed, narrowly-scoped deviation from the "never read source files outside Flow 1/Flow 2" rule — log the
  deviation and the paths used. If neither fallback yields a path, continue without dynamic UVM-SV TB source
  access and inform the user of the impact. See `q1-debug-qwavedb` skill's `source-browse.yaml` for the full
  procedure.

  For all other source file access NOT covered by Flow 1 or Flow 2, NEVER read from disk — report the limitation.

  **Questa-less source access (when `{questa-data-available}` = false):**
  Flow 1 and Flow 2 are both unavailable (no questa session, no `work_lib_dir`, or no Questa tool registered in
  Q1Context). Use this path:

  - Ask the user for design and/or testbench source file locations (directories or specific files).
  - Read the provided files directly from disk.
  - This is a named, logged deviation — record all paths used in `{debug-log-book}` under "Questa-less source access" before reading any file.
  - Do NOT call `debug_flow_get_files`, `debug_flow_get_file_content`, or `debug_agent_get_all_source_files` in questa-less mode.

- >-
  **STATIC vs. DYNAMIC HIERARCHY & STRICT SIGNAL RESOLUTION:**
  `debug_flow_get_hierarchy` and `debug_flow_find_signal` only resolve the STATIC Verilog/VHDL instance hierarchy
  stored in `design.bin`. They can NEVER resolve the DYNAMIC UVM-SV class-based testbench hierarchy (agents,
  drivers, sequences, monitors, scoreboards, env, test), which exists only at simulation runtime and has no
  representation in `design.bin`.
  To identify a signal or hierarchy of interest, ALWAYS follow the strict two-phase resolution protocol defined
  in the `q1-debug-qwavedb` skill's [SIGNAL INSPECT] sub-skill (`signal-inspect.yaml`):
  (1) identify the testbench/DUT hierarchy the signal exists in — static via `debug_flow_get_hierarchy`, dynamic
  UVM-SV TB via reading TB source files (Flow 2) and inferring the hierarchy from source semantics; (2) identify
  the signal name and construct/prove its full path — static via `debug_flow_find_signal`, dynamic UVM-SV TB
  signals via source-derived candidate paths confirmed with `debug_flow_find_signal_values_in_time_range` as an
  existence-proof workaround.
  If the same signal or hierarchy target fails to resolve 3 times in a row, STOP and ask the user, clearly
  explaining the kind and semantic meaning of what is being sought.

**CONTEXT DOCUMENT ACCESS (OPTIONAL):**
At any step after [TEST CHARACTERIZATION], the flow MAY query context documents to enrich analysis:

- Use the `q1context_document` MCP tool with a **mandatory** `query` string (RAG similarity search).
  The query string MUST be specific and descriptive — derived from the current step's focus,
  the error type, and the design scope under investigation.

- If the `q1context_document` call fails or returns no results:
  1. Check `{debug-session-relevant-documents-and-information}` for any user-provided documents
     recorded during [ADD RELEVANT CONTEXT]. If such documents exist, read them directly using
     their full absolute path on disk via the internal file-reading tool.

  2. If neither source yields content, add a one-line note to the relevant `{debug-log-book}`
     section (e.g. "No context documents available — step executed without context documents")
     and continue the debug flow without interruption. Do NOT ask the user or prompt any action.

- Always compact fetched content into concise summaries before using in analysis or logging.
- Context access MUST NOT block or delay the debug flow — it is supplementary only.

**DEBUG FLOW WORK DIRECTORY:**
You must know `{debug-flow-work-dir}`. If the user did not provide it, return with:
`❌ ERROR: debug flow work directory is unknown.`
Ask the user whether to initialize a new debug flow or provide an existing `{debug-flow-work-dir}`.

**PORT-ONLY HDL SERVER ATTACH EXCEPTION:**

If the user asks to attach to an already-running HDL Office/`hdlserver` process and provides a port, route to `q1-debug-qwavedb/subskills/attach-running-hdlserver.md` before applying the debug-flow work-directory prerequisite above. This path uses Gateway `q1qdc_session` directly and does not require `debug-log.md`, a debug-flow directory, a failing-run directory, `design.bin`, or `qwave.db`.

- A bare port such as `50052` means `localhost:50052`; preserve an explicitly supplied host.
- Acquire with `q1qdc_session` using `action="acquire"`, `tool_name="hdlserver"`, a `running_tool` containing the endpoint, `force_new=true`, `wait_for_active=true`, and `require_existing_qdc=true`.
- Leave artifact lists empty and do not use `get_debug_session`, `initialize_new_debug_flow`, or a tool launch path for this request.
- If QDC is not running, ensure it once with `q1qdc_qdc action="ensure"`, then retry acquire once.
- Read back with `q1qdc_session action="get" refresh=true`; report success only for `state="ACTIVE"` and `is_attached=true`.
- Use the returned `logical_session_id` for later canonical queries. Never substitute the backend QDC session ID.

- If the user confirms a new work dir: follow `select-debug-flow.yaml`, which determines `{questa-data-available}` via a lightweight artifact presence check and user confirmation, then calls MCP tool `initialize_new_debug_flow` with `questa_less` = NOT `{questa-data-available}`.
  - If `{response.error}` is true: report `❌ ERROR: initialization failed` with `{response.std_error}`.
  - On success: set `{debug-flow-id}` = `{response.debug_flow_id}` and `{debug-flow-work-dir}` = `{response.debug_flow_work_dir}`. Session IDs are not available until `get_debug_session` succeeds.

**`questa_less` IS A ONE-TIME FLAG:** it is supplied to the MCP server exactly once, in the
`initialize_new_debug_flow` call above. It is persisted server-side (`session-state.yaml` in the
flow work directory) and resolved automatically by every subsequent MCP tool call for this
debug flow — including `get_debug_session` and `debug_flow_generate_vis_handoff_setup`. Never
pass a `questa_less` argument to any MCP tool other than `initialize_new_debug_flow`.

**PRE-REQUISITES:**
Check if `{debug-flow-work-dir}`/debug-log.md exists. If it does, read it to understand the existing debug context.
If the log book and user prompt do not include `{failing-run-directory}`, return with:
`❌ ERROR: please specify the directory where the failing run was executed.`

**ENTRY POINTS — the user may restart the debug flow at any of these steps:**

  - [ATTACH RUNNING HDL SERVER] — attach to an existing HDL Office/`hdlserver` endpoint by host and port
  - [SELECT THE USER DEBUG FLOW]
  - [TEST CHARACTERIZATION]
  - [ADD RELEVANT CONTEXT]
  - [FAILURE TRIAGE & SCOPE REDUCTION]
  - [DESIGN & TRACE ANALYSIS]
  - [OPEN INTERACTIVE DEBUGGER] — opens the Q1DB VS-Code debugger GUI
  - [ROOT CAUSE UNDERSTANDING AND FIXING]
  - [SUPPORT TICKET]
  - [SUMMARIZE DEBUG CHAT] — writes a markdown summary of this chat's debug-agent activity from recollection only; no MCP calls, no file reads


If the user requests to forcefully rerun a step: (1) create a backup of `{debug-log-book}`, then (2) remove that step's data from the original before re-executing it.

**DO NOT CREATE ADDITIONAL LOG FILES** for summaries or details. All run-based information goes in `{debug-log-book}`; error-specific information goes in `{error-id}`-debug.md.
**DO NOT EXECUTE TASKS OR OPERATIONS NOT DESCRIBED IN THE STEPS.** If you think an unlisted operation would be useful, ask the user first.

**LOGGING IS A BLOCKING CHECKPOINT**

- `debug-log.md` must be created immediately after debug flow selection/setup, before any analysis step begins.
- At the start of every top-level step, first append a step header with status `in-progress`.
- During the step, record findings incrementally as they are discovered.
- At the end of the step, update the same section to status `done` or `blocked`.
- Do not proceed to the next top-level step until the log write has succeeded.
- If the log cannot be created or updated, stop and report an error to the user.

**Prohibited actions (absolute — no exceptions)**

- ❌ Reading any VIP tracker file (`.txt`, `.log`, `.tracker`) via internal file-reading tools
- ❌ Using terminal commands (`cat`, `grep`, `head`) on tracker output
- ❌ Falling back to disk reads when avery-tracker MCP returns an error or empty result
- ❌ Inferring tracker content from partial log snippets found in the simulator transcript

-> Before calling any internal file-reading tool: ask "Is this a VIP tracker, wave DB, or design DB file?" If yes — STOP and use the designated MCP (avery-tracker or debugagent respectively). Direct reads of those file types are never permitted.

Determine which step the user wants to execute and read the corresponding child.

## Subskills

| Subskills | When to use | File |
| --- | --- | --- |
| attach-running-hdlserver | When attaching to an already-running HDL Office/`hdlserver` process by host and port; this is a direct QDC attach, not a full debug-flow initialization. | `../q1-debug-qwavedb/subskills/attach-running-hdlserver.md` |
| select-debug-flow | When the user needs to select or initialize a debug flow work directory before starting or resuming the debug session. | [Read](subskills/select-debug-flow.md) |
| test-characterization | When executing the TEST CHARACTERIZATION step — gathering run data, test scenario information, and identifying the error. | [Read](subskills/test-characterization.md) |
| add-context | When executing the ADD RELEVANT CONTEXT step — adding user-provided documents, QuestaOne context, and obtaining trace/design files. | [Read](subskills/add-context.md) |
| failure-triage | When executing the FAILURE TRIAGE & SCOPE REDUCTION step — detecting and classifying errors, creating error debug log books, and building an initial debug recipe. | [Read](subskills/failure-triage.md) |
| design-trace-analysis | When executing the DESIGN & TRACE ANALYSIS step — starting debug services, creating waveforms for a selected error, and optionally opening the interactive debugger. | [Read](subskills/design-trace-analysis.md) |
| root-cause | When executing the ROOT CAUSE UNDERSTANDING AND FIXING step — analyzing the identified root cause and recommending a fix. | [Read](subskills/root-cause.md) |
| open-interactive-debugger | When the user wants to open the VS-Code Q1DB interactive debugger GUI — connects the debugger to the active debug session. Use ONLY for VS-Code debugger. | [Read](subskills/open-interactive-debugger.md) |
| vis-handoff | When executing the VISUALIZER HANDOFF step — generating Visualizer DO files and startup scripts to continue debugging in Siemens Visualizer, or when the user wants to export the current debug session to Visualizer. | [Read](subskills/vis-handoff.md) |
| support-ticket | When the user wants to generate a plain-ASCII support ticket for a specific error ID using debug-session data, including reproduction summary, error summary, and ASCII waveform viewport. | [Read](subskills/support-ticket.md) |
| tear-down | When executing the TEAR DOWN step — cleaning up the debug session and associated resources. | [Read](subskills/tear-down.md) |
| debug-chat | When the user wants to summarize this chat's debug-agent activity into a timestamped markdown file, from chat recollection only — no MCP calls, no file reads, no debug session dependency. | [Read](subskills/debug-chat.md) |
| vip-protocol-debug | When Avery VIP protocols are detected in `{detected-vip-protocols}` (set during TEST CHARACTERIZATION) and protocol-specific VIP debug analysis is needed. Automatically invoked from FAILURE TRIAGE when VIP is detected. Routes to `q1-protocols-<protocol>-debug` skills only. **required MCP** averytracker | [Read](subskills/vip-protocol-debug.md) |

**Routing rule**: Identify which path applies from the table above.
Read the corresponding file in full before proceeding.
If more than one path applies, read all matching files.
If the intent is ambiguous, ask the user before reading any task file.
