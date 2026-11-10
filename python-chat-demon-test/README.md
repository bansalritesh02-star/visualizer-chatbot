# Standalone terminal chat

This project runs the local `src/testing_engine.py` against `chat_package.backend` from
the wheel installed in this project's `.venv`. It does not import the sibling
daemon source tree or use an editable installation.

## Setup and run

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer. The
`.python-version` file selects Python 3.13 by default.

From the repository root:

```sh
cd python-chat-daemon-test
uv sync
uv run python -m src.testing_engine --test tests/top.yaml
OR 
uv run python -m src.testing_engine --test tests/sessions_test/top.yaml
OR
uv run python -m src.testing_engine --test tests/sessions_test/TEST1.yaml
```

The `testing-engine` project command is an equivalent shorter entry point:

```sh
uv run testing-engine --test tests/top.yaml
```

`uv sync` creates `.venv` here and installs the wheel and its dependencies.
The wheel is built by the sibling `python-chat-demon-whl` project and is
currently named `chat_package-0.1.0-py3-none-any.whl` (distribution:
`chat-package`, import: `chat_package`). Its local path is configured in
`pyproject.toml`; it must exist before installation.

After setup, you can alternatively run the virtual environment's interpreter:

```sh
.venv/bin/python -m src.testing_engine --test tests/sessions_test/TEST.yaml
```

The default provider is `github_copilot`. Authenticate/configure your chosen
provider as required by the daemon before sending messages. No backend server
is required; the CLI uses the installed backend API in this process.

The CLI requires `--test` with a YAML or JSON file path. Missing the option or its value
produces an argument error and exits with status 2. There is no interactive mode.
Use `--help` to display usage.

To verify the backend comes from this virtual environment:

```sh
.venv/bin/python -c "import chat_package.backend as b; print(b.__file__)"
```

The printed path should be inside `.venv/.../site-packages/chat_package/`.

## Standalone semantic judge

`src/semantic_judge.py` is a standalone comparison tool that sends two files to a
LangChain chat model with a comparison system prompt. Claude model IDs use the
Anthropic-compatible gateway and `ANTHROPIC_API_KEY`; other model IDs use the
OpenAI-compatible gateway and `OPENAI_API_KEY`.
Use only a local or approved endpoint: both files' full contents are sent to it.
Configure credentials through `.env`, not source code or CLI arguments.

The judge reads settings directly from `.env` in this project directory.
Shell environment values are ignored, and the shell environment is not modified.
For Claude models, configure the Anthropic-compatible endpoint:

```dotenv
ANTHROPIC_BASE_URL=https://your-approved-gateway
ANTHROPIC_API_KEY=your-key
```

For OpenAI-compatible models, use `ENDPOINT_URL` (or `OPENAI_BASE_URL`) and
`OPENAI_API_KEY`.
`.env` is ignored by git. Endpoint precedence is explicit `--base-url` (or the
Python `base_url` argument), then the corresponding provider-specific endpoint
in `.env`. The key must be set in `.env`; a missing file, key, or endpoint
produces an explicit error with no fallback to shell settings. Variable
interpolation is disabled so shell variables cannot supply `.env` values.
With the endpoint configured in `.env`, omit `--base-url`. Claude model IDs
automatically select the Anthropic provider; other IDs select OpenAI-compatible.

```sh
uv run python -m src.semantic_judge REF/sessions_test/TEST2_results.yaml results/sessions_test/TEST2_results.yaml \
  --model claude-haiku-5-5
```

Omit `--base-url` to use the endpoint configured in `.env`.
The model defaults to `model_name` in `semantic_judge.py` (`claude-sonnet-5-5`);
`--model` overrides it, for example `claude-haiku-5-5` or `claude-opus-5-5`.
The endpoint/model must support strict JSON-schema
structured output. Output contains `equivalent`, `reason`, and `differences`.
Equivalent results exit 0; non-equivalent results exit 1. File, API, timeout, and
output-validation errors propagate instead of returning a match.

The judge accepts equivalent wording, ignores generated session ID values and
active-session ordering, and checks factual meaning and session continuity.
LLM judgments are probabilistic, not proof of equivalence.
Python callers can use `compare_files(reference, actual, model=..., base_url=...)`
to receive a validated `ComparisonVerdict`.

