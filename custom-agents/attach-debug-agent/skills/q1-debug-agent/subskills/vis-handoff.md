Generate a complete Visualizer handoff setup for continuing debug work in Siemens Visualizer.
This creates a DO file and startup scripts that allow the user to view waveforms in Visualizer with the same signals, markers, and highlights from the current debug session.

**PREREQUISITES:**

- The `{debug-flow-work-dir}` must be known and accessible.
- At least one error debug log book (*-debug.md) must exist in `{debug-flow-work-dir}`.

Read the full `{debug-log-book}` to understand the debug session context before proceeding.

## Steps

**1. Identify or select error-id for handoff**
> ⚠️ **BLOCKING INTERACTION REQUIRED** — If multiple error logs exist, you MUST ask the user to specify which one. Do NOT assume or pick automatically.

Search `{debug-flow-work-dir}` for all error debug log files matching the pattern `*-debug.md` (excluding `debug-log.md`).

**If NO error debug log files are found:**
Return with:
`❌ ERROR: No error debug log books found in {debug-flow-work-dir}. Execute the FAILURE TRIAGE & SCOPE REDUCTION step first to create error debug log books.`
**ABORT** the handoff process.

**If EXACTLY ONE error debug log file is found:**

- Extract the `{error-id}` from the filename (e.g., "error-001-debug.md" → "error-001")
- Inform the user: "Found error debug log for {error-id}. Proceeding with Visualizer handoff for this error."
- Set `{error-id}` and proceed to next step

**If MULTIPLE error debug log files are found:**

- List all found error-ids with brief summaries (error type, description from the debug log if available)
- **STOP and ask the user** (do not proceed without an answer):
  > "Multiple error debug logs found:
  > - {error-id-1}: {brief-description-1}
  > - {error-id-2}: {brief-description-2}
  > - ...
  >
  > Which error would you like to create a Visualizer handoff for?"

- Wait for user to specify the error-id
- Set `{error-id}` based on user selection

**After `{error-id}` is determined:**

- Verify that `{debug-flow-work-dir}`/`{error-id}`-debug.md exists and is readable
- Read the `{error-id}`-debug.md file to confirm that the DESIGN & TRACE ANALYSIS step has been completed
- Look for a section indicating waveform creation with signals, markers, and viewport information
- If this information is missing, return with:
  `❌ ERROR: no waveform information found in {error-id}-debug.md. Execute the DESIGN & TRACE ANALYSIS step first for this error to create a waveform.`
  **ABORT** the handoff process.

Read the full `{error-id}`-debug.md to understand the error-specific debug context.

**2. Check for existing handoff results**
> ⚠️ **BLOCKING INTERACTION REQUIRED** — You MUST ask the user before proceeding. Do NOT skip this step or assume intent based on the debug log status.

Before generating new Visualizer handoff files, check if they already exist from a previous handoff operation.

Read the "Debug session" section from `{debug-log-book}` to obtain the `{debug-flow-id}`.

**Handoff files are named with both debug-flow-id and error-id for uniqueness.**

Check for the existence of the following files in `{debug-flow-work-dir}`/vis_handoff/:

- DO file: `{debug-flow-id}`_`{error-id}`.do
- Bash script: `{debug-flow-id}`_`{error-id}`.sh
- Csh script: `{debug-flow-id}`_`{error-id}`.csh

**If ALL three files exist** (regardless of what the debug log says about prior handoff status):

- Inform the user that Visualizer handoff files already exist
- Display the file paths and timestamps (if available)
- **STOP and ask the user** (do not proceed without an answer):
  > "Visualizer handoff files already exist. Would you like to:
  > - **Option 1**: Use existing handoff files
  > - **Option 2**: Recreate handoff files"

- **Do NOT default to Option 1 automatically**, even if the debug log already records a "Visualizer Handoff *(done)*" section.

**If user chooses Option 1 (Use existing):**

