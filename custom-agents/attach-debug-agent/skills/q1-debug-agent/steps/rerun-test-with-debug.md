Purpose: Rerun the run from `{failing-run-directory}`, with debug enabled. Generate `{debug-trace-file}` and `{debug-design-file}` and return their location.

**FOLLOW** all steps in the protocol below to collect information from the run context and return it
**USE INTERNAL TOOLS** for file and folder handling

1. Identify compilation, optimization and simulation flow
Read `{debug-flow-work-dir}`/debug-log.md to understand compile, optimization and simulation step input and arguments.
- If you are unable to understand any of the steps, return with an error: '❌ ERROR: telling the user which part cannot be re-produced.'
- Ask the user if the debug sessoin shall continue or if it shall be aborted.

2. Run the compile -> optimize -> simulation flow
Use the QuestaSim MCP tools to run the compile, optimize and simualation flow. *YOU MUST* ensure that debug is enabled such that `{debug-trace-file}` and `{debug-design-file}` are generated.

3. Check run and return data
Check that the run failed with the same symptom as described in `{debug-flow-work-dir}`/debug-log.md
- If not, analyze the difference and return the analysis to the user