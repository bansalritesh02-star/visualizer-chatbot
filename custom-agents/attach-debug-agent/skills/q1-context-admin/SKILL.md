---
name: q1-context-admin
description: >-
  Manage the QuestaOne Context store — contexts, applications, and documents — using the q1context MCP server. Use for User wants to create, list, or remove a named context, User wants to add or manage applications and their versions, User wants to add, list, fetch, retrieve, or remove documents, User wants to check the workspace overview, User wants to configure or inspect tool properties such as viq.server_url. Do NOT use for User wants to run a Questa simulation, lint, or CDC analysis, User wants to create a module build recipe (use q1-context-module-instructions instead). Triggers: add context, add application, add application version, add document, list contexts, list documents, context overview, set tool property, list tool properties, VIQ server URL, remove context, remove document.
argument-hint: Describe what you want to do with QuestaOne Context
copyright: Unpublished work. Copyright 2026 Siemens
license: Subject to the terms of the Siemens Universal Customer Agreement (www.sw.siemens.com/en-US/sw-terms/base/uca/) and applicable product-specific terms (www.sw.siemens.com/en-US/sw-terms/supplements/).
---

## How contexts work
Every workspace has a **global context** (`_global`) — it is always present and is the
default target for all commands. Omit `context_name` to operate on the global context.
Named contexts are optional groupings; items in a named context are visible alongside
global items when that context is queried (inheritance).

**IMPORTANT:** Always operate on the global context unless the user explicitly names a
context. Do NOT create a named context unless the user asks for one. Do NOT ask the user
which context to use — if they haven't mentioned one, use global.

## Subskills

| Subskills | When to use | File |
| --- | --- | --- |
| manage | User wants to create, configure, list, or remove contexts; configure or inspect tool properties; or add, list, fetch, activate, remove, or test applications and their versions. | [Read](subskills/manage.md) |
| documents | User wants to add, list, fetch content, search/retrieve (RAG), or remove documents or document versions. | [Read](subskills/documents.md) |

**Routing rule**: Identify which path applies from the table above.
Read the corresponding file in full before proceeding.
If more than one path applies, read all matching files.
If the intent is ambiguous, ask the user before reading any task file.
