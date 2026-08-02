# Ordered Execution

- Treat the workflow order from the instruction file as a dependency chain, not a suggestion.
- Step 1 is `bootstrap_qdc_session` with valid `design_file`, `qwavedb_file`, and `binary_path`.
- Step 2 is hierarchy/signal resolution (`get_top_modules`, `get_child_instances_name`, `get_mod_inst_info`, `get_mod_inst_vars_info`).
- Step 3 is tracing (`get_tracing_of_signal`) only after scope and signal resolution.
- Step 4 is waveform inspection (`get_loaded_waveforms`, `get_wave_values_range`, optional `get_wave_statistics`) around target simulation time.
- Do not jump to later MCP tools when an earlier prerequisite step is missing.
- If you skip a step because it is already satisfied, state the evidence for that decision.