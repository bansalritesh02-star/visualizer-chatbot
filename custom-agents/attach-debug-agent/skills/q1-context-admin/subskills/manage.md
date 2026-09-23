You manage contexts and applications using `q1-context-manage` through the gateway
`invoke_tool` meta-tool.
Each call selects one action via the `action` field.

This subskill is the procedure. The target tool's own description carries the call schema only,
so the guidance below is not repeated there — follow it here rather than working from the
tool description alone.

## Call shape

Call `invoke_tool` with `tool_name` set to `q1-context-manage`. Every target-domain
field — `action` and everything below it — goes under `arguments.params`. Registered
target envelope fields (`job_id`, `dry_run`, ...) stay directly under `arguments`:

```yaml
tool_name: q1-context-manage
arguments:
  params:
    action: context_list
    directory: /workspace
```

The target rejects unknown fields directly under `arguments`, so putting `action` (or any
other domain field) there fails validation with a message naming the offending fields.
Decode the JSON string returned by `invoke_tool` before reading target status, errors, or
result data.

## Context model

Every workspace has a **global context** (`_global`) that is always present.
All commands target the global context by default — omit `context_name` or leave it null.
Named contexts are optional groupings. When you query a named context, you see its items
**plus** all global items (inheritance). Names are unique across all contexts.

**IMPORTANT:** Always operate on the global context unless the user explicitly names a
context. Do NOT create a named context unless the user asks for one. Do NOT ask the user
which context to use — if they haven't mentioned one, omit `context_name`.

The context root must already exist (created by `q1atk init` or `q1atk update`). If it's
missing, the tool returns an error directing the user to run `q1atk init`.

## Use context_add for all context creation

`context_add` is the single action for creating named contexts. It supports:

- Simple context creation (just name + description)
- Context + applications + versions in one call (pass `applications` list)
- Several contexts in one call (pass `contexts` — a list of entries, each with its own
  `name`, `description`, `directory` and `applications`)

**Never split what one `context_add` call can do into several calls.** If the user
describes a context with applications and versions, send it as one call.

Creating several contexts at once:
```json
{"params": {"action": "context_add", "directory": "/workspace",
 "contexts": [
   {"name": "proj_a", "description": "Block A regression",
    "directory": "/workspace/proj_a",
    "applications": [{"name": "questa",
      "versions": [{"version": "2024.1", "commands": ["source /opt/questa/2024.1/setup.sh"]}],
      "activate_version": "2024.1", "test_commands": ["vsim -version"]}]}
 ]}}
```

## Action reference

| User request | action value | key params |
|---|---|---|
| Create a named context (with or without apps/versions) | `context_add` | context_name, context_description, applications |
| List all named contexts | `context_list` | |
| Show workspace overview or named context detail | `context_overview` | context_name (optional) |
| Remove a named context | `context_remove` | context_name |
| Get a context config value | `context_config_get` | context_name, config_key |
| Set a context config value | `context_config_set` | context_name, config_key, config_value |
| List supported tool properties and current values | `context_property_list` | |
| Get a tool property | `context_property_get` | config_key |
| Set a tool property | `context_property_set` | config_key, config_value |
| Add an application (no version yet) | `application_add` | application_name |
| Add a version to an existing application | `application_add` | application_name, application_version, env_vars/commands |
| Activate a specific application version | `application_add` | application_name, application_version (only — no env_vars/commands) |
| Add version and activate in one call | `application_add` | application_name, application_version, env_vars/commands, activate=true |
| List all applications | `application_info` | (no application_name) |
| Fetch details of one application | `application_info` | application_name |
| List versions of an application | `application_info` | application_name, detail="versions" |
| Preview setup script for a shell type | `application_info` | application_name, detail="setup_preview", shell |
| Remove an application entirely | `application_remove` | application_name |
| Remove a specific version of an application | `application_remove` | application_name, application_version |
| Test the application setup | `test_setup` | application_name |

## Tool properties

Tool-specific settings under `context.json`'s `properties` object use
`context_property_list`, `context_property_get`, and `context_property_set`. Do not use
`context_config_get` or `context_config_set` for these values.

Tool properties are workspace-wide and stored in `_global` only. Omit `context_name`
for every property action. Named contexts select application setup only; they do not
override tool properties. The gateway therefore reads `viq.server_url` from `_global`
even when a VIQ invocation names a context for application setup.

