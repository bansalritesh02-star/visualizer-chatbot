Purpose: Describe the test that was executed in `{failing-run-directory}`, do not do root cause analysis or hypothesis. This will be done later.

> ⛔ **SOURCE FILE PROHIBITION:** Read only log and script files in `{failing-run-directory}`. Do NOT
> open any HDL/HVL/C source files (.sv, .v, .vhd, .c, .cpp, .h, etc.) from the file system at any
> point during test characterization.

**FOLLOW** all steps in the protocol below to collect information from the run context and return it
**USE INTERNAL TOOLS** for file and folder handling

1. Classify the run

The run directory `{failing-run-directory}` shall include a log and shell script files, collect the following information from the log and shell script files you find. 

From the log file classify the run as:
- Formal run using QuestaOne Formal
- Simulation run using QuestaOne Simulation
  - Simulation run with UVM-SV TB
  - Simulation run **without** UVM-SV TB
- Any other run: abort the protocol and inform the user that the run cannot be classified into any of the above cases.

Based on the classification, continue at step 2,3 or 4 below. **ONLY execute one of the steps depending on the run classification**
- In all cases, you must clearly describe the error or failure that you collected. 

**IF you cannot identify an ERROR**, return all collected information and ask the user to describe the error.

2. Describe formal run setup and proves
Description of formal runs is not supported yet. Stop the protocol here and inform the user that formal run description is not supported yet.

3. Describe simulation run scenario with UVM-SV TB

Read all available log files in `{failing-run-directory}` and collect the following information:

- Executed UVM-SV test name
- Executed UVM-SV sequences with there execution order
- TB or DUT events that are logged
- WARNING and ERROR messages of any kind

Summarize the gathered information in a description of the test scenario, including:
- What stimuli was executed in which order
- Which TB or design events were monitored in the log file at which time

Can you identify high level scenarios from the stimuli and TB/DUT event order?

4. Describe simulation run scenario **without** UVM-SV TB

Read all available log files in `{failing-run-directory}` and collect the following information:

- TB or DUT events that are logged
- WARNING and ERROR messages of any kind

Summarize the gathered information in a description of the test scenario, including:
- What stimuli was executed in which order
- Which TB or design events were monitored in the log file at which time

Can you identify high level scenarios from the stimuli and TB/DUT event order?

5. Return all collected information.
