"""Post-run validators for saved YAML test results.

Available validators (declare in a test with ``- validators: [...]``):

    validate-sessions    SessionsValidator
        Checks saved ``sessions`` snapshots against the test's session nesting:
        provider/count, duplicate IDs, parent continuity, closed children, and
        ID reuse across independent blocks. Verdict: ``passed`` / ``failed``.

    validate-streaming   StreamingValidator
        Requires every question (including nested sessions and includes) to
        have recorded non-empty text, reasoning, or tool stream data.
        Verdict: ``passed`` / ``failed``.

    validate-text        TextValidator
        Exact comparison of the results file with its ``REF/`` counterpart,
        ignoring only generated ``cli-*`` session IDs. No LLM.
        Status: ``match`` / ``mismatch`` / ``missing`` / ``error``.

    validate-text-llm    TextLlmValidator
        Asks the LLM judge whether the whole results file is semantically
        equivalent to its ``REF/`` counterpart.
        Status: ``match`` / ``mismatch`` / ``not_run`` / ``error``.

    validate-summary     SummaryValidator
        Asks the LLM judge to compare only the ``summarize`` step outputs with
        the matching summaries in the ``REF/`` file.
        Status: ``match`` / ``mismatch`` / ``not_run`` / ``error``.

Only ``passed`` and ``match`` count as success.

Every validator subclasses :class:`Validator`, sets a unique ``name`` (the tag
listed under a test's ``validators``), and implements ``check``. The base
class's ``validate`` runs ``check`` and turns expected failures into a
verdict, so the engine drives every validator the same way::

    Validator
    ├── SessionsValidator          validate-sessions
    ├── StreamingValidator         validate-streaming
    └── ReferenceValidator         (compares with the matching REF/ file)
        ├── TextValidator          validate-text
        └── JudgeValidator         (asks an LLM judge)
            ├── TextLlmValidator   validate-text-llm
            └── SummaryValidator   validate-summary

Judge validators default to the GitHub Copilot judge in
``compilot_semantic_judge``. It is imported lazily because that module drives
sessions through ``testing_engine``, which imports this module.
"""

import asyncio
import inspect
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, ClassVar

import yaml


@dataclass(frozen=True)
class ValidationContext:
    """Everything a validator may inspect for one finished test."""

    steps: list[dict[str, Any]]
    results: Any
    result_path: Path
    reference_path: Path
    inherited_providers: list[str] = field(default_factory=list)
    providers: Collection[str] = ()


