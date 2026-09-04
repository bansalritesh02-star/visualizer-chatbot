# VS Code Q1ATK Session

1. `q1atk init`

   1. Select `github_copilot` as the coding agent in this.
   2. Select only `debug` as the solution in the next step.
   3. This generates the following in the root folder:
		- `.github`
		- `.vscode`
		- `.q1atk`
		- `.mcp.json`

2. Modify `.vscode/mcp.json` to include these MCP servers:

	```jsonc
	"q1_qdc_personal": {
	  "type": "stdio",
	  "command": "/s/rbansal/git_repo/q1_qdc_personal/.venv/bin/q1-qdc-personal-server",
	  "args": [
	    "--transport",
	    "stdio"
	  ],
	  "env": {
	    "Q1QDC_CONFIG": "/s/rbansal/git_repo/q1_qdc_personal/qdc.yaml"
	  }
	},
	"gateway": {
	  "type": "stdio",
	  "command": "/bata/rbansal/q1atk2/QuestaOneAgenticToolkit-2026.2-linux_x86_64/bin/questa-gateway-mcp-server",
	  "args": [
	    "--transport",
	    "stdio"
	  ],
	  "env": {
	    "SALT_LICENSE_SERVER": "1700@licsvr3:1700@licsvr4:1700@licsvr:1650@licsvr:5300@licsvr:1650@oemlicsvr:1717@wv-lic-03.wv.mentorg.com:1717@wv-lic-01.wv.mentorg.com:1717@wv-lic-toolworks.wv.mentorg.com"
	  }
	}
	```

3. In the GitHub Copilot Chat window, enter these prompts:

	```text
	can u create a session with hdloffice as /bata/rbansal/mainline_vis_agentic/modeltech/linux_x86_64/hdloffice and design.bin in cwd as design.bin and qwave as in faults_dir/wavefiles/qwave.db
	```

	```text
	what are the top level modules in this design
	```

4. MCP tools exposed by the configured servers:

	 - `q1_qdc_personal`
		 - `q1qdc_session`: acquire, list, get, destroy, and inspect session operations.
		 - `q1qdc_design`: query top modules, child instances, hierarchy, modules, signals, variables, source locations, and module information.
		 - `q1qdc_wave`: list or load waveforms, query time ranges, signal values, signal activity, statistics, and compare wave signals.
		 - `q1qdc_di`: access design-introspection operations.
		 - `q1qdc_diagnostics`: retrieve QDC diagnostics.
		 - `q1qdc_qdc`: execute QDC operations.
		 - `q1qdc_query`: run QDC queries.

	 - `gateway`
		 - `q1context_manage`: manage QuestaOne contexts and applications.
		 - `q1context_document`: add, list, retrieve, and remove context documents.
		 - `check_background_job_status`: check gateway background jobs.
		 - `list_background_jobs`: list gateway background jobs.
		 - `terminate_background_job`: terminate a gateway background job.
		 - `questa_compile`: compile Questa sources.
		 - `questa_optimize`: optimize a Questa design.
		 - `questa_simulate`: run Questa simulations.
		 - `questa_qrun_uvm_sv_simulate`: run UVM/SystemVerilog simulations with QRun.
		 - `questa_vhdl_compile`: compile VHDL sources.
		 - `questa_ucdb_merge`: merge UCDB coverage databases.
		 - `questa_ucdb_ranktest`: rank tests using UCDB data.
		 - `questa_ucdb_report`: generate UCDB reports.
		 - `questa_window`: inspect and control the Questa window, design hierarchy, signals, instances, source locations, waveforms, and wave statistics.
