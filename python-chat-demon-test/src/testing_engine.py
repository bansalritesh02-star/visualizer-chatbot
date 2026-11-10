"""Session functions and YAML/JSON testing engine using the installed chat_package wheel.

Reuses backend.py's per-(lm_type, session_id) agent cache and provider event
streams, so this exercises the exact same code path the FastAPI /chat route
uses. The CLI requires ``--test TEST.yaml`` (or a legacy JSON test file).
"""

import argparse
import ast
import asyncio
import inspect
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

import yaml
from .validators import ValidationContext, Validator, has_stream_data

from chat_package.backend import (
    _cached_agent_session_is_alive as _cached_agent_is_alive,
    _close_cached_agent_session as _close_cached_agent,
    _normalize_lm_type,
    agent_sessions as agents,
    get_agent_session as get_agent,
)

DEFAULT_LM_TYPE = "github_copilot"
DEFAULT_SUMMARY_LABEL = "conversation_summary"
SUMMARIZE_PROMPT = (
    "Summarize our conversation in this session so far. Cover every earlier "
    "request I made and your response, in order, including key facts, numbers, "
    "and anything I asked you to remember. Do not mention this summarization "
    "request. Reply with only the summary."
)
PROJECT_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_DIR / "results"
REF_DIR = PROJECT_DIR / "REF"


def _print_test_status(message: str) -> None:
    stderr = sys.stderr
    use_color = (
        stderr.isatty()
        and not os.environ.get("NO_COLOR")
        and os.environ.get("TERM") != "dumb"
    )
    if use_color:
        message = f"\033[32m{message}\033[0m"
    print(message, file=stderr, flush=True)