class Validator(ABC):
    """Base class: subclasses set ``name`` and implement ``check``."""

    name: ClassVar[str] = ""
    _registry: ClassVar[dict[str, type["Validator"]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        name = cls.__dict__.get("name")
        if name:
            if name in Validator._registry:
                raise TypeError(f"Duplicate validator name: {name}")
            Validator._registry[name] = cls

    @staticmethod
    def names() -> list[str]:
        return sorted(Validator._registry)

    @staticmethod
    def create(name: str) -> "Validator":
        try:
            return Validator._registry[name]()
        except KeyError:
            raise ValueError(f"Unknown validator: {name}") from None

    async def validate(self, context: ValidationContext) -> Any:
        """Run ``check`` (sync checks in a worker thread) and return the recorded verdict."""
        try:
            if inspect.iscoroutinefunction(self.check):
                verdict = await self.check(context)
            else:
                verdict = await asyncio.to_thread(self.check, context)
        except (ValueError, OSError, yaml.YAMLError) as exc:
            label = self.name or type(self).__name__
            print(f"{context.result_path}: {label} failed: {exc}", file=sys.stderr)
            return self.failed(str(exc))
        return self.report(context, verdict)

    @abstractmethod
    def check(self, context: ValidationContext) -> Any:
        """Return a verdict, or raise ``ValueError`` for a validation failure."""

    def report(self, context: ValidationContext, verdict: Any) -> Any:
        """Convert ``check``'s verdict into the value recorded in results."""
        return verdict

    def pending(self) -> Any:
        """Placeholder recorded while the test is still running."""
        return "pending"

    def failed(self, reason: str) -> Any:
        """Verdict when ``check`` raised."""
        return "failed"

    def skipped(self, reason: str) -> Any:
        """Verdict when the test's execution failed, so ``check`` never ran."""
        return "failed"


class SessionsValidator(Validator):
    """Check saved session snapshots against the test steps without live agents.

    Session identities are inferred across snapshots, not from their ordering.
    Unsampled blocks are reported as unverified; snapshots cannot prove external
    process termination or lifecycle transitions that were never recorded.
    """

    name = "validate-sessions"

    def report(self, context: ValidationContext, verdict: dict[str, Any]) -> str:
        if verdict["unverified_sessions"]:
            print(
                f"{context.result_path}: {self.name}: unverified sessions: "
                f"{verdict['unverified_sessions']!r}",
                file=sys.stderr,
            )
        return verdict["status"]

    def check(self, context: ValidationContext) -> dict[str, Any]:
        steps, results = context.steps, context.results
        inherited_providers = context.inherited_providers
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


class StreamingValidator(Validator):
    """Require saved evidence of non-empty stream data for every question."""

    name = "validate-streaming"

    def check(self, context: ValidationContext) -> str:
        steps, results = context.steps, context.results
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


class ReferenceValidator(Validator):
    """Compares saved results with the matching approved file in ``REF/``.

    Reference verdicts are mappings with a ``status`` key.
    """

    def pending(self) -> dict[str, str]:
        return {"status": "pending"}

    def failed(self, reason: str) -> dict[str, str]:
        return {"status": "error", "error": reason}

    def skipped(self, reason: str) -> dict[str, str]:
        return {"status": "not_run", "reason": reason}


class TextValidator(ReferenceValidator):
    """Exactly compare saved results with a reference, ignoring generated session IDs.

    Statuses: ``match``, ``mismatch``, ``missing`` (no reference), or ``error``
    (unreadable/invalid YAML). Only ``match`` passes.
    """

    name = "validate-text"

    def check(self, context: ValidationContext) -> dict[str, str]:
        verdict = {"ref_file": str(context.reference_path)}
        if not context.reference_path.exists():
            return {"status": "missing", **verdict}
        try:
            actual = yaml.safe_load(context.result_path.read_text(encoding="utf-8"))
            expected = yaml.safe_load(context.reference_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            return {"status": "error", **verdict, "error": str(exc)}
        providers = context.providers
        matches = self._normalized(actual, providers) == self._normalized(expected, providers)
        return {"status": "match" if matches else "mismatch", **verdict}

    @classmethod
    def _normalized(cls, value: Any, providers: Collection[str]) -> Any:
        """Mask generated ``cli-*`` session IDs; all other content is compared exactly."""
        if isinstance(value, list):
            return [cls._normalized(item, providers) for item in value]
        if isinstance(value, dict):
            return {
                key: (
                    "<session-id>"
                    if (key == "session_id" or key in providers)
                    and isinstance(item, str) and item.startswith("cli-")
                    else cls._normalized(item, providers)
                )
                for key, item in value.items()
            }
        return value


class JudgeValidator(ReferenceValidator):
    """Asks an LLM judge for a Verdict/Summary/Differences response.

    ``judge`` overrides the default ``compilot_semantic_judge.<judge_name>``.
    """

    judge_name: ClassVar[str]

    def __init__(self, judge: Callable[..., Awaitable[str]] | None = None) -> None:
        self.judge = judge

    def _base_verdict(self, context: ValidationContext) -> dict[str, Any]:
        return {
            "status": "not_run", "model": "github_copilot",
            "ref_file": str(context.reference_path),
        }

    async def _ask(self, comparison: dict[str, Any], *args: Any) -> dict[str, Any]:
        judge = self.judge
        if judge is None:
            from . import compilot_semantic_judge

            judge = getattr(compilot_semantic_judge, self.judge_name)
        try:
            response = await judge(*args)
        except Exception as exc:
            return {**comparison, "status": "error", "error": f"{type(exc).__name__}: {exc}"}
        return {**comparison, **self.parse_verdict(response)}

    @staticmethod
    def parse_verdict(response: str) -> dict[str, Any]:
        """Parse a judge's Verdict/Summary/Differences response."""
        verdict = re.search(
            r"(?im)^\s*Verdict\s*:\s*(equivalent|not equivalent|uncertain)\b",
            response,
        )
        if verdict is None:
            return {
                "status": "error",
                "error": "GitHub Copilot response did not contain a recognized Verdict line.",
                "response": response,
            }
        verdict_value = verdict.group(1).lower()
        summary_match = re.search(
            r"(?ims)^\s*Summary\s*:\s*(.*?)(?=^\s*Differences\s*:|\Z)",
            response,
        )
        differences_match = re.search(r"(?ims)^\s*Differences\s*:\s*(.*)\Z", response)
        differences_text = differences_match.group(1).strip() if differences_match else ""
        differences = (
            []
            if not differences_text or differences_text.lower() == "none"
            else [
                line.strip().lstrip("-* ").strip()
                for line in differences_text.splitlines()
                if line.strip()
            ]
        )
        return {
            "status": "match" if verdict_value == "equivalent" else "mismatch",
            "verdict": verdict_value,
            "reason": summary_match.group(1).strip() if summary_match else response,
            "differences": differences,
            "response": response,
        }


class TextLlmValidator(JudgeValidator):
    """Ask the judge whether whole result files show equivalent behavior."""

    name = "validate-text-llm"
    judge_name = "compare_files"

    async def check(self, context: ValidationContext) -> dict[str, Any]:
        comparison = self._base_verdict(context)
        if not context.reference_path.exists():
            return {**comparison, "reason": "Reference file is missing"}
        try:
            yaml.safe_load(context.reference_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            return {**comparison, "reason": f"Reference file is unreadable or invalid: {exc}"}
        return await self._ask(comparison, context.reference_path, context.result_path)


class SummaryValidator(JudgeValidator):
    """Judge only the conversation summaries against the reference's summaries.

    The judge receives ``{path: {"reference": ..., "actual": ...}}`` pairs.
    """

    name = "validate-summary"
    judge_name = "compare_summaries"

    async def check(self, context: ValidationContext) -> dict[str, Any]:
        def collect(results: Any) -> dict[str, str]:
            # Map ``session.label`` paths to summary texts in this file's own sessions;
            # included tests' summaries are validated by those tests themselves.
            found: dict[str, str] = {}

            def walk(scope: Any, prefix: str) -> None:
                if not isinstance(scope, dict):
                    return
                for key, value in scope.items():
                    if key in {"includes", "summary", "validators"} or not isinstance(value, dict):
                        continue
                    path = f"{prefix}{key}"
                    if set(value) == {"summary"} and isinstance(value["summary"], str):
                        found[path] = value["summary"]
                    elif "ask" not in value:
                        walk(value, f"{path}.")

            walk(results, "")
            return found

        comparison = self._base_verdict(context)
        try:
            actual = collect(
                yaml.safe_load(context.result_path.read_text(encoding="utf-8"))
            )
        except (OSError, yaml.YAMLError) as exc:
            return {**comparison, "status": "error", "error": f"Unreadable results: {exc}"}
        if not actual:
            return {**comparison, "status": "error", "error": "No summaries recorded in results"}
        if not context.reference_path.exists():
            return {**comparison, "reason": "Reference file is missing"}
        try:
            expected = collect(
                yaml.safe_load(context.reference_path.read_text(encoding="utf-8"))
            )
        except (OSError, yaml.YAMLError) as exc:
            return {**comparison, "status": "error", "error": f"Unreadable reference: {exc}"}
        comparison["compared"] = sorted(actual)
        missing = sorted(expected.keys() - actual.keys())
        extra = sorted(actual.keys() - expected.keys())
        if missing or extra:
            return {
                **comparison,
                "status": "mismatch",
                "reason": "Summary labels differ from the reference",
                "differences": [f"{path}: missing from results" for path in missing]
                + [f"{path}: not in reference" for path in extra],
            }
        pairs = {
            path: {"reference": expected[path], "actual": actual[path]} for path in sorted(actual)
        }
        return await self._ask(comparison, pairs)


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
