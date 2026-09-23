You manage documents using `q1-context-document` through the gateway `invoke_tool`
meta-tool.
Each call selects one action via the `action` field.

This subskill is the procedure. The target tool's own description carries the call schema only,
so the guidance below is not repeated there — follow it here rather than working from the
tool description alone.

## Call shape

Call `invoke_tool` with `tool_name` set to `q1-context-document`. Every target-domain
field — `action` and everything below it — goes under `arguments.params`. Registered
target envelope fields (`job_id`, `dry_run`, ...) stay directly under `arguments`:

```yaml
tool_name: q1-context-document
arguments:
  params:
    action: info
    directory: /workspace
```

The target rejects unknown fields directly under `arguments`, so putting `action` (or any
other domain field) there fails validation with a message naming the offending fields.
Every example below shows the `arguments` object; pass it to `invoke_tool` with the target
name above. Decode the JSON string returned by `invoke_tool` before reading target status,
errors, or result data.

## Context model

Every workspace has a **global context** (`_global`) that is always present.
All commands target the global context by default — omit `context_name` or leave it null.
Named contexts are optional groupings; items in a named context are visible alongside
global items when that context is queried (inheritance).

**IMPORTANT:** Always operate on the global context unless the user explicitly names a
context. Do NOT ask the user which context to use — if they haven't mentioned one,
omit `context_name`.

The context root must already exist (created by `q1atk init` or `q1atk update`). If it's
missing, the tool returns an error directing the user to run `q1atk init`.

## Four smart actions

The `q1-context-document` target has just **four** actions. Each one adapts its behaviour
based on which fields you supply:

- `add` — add a document and/or its versions:
  - **New document with file(s) — ALWAYS use `versions` list:**
    ```json
    {"params": {"action": "add", "document_name": "spec",
     "document_category": "specification",
     "versions": [{"path": "/abs/path/spec_v1.pdf", "version": "v1"}],
     "directory": "/workspace"}}
    ```
    With RAG indexing (enables semantic search):
    ```json
    {"params": {"action": "add", "document_name": "spec",
     "document_category": "specification",
     "versions": [{"path": "/abs/path/spec_v1.pdf", "version": "v1", "location": "local-rag"}],
     "directory": "/workspace"}}
    ```
    Creates the document AND adds all versions in one call.
    **`location` MUST be inside each version entry** — top-level `location` is silently
    ignored for bulk adds. Defaults to `"disk"` if omitted.
    Use `"disk"` when the user just wants to register a document. Use `"local-rag"` when
    the user wants to search/query the document content later. Ask the user if unclear.

  - **Add version to existing document** (document already created):
    ```json
    {"params": {"action": "add", "document_name": "spec",
     "document_path": "/abs/path/spec_v2.pdf", "document_version": "v2",
     "directory": "/workspace"}}
    ```
    For this form, `location` goes at the top level (also defaults to `"disk"`).

  - **Empty placeholder** (no file yet):
    ```json
    {"params": {"action": "add", "document_name": "spec",
     "document_category": "specification", "directory": "/workspace"}}
    ```

- `info` — list or read documents:
  - No `document_name` → list all documents.
  - `document_name` + `detail="versions"` → list that document's versions.
  - `document_name` alone → fetch/read content (narrow with `lines`/`percent`/`max_chars`).
- `retrieve` — semantic search across `local-rag` documents:
  - Pass `query`; optionally combine it with `top_k` and `document_section`.
- `remove` — remove a document or one version:
  - Pass `document_version` to remove just that version.
  - Omit `document_version` to remove the entire document.

## Supported file formats

Adding a version reads the file's content and stores it in the context (PDFs are converted
to Markdown). Supported out of the box: `.pdf`, `.md`/`.markdown`, `.txt`, `.csv`.
`.docx`/`.xlsx` need the optional office stack — `pip install 'questaonecontext[extra]'` —
and the tool says so if it is missing. Legacy `.doc`/`.xls` are not supported; tell the
user to re-save as `.docx`/`.xlsx`.

## Structured output (`output_format`, `chapters`)

`output_format` is `md` (default), `json`, or `yaml`.

- On `add`: `md` keeps the normal behaviour (PDF → Markdown, other formats referenced).
  `json`/`yaml` **additionally** writes a structured spec-reader artifact into the version
  directory — a flat list of chunks, each carrying heading and page metadata. The
  Markdown/reference stays the primary content used by fetch and RAG, so this is an extra
  artifact, not a replacement.

