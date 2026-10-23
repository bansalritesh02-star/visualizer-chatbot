"""Post-run validators for saved YAML test results."""

from pathlib import Path
from typing import Any

import yaml


def has_stream_data(events: list[dict[str, Any]]) -> bool:
    """Ignore empty payloads and lifecycle/identifier-only events."""
    def nonempty(value: Any) -> bool:
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, dict):
            return any(nonempty(item) for item in value.values())
        if isinstance(value, list):
            return any(nonempty(item) for item in value)
        return value is not None

    return any(
        event.get("type") in {"text", "reasoning", "tool_call", "tool_result"}
        and any(nonempty(event[key]) for key in ("content", "name", "arguments", "result")
                if key in event)
        for event in events
    )


def validate_streaming(steps: list[dict[str, Any]], results: dict[str, Any]) -> str:
    """Require saved evidence of non-empty stream data for every question."""
    checked = 0

    def walk(commands: list[dict[str, Any]], scope: Any, location: str) -> None:
        nonlocal checked
        if not isinstance(scope, dict):
            raise ValueError(f"{location}: missing result mapping")
        include_index = 0
        for step in commands:
            if "session" in step:
                name = step["session"]
                walk(step["steps"], scope.get(name), f"{location}.{name}")
            elif "include" in step:
                includes = scope.get("includes", [])
                if include_index >= len(includes):
                    raise ValueError(f"{location}: missing included results")
                included = includes[include_index]
                include_index += 1
                if included.get("status") != "passed":
                    raise ValueError(f"{location}: included test did not complete")
                child = included.get("session_results")
                if child is None:
                    child = yaml.safe_load(
                        Path(included["results_file"]).read_text(encoding="utf-8")
                    )
                walk(step["steps"], child, f"{location}.include[{include_index}]")
            elif "query" in step:
                label = step["save_as"]
                query = scope.get(label)
                if not isinstance(query, dict) or query.get("stream_data") is not True:
                    raise ValueError(f"{location}.{label}: no non-empty stream data recorded")
                checked += 1

    walk(steps, results, "results")
    if not checked:
        raise ValueError("No questions recorded; streaming validation requires at least one question")
    return "passed"


def validate_sessions(
    steps: list[dict[str, Any]],
    results: dict[str, Any],
    *,
    inherited_providers: list[str] | None = None,
) -> dict[str, Any]:
    """Check saved snapshots against normalized test steps without live agents.

    Session identities are inferred across snapshots, not from their ordering.
    Unsampled blocks are reported as unverified; snapshots cannot prove external
    process termination or lifecycle transitions that were never recorded.
    """
    providers = list(inherited_providers or [])
    names = [f"inherited[{index}]" for index in range(len(providers))]
    snapshots: list[tuple[str, tuple[int, ...], set[tuple[str, str]]]] = []

    def walk(
        commands: list[dict[str, Any]], scope: dict[str, Any],
        active: tuple[int, ...], location: str,
    ) -> None:
        if not isinstance(scope, dict):
            raise ValueError(f"{location}: expected a result mapping")
        include_index = 0
        for step in commands:
            if "session" in step:
                name = step["session"]
                here = f"{location}.{name}"
                token = len(providers)
                providers.append(step["provider"])
                names.append(here)
                if name not in scope:
                    raise ValueError(f"{here}: missing session results")
                walk(step["steps"], scope[name], (*active, token), here)
            elif "include" in step:
                includes = scope.get("includes", [])
                if include_index >= len(includes):
                    raise ValueError(f"{location}: missing included results")
                included = includes[include_index]
                include_index += 1
                if included["status"] != "passed":
                    raise ValueError(f"{location}: included test did not complete")
                if "session_results" in included:
                    child = included["session_results"]
                else:
                    child = yaml.safe_load(
                        Path(included["results_file"]).read_text(encoding="utf-8")
                    )
                walk(step["steps"], child, active, f"{location}.include[{include_index}]")
            elif "active_sessions" in step:
                label = step["save_as"]
                here = f"{location}.{label}"
                snapshot = scope.get(label)
                if not isinstance(snapshot, list):
                    raise ValueError(f"{here}: missing or invalid session snapshot")
                pairs: set[tuple[str, str]] = set()
                ids: set[str] = set()
                for item in snapshot:
                    if not isinstance(item, dict) or len(item) != 1:
                        raise ValueError(f"{here}: invalid session entry {item!r}")
                    provider, session_id = next(iter(item.items()))
                    if (
                        not isinstance(provider, str) or not provider.strip()
                        or not isinstance(session_id, str) or not session_id.strip()
                    ):
                        raise ValueError(f"{here}: provider and session ID must be non-empty strings")
                    if session_id in ids:
                        raise ValueError(f"{here}: duplicate session ID {session_id!r}")
                    ids.add(session_id)
                    pairs.add((provider, session_id))
                if len(pairs) != len(active):
                    raise ValueError(
                        f"{here}: expected {len(active)} active sessions, found {len(pairs)}"
                    )
                snapshots.append((here, active, pairs))

    walk(steps, results, tuple(range(len(providers))), "results")
    if not snapshots:
        raise ValueError("No session snapshots recorded; add sessions steps to validate lifecycle")

    observed = set().union(*(pairs for _, _, pairs in snapshots))
    candidates: dict[int, set[tuple[str, str]]] = {}
    unverified = []
    for token, provider in enumerate(providers):
        if not any(token in active for _, active, _ in snapshots):
            unverified.append(names[token])
            continue
        possible = {pair for pair in observed if pair[0] == provider}
        for _, active, pairs in snapshots:
            if token in active:
                possible &= pairs
            else:
                possible -= pairs
        if not possible:
            raise ValueError(f"{names[token]}: session identity/provider is inconsistent across snapshots")
        candidates[token] = possible

    assigned: dict[tuple[str, str], int] = {}

    def match(token: int, visited: set[tuple[str, str]]) -> bool:
        for pair in sorted(candidates[token]):
            if pair in visited:
                continue
            visited.add(pair)
            if pair not in assigned or match(assigned[pair], visited):
                assigned[pair] = token
                return True
        return False

    for token in candidates:
        if not match(token, set()):
            raise ValueError(f"{names[token]}: session ID reused across independent session blocks")
    if len({session_id for _, session_id in assigned}) != len(assigned):
        raise ValueError("Session ID reused across providers")
    return {
        "status": "passed",
        "snapshots_checked": len(snapshots),
        "unverified_sessions": unverified,
    }