- Set `{reusing-existing-handoff}` = true
- Skip the following steps: "Validate debug session is active", "Extract waveform configuration", and "Generate Visualizer handoff setup"
- Jump directly to "Explain handoff process to user" step with the existing file paths

**If user chooses Option 2 (Recreate) OR if files do NOT exist:**

- Set `{reusing-existing-handoff}` = false
- Proceed to "Validate debug session is active" step

**3. Validate debug session is active**
**If `{questa-data-available}` = false (questa-less mode):**
No explicit action is needed here — `get_debug_session` and `debug_flow_generate_vis_handoff_setup` automatically resolve the debug flow's persisted `questa_less` state (set once at `initialize_new_debug_flow`) and never start the debug service stack. Set `{reusing-questa-less-mode}` = true and proceed directly to "Extract waveform configuration".

**Primary flow (`{questa-data-available}` = true):**
**SKIP THIS STEP** if `{reusing-existing-handoff}` = true.

Before proceeding with Visualizer handoff generation, verify that the debug session is active and accessible.

Use the `debugagent (questa-debugagent-mcp-server)` MCP tool to validate the session using `{debug-flow-id}`:

- Call an MCP tool such as `debug_flow_get_session_info` or equivalent to verify the debug session exists
- Alternatively, attempt to retrieve basic session information using `{debug-flow-id}`

**If the session validation fails:**
Return with:
`❌ ERROR: Debug session is not active or accessible. The debug session may have been torn down or the debug services may not be running. Please restart the DESIGN & TRACE ANALYSIS step to create an active debug session before generating Visualizer handoff.`

**ABORT the handoff process** if session validation fails. Do not proceed to subsequent steps.

**If the session validation succeeds:**
Confirm that the session is ready and proceed to extract waveform configuration.

**4. Extract waveform configuration**
**SKIP THIS STEP** if `{reusing-existing-handoff}` = true.

From the `{error-id}`-debug.md file, extract the following information that was used to create the waveform:

- List of signal names (hierarchical paths)
- Time markers (with timepoints, labels, and colors)
- Signal highlights (with signal names, time regions, annotations, and colors)
- Viewport configuration (start and end timepoints)

**IMPORTANT:** Signal names must be in the format expected by the MCP tool:

- WITHOUT the '[top]/' prefix
- WITH hierarchy separator as '.' (DOT), not '/'

Transform signal names as needed to match this format.

**5. Generate Visualizer handoff setup**
**SKIP THIS STEP** if `{reusing-existing-handoff}` = true.

Use the `debugagent (questa-debugagent-mcp-server)` MCP tool `debug_flow_generate_vis_handoff_setup` to create:

1. A DO file with all signals, markers, highlights, and viewport settings
2. A bash startup script (.sh) to launch Visualizer
3. A csh startup script (.csh) to launch Visualizer

All files will be saved to `{debug-flow-work-dir}`/vis_handoff/

**MCP Tool Parameters:**

- `debug_flow_id`: The debug flow ID (from debug session)
- `error_id`: The error ID for this specific error (e.g., "error-001") — used in generated file names
- `signal_names`: List of signal names extracted in the previous step
- `markers`: List of time marker specifications (optional)
- `signal_highlights`: List of signal highlight specifications (optional)
- `viewport_from_timepoint`: Start timepoint for viewport (optional)
- `viewport_to_timepoint`: End timepoint for viewport (optional)
- `debug_summary`: Brief description of the error being debugged (optional, extract from error-id-debug.md)

**Do NOT pass a `questa_less` parameter** — this tool has no such input. Questa-less behavior is resolved automatically from the debug flow's persisted session state (set once at `initialize_new_debug_flow`).

**Questa-less mode (`{questa-data-available}` = false):** signal type metadata is unavailable, so signals are emitted as `wave add {signal}` without any `-radix` argument (Visualizer default radix applies). Startup scripts invoke `visualizer -do {do_file}` only, without `-designfile` or `-wavefile` flags.

**Primary flow:** The tool automatically determines the appropriate radix (binary, hexadecimal, etc.) for each signal based on its type and width from `design.bin`.