Offline validation: `uv run python -m unittest -v smoke_test.test_semantic_judge`.

## GitHub Copilot result comparison

To ask the configured GitHub Copilot agent to compare two result files without
using the standalone semantic judge, run:

```sh
uv run python -m src.compilot_semantic_judge REF/sessions_test/TEST4_results.yaml results/sessions_test/TEST4_results.yaml
```

This creates a fresh `github_copilot` session, prints its comparison, and closes
the session afterward. The result files are sent to the configured Copilot
provider. YAML tests use this comparison only when they declare `validate-text-llm`;
the comparison is recorded under `validators.validate-text-llm` in both the test
results and parent suite results. This command does
not modify `src/semantic_judge.py` or suite results.
Run its tests offline with `uv run python -m unittest -v smoke_test.test_compilot_semantic_judge`.

## Session functions

Import the functions from `testing_engine` and use them in one Python process and
one event loop:

```python
import asyncio
from src.testing_engine import active_sessions, create_session, destroy_session, post_query


async def example():
    session1 = await create_session("github_copilot")
    try:
        print(active_sessions())
        events = await post_query(session1, "Hello")
        print(events)
    finally:
        await destroy_session(session1)


asyncio.run(example())
```

- `await create_session(lm_type="github_copilot")` creates the provider agent
  immediately and returns a session ID string. Provider authentication is required.
- `await destroy_session(session_id)` removes the cached session and uses the
  backend's best-effort agent teardown. Unknown/destroyed IDs raise `KeyError`.
- `active_sessions()` returns a list of `{"session_id": "...", "lm_type": "..."}`
  for live sessions in this process, not saved history or other processes.
- `await post_query(session_id, query)` waits for completion and returns a list
  of provider event dictionaries, including text, reasoning,
  tool calls, tool results, and error events with their metadata. Blank queries,
  unknown sessions, and dead sessions raise errors. Error events remain in the
  returned list; callers should inspect them. Python exceptions propagate.
  Consecutive text chunks with matching metadata are joined into one answer
  event (for example, `"Hello"` and `"!"` become `"Hello!"`). Tool events,
  reasoning, errors, and changes in text metadata retain their boundaries.

Calls are intended to be sequential; do not query and destroy the same session
concurrently.

### Opt-in post-run validators

Declare validators once at file level, anywhere in a YAML test:

```yaml
- validators: [validate-sessions, validate-streaming, validate-text, validate-text-llm]
- use: github_copilot
  session: parent
  run:
    - sessions -> before
    - use: github_copilot
      session: child
      run:
        - sessions -> both
    - sessions -> after
- sessions
```

Validators run concurrently after the file's execution has completed
and its owned sessions have closed, using saved results, never the live agent
cache. An included file runs its own declared validators when that include
finishes; an enclosing session remains open. Declarations are not inherited.
Synchronous session and streaming checks run in worker threads alongside the
asynchronous LLM comparison. All verdicts are collected before finalizing the
test, and output preserves declaration order. A failed check does not prevent
the other declared validators from completing.
Omit the section (or use `validators: []`) to run no validators or comparisons.
JSON tests do not invoke these validators.

- `validate-sessions` (`SessionsValidator`): deterministic checker. Compares saved
  snapshots with the session nesting in the test, checking provider/count,
  duplicate IDs, parent continuity, closed children, and ID reuse across
  independent blocks. Snapshot list ordering does not matter. Includes are
  checked through their saved result files, with enclosing session scopes.
  Top-level tests assume no unrelated sessions are active.
- `validate-text` (`TextValidator`): exact comparison of the saved results with the matching file
  in `REF/`, ignoring only generated `cli-*` session IDs. Statuses are `match`,
  `mismatch`, `missing`, or `error`; only `match` passes. No LLM is involved.
- `validate-text-llm` (`TextLlmValidator`): semantic comparison of the saved
  results with the matching file in `REF/` using the GitHub Copilot comparator.
  No LLM call occurs without this explicit declaration.
- `validate-streaming` (`StreamingValidator`): checks that every question, including nested sessions
  and included tests, received non-empty text, reasoning, or tool data.
  Queries record `stream_data: true/false` when this validator is selected
  by their file or an enclosing suite. Empty/whitespace payloads, lifecycle
  notifications, identifier-only events, and errors do not count. Tool names,
  arguments, and result content count as data. Validation runs afterward
  against that saved evidence, not live agents, and records only
  `validate-streaming: passed` or `failed`. Missing evidence or no questions
  fails explicitly; failure reasons go to stderr. This checks data arrival,
  not chunk timing, latency, or answer correctness.
