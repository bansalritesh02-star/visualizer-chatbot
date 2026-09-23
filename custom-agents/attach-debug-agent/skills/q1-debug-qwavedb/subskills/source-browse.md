List and read HDL source files associated with a design or testbench instance.

**DO NOT USE the MCP server `siemens.eda.debug.*`** — only use `debugagent (questa-debugagent-mcp-server)`.

**⚙️ LOW FREEDOM — run exactly one of the two flows below as written; do not improvise tool names, parameters, or order. If a precondition is missing, stop and report rather than working around it.**

## Source file tool selection

Two tools are available. Choose based on what you need:

| | `debug_flow_get_files` | `debug_agent_get_all_source_files` |
|---|---|---|
| **Requires active session?** | YES — `{debug-flow-id}` must be set | NO |
| **Reliably covers** | Design-unit files + top-level UVM-SV package files | ALL of the above **plus** UVM-SV testbench-internal files (driver, agent, sequence, monitor, scoreboard, env, test classes) |
| **Use when** | You need session-grounded file access and testbench-internal files are not the focus | You need testbench-internal files, OR `debug_flow_get_files` did not return the file you need |
| **Key input** | `debug_flow_id` | `work_lib_dir` (`questa_home` is optional) |
| **Read content from disk?** | NO — use `debug_flow_get_file_content` with returned file ID | YES — tool response grants explicit permission to read returned paths directly from disk |

---

## Flow A — Session-based (design units + top-level UVM-SV packages)

**WHEN:** You have an active debug session and need source files for design units or top-level UVM-SV packages.
**YOU MUST** retrieve the instance hierarchy with `q1qdc_hierarchy` and `{logical-session-id}` before filtering by instance (see signal-inspect subskill).
**If `{debug-flow-id}` is not available**, go to Flow B or return:
`❌ ERROR: no active debug session. Run the INIT SESSION subskill first.`
Every `debug_flow_get_files` response (success or error) carries a hint in `std_output` explaining that files are
only known once related design entities were queried, and pointing to Flow B for testbench-internal or
pre-processor included files.

## Steps

**1. [Flow A] List available files**
Use `debug_flow_get_files` to list files known to the current design.

- Optional: filter by `file_name` to search by name, or `instance_name` to get files relevant to a specific instance.
- Returns a list of (file name, file ID) pairs.

**2. [Flow A] Read file content**
Use `debug_flow_get_file_content` with the file ID and optional `from_line` / `to_line` to retrieve source code.

- Line numbering starts at 1; use `-1` for the last line.
- For large files, request only the relevant line range.

Present retrieved source in a fenced code block captioned with the file path and line range.

**3. [Flow B] Get all source files via vdir (UVM-SV testbench-internal + all design files)**
**WHEN to use Flow B:**

- You need UVM-SV testbench-internal files (driver, agent, sequence, monitor, scoreboard, env, test classes, etc.)
- OR you need pre-processor included files (their expanded content lands in a Flow-A-accessible source file,
  but their own content is never accessible via Flow A — compile-time expansion)

- OR `debug_flow_get_files` did not return the file you are looking for
- OR no active debug session is available

**INPUT — how to find the required parameter:**

- Omit optional `questa_home` so the tool uses the server-configured trusted `qdc.install_dir`.
- `work_lib_dir`: absolute path to the Questa work library directory.
  Infer from compile log files (look for `-work <path>` or the directory named `work` / `work_lib` under the compile output directory).
  This is the library directory itself, NOT the simulation run directory.

**Fallback #1 — ask the user for the work library path (preferred; keeps Flow B usable):**

1. Ask the user directly for the full absolute path of the QuestaSim work library used during the run.
2. If the user provides a path: record it as `{work-lib-dir}` in `{debug-log-book}`, then proceed with the
   normal Flow B call below using it as `work_lib_dir`. This is **not** a rule deviation — it is a normal
   Flow B call with a user-supplied input.

3. If the call still fails with the user-supplied path (e.g. `debug_agent_get_all_source_files` reports the
   directory does not exist or `vdir` errors), or the user cannot provide a path at all: continue to
   Fallback #2.

**Fallback #2 — ask the user for TB directory/file paths (only if Fallback #1 did not work):**

1. Clearly tell the user: the debug flow cannot automatically identify the source files implementing the
   dynamic UVM-SV testbench, because the QuestaSim work library location is unknown or unusable.

2. Ask the user to point to a directory or specific file(s) containing the TB implementation.
3. If the user provides path(s): treat those as the TB source files. Reading them directly from disk here
   is an **explicitly allowed, narrowly-scoped deviation** from the "never read source files outside Flow 1/
   Flow 2" rule — valid ONLY for user-provided paths in this fallback case. Record the deviation and the
   paths used in `{debug-log-book}` / `{error-id}-debug.md`.

4. If the user cannot provide any path either: continue without dynamic UVM-SV TB source access and
   explicitly inform the user of the impact (TB-internal hierarchy/signal hypotheses cannot be source-derived).

**INPUT — how to find the required parameter (when `{work-lib-dir}` is known):**

- `work_lib_dir`: use `{work-lib-dir}` as recorded in `{debug-log-book}` (whether found during TEST
  CHARACTERIZATION or supplied by the user via Fallback #1).

- The tool resolves the QuestaSim tool setup (env vars + commands) itself from
  the Q1Context store rooted at the current working directory, merging the global (`_global`) context with
  an optional `context_name` (only pass this if the user explicitly named a context) and applying it with
  `user_interpreter` (defaults to `csh`; only override if the user explicitly specified a shell).

Call `debug_agent_get_all_source_files` with `work_lib_dir` (and `context_name` / `user_interpreter` only if
explicitly overridden).

If the tool errors because no Questa tool is registered in Q1Context, tell the user to add a QuestaSim
application (with an active version) to the context — see the `q1-context-admin` skill — rather than
retrying with a guessed path.

On success: the `std_output` explicitly grants permission to read the returned file paths directly from disk.
Read file content using the internal file-reading tool for any path listed in `all_source_files`.

Present retrieved source in a fenced code block captioned with the file path and line range.

## Guardrails

- DO NOT USE any siemens.eda.debug.* MCP server — only use debugagent (questa-debugagent-mcp-server) server tools
- Source-file MCP tools (`debug_flow_get_files`, `debug_flow_get_file_content`, `debug_agent_get_all_source_files`) are for design/testbench source files ONLY — NEVER use them to read simulation logs, transcripts, or VIP tracker files; use framework/internal file-reading tools for those
- To reconstruct a dynamic UVM-SV TB hierarchy from files returned here, follow the resolution protocol in signal-inspect.yaml (source read + `debug_flow_find_signal_values_in_time_range` as existence proof) — do not assume a hierarchy exists just because source files reference it
- Before calling `debug_agent_get_all_source_files` (Flow B), always check `{debug-log-book}` for `{work-lib-dir}` — if it was logged as missing during TEST CHARACTERIZATION, do NOT guess a path
- If `{work-lib-dir}` is missing, run the two-tiered fallback in strict order — first ask the user for the work library's absolute path and use it for a normal Flow B call (no rule deviation); only if that fails or the user cannot provide it, ask the user for TB directory/file paths and read them directly as an explicitly logged rule deviation; if neither works, continue without dynamic UVM-SV TB source access and inform the user of the impact (TB-internal hierarchy/signal hypotheses cannot be source-derived)