**Generated file naming:** All files will include both `{debug-flow-id}` and `{error-id}` in their names:

- `{debug-flow-id}_{error-id}.do`
- `{debug-flow-id}_{error-id}.sh`
- `{debug-flow-id}_{error-id}.csh`

**6. Explain handoff process to user**
Provide clear instructions to the user for using the Visualizer handoff files.

**If `{reusing-existing-handoff}` = true:**

- Inform the user that existing handoff files are being reused for `{error-id}`
- Construct file paths based on `{debug-flow-work-dir}`/vis_handoff/, `{debug-flow-id}`, and `{error-id}`:
  - DO file: `{debug-flow-work-dir}`/vis_handoff/`{debug-flow-id}`_`{error-id}`.do
  - Bash script: `{debug-flow-work-dir}`/vis_handoff/`{debug-flow-id}`_`{error-id}`.sh
  - Csh script: `{debug-flow-work-dir}`/vis_handoff/`{debug-flow-id}`_`{error-id}`.csh

**If `{reusing-existing-handoff}` = false:**

- Inform the user that new handoff files were successfully generated
- Use the file paths returned from the MCP tool:
  - DO file: `{do_file_path}`
  - Bash script: `{bash_script_path}`
  - Csh script: `{csh_script_path}`

**Handoff Files:**

- DO file: `{file_path_to_do}`
- Bash script: `{file_path_to_bash}`
- Csh script: `{file_path_to_csh}`

**Next Steps for User:**

1. Open a remote desktop application to access the verification environment
2. Set up the Siemens Visualizer tool in your environment (ensure it's in your PATH)
3. Navigate to the directory containing the generated scripts
4. Execute either:
   - For bash users: `bash {file_path_to_bash}`
   - For csh/tcsh users: `csh {file_path_to_csh}`
5. Visualizer will launch with the waveform pre-loaded showing all signals, markers, and highlights from your debug session

**Understanding the Scripts:**

- The scripts automatically launch Visualizer with the correct design file, waveform database, and DO file
- The DO file contains commands to:
  - Add all signals with appropriate radix settings
  - Create time markers at points of interest
  - Apply signal highlights (as comments in the DO file)
  - Set the viewport to the relevant time range

You can manually edit the DO file or scripts if you need to customize the setup.

**7. Document handoff in debug log**
Update `{debug-log-book}` with a new section "Visualizer Handoff" containing:

- Timestamp of handoff operation
- Error ID for which handoff was created/reused
- Whether existing files were reused or new files were generated (`{reusing-existing-handoff}`)
- Paths to handoff files (DO file, bash script, csh script)
- Number of signals included (if new files were generated)
- Number of markers included (if new files were generated)
- Viewport time range (if new files were generated)
- Brief summary of next steps

Also update `{error-id}`-debug.md with a "Visualizer Handoff" section documenting:

- Success status of handoff operation
- Whether files were reused or newly generated
- File locations
- Instructions reference

## Guardrails

- If multiple error debug logs exist, MUST ask user to specify which error-id to use — do not pick automatically
- Always check for existing handoff files (with error-id in filename) before proceeding with regeneration
- If existing files are found, MUST ask user whether to reuse or recreate — do not assume
- Do NOT proceed with handoff generation if debug session validation fails — this is a blocking requirement (only when recreating)
- Do NOT create handoff setup without first validating that waveform information exists in {error-id}-debug.md
- Do NOT skip extraction of markers and highlights when recreating — these provide crucial context for debug
- Always include error_id parameter when calling the MCP tool debug_flow_generate_vis_handoff_setup
- File naming must include both debug-flow-id and error-id `{debug-flow-id}`_`{error-id}`.[do|sh|csh]
- Always transform signal names to the correct format (no '[top]/' prefix, '.' separator) before calling the MCP tool
- Always provide complete user instructions including remote desktop access and script execution
- Update both {debug-log-book} and {error-id}-debug.md before completing this step
- If the MCP tool returns an error, report it clearly and do not proceed with user instructions