Set the VIQ server URL:
```json
{
  "params": {
    "action": "context_property_set",
    "directory": "/workspace",
    "config_key": "viq.server_url",
    "config_value": "https://viq.example.com:8443"
  }
}
```

## Adding an application version

`application_add` chooses what to do from the fields you send:

| Fields sent | What it does |
|---|---|
| `application_name` only | creates the application placeholder |
| `application_name` + `application_version` + `env_vars`/`commands` | adds that version |
| `application_name` + `application_version` alone | **activates** a version that already exists |

**If the user wants a version added and has not given `env_vars` or `commands`, ask them
for the setup before calling.** Sending `application_version` on its own is not a neutral
"add" — it is read as *activate this version*, so it fails when the version was never
added, and the failure comes back without a usable reason. Ask once, then make a single
call carrying the setup. Do not retry variations of the call to infer what is missing.

An application has to exist before a version can be added to it. When the user names both
at once, call `application_add` twice: first with the name alone to create it, then again
with the version and its `env_vars`/`commands`.

## Verifying an application setup (`test_setup`)

`test_setup` checks that an application's environment actually works. It runs in two steps:

1. **Sources** the application's setup — the `env_vars` and `commands` registered via
   `application_add` (e.g. `source /opt/questa/setup.sh`, `PATH=/opt/questa/bin`).

2. **Runs** the application's `test_commands` (e.g. `vsim -version`) to confirm the tools
   work once that environment is in place.

Setup commands and test commands are not the same thing: setup commands configure the
environment, test commands prove it worked. Pass `application_name` to test one application
(its active version, or a specific one via `application_version`); omit `application_name`
to test every application in the context.

## Key field guidance

- `directory`: **ALWAYS provide the user's workspace absolute path on every call.** Never omit it.
- `context_name`: omit (or null) to target the global context (`_global`). Set to a named
  context when the user explicitly wants to operate on one.

- `application_name`: required for all application ops.
- `application_version`: required when adding a version or activating a version.
- `activate`: set to `true` to activate the version after adding it (application_add only).
- `detail`: set to `"versions"` with `application_info` to list only version names;
  set to `"setup_preview"` to render the setup script for a specific shell (combine with `shell`).

- `env_vars`: list of `KEY=VALUE` strings (auto-formatted per shell — csh: `setenv`, bash: `export`).
- `commands`: list of shell commands run verbatim to set up the tool environment
  (e.g. `source /opt/questa/setup.sh`, `module load questa/2024.1`).

- `test_commands`: commands that verify the application works (e.g. `vsim -version`).
  Registered on the application, not per-version.

## context_add with applications

To create a named context with applications and versions in one call, pass `applications` as
a list of AppSpec objects. Each AppSpec can include `versions` (list of VersionSpec objects).

The same rule applies to each VersionSpec: ask the user for `env_vars` and `commands` before
adding a version, rather than sending a bare version and guessing from the failure.

## Inputs

| Input | Required | Default | Description |
| --- | --- | --- | --- |
| context_name | No | null | Name of the named context to operate on. Omit to use the global context. |
| application_name | No | null | Name of the application to operate on. Ask the user if required and not provided. |

## Steps

**1. Identify the operation and select an action**
Determine what the user wants from the action reference table above.
If their request involves creating a context with applications, use `context_add` with
the `applications` field.
For multiple sequential ops, plan each op and execute them one by one.

**2. Gather missing required fields**
Before calling the MCP tool, ensure all required fields are present:

- `directory`: always required. Use the user's workspace root (absolute path). If unknown, ask.
- If `context_name` is needed and not provided, ask the user.

**3. Confirm destructive actions**
For `context_remove` and `application_remove` (whether removing the whole app
or just a version), confirm with the user before calling the MCP tool.

**4. Call the MCP tool**
Call `invoke_tool` with `tool_name` set to `q1-context-manage` and all required
target-domain fields under `arguments.params`.

**5. Report the result**
Decode the JSON string returned by `invoke_tool` before inspecting the result.
Summarise what was done and report success or failure clearly.
If multiple ops were executed, summarise each one in order.

## Guardrails

- Always pass `directory` (absolute workspace path) under `arguments.params` on every q1-context-manage call
- Never remove a context or application without explicit user confirmation
- Use context_add with `applications` when the user wants a context with apps in one go
- Never set config keys or remove items speculatively — only act on explicit user instruction