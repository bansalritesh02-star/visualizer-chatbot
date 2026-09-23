Write a structured markdown summary of this chat's debug-agent activity to a new, dedicated file.

**THIS SUB-SKILL NEVER CALLS ANY MCP TOOL AND NEVER READS ANY FILE FROM DISK.**
The summary is produced entirely from the agent's own recollection of the conversation that has
happened so far in this chat. Do not call `debugagent` (or any other) MCP server, do not open a
debug session, and do not read `{debug-log-book}` or any `{error-id}`-debug.md file to compile
the summary content — only the chat history itself is the source.

If `{debug-flow-work-dir}` is not yet known, ask the user where to write the summary file before
proceeding. Do not fall back to the current working directory.

## Steps

**1. Determine target file**
If `{debug-flow-work-dir}` is unknown, ask the user for the directory to write the summary
file into, and use that answer as `{debug-flow-work-dir}` for this step only.

Compute the current wall-clock timestamp in `YYYYMMDD_HHMMSS` format and build the target
file path:
`{debug-flow-work-dir}/debug-chat-flow-<YYYYMMDD_HHMMSS>.md`

**2. Compose the summary from chat recollection only**
Using only your own recollection of this conversation (no tool calls, no file reads), write
the summary with the following required sections, in order:

1. **Table of contents** — links to every section below.
2. **Conclusion summary** — a short paragraph plus a table of the major debug steps taken
   so far (columns: step name, key tools used, key finding).

3. **Per-step detail** — one subsection per major step from the table above, each covering:
   - Main reasoning followed during the step
   - Inputs and outputs of relevant tool calls made during the step
   - MCP tools invoked during the step
   - Skills read or invoked during the step, and when (which step)
4. **Issues found** — a final section listing every issue discovered during the chat so far.
   Issues are not necessarily debug-agent skill/agent defects — include missing data from the
   user, wrong or unusable data supplied by the user, and any access failures encountered.

Keep the writing concise, structured, and table-preferred, consistent with the rest of the
debug-agent log style.

**3. Write the file and log it**
Create the file at the path computed in step 1 with the content composed in step 2.

If `{debug-log-book}` (`{debug-flow-work-dir}`/debug-log.md) exists, append a short entry to
it named "Debug chat summary" recording:

- The summary file name
- The creation timestamp

Do not create the entry if `{debug-log-book}` does not exist yet (e.g. summary requested
before any flow step has been logged) — writing the summary file itself is not blocked by
this.

Report completion to the user with:
`✅ Debug chat summary written: {debug-flow-work-dir}/debug-chat-flow-<YYYYMMDD_HHMMSS>.md`

## Guardrails

- Never call any MCP tool from this sub-skill.
- Never read `{debug-log-book}`, any `{error-id}`-debug.md, or any other file from disk to source summary content — chat recollection only.
- Never fall back to the current working directory when `{debug-flow-work-dir}` is unknown — always ask the user.
- Always report the absolute path of the created summary file on completion.