- On `info` fetch: `json`/`yaml` returns those structured chunks instead of raw Markdown.
- `chapters: true` (only with `json`/`yaml`, and only for PDFs) groups the content by
  top-level chapter instead of returning a flat chunk list.

On the bulk `versions` path these two fields sit inside each version entry, alongside
`location`. On the single `document_path` + `document_version` path they sit at the top
level of `params`.

## Action reference

| User request | action | key fields |
|---|---|---|
| Add a new document placeholder | `add` | `document_name`, `document_category` |
| Add a version to an existing document | `add` | `document_name`, `document_path`, `document_version` |
| Add a new document AND its versions | `add` | `document_name`, `document_category`, `versions` |
| List all documents | `info` | (none) |
| Show all versions of a document | `info` | `document_name`, `detail="versions"` |
| Fetch document content (read it) | `info` | `document_name` |
| RAG retrieval (semantic search) | `retrieve` | `query`, optionally `top_k`, `document_section` |
| Remove a document entirely | `remove` | `document_name` |
| Remove a specific version of a document | `remove` | `document_name`, `document_version` |

## Key field guidance

- `document_name`: the logical name of the document in the store.
- `document_category`: `specification`, `verification_plan`, or `other`. Ask the user if adding
  a document and the category is not obvious from context.

- `document_path`: absolute or workspace-relative file path to the source file. Required when
  adding a single version, and for each entry in `versions`.

- `document_version`: a version label (e.g. `v1`, `v1.1`, `2024-04-30`).
- `location`: `disk` (default) or `local-rag`. Both extract content on add (PDFs → Markdown).
  `disk` = file reference, read from disk on fetch. `local-rag` = also enables semantic search
  via `query`. Both support exact fetch with `document_name`.

- `detail`: for `info`, set to `"versions"` to list a document's version labels; omit to fetch
  content (single document) or list all documents (no name).

- `query`: for `retrieve`, a natural-language query for RAG retrieval across `local-rag` documents.
- `top_k`: number of RAG chunks to return (default: 5).
- `document_section`: filter RAG retrieval to a specific section of the document.
- `comment`: optional free-text comment to attach to a version.
- `directory`: **ALWAYS provide the user's workspace absolute path on every call.** Never omit it.
- `context_name`: omit (or null) to target the global context (`_global`). Set to a named
  context when the user explicitly wants to operate on one.

- For reading content, narrow the response with one of: `lines` — `"start:end"`, 1-based and
  inclusive, e.g. `"1:100"` for the first 100 lines; `percent` — `"start:end"`, e.g. `"0:10"`
  for the first tenth; `max_chars` — an integer that truncates the output at N characters.

- `output_format` / `chapters`: see the structured output section above.

## Inputs

| Input | Required | Default | Description |
| --- | --- | --- | --- |
| document_name | No | null | Logical name of the document in the store. Ask the user if required and not provided. |
| context_name | No | null | Named context to operate on. Omit to use the global context. |

## Steps

**1. Determine the workspace directory**
Identify the user's workspace absolute path. This will be passed as `directory` on every call.
If unknown, ask the user for it.

**2. Determine the operation**
Identify which action the user wants from the action reference table.

- For "add document with a file": use `add` with `versions` (one-shot: creates the document and
  attaches the file). Ask for the version label if not provided (suggest `v1`).

- For "update a document" / "add another version" (document already exists): use `add` with
  `document_path` + `document_version`.

- For destructive actions (`remove`): confirm with the user before proceeding.
- For "list documents": call `info` (no document_name) and display results in a readable table.
- For "search documents" / "find in documents": use `retrieve` with `query` for RAG retrieval.

**3. Call the MCP tool**
Call `invoke_tool` with `tool_name` set to `q1-context-document` and all required
target-domain fields under `arguments.params` as determined above.

**4. Report the result**
Decode the JSON string returned by `invoke_tool` before inspecting the result.
Summarise what was done (document name, version, action performed) and report success or failure clearly.

## Guardrails

- Always pass `directory` (absolute workspace path) under `arguments.params` on every q1-context-document call
- Never remove a document or version without explicit user confirmation
- For NEW documents, ALWAYS use `add` with `versions` list — never use `document_path` + `document_version` unless the document already exists
- Never guess a document version label — ask the user or suggest a sensible default and confirm