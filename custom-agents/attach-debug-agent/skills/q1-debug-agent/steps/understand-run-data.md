Purpose: Understand verification run information for the run in `{failing-run-directory}`

> ⛔ **SOURCE FILE PROHIBITION:** In this step you are permitted to read **log files, shell scripts, and
> Makefile-type build files only**. Do NOT open, read, or search for HDL/HVL/C source files (.sv, .v,
> .vhd, .c, .cpp, .h, etc.) from the file system — not even to identify module names or port lists.
> Source file access is exclusively handled later via `debugagent (questa-debugagent-mcp-server)` MCP tools.

**FOLLOW** all steps in the protocol below to collect information from the run context and return it
**USE INTERNAL TOOLS** for file and folder handling

1. Gather verification tool and design information
2. Gather design build information
3. Return all gathered information

# Verification tool and design information

The run directory `{failing-run-directory}` shall include a log and shell script files, collect the following information from the log and shell script files you find. 

**FOR THIS step in the protocol, ONLY check files in the run directory and not any child or parent directory**

- The verification tool (QuestaSim simulation, OneSpin formal), its version and installation location
- Command line of the verification run
- Location of the work library and the simulated top level
  - **Explicitly track `{work-lib-dir}`**: the full absolute path of the QuestaSim work library used during
    simulation (not the run directory — the actual library directory, e.g. from `-work <path>` in compile/sim
    command lines). Record `{work-lib-dir}` in the "Run data" section of `{debug-log-book}`.
  - **If `{work-lib-dir}` cannot be found**, explicitly log this absence in `{debug-log-book}` (do not silently
    omit it) and add a note that the Flow 2 fallback (`debug_agent_get_all_source_files`, used later to access
    UVM-SV testbench-internal source files) will not be usable without it.
- In case of simulation, identify if the testbench is a UVM-SV testbench, identify the UVM-TEST name in that case
- Location of `{debug-trace-file}` and `{debug-design-file}` like qwave.db and <design>.bin. Explicitly return a note of the collected file names or highlight if those files are missing
- Ensure you understand the timescale `{timescale-time_unit}` and `{timescale-time_precision}`  from the log file, check for a switch called -timescale=<time_unit>/<time_precision>
  - Record this information, if you do not find that information, inform the user and suggest that the user adds the information into the log file. This data is very important for later access of the trace data.
  - You need to be able to translate the timestamps values (just numbers) used in `{debug-trace-file}` access into time units used in log files (e.g. ns, ps) - One (1) timestamp unit is equal to `{timescale-time_precision}`

Did you find any additional **tooling or design** information in the **log files**, collect it as well.

# Questa data cross-check

`{questa-data-available}` was already determined and confirmed with the user during SELECT DEBUG
FLOW (before `initialize_new_debug_flow` was called with the `questa_less` flag) — it is persisted
server-side and cannot be changed after flow initialization. Read the recorded value from the
"Debug Flow Setup" section of `{debug-log-book}`; do not re-ask the user to confirm it here.

Cross-check it against the detailed file search performed in this step:
- If `{questa-data-available}` = true but `{debug-trace-file}` or `{debug-design-file}` could not be
  located here, log a warning in `{debug-log-book}` ("Run data" section) noting the discrepancy —
  the session remains in its persisted mode; do not attempt to override it.
- If `{questa-data-available}` = false, record the "Run data" section as usual and continue —
  no further confirmation is needed.

# Design build information

Check if the `{failing-run-directory}` path ends with `simulate`, check if there are sibling directories called `compile` or `optimize`
- If any of those sibling directories exist, the run was most likely executed in a pipeline that is managed by QuestaOne Agentic Toolkit MCP servers
- Check logs and scripts in the `compile` and `optimize` directory to collect:
  - Compile command line and switches and compile tool version
  - Optimize command and switches and compile tool version

# Avery VIP Protocol Detection

Scan the run directory and log files for Avery VIP presence. Record the result in `{debug-log-book}` as `{detected-vip-protocols}`.

**Step 1 — Scan for Avery tracker files:**
In `{failing-run-directory}` (and any immediate subdirectories), look for files whose names match these patterns (case-insensitive):
- Contains `_tracker` (e.g., `pcie_tracker.log`)
- Starts with `apci`, `acxl`, `aenet`, `aucie`, `aulink`, `achi`, `aahb`, `aapb`
- Contains `avery`

**Step 2 — Scan simulation log file(s) for VIP keywords:**
Search log files in `{failing-run-directory}` for the following strings (case-insensitive):
`avery`, `apcievip`, `AVERY_PCIE`, `AVERY_CXL`, `AVERY_ENET`, `AVERY_UCIE`, `AVERY_ULINK`

**Step 3 — Map each indicator to a protocol:**

| Indicator pattern | Protocol |
|---|---|
| `apci`, `apcievip`, `AVERY_PCIE`, `acxl`, `AVERY_CXL`, `pcie_tracker`, `cxl_tracker` | PCIe/CXL |
| `aenet`, `AVERY_ENET`, `enet_tracker` | Ethernet |
| `aucie`, `AVERY_UCIE`, `ucie_tracker` | UCIe |
| `aulink`, `AVERY_ULINK`, `ulink_tracker` | UALink |
| `achi`, `AVERY_CHI`, `chi_tracker` | CHI |
| `aahb`, `AVERY_AHB`, `ahb_tracker` | AHB |

**Step 4 — Record results:**
Record in `{debug-log-book}` under "Run data":
- `{detected-vip-protocols}`: list of detected Avery VIP protocols, or "none" if nothing found.
- For each detected protocol: list the indicator files or log keywords that triggered the detection.