- `validate-summary` (`SummaryValidator`): compares only the conversation summaries recorded by
  `summarize` steps with those in the matching `REF/` file, using the GitHub
  Copilot judge. Replies, snapshots, and session IDs are ignored. See
  [Conversation summaries](#conversation-summaries).

All validator logic, including use of the Copilot judge (`src/compilot_semantic_judge.py`),
lives in `src/validators.py` as subclasses of `Validator`:

```text
Validator                      base: registry + validate()
├── SessionsValidator          validate-sessions
├── StreamingValidator         validate-streaming
└── ReferenceValidator         compares with the matching REF/ file
    ├── TextValidator          validate-text
    └── JudgeValidator         asks an LLM judge, parses its verdict
        ├── TextLlmValidator   validate-text-llm
        └── SummaryValidator   validate-summary
```

Each subclass sets `name` (its tag, registered automatically) and implements
`check(context)`, sync or async. The base class's `validate(context)` runs
`check` (sync checks in a worker thread), turns `ValueError`/`OSError`/YAML
errors into the subclass's failure verdict, and applies `report()`. Subclasses
also define the `pending()` placeholder and the `skipped()` verdict used when
execution fails. The engine only builds a `ValidationContext` (normalized
steps, saved results, result path, `REF/` path, providers) and calls
`Validator.create(name).validate(context)`; a new validator needs no engine
change. Judge validators default to the Copilot judge, and callers may pass a
different `judge` coroutine, e.g. `TextLlmValidator(judge)`.

Results include a `validators` mapping keyed by the selected validator names.
Session validation records only `validate-sessions: passed` or
`validate-sessions: failed`. Failure reasons and warnings about unverified
sessions are printed to stderr rather than included in the YAML.
LLM statuses (`validate-text-llm`, `validate-summary`) are `match`, `mismatch`, `not_run`, or `error`.
Validation failures cause a nonzero CLI exit after remaining tests finish.

The session checker can only verify recorded snapshots: add snapshots inside
each session, after children close, and after the outer session closes to
cover those transitions. Blocks with no active snapshot produce an unverified
session warning; a test with no snapshots fails validation explicitly.
This does not prove external process termination or unrecorded transitions.
For offline callers, `SessionsValidator().check(ValidationContext(steps=normalized_steps,
results=saved_results, result_path=..., reference_path=...))` returns the verdict or raises
`ValueError`; normalized steps are the `steps`
returned by `src.testing_engine._yaml_steps(yaml.safe_load(test_text), test_path)`.

The existing `TEST*.yaml` examples enable `validate-sessions` and, when they
ask questions, `validate-streaming`. The session-only test leaves streaming off.
When a file with session or streaming validation includes other tests, each include summary
also retains that execution's `session_results`. This lets post-run checking
use the correct session IDs and stream evidence even when repeated includes
overwrite the same result file.
Offline validation: `uv run python -m unittest -v smoke_test.test_validators smoke_test.test_testing_engine`.

## YAML-driven test loop

### Suites and includes

Run all ten numbered tests with:

```sh
uv run python -m src.testing_engine --test top.yaml
```

`top.yaml` lists subtests in execution order:

```yaml
- include: tests/TEST1.yaml
- include: tests/TEST2.yaml
```

To run a suite from a folder, use `include_folder`; that folder must contain a
`top.yaml`, which is run as an included test:

```yaml
- include_folder: sessions_test
```

Include paths are relative to the file containing the include, not the terminal's
working directory. Includes can reference further includes. Missing files,
cycles, and invalid test structures are rejected before creating sessions.
Each included file has its own name/ID validation scope, so independent tests
can reuse names and IDs. `includes`, `summary`, and `validators` are reserved as output labels.

All generated output goes into the project's `results/` directory, created
automatically regardless of the terminal's working directory.
The `tests/` folder layout is mirrored directly under `results/` (and `REF/`),
without a `tests/` level: `tests/sessions_test/TEST1.yaml` writes
`results/sessions_test/TEST1_results.yaml`, and `tests/top.yaml` writes
`results/top_results.yaml`. Other project files mirror their path from the
project root (a root-level `example.json` writes `results/example_results.json`).
Includes use the same mapping.
Tests outside the project use their entry file's parent as the input root;
includes outside that root go under `results/_external/` with their absolute
directory hierarchy preserved.
The parent's results contain an `includes` list with `test`, `results_file`,
and `status` (`passed` or `failed`, plus `error` on failure).
The `test` name is relative to the project root (or the entry file's parent
for tests outside the project), including in summary rows. Includes outside
that root use `../` paths. Result file paths remain unchanged.
Runtime/provider
errors stop execution after closing owned sessions; reference failures do not
stop subsequent tests. Completed results are retained.
Repeated includes of the same file execute again and replace that file's
previous results; each execution has its own parent-summary entry.

Suite result files (including `results/top_results.yaml`) also end with a
compact `summary`: one totals line, then one line per test giving its overall
result followed by each declared validator, as pass/fail only:

```yaml
summary:
  totals: {total: 2, passed: 1, failed: 1}
  tests:
  - sessions_test/TEST2.yaml: {overall: failed, validate-sessions: passed, validate-text-llm: failed}
  - sessions_test/TEST1.yaml: {overall: passed, validate-sessions: passed, validate-text-llm: passed}
```

Failed tests are listed first, then any still running, then passed tests; each
group keeps run order. A validator is `passed` only when it reported `passed` or `match`; anything
else (mismatch, error, not_run, missing, failed) is `failed`. For details
(reasons, differences, reference files), see that test's entry under `includes`
or its own results file. Validators awaiting execution show `pending`, and
`totals` adds `running: N` only if a run stopped while a test was in progress.
Repeated includes of the same file get one line each.

Overall pass/fail follows the CLI exit rules: execution failures, any declared
validator not reporting `passed`/`match`, or failed nested tests count as
failures and cause a nonzero CLI exit after remaining tests finish. Tests with
no validators show only their overall result. The include's `status`
describes execution only; the summary line gives the final verdict.
Totals cover includes in that result file, including includes inside session
blocks; child suites have their own summaries and propagate failures to the
parent line without double-counting descendants. The summary is written only
when that result file's run finishes, including when it stops on a runtime
failure. During execution, inspect the latest `includes` entry for the current
test's status and pending validators; no summary is generated dynamically.
Tests never reached after a runtime failure are not counted.

Includes also work inside `run`, using the current session:

```yaml
- use: github_copilot
  session: session1
  run:
    - ask: Remember the word blue. -> before
    - include: fragments/followup.yaml
    - ask: What word did I ask you to remember? -> after
```

The fragment can contain `ask`, `sessions`, or nested `use` blocks. A plain
`ask` uses the existing session, while a `use` block creates and closes its own
nested session. Fragment results are written to the fragment's results file,
not mixed into the parent's replies. After the include, the parent's session
and output scope resume unchanged.

YAML test inputs live in `tests/`. Reference results live in the sibling `REF/`
directory, mirroring the output folder structure.

### Opt-in reference comparison

Each completed YAML test can compare its results with the matching file in
`REF/` using two independent validators: `validate-text` (exact) and/or
`validate-text-llm` (semantic). Declare either or both:

```yaml
- validators: [validate-text, validate-text-llm]
```

For example, `results/sessions_test/TEST9_results.yaml` is compared
with `REF/sessions_test/TEST9_results.yaml`. Formatting and mapping key order do not
matter in `validate-text`; values and list order do, except generated `cli-*` session ID values
under provider names or `session_id` fields. Those IDs are ignored during
comparison only; output files retain the real IDs. Providers, session counts,
replies, and other content must still match. Reply text is never normalized,
even if it contains a `cli-*` string. Because live model wording varies,
`validate-text` usually suits deterministic tests (for example session-only
checks), while `validate-text-llm` suits tests with model replies.

When the test is included in a suite, the parent summary includes:

```yaml
- test: tests/TEST9.yaml
  results_file: /path/to/results/sessions_test/TEST9_results.yaml
  status: passed
  validators:
    validate-text:
      status: mismatch
      ref_file: /path/to/REF/sessions_test/TEST9_results.yaml
    validate-text-llm:
      status: match
      model: github_copilot
      ref_file: /path/to/REF/sessions_test/TEST9_results.yaml
      verdict: equivalent
      reason: Both answers are equivalent greetings.
      differences: []
```

`validate-text` statuses are `match`, `mismatch`, `missing`, or `error`
(unreadable/invalid reference, with an `error` message). `validate-text-llm` statuses
are `match`, `mismatch`, `error`, or `not_run`; it runs independently of
`validate-text`. Undeclared validators are absent from `validators` and do not
fail the test. There are no separate `llm_compare`, `text_compare`, or
`ref_file` fields outside the validators.
Missing/invalid references skip the
LLM call (`not_run`, with an explanatory reason). Judge timeouts, API failures, and invalid
responses record `validators.validate-text-llm.status: error` with an error message and do not
stop remaining tests. Each comparison sends the full files to the configured
endpoint, so use only a local or approved endpoint and configure `.env` first.

Execution `status` remains `passed` when the test ran
successfully, regardless of reference comparison. Only runtime/provider failures
set execution `status: failed`. Reference differences are reported separately
under `validators.validate-text` and `validators.validate-text-llm`;
`subtests_ref_failed: true` flags validation failures
inside a nested include. The summary is saved and remaining tests run.
After all tests complete,
the CLI exits nonzero if execution, session validation, or any requested text or LLM
comparison failed (or could not run), without a traceback for comparison failures.
`run_test_file()` returns the full summary rather than raising for reference
failures. Provider/execution failures
skip reference comparisons with `not_run`. References are never created or overwritten automatically:
place approved results in `REF/` before running a suite. Nested include
summaries are compared as part of their parent's result too.
Standalone tests also run their declared validators when their results are
finalized; no including parent is required.

Examples: `TEST.yaml` contains independent sequential sessions;
`TEST2.yaml` adds a nested session and resumes the outer conversation.
Run the nested example with `uv run python -m src.testing_engine --test tests/sessions_test/TEST2.yaml`;
its output is saved to `results/sessions_test/TEST2_results.yaml`.

Ten numbered variations are included, all using `github_copilot`:

Their query result labels use `query1`, `query2`, etc. in execution order within
each file, including nested sessions. The automatic-label example leaves its
first queries unlabeled to exercise the same defaults.

| Input         | Scenario                                                |
| ------------- | ------------------------------------------------------- |
| `TEST1.yaml`  | Basic greeting and conversation recall                  |
| `TEST2.yaml`  | Nested session, resumption, then an independent session |
| `TEST3.yaml`  | Independent conversations remembering different facts   |
| `TEST4.yaml`  | Three levels of nesting and inner-to-outer cleanup      |
| `TEST5.yaml`  | Two sibling child sessions under one parent             |
| `TEST6.yaml`  | Session snapshots without model queries                 |
| `TEST7.yaml`  | Explicit numeric IDs                                    |
| `TEST8.yaml`  | Automatic reply labels                                  |
| `TEST9.yaml`  | Comments, quoted hashes/colons, and multiline prompts   |
| `TEST10.yaml` | Longer conversation with a nested arithmetic session    |

Each writes its own `results/sessions_test/TEST<number>_results.yaml` file. The offline test suite
executes every numbered example with mocked providers; live runs require
provider authentication. These examples exercise behavior but do not assert
the correctness of live model answers.

The recommended input is `TEST.yaml`:

```yaml
- use: github_copilot
  session: session1
  run:
    - ask: Reply with a short greeting. -> query1
    - ask: What did I ask you previously? -> query2
    - sessions -> sessions

- sessions

- use: github_copilot
  session: session2
  run:
    - ask: What is 2 + 2? -> query3

- sessions
```

Run `uv run python -m src.testing_engine --test tests/sessions_test/TEST.yaml`. Every session block creates a
fresh session and automatically closes it when its `run` finishes or fails.
Queries in the same block share conversation history. Top-level session blocks
run sequentially. `sessions` works inside a block or at the top level.
Session blocks can also be nested inside another block's `run`:

```yaml
- use: github_copilot
  session: session1
  run:
    - ask: Remember the word blue. -> query1
    - use: github_copilot
      session: session2
      run:
        - ask: Hello from session2. -> query2
        - sessions -> both_active
    - ask: What word did I ask you to remember? -> resumed_reply
    - sessions -> only_session1
- sessions
```

Session1 stays open throughout session2's block; the inner `sessions` check
lists both. Session2 closes when its block ends, then later queries resume the
same session1 conversation. Session1 closes at the end of the outer block.
If a nested step fails, both blocks close their sessions in inner-to-outer order.
Output mirrors this nesting: session2's replies appear under
`session1.session2`, and resumed replies appear under `session1`. A nested
session name must not collide with a reply/session-check label in its parent.

The final `-> name` assigns the output label. Unnamed queries default to
`query1`, `query2`, etc. within each block. Unnamed session checks inside a block
use `sessions`; use distinct labels for repeated checks. Top-level checks
default to `global_sessions_1`, `global_sessions_2`, etc. Output labels must not
collide with other labels in the same scope or top-level session names.

The runner writes `results/sessions_test/TEST_results.yaml` and prints the same
readable mapping. Output paths mirror the input directory structure and use
`<name>_results.yaml` filenames. Suites write their summary to
`results/top_results.yaml`. Inputs with the same basename in different folders
have separate result files.
Each run starts fresh. Results are persisted as steps complete, so completed
answers remain available after later failures. Each named reply contains `ask`
(the original query without its `->` label) followed by `reply` (joined answer
text), not streaming chunks, reasoning, or tool events; provider error
events fail the run explicitly. The Python APIs and legacy JSON format still
provide structured events.

Example output:

```yaml
session1:
  query1:
    ask: Reply with a short greeting.
    reply: Hi! 👋
  query2:
    ask: What did I ask you previously?
    reply: You asked me to 'Reply with a short greeting.'
  sessions:
    - github_copilot: cli-example-session1
global_sessions_1: []
session2:
  query3:
    ask: What is 2 + 2?
    reply: '4'
global_sessions_2: []
```

Reference files must use the same `ask`/`reply` structure; older reference files
containing plain reply strings will compare as mismatches.

Numeric IDs are optional and omitted from readable output. Add them using
mapping steps:

```yaml
- id: 1
  use: github_copilot
  session: session1
  run:
    - id: 2
      ask: Hello -> query1
    - id: 3
      sessions: sessions
- id: 4
  sessions: true
```

IDs must be positive integers and unique throughout the input. Omitted IDs use
depth-first positions; collisions are rejected before creating sessions.
Native YAML `#` comments work. Quote an entire `ask` value when it contains
YAML-sensitive text such as `: ` or ` #`, for example
`ask: "Explain #define -> query1"`. Names and prompts are strings, not Python
expressions.

### Conversation summaries

Add `summarize` inside a session block to have that session's agent summarize
its conversation so far and save the summary in the test's results:

```yaml
- use: github_copilot
  session: session1
  run:
    - ask: Remember the word blue. -> query1
    - ask: What is 2 + 2? -> query2
    - summarize                  # saved as conversation_summary
    - summarize -> final_summary # explicit label
```

Output:

```yaml
session1:
  query1: {ask: ..., reply: ...}
  query2: {ask: ..., reply: ...}
  conversation_summary:
    summary: You asked me to remember the word blue, then asked 2 + 2; I answered 4.
  final_summary:
    summary: ...
```

The mapping form `summarize: final_summary` (or `summarize: true`) also works,
optionally with an `id`. The unnamed default label is `conversation_summary`
(`summary` is reserved); use distinct labels for repeated summaries.
`summarize` is rejected outside a session block. It sends the fixed
`SUMMARIZE_PROMPT` from `src/testing_engine.py` to the same session, so the
request and its answer become part of that conversation's history for later
`ask` steps. Provider errors or an empty summary fail the test. Summaries are
not questions: `validate-streaming` does not check them. Like replies,
summaries make `validate-text` mismatch when wording differs; `validate-text-llm`
and `validate-summary` judge them semantically. Legacy grouped JSON tests accept
`{"summarize": true, "save_as": "...", "dump": true}` inside a session block.

#### Summary validator

Declare `validate-summary` to judge only the summaries against `REF/`:

```yaml
- validators: [validate-summary]
```

After the test finishes, every `{summary: ...}` entry in this file's results is
collected by its session path and label (for example `outer.inner.inner_summary`),
including nested sessions but not included tests (they validate themselves).
The same paths are collected from the matching `REF/` file, and all pairs are
sent in one request to a fresh GitHub Copilot session via
`compilot_semantic_judge.compare_summaries()`. The judge accepts different
wording but requires the same requests, order, facts, and answers.

```yaml
validators:
  validate-summary:
    status: match
    model: github_copilot
    ref_file: /path/to/REF/conversation_summary/TEST3_results.yaml
    compared: [outer.inner.inner_summary, outer.outer_summary]
    verdict: equivalent
    reason: Both summaries describe the same conversations.
    differences: []
```

- No summaries in the results: `error` (fails the test).
- Missing reference: `not_run` with a reason (fails the test), no LLM call.
- Different summary paths in results vs. reference: `mismatch` listing the
  missing/extra paths, no LLM call.
- Judge failures or unparseable responses: `error`.
- Execution failure: `not_run`.

Only summary texts are sent to the Copilot provider, but they may contain
conversation content.

The `tests/conversation_summary/` suite uses `validate-summary` only, with five tests
(also included by `tests/top.yaml`):

| Input        | Scenario                                                     |
| ------------ | ------------------------------------------------------------ |
| `TEST1.yaml` | Single session with recalled facts, then one summary         |
| `TEST2.yaml` | Early and final summaries as the conversation grows          |
| `TEST3.yaml` | Nested session summary isolated from the outer summary       |
| `TEST4.yaml` | Independent sequential sessions with separate summaries      |
| `TEST5.yaml` | Conversation continues after a midpoint summary, then final  |

Run it with `uv run python -m src.testing_engine --test tests/conversation_summary/top.yaml`;
results go to `results/conversation_summary/`. Before `validate-summary`
can pass, review a run's results and copy the approved files to
`REF/conversation_summary/`.

Run offline tests with `uv run python -m unittest -v smoke_test.test_testing_engine`.

## Legacy JSON test formats

Existing JSON tests are still supported:

```sh
uv run python -m src.testing_engine --test TEST.json
```

The recommended format groups queries inside session blocks:

```json
{
  "steps": [
    {
      "id": 1,
      "session": "session1",
      "provider": "github_copilot",
      "steps": [
        {"id": 2, "query": "Hello", "save_as": "query1", "dump": true},
        {"id": 3, "query": "What did I just say?", "save_as": "query2", "dump": true},
        {"id": 4, "active_sessions": true, "dump": true}
      ]
    },
    {"id": 5, "active_sessions": true, "dump": true}
  ]
}
```

- A `session` block creates a fresh session, executes its steps in order, and
  automatically closes it, including on failure. Names must be non-empty and
  unique. `provider` defaults to `github_copilot`.
- Every grouped step has an `id`. Explicit IDs must be positive integers,
  unique across the whole document, including nested steps. If omitted, the
  step's position in depth-first order (starting at 1) is used. Collisions
  between explicit and generated IDs are rejected. IDs appear in returned/
  printed records, errors, and dumped leaf results. A session block's creation
  and destruction records share its ID and are distinguished by `command`.
  For example, a dumped reply contains
  `{"id": 2, "type": "POST_QUERY", "result": [...]}`.
- A `query` leaf uses its enclosing session, preserving conversation across
  queries. Queries outside a session block are rejected.
- An `active_sessions` leaf works inside or outside a block. In the example,
  the inner leaf lists session1; the final leaf runs after it closes.
- Nested session blocks are supported; the outer session stays open while the
  inner block runs. Sibling blocks execute sequentially.
- Optional `save_as` labels a leaf's returned/printed result record. It is a
  label, not a variable expression; no assignment syntax is needed.
- Optional `dump: true` immediately writes that leaf's result using the existing
  reply/session dump APIs. The first dump resets the results file for that run;
  later dumps append. The file location and format are described below.
- The complete structure is validated before creating agents. Unknown fields,
  invalid types, and unsupported providers produce explicit errors.
- Output records include a step path (such as `steps[1].steps[2]`), command,
  result, and optional metadata. Creation and automatic destruction are also
  recorded.

Hash comments still work in this format. The CLI invocation is unchanged.
The Python session functions and dump APIs are unchanged.

### Legacy command lists

The original array of assignment-style command strings is also supported:

```json
[
  "session1 = CREATE_SESSION",
  "session2 = CREATE_SESSION('claude_sdk_agent')",
  "sessions = ACTIVE_SESSIONS",
  "query1 = POST_QUERY(session1, 'Hello')",
  "DUMP_ACTIVE_SESSIONS(sessions)",
  "DUMP_REPLY(query1)",
  "POST_QUERY(session1, 'What did I just say?')",
  "DESTROY_SESSION(session1)",
  "DESTROY_SESSION(session2)",
  "ACTIVE_SESSIONS"
]
```

`CREATE_SESSION` and `ACTIVE_SESSIONS` can be written without parentheses.
`CREATE_SESSION()` also works. Arguments may be quoted strings or previously
assigned variables; keyword arguments such as
`CREATE_SESSION(lm_type='github_copilot')` are supported.
Only the six uppercase commands above are accepted; commands are parsed, never
executed as arbitrary Python. Each command emits a JSON record containing
`step`, `command`, and `result` (`null` for destruction). Provider diagnostics
may also appear on the terminal.

The runner stops on exceptions with the failing step and command. It closes
sessions it created on success or failure, leaving pre-existing sessions alone.
Provider error events are reported in query results without stopping the loop.
`await run_test_file(path)` can also be called from Python to obtain all records.

### Hash comments (both formats)

The test runner supports `#` comments outside JSON strings, both on their own
line and after an array entry:

```text
[
  # Create a session
  "session1 = CREATE_SESSION",
  "sessions = ACTIVE_SESSIONS", # Snapshot of live sessions
  "# This comment string is also skipped",
  "query1 = POST_QUERY(session1, 'Explain #define')",
  "DUMP_REPLY(query1) # Inline command comment",
  "DESTROY_SESSION(session1)"
]
```

Hashes inside quoted query text are preserved. Standalone comment strings do
not produce result records; step numbers still reflect their array positions.
Commas are still required between entries, and trailing commas are not allowed.
Files with comments are a runner-specific JSON extension; standard JSON tools
and editors may flag them.

### Saving selected results

Assign the results you want to keep, then explicitly dump them:

```json
[
  "session1 = CREATE_SESSION",
  "sessions = ACTIVE_SESSIONS",
  "query1 = POST_QUERY(session1, 'Hello')",
  "query2 = POST_QUERY(session1, 'What is 2 + 2?')",
  "DUMP_ACTIVE_SESSIONS(sessions)",
  "DUMP_REPLY(query1)",
  "DUMP_REPLY(query2)",
  "DESTROY_SESSION(session1)"
]
```

The runner mirrors JSON input folders too: `tests/TEST.json` writes
`results/TEST_results.json`. A root-level `example.json` writes
`results/example_results.json`.
The first dump of each run replaces previous results; subsequent dumps append
to the same JSON array. Runs with no dump commands leave existing results
untouched. Each dump persists immediately, even if a later command fails.
Session snapshots reflect the time `ACTIVE_SESSIONS` was called, not dump time.

The output has this shape:

```json
[
  {
    "type": "ACTIVE_SESSIONS",
    "result": [{"session_id": "cli-...", "lm_type": "github_copilot"}]
  },
  {
    "type": "POST_QUERY",
    "result": [{"type": "text", "content": "Hello!"}]
  }
]
```

All provider event fields are preserved in reply dumps. Serialization and file
errors fail the command explicitly. Both dump commands return the output path.
The Python APIs `dump_reply(reply, path=None, append=True)` and
`dump_active_sessions(sessions, path=None, append=True)` also work directly.
Their default output is `results/TEST_results.json`; an explicit `path` is
respected as provided. Pass `append=False` to start a fresh file when using
these APIs outside the runner.

Run the offline unit tests (mocked providers, no credentials or model requests):

```sh
uv run python -m unittest -v smoke_test.test_testing_engine
```

## After rebuilding the wheel

If you replace the wheel at the same path, refresh the dependency and reinstall:

```sh
uv lock --refresh-package chat-package
uv sync --locked --reinstall-package chat-package
```

uv automatically records wheel hashes in `uv.lock`. Refreshing updates the
recorded hash for the rebuilt wheel. Only refresh replacement wheels you trust.

If uv warns that `VIRTUAL_ENV` points to another project's environment, run
`deactivate` first (or open a fresh terminal). uv uses this project's `.venv`
instead of the other environment. Do not use `--active` unless you intentionally
want to install into the other environment.
