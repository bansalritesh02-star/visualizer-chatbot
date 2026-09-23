---
name: q1-debug-qwavedb
description: >-
  Provides direct access to Questa trace and wave data through Debug Agent lifecycle/workflow tools and privileged Gateway Q1QDC query tools. Use for The user wants to connect to or start a debug session, The user wants to inspect signal values at specific timepoints, The user wants to browse design hierarchy or find signals, The user wants to add signals or highlights to a wave view, The user wants to read HDL source files from a debug session. Do NOT use for The user needs a full structured debug workflow with error triage and root cause analysis (use q1-debug-agent instead), The request is about running or building a simulation (use q1-simulation-run). Triggers: inspect signal, add signal to wave, highlight signal, query signal values, browse design hierarchy, read source file from debug session, wave view, qwavedb, open wave, signal trace, init debug session, start debug session, connect debug session, session health, trace drivers, wave statistics.
copyright: Unpublished work. Copyright 2026 Siemens
license: Subject to the terms of the Siemens Universal Customer Agreement (www.sw.siemens.com/en-US/sw-terms/base/uca/) and applicable product-specific terms (www.sw.siemens.com/en-US/sw-terms/supplements/).
---

Provides direct access to Questa trace and wave data through two coordinated surfaces:

- `debugagent (questa-debugagent-mcp-server)` owns session lifecycle plus local GUI, rendering, and source workflows.
- Gateway owns privileged canonical `q1qdc_*` protocol queries, visible only while Debug Agent is attested.

**GENERAL RULES:**

- **NEVER use any MCP server with name matching `siemens.eda.debug.*`.**
- Use Debug Agent tools for lifecycle/workflows and canonical Gateway `q1qdc_*` tools for protocol queries.
- Each subskill can be executed independently. The user may invoke any of them directly.
- `{debug-flow-work-dir}` and `{debug-flow-id}` are required for local workflow tools. `{logical-session-id}` is required for canonical protocol queries. If missing, redirect the user to [INIT SESSION].
- **DESIGN/TESTBENCH FILE ACCESS ONLY:** all hierarchy, signal, and source-file MCP tools operate on `design.bin` and
  compiled design/testbench source. NEVER use them to read simulation log files, transcripts, or VIP tracker
  output — use framework/internal file-reading tools for those instead.

- **STATIC vs. DYNAMIC HIERARCHY:** `q1qdc_hierarchy` and `q1qdc_find_signal_pattern` only resolve the
  STATIC Verilog/VHDL instance hierarchy in `design.bin`. They cannot resolve the DYNAMIC UVM-SV class-based
  testbench hierarchy, which only exists at simulation runtime. See [SIGNAL INSPECT] for the strict resolution
  protocol used to identify signals/hierarchies in either case, including the 3-strikes-then-ask-user escalation rule.

- **DEGREES OF FREEDOM.** Fragile, order-/parameter-sensitive subskills are marked **⚙️ LOW FREEDOM** — run them exactly as written ([INIT SESSION], [SOURCE BROWSE]). Analysis subskills are marked **⚙️ HIGH FREEDOM** — adapt tool choice and order to the evidence ([SIGNAL INSPECT], [TRACE CONNECTIVITY], [WAVE ANALYTICS]). Respect each subskill's banner.

**PRE-REQUISITES:**
`{debug-flow-work-dir}` must always be known. If not provided, return with:
`❌ ERROR: debug flow work directory is not available. This skill cannot proceed.`

**ENTRY POINTS — the user may invoke any of these directly:**

- [ATTACH RUNNING HDL SERVER]
- [INIT SESSION]
- [SESSION HEALTH]
- [SIGNAL INSPECT]
- [TRACE CONNECTIVITY]
- [X TRACE]
- [WAVE ANALYTICS]
- [WAVE ANNOTATE]
- [SOURCE BROWSE]
- [WAVE ASCII]

**DO NOT EXECUTE TASKS OR OPERATIONS NOT DESCRIBED IN THE SUBSKILLS.** If you think an unlisted operation would be useful, ask the user first.

Determine which subskill the user wants to execute and read the corresponding child.

## Subskills

| Subskills | When to use | File |
| --- | --- | --- |
| attach-running-hdlserver | When the user wants to attach to an already-running HDL Office/`hdlserver` process by host and port. | [Read](subskills/attach-running-hdlserver.md) |
| init-session | When the user wants to connect to or initialize a debug session for access to trace and wave data. | [Read](subskills/init-session.md) |
| session-health | When the user wants to confirm the QDC backend is alive and responsive, check combined server/session status, list known sessions or advertised services, or collect a one-shot diagnostic snapshot — especially when other subskills fail, hang, or a large (100 GB-class) database is still loading. | [Read](subskills/session-health.md) |
| signal-inspect | When the user wants to browse the design hierarchy, find signals by name pattern, query signal properties, or retrieve signal values over a time range.
Also the canonical home for the strict two-phase signal/hierarchy resolution protocol (static design.bin hierarchy vs. dynamic UVM-SV testbench hierarchy) and the 3-strikes-then-ask-user escalation rule.
 | [Read](subskills/signal-inspect.md) |
| trace-connectivity | When the user wants to trace the structural drivers or receivers of a signal/net ("what drives this signal?" / "what does it feed?"). Trace DRIVERS first for wrong-value root-cause analysis; trace RECEIVERS for fan-out/impact. | [Read](subskills/trace-connectivity.md) |
| x-trace | When the user wants to find the root cause of an X, Z, or unknown signal value at a known simulation time. | [Read](subskills/x-trace.md) |
| wave-analytics | When the user wants the simulation time range, per-signal activity statistics (stuck-signal/toggle detection), a point-in-time signal value, a comparison of two signals, or to load/unload an additional waveform to diff a golden run against a failing run. | [Read](subskills/wave-analytics.md) |
| wave-annotate | When the user wants to add signals to the wave view, add time markers, or highlight signal regions with annotations. | [Read](subskills/wave-annotate.md) |
| source-browse | When the user wants to list or read HDL source files associated with a design or testbench instance.
Use Flow A (debug_flow_get_files) for design-unit and top-level UVM-SV package files when an active session is available.
Use Flow B (debug_agent_get_all_source_files) when UVM-SV testbench-internal files (driver, agent, sequence, monitor, scoreboard, etc.) are needed, or when debug_flow_get_files did not return the required file, or when no active session is available.
 | [Read](subskills/source-browse.md) |
| wave-ascii | When the user wants to render signal values as an ASCII waveform in the terminal. | [Read](subskills/wave-ascii.md) |

**Routing rule**: Identify which path applies from the table above.
Read the corresponding file in full before proceeding.
If more than one path applies, read all matching files.
If the intent is ambiguous, ask the user before reading any task file.

An explicit request to attach to a running `hdlserver`/HDL Office process by port always routes to [ATTACH RUNNING HDL SERVER]. Do not route it to [INIT SESSION] merely because the word "session" appears in the request.
