Purpose: Invoke the appropriate Avery VIP protocol-specific debug skill when an Avery VIP is identified in the failing run.

This subskill is executed when `{detected-vip-protocols}` (recorded during TEST CHARACTERIZATION) is non-empty. It routes to the correct `q1-protocols-<protocol>-debug` skill. VIP debug skills always run as part of a debug-agent session — there is no standalone mode.

## ⚠️ Protocol Skill Usage Rules

**MUST use** — `q1-protocols-<protocol>-debug` skills for VIP protocol analysis.
**MAY use** — `q1-protocols-<protocol>-knowledge` skills as read-only protocol background. Read the knowledge skill's SKILL.md (if available) before invoking the debug skill to enrich analysis context with protocol domain knowledge.
**MUST NOT use** — `q1-protocols-<protocol>-stimulus` skills. Stimulus skills provide TLM and sequence-generation guidance intended for testbench development; that guidance is irrelevant during debug and must never be introduced into a debug session.

## Protocol-to-Debug-Skill Mapping

| Protocol | Debug Skill SKILL.md path | Available |
|---|---|---|
| PCIe / CXL | `.github/skills/q1-protocols-pcie-debug/SKILL.md` | Check at runtime |
| Ethernet | `.github/skills/q1-protocols-ethernet-debug/SKILL.md` | Check at runtime |
| UCIe | `.github/skills/q1-protocols-ucie-debug/SKILL.md` | Check at runtime |
| UALink | `.github/skills/q1-protocols-ulink-debug/SKILL.md` | Check at runtime |
| CHI | `.github/skills/q1-protocols-chi-debug/SKILL.md` | Check at runtime |
| AHB | `.github/skills/q1-protocols-ahb-debug/SKILL.md` | Check at runtime |

## Steps

**1. Check for detected VIP protocols**
Read `{debug-log-book}` and find the `{detected-vip-protocols}` entry under "Run data".

- If `{detected-vip-protocols}` is "none" or empty: return immediately — no VIP debug needed.
- Otherwise, continue.

**2. Verify pre-state in `{debug-log-book}`**
Before invoking any VIP skill, confirm the following are recorded in `{debug-log-book}`:

- `{timescale-time_unit}` and `{timescale-time_precision}` (under "Run data")
- `{debug-trace-file}` and `{debug-design-file}` (present or explicitly absent, under "Run data")
- `{work-lib-dir}` (recorded or explicitly noted as missing, under "Run data")
- At least one `{error-id}` with scope and observed behaviour (under "Failure detection and scope reduction")

If any required item is missing, record the gap in `{debug-log-book}` under "VIP Protocol Debug — pre-state check" and continue. Do not block invocation for missing optional items (`{error-ts}`, `{primary-hypothesis}`).

**3. Check skill availability for each detected protocol**
For each protocol in `{detected-vip-protocols}`:

- Look up the debug skill SKILL.md path from the mapping table above.
- Check whether the SKILL.md file exists using internal file tools.
- If the file exists: mark the protocol as actionable.
- If the file does NOT exist: log a note in `{debug-log-book}` under "VIP Protocol Debug":
  `"No protocol-specific debug skill available for <protocol> — skipping VIP-specific analysis."`
  Do NOT use a stimulus skill as a substitute. A knowledge skill is not a substitute for the debug skill — only read a knowledge skill alongside an available debug skill, never as a replacement.

**4. Invoke each actionable protocol debug skill**
For each protocol with an available debug skill:

1. Check for a `q1-protocols-<protocol>-knowledge` skill: look for `.github/skills/q1-protocols-<protocol>-knowledge/SKILL.md`. If found, read its SKILL.md in full before proceeding — this loads protocol domain context that enriches subsequent debug analysis. If not found, continue without it.
2. Read the debug skill's SKILL.md in full.
3. Follow all instructions in that skill. Pass the following context:
   - `{failing-run-directory}` — the simulation run directory (canonical variable name; do NOT alias to `{run-dir}`)
   - `{debug-flow-work-dir}` — the debug-agent work directory (required; all skill output is written here)
4. The VIP skill reads `{debug-flow-work-dir}/debug-log.md` on entry to restore existing debug-agent context. It must not re-execute steps the debug-agent has already completed.
5. After completing its analysis, the VIP skill appends a concise summary section to `{debug-flow-work-dir}/debug-log.md` (e.g. `## PCIe VIP debug summary`) and writes all analysis files under `{debug-flow-work-dir}`.

**5. Read back and record VIP findings**
After each VIP skill completes, read the summary section it appended to `{debug-flow-work-dir}/debug-log.md`.
Append a "VIP Protocol Debug" section to `{debug-log-book}` containing:

- List of detected protocols
- For each protocol: which debug skill was invoked, its verdict and root-cause one-liner (from the summary), or why it was skipped
- Path to the full analysis report produced by each invoked skill

## Guardrails

- Only `q1-protocols-<protocol>-debug` skills are invoked for VIP analysis. `q1-protocols-<protocol>-knowledge` skills are permitted as read-only supplementary context (read before the debug skill); they must not be used as a substitute for the debug skill or invoked as a primary analysis driver. Never use `q1-protocols-<protocol>-stimulus` skills under any circumstances in a debug session.
- Always pass `{failing-run-directory}` and `{debug-flow-work-dir}` by their canonical names — no aliases.
- Do NOT skip VIP protocol debug silently — always record the outcome (invoked / skipped with reason) in `{debug-log-book}`.
- If multiple VIP protocols are detected, process each one in sequence.
- This subskill is supplementary — failure to complete VIP protocol debug (e.g. no skill available) must NOT block the main debug flow.
- All output written by VIP skills must reside under `{debug-flow-work-dir}` — no files outside this directory.