def _has_failed_includes(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    return any(
        (item if isinstance(item, str) else item.get("status")) not in {"passed", "match"}
        for item in value.get("validators", {}).values()
    ) or any(
        item.get("status") == "failed"
        or _has_failed_includes(item)
        or item.get("subtests_ref_failed", False)
        for item in value.get("includes", [])
    ) or any(_has_failed_includes(item) for key, item in value.items() if key != "includes")


def _suite_summary(value: dict[str, Any]) -> dict[str, Any]:
    rows = []

    def collect(scope: dict[str, Any]) -> None:
        for item in scope.get("includes", []):
            overall = (
                "running" if item["status"] == "running"
                else "failed" if _has_failed_includes({"includes": [item]})
                else "passed"
            )
            rows.append({
                "test": item["test"],
                "execution": item["status"],
                "validators": {
                    name: verdict if isinstance(verdict, str) else verdict.get("status", "not_run")
                    for name, verdict in item.get("validators", {}).items()
                },
                "overall": overall,
            })
        for key, child in scope.items():
            if key not in {"includes", "summary"} and isinstance(child, dict):
                collect(child)

    collect(value)
    return {
        "total": len(rows),
        "passed": sum(row["overall"] == "passed" for row in rows),
        "failed": sum(row["overall"] == "failed" for row in rows),
        "running": sum(row["overall"] == "running" for row in rows),
        "table": rows,
    }


class _OneLine(dict):
    """Mapping written on a single YAML line, e.g. ``{overall: passed, validate-text: passed}``."""


class _ResultsDumper(yaml.SafeDumper):
    pass


_ResultsDumper.add_representer(
    _OneLine,
    lambda dumper, data: dumper.represent_mapping(
        "tag:yaml.org,2002:map", data.items(), flow_style=True,
    ),
)


def _dump_results(output: dict[str, Any]) -> str:
    return yaml.dump(output, Dumper=_ResultsDumper, allow_unicode=True, sort_keys=False)


def _summary_lines(summary: dict[str, Any]) -> dict[str, Any]:
    """Compact form written to results: one totals line, then one line per test."""
    totals = _OneLine(
        total=summary["total"], passed=summary["passed"], failed=summary["failed"],
    )
    if summary["running"]:
        totals["running"] = summary["running"]
    tests = []
    order = {"failed": 0, "running": 1, "passed": 2}
    for row in sorted(summary["table"], key=lambda row: order.get(row["overall"], 0)):
        line = _OneLine(overall=row["overall"])
        for name, status in row["validators"].items():
            line[name] = (
                "passed" if status in {"passed", "match"}
                else "pending" if status == "pending" else "failed"
            )
        tests.append({row["test"]: line})
    return {"totals": totals, "tests": tests}


def _results_path(source: Path, suffix: str, root: Path | None = None) -> Path:
    """Map an input file to its results file.

    Files under ``tests/`` mirror that folder directly under ``results/``
    (``tests/sessions_test/TEST1.yaml`` -> ``results/sessions_test/TEST1_results.yaml``),
    matching the ``REF/`` layout. Other project files mirror the project root.
    """
    source = source.resolve()
    tests_dir = PROJECT_DIR / "tests"
    if source.is_relative_to(tests_dir):
        root = tests_dir
    elif source.is_relative_to(PROJECT_DIR):
        root = PROJECT_DIR
    elif root is None:
        root = source.parent
    if source.is_relative_to(root):
        relative = source.relative_to(root)
    else:
        relative = Path("_external", *source.parts[1:])
    destination = RESULTS_DIR / relative.parent / f"{source.stem}_results{suffix}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    return destination


KNOWN_LM_TYPES = (
    "github_copilot",
    "github_copilot_cli_persistent",
    "claude_agent",
    "claude_sdk_agent",
    "codex_sdk_agent",
    "cursor_sdk_agent",
    "claude_cli_persistent",
    "codex_cli_persistent",
    "cursor_cli_persistent",
    "codex_acp_persistent",
    "github_copilot_acp_persistent",
    "fuse_ai",
    "dvt_llms",
)


async def create_session(lm_type: str = DEFAULT_LM_TYPE) -> str:
    """Create a provider agent immediately and return its session ID."""
    provider = _normalize_lm_type(lm_type)
    if provider not in KNOWN_LM_TYPES:
        raise ValueError(f"Unknown provider: {lm_type!r}")
    session_id = f"cli-{uuid.uuid4().hex}"
    await get_agent(provider, session_id)
    return session_id


def _session_key(session_id: str) -> tuple[str, str]:
    for key in agents:
        if key[1] == session_id:
            return key
    raise KeyError(f"Unknown or destroyed session: {session_id!r}")


async def destroy_session(session_id: str) -> None:
    """Remove a session from the cache and ask the backend to close its agent."""
    key = _session_key(session_id)
    agent = agents.pop(key)
    await _close_cached_agent(agent)


def active_sessions() -> list[dict[str, str]]:
    """List live sessions in this process, including their provider."""
    return [
        {"session_id": session_id, "lm_type": provider}
        for (provider, session_id), agent in sorted(agents.items())
        if _cached_agent_is_alive(agent)
    ]


async def post_query(session_id: str, query: str) -> list[dict[str, Any]]:
    """Collect events, joining consecutive text chunks with matching metadata."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string")
    provider, _ = _session_key(session_id)
    agent = agents[(provider, session_id)]
    if not _cached_agent_is_alive(agent):
        raise RuntimeError(f"Session is no longer active: {session_id!r}")
    events: list[dict[str, Any]] = []
    async for event in agent.stream_prompt(query):
        if (
            events
            and event.get("type") == "text"
            and isinstance(event.get("content"), str)
            and isinstance(events[-1].get("content"), str)
            and {key: value for key, value in event.items() if key != "content"}
            == {key: value for key, value in events[-1].items() if key != "content"}
        ):
            events[-1]["content"] += event["content"]
        else:
            events.append(dict(event))
    return events


def _dump_result(
    result: list[dict[str, Any]], kind: str, path: str | Path, *, append: bool, step_id: int | None = None
) -> str:
    if not isinstance(result, list) or not all(isinstance(item, dict) for item in result):
        raise ValueError("Dump data must be a list of result dictionaries")
    destination = Path(path)
    records = []
    if append and destination.exists():
        records = json.loads(destination.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError(f"Results file must contain a JSON array: {destination}")
    record: dict[str, Any] = {"type": kind, "result": result}
    if step_id is not None:
        record["id"] = step_id
    records.append(record)
    content = json.dumps(records, indent=2, allow_nan=False) + "\n"
    destination.write_text(content, encoding="utf-8")
    return str(destination)


def dump_reply(
    reply: list[dict[str, Any]], path: str | Path | None = None, *, append: bool = True,
    step_id: int | None = None,
) -> str:
    """Save structured query events, returning the results file path."""
    destination = _results_path(Path("TEST"), ".json") if path is None else path
    return _dump_result(reply, "POST_QUERY", destination, append=append, step_id=step_id)


def dump_active_sessions(
    sessions: list[dict[str, str]], path: str | Path | None = None, *, append: bool = True,
    step_id: int | None = None,
) -> str:
    """Save an active-session snapshot, returning the results file path."""
    destination = _results_path(Path("TEST"), ".json") if path is None else path
    return _dump_result(sessions, "ACTIVE_SESSIONS", destination, append=append, step_id=step_id)


def _strip_json_comments(source: str) -> str:
    """Replace hash comments with spaces, preserving JSON error locations."""
    characters = list(source)
    in_string = False
    escaped = False
    in_comment = False
    for index, character in enumerate(source):
        if in_comment:
            if character in "\r\n":
                in_comment = False
            else:
                characters[index] = " "
        elif in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
        elif character == '"':
            in_string = True
        elif character == "#":
            in_comment = True
            characters[index] = " "
    return "".join(characters)


def _parse_test_command(command: str) -> tuple[str | None, str, list[ast.expr], list[ast.keyword]]:
    statements = ast.parse(command).body
    if len(statements) != 1:
        raise ValueError("Expected one command per JSON string")
    statement = statements[0]
    target = None
    if isinstance(statement, ast.Assign):
        if len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
            raise ValueError("Assignment requires one simple variable name")
        target = statement.targets[0].id
        expression = statement.value
    elif isinstance(statement, ast.Expr):
        expression = statement.value
    else:
        raise ValueError("Expected a command or assignment")
    if isinstance(expression, ast.Name):
        return target, expression.id, [], []
    if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name):
        return target, expression.func.id, expression.args, expression.keywords
    raise ValueError("Expected COMMAND or COMMAND(arguments)")


async def _run_grouped_steps(
    document: dict[str, Any], dump: Callable[..., str],
    on_record: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    names: set[str] = set()
    ids: set[int] = set()
    step_ids: dict[str, int] = {}

    def validate(steps: Any, location: str, in_session: bool = False) -> None:
        nonlocal names, ids
        if not isinstance(steps, list):
            raise ValueError(f"{location} must be an array")
        for index, step in enumerate(steps, start=1):
            here = f"{location}[{index}]"
            if not isinstance(step, dict):
                raise ValueError(f"{here} must be an object")
            step_id = step.get("id", len(step_ids) + 1)
            if type(step_id) is not int or step_id < 1 or step_id in ids:
                raise ValueError(f"{here}: id must be a positive, globally unique integer")
            ids.add(step_id)
            step_ids[here] = step_id
            if "include" in step:
                allowed = {"include", "steps", "validators"}
                parent_names, parent_ids = names, ids
                names, ids = set(), set()
                try:
                    validate(step["steps"], f"{here}.steps", in_session)
                finally:
                    names, ids = parent_names, parent_ids
            elif "session" in step:
                allowed = {"session", "provider", "steps"}
                name = step["session"]
                if not isinstance(name, str) or not name.strip() or name in names:
                    raise ValueError(f"{here}: session name must be non-empty and unique")
                names.add(name)
                if not isinstance(step.get("provider", DEFAULT_LM_TYPE), str):
                    raise ValueError(f"{here}: provider must be a string")
                provider = _normalize_lm_type(step.get("provider", DEFAULT_LM_TYPE))
                if provider not in KNOWN_LM_TYPES:
                    raise ValueError(f"{here}: unknown provider {provider!r}")
                validate(step.get("steps"), f"{here}.steps", True)
            elif "query" in step:
                allowed = {"query", "save_as", "dump"}
                if not in_session:
                    raise ValueError(f"{here}: query requires a session block")
                if not isinstance(step["query"], str) or not step["query"].strip():
                    raise ValueError(f"{here}: query must be a non-empty string")
            elif "summarize" in step:
                allowed = {"summarize", "save_as", "dump"}
                if not in_session:
                    raise ValueError(f"{here}: summarize requires a session block")
                if step["summarize"] is not True:
                    raise ValueError(f"{here}: summarize must be true")
            elif "active_sessions" in step:
                allowed = {"active_sessions", "save_as", "dump"}
                if step["active_sessions"] is not True:
                    raise ValueError(f"{here}: active_sessions must be true")
            else:
                raise ValueError(f"{here}: expected session, query, summarize, or active_sessions")
            allowed.add("id")
            if step.keys() - allowed:
                raise ValueError(f"{here}: unknown fields {sorted(step.keys() - allowed)}")
            if "dump" in step and not isinstance(step["dump"], bool):
                raise ValueError(f"{here}: dump must be a boolean")
            if "save_as" in step and (
                not isinstance(step["save_as"], str) or not step["save_as"].strip()
            ):
                raise ValueError(f"{here}: save_as must be a non-empty string")

    if set(document) != {"steps"}:
        raise ValueError("Grouped tests require exactly one top-level 'steps' field")
    validate(document["steps"], "steps")
    results: list[dict[str, Any]] = []

    async def record(location: str, command: str, result: Any, **metadata: Any) -> None:
        entry = {"id": step_ids[location], "step": location, "command": command, "result": result, **metadata}
        results.append(entry)
        if on_record is None:
            print(json.dumps(entry), flush=True)
        else:
            callback_result = on_record(entry)
            if inspect.isawaitable(callback_result):
                await callback_result

    async def execute(
        steps: list[dict[str, Any]], location: str, session_id: str | None = None
    ) -> None:
        for index, step in enumerate(steps, start=1):
            here = f"{location}[{index}]"
            try:
                if "include" in step:
                    metadata = (
                        {"document": {
                            "steps": step["steps"], "validators": step.get("validators", []),
                        }}
                        if on_record is not None else {}
                    )
                    await record(here, "INCLUDE", step["include"], **metadata)
                    try:
                        await execute(step["steps"], f"{here}.steps", session_id)
                    except Exception as exc:
                        await record(here, "END_INCLUDE", {"status": "failed", "error": str(exc)})
                        raise
                    else:
                        await record(here, "END_INCLUDE", {"status": "passed"})
                elif "session" in step:
                    current = await create_session(step.get("provider", DEFAULT_LM_TYPE))
                    try:
                        metadata = (
                            {"provider": _normalize_lm_type(step.get("provider", DEFAULT_LM_TYPE))}
                            if on_record is not None else {}
                        )
                        await record(
                            here, "CREATE_SESSION", current, session=step["session"],
                            **metadata,
                        )
                        await execute(step["steps"], f"{here}.steps", current)
                    finally:
                        await destroy_session(current)
                        await record(here, "DESTROY_SESSION", None, session=step["session"])
                else:
                    metadata: dict[str, Any] = {}
                    if "query" in step:
                        assert session_id is not None
                        result = await post_query(session_id, step["query"])
                        command, dumper = "POST_QUERY", dump_reply
                        metadata.update(session_id=session_id, query=step["query"])
                    elif "summarize" in step:
                        assert session_id is not None
                        result = await post_query(session_id, SUMMARIZE_PROMPT)
                        command, dumper = "SUMMARIZE", dump_reply
                        metadata.update(session_id=session_id, query=SUMMARIZE_PROMPT)
                    else:
                        result = active_sessions()
                        command, dumper = "ACTIVE_SESSIONS", dump_active_sessions
                    if "save_as" in step:
                        metadata["save_as"] = step["save_as"]
                    if step.get("dump", False):
                        metadata["dump_path"] = dump(dumper, result, step_id=step_ids[here])
                    await record(here, command, result, **metadata)
            except Exception as exc:
                raise RuntimeError(f"TEST.json {here} (id={step_ids[here]!r}) failed: {exc}") from exc

    await execute(document["steps"], "steps")
    return results


def _yaml_steps(
    document: Any, source: Path | None = None, chain: tuple[Path, ...] = (),
    in_session: bool = False,
) -> dict[str, Any]:
    if not isinstance(document, list):
        raise ValueError("YAML tests must contain a list of session blocks or sessions checks")
    output_names: set[str] = {"includes", "summary", "validators"}
    global_count = 0
    selected: list[str] = []
    declared = False
    executable = []
    for item in document:
        if isinstance(item, dict) and "validators" in item:
            if set(item) != {"validators"} or declared:
                raise ValueError("Declare validators once, at file level")
            declared = True
            choices = item["validators"]
            if (
                not isinstance(choices, list)
                or any(
                    not isinstance(choice, str) or choice not in Validator.names()
                    for choice in choices
                )
                or len(set(choices)) != len(choices)
            ):
                raise ValueError(
                    f"validators must list unique {'/'.join(Validator.names())} names"
                )
            selected = choices
        else:
            executable.append(item)

    def name(value: Any, used: set[str]) -> str:
        if not isinstance(value, str) or not value.strip() or value in used:
            raise ValueError(f"Output names must be non-empty, unique strings: {value!r}")
        used.add(value)
        return value

    def command(value: str, default: str) -> tuple[str, str]:
        instruction, separator, label = value.rpartition("->")
        if separator:
            if not instruction.strip() or not label.strip():
                raise ValueError(f"Invalid result assignment: {value!r}")
            return instruction.strip(), label.strip()
        return value.strip(), default

    def leaves(items: Any, in_session: bool) -> list[dict[str, Any]]:
        nonlocal global_count
        if not isinstance(items, list):
            raise ValueError("run must be a list")
        converted = []
        local_names: set[str] = {"includes", "summary", "validators"}
        query_count = 0
        for item in items:
            if isinstance(item, dict) and ("include" in item or "include_folder" in item):
                if "include_folder" in item:
                    if (
                        set(item) != {"include_folder"}
                        or not isinstance(item["include_folder"], str)
                        or not item["include_folder"].strip()
                    ):
                        raise ValueError(
                            "Include-folder steps require only a non-empty 'include_folder' path"
                        )
                    include_path = Path(item["include_folder"]) / "top.yaml"
                else:
                    if (
                        set(item) != {"include"}
                        or not isinstance(item["include"], str)
                        or not item["include"].strip()
                    ):
                        raise ValueError("Include steps require only a non-empty 'include' path")
                    include_path = Path(item["include"])
                if source is None:
                    raise ValueError("Includes require a source YAML file path")
                included = (source.parent / include_path).resolve()
                ancestry = (*chain, source.resolve())
                if included in ancestry:
                    raise ValueError(f"Include cycle: {' -> '.join(map(str, (*ancestry, included)))}")
                if included.suffix.lower() not in {".yaml", ".yml"}:
                    raise ValueError(f"Include must reference YAML: {included}")
                child = _yaml_steps(
                    yaml.safe_load(included.read_text(encoding="utf-8")),
                    included, ancestry, in_session,
                )
                step = {"include": str(included), "steps": child["steps"]}
                if child.get("validators"):
                    step["validators"] = child["validators"]
            elif isinstance(item, dict) and "use" in item:
                if item.keys() - {"use", "session", "run", "id"}:
                    raise ValueError("Session blocks accept use, session, run, id")
                session_name = name(item.get("session"), local_names if in_session else output_names)
                step = {
                    "session": session_name, "provider": _normalize_lm_type(item["use"]),
                    "steps": leaves(item.get("run"), True),
                }
            else:
                if isinstance(item, str):
                    operation, label = command(item, "")
                    if operation not in {"sessions", "summarize"}:
                        raise ValueError(f"Unknown YAML command: {item!r}")
                    item = {operation: label or True}
                if not isinstance(item, dict) or item.keys() - {"ask", "sessions", "summarize", "id"}:
                    raise ValueError(f"Invalid YAML step: {item!r}")
                if sum(key in item for key in ("ask", "sessions", "summarize")) != 1:
                    raise ValueError("A leaf requires exactly one of ask, sessions, or summarize")
                if "summarize" in item:
                    if not in_session:
                        raise ValueError("summarize requires a session block")
                    value = item["summarize"]
                    if value is not True and (not isinstance(value, str) or not value.strip()):
                        raise ValueError("summarize must be true or a non-empty output label")
                    label = DEFAULT_SUMMARY_LABEL if value is True else value.strip()
                    step = {"summarize": True, "save_as": name(label, local_names)}
                elif "ask" in item:
                    if not in_session or not isinstance(item["ask"], str):
                        raise ValueError("ask requires a string inside a session block")
                    query_count += 1
                    query, label = command(item["ask"], f"query{query_count}")
                    step = {"query": query, "save_as": name(label, local_names)}
                else:
                    if not in_session:
                        global_count += 1
                    default = "sessions" if in_session else f"global_sessions_{global_count}"
                    label = default if item["sessions"] is True else item["sessions"]
                    step = {
                        "active_sessions": True,
                        "save_as": name(label, local_names if in_session else output_names),
                    }
            if "id" in item:
                step["id"] = item["id"]
            converted.append(step)
        return converted

    result: dict[str, Any] = {"steps": leaves(executable, in_session)}
    if selected:
        result["validators"] = selected
    return result


async def _run_yaml_file(path: Path) -> dict[str, Any]:
    source = path.resolve()
    input_root = PROJECT_DIR if source.is_relative_to(PROJECT_DIR) else source.parent
    document = _yaml_steps(yaml.safe_load(path.read_text(encoding="utf-8")), path)
    output: dict[str, Any] = {}
    scopes: list[dict[str, Any]] = [output]
    destination = _results_path(path, ".yaml", input_root)
    contexts: list[tuple[dict[str, Any], list[dict[str, Any]], Path, Path]] = []
    validation_contexts: list[tuple[dict[str, Any], list[str]]] = []
    current_document = document
    current_test = source
    inherited_providers: list[str] = []
    providers: list[str] = []
    completed = False

    def test_label(test: Path) -> str:
        return Path(os.path.relpath(test, input_root)).as_posix()

    _print_test_status(f"Running test: {test_label(source)}")

    def persist(*, final: bool = False) -> None:
        if final:
            summary = _suite_summary(output)
            if summary["total"]:
                output["summary"] = _summary_lines(summary)
        destination.write_text(
            _dump_results(output), encoding="utf-8"
        )

    async def validate_result() -> None:
        selected = current_document.get("validators", [])
        if not selected:
            return
        persist()
        saved = yaml.safe_load(destination.read_text(encoding="utf-8"))
        context = ValidationContext(
            steps=current_document["steps"],
            results=saved,
            result_path=destination,
            reference_path=REF_DIR / destination.relative_to(RESULTS_DIR),
            inherited_providers=inherited_providers,
            providers=KNOWN_LM_TYPES,
        )
        verdicts = await asyncio.gather(
            *(Validator.create(name).validate(context) for name in selected)
        )
        output["validators"] = dict(zip(selected, verdicts))
        persist()

    async def record(entry: dict[str, Any]) -> None:
        nonlocal output, scopes, destination, current_document, current_test, inherited_providers
        if entry["command"] == "INCLUDE":
            included = Path(entry["result"])
            child_destination = _results_path(included, ".yaml", input_root)
            if child_destination.resolve() == destination.resolve():
                raise ValueError(f"Include output collides with parent output: {child_destination}")
            _print_test_status(f"Running test: {test_label(included)}")
            scopes[-1].setdefault("includes", []).append({
                "test": Path(os.path.relpath(included, input_root)).as_posix(),
                "results_file": str(child_destination), "status": "running",
                "validators": {
                    name: Validator.create(name).pending()
                    for name in entry["document"].get("validators", [])
                },
            })
            persist()
            contexts.append((output, scopes, destination, current_test))
            validation_contexts.append((current_document, inherited_providers))
            current_document = entry["document"]
            current_test = included
            inherited_providers = list(providers)
            output, destination = {}, child_destination
            scopes = [output]
        elif entry["command"] == "END_INCLUDE":
            persist()
            _print_test_status(f"Validating test: {test_label(current_test)}")
            if entry["result"]["status"] == "passed":
                await validate_result()
            elif current_document.get("validators"):
                output["validators"] = {
                    name: Validator.create(name).skipped("Test execution failed")
                    for name in current_document["validators"]
                }
                persist()
            persist(final=True)
            child_failed = _has_failed_includes(output)
            verdicts = output.get("validators", {})
            child_output = output
            child_test = current_test
            output, scopes, destination, current_test = contexts.pop()
            current_document, inherited_providers = validation_contexts.pop()
            summary = scopes[-1]["includes"][-1]
            summary.update(entry["result"])
            summary["validators"] = verdicts
            if any(
                any(name in plan.get("validators", [])
                    for name in ("validate-sessions", "validate-streaming"))
                for plan in [current_document, *(plan for plan, _ in validation_contexts)]
            ):
                summary["session_results"] = child_output
            if summary["status"] == "passed":
                if child_failed:
                    summary["subtests_ref_failed"] = True
            status = "failed" if _has_failed_includes({"includes": [summary]}) else "passed"
            _print_test_status(f"Test completed: {test_label(child_test)} ({status})")
        elif entry["command"] == "CREATE_SESSION":
            providers.append(entry["provider"])
            current: dict[str, Any] = {}
            scopes[-1][entry["session"]] = current
            scopes.append(current)
        elif entry["command"] == "DESTROY_SESSION":
            providers.pop()
            scopes.pop()
        else:
            if entry["command"] == "POST_QUERY":
                errors = [event for event in entry["result"] if event.get("type") == "error"]
                if errors:
                    raise RuntimeError(f"Provider error: {errors!r}")
                value: Any = {
                    "ask": entry["query"],
                    "reply": "".join(
                        event["content"] for event in entry["result"] if event.get("type") == "text"
                    ),
                }
                if any(
                    "validate-streaming" in plan.get("validators", [])
                    for plan in [current_document, *(plan for plan, _ in validation_contexts)]
                ):
                    value["stream_data"] = has_stream_data(entry["result"])
            elif entry["command"] == "SUMMARIZE":
                errors = [event for event in entry["result"] if event.get("type") == "error"]
                if errors:
                    raise RuntimeError(f"Provider error: {errors!r}")
                summary_text = "".join(
                    event["content"] for event in entry["result"] if event.get("type") == "text"
                ).strip()
                if not summary_text:
                    raise RuntimeError("Summarize returned no text")
                value = {"summary": summary_text}
            else:
                value = [{session["lm_type"]: session["session_id"]} for session in entry["result"]]
            scopes[-1][entry["save_as"]] = value
        persist()

    try:
        await _run_grouped_steps(
            {"steps": document["steps"]}, lambda *_args, **_kwargs: "", on_record=record,
        )
        _print_test_status(f"Validating test: {test_label(source)}")
        await validate_result()
        completed = True
    finally:
        persist(final=True)
        status = "passed" if completed and not _has_failed_includes(output) else "failed"
        _print_test_status(f"Test completed: {test_label(source)} ({status})")
    print(_dump_results(output), end="", flush=True)
    return output


async def run_test_file(path: str | Path) -> list[dict[str, Any]] | dict[str, Any]:
    """Run YAML session blocks or legacy JSON tests, closing owned sessions."""
    path = Path(path)
    if path.suffix.lower() in {".yaml", ".yml"}:
        return await _run_yaml_file(path)
    commands = json.loads(_strip_json_comments(path.read_text(encoding="utf-8")))
    has_dumped = False

    def dump(function: Callable[..., str], data: Any, *, step_id: int | None = None) -> str:
        nonlocal has_dumped
        destination = function(
            data, _results_path(path, ".json"), append=has_dumped, step_id=step_id
        )
        has_dumped = True
        return destination

    if isinstance(commands, dict):
        return await _run_grouped_steps(commands, dump)
    if not isinstance(commands, list) or not all(isinstance(item, str) for item in commands):
        raise ValueError("TEST.json must contain a steps object or an array of command strings")

    functions: dict[str, Callable[..., Any]] = {
        "CREATE_SESSION": create_session,
        "DESTROY_SESSION": destroy_session,
        "ACTIVE_SESSIONS": active_sessions,
        "POST_QUERY": post_query,
        "DUMP_REPLY": lambda reply: dump(dump_reply, reply),
        "DUMP_ACTIVE_SESSIONS": lambda sessions: dump(dump_active_sessions, sessions),
    }
    variables: dict[str, Any] = {}
    results: list[dict[str, Any]] = []
    owned_sessions: set[str] = set()

    def resolve(node: ast.expr) -> Any:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name) and node.id in variables:
            return variables[node.id]
        raise ValueError("Arguments must be strings or previously assigned variables")

    try:
        for step, command in enumerate(commands, start=1):
            if command.lstrip().startswith("#") and all(
                not line.strip() or line.lstrip().startswith("#")
                for line in command.splitlines()
            ):
                continue
            try:
                target, name, args, keywords = _parse_test_command(command)
                if name not in functions:
                    raise ValueError(f"Unknown command: {name}")
                if target in functions:
                    raise ValueError("Variable names cannot replace command names")
                if any(keyword.arg is None for keyword in keywords):
                    raise ValueError("Keyword unpacking is not supported")
                keyword_names = [keyword.arg for keyword in keywords]
                if len(keyword_names) != len(set(keyword_names)):
                    raise ValueError("Duplicate keyword arguments")
                function = functions[name]
                positional = [resolve(arg) for arg in args]
                named = {keyword.arg: resolve(keyword.value) for keyword in keywords if keyword.arg is not None}
                if name not in {"DUMP_REPLY", "DUMP_ACTIVE_SESSIONS"}:
                    if any(not isinstance(value, str) for value in [*positional, *named.values()]):
                        raise ValueError("Session commands require string arguments")
                inspect.signature(function).bind(*positional, **named)
                result = function(*positional, **named)
                if inspect.isawaitable(result):
                    result = await result
                if name == "CREATE_SESSION":
                    owned_sessions.add(result)
                elif name == "DESTROY_SESSION":
                    session_id = positional[0] if positional else named["session_id"]
                    owned_sessions.discard(session_id)
                if target is not None:
                    variables[target] = result
                record = {"step": step, "command": command, "result": result}
                results.append(record)
                print(json.dumps(record), flush=True)
            except Exception as exc:
                raise RuntimeError(f"TEST.json step {step} ({command!r}) failed: {exc}") from exc
    finally:
        for session_id in sorted(owned_sessions):
            await destroy_session(session_id)
    return results


def run() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", required=True, type=Path, metavar="TEST.yaml", help="Run YAML or JSON session tests")
    args = parser.parse_args()
    result = asyncio.run(run_test_file(args.test))
    if _has_failed_includes(result):
        parser.exit(1, "Test completed with failed validators or included tests; see results.\n")


if __name__ == "__main__":
    run()
