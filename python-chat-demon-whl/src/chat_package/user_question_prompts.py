"""Helpers to surface clarifying questions via the AskUserQuestion MCQ UI.

Claude uses ``AskUserQuestion``; Copilot ``ask_user`` / elicitation and Codex
MCP elicitation are mapped into the same ``kind: ask_user_question`` payload
so the front-end can collect structured answers instead of Deny/Allow.
"""

from __future__ import annotations

from typing import Any


def questions_from_choices(
    question: str,
    choices: list[str] | None,
) -> list[dict[str, Any]]:
    """Build a single MCQ item from a free-text question + choice labels."""
    labels = [str(c) for c in (choices or []) if str(c).strip()]
    return [
        {
            "question": question.strip() or "Please choose an option",
            "options": [{"label": label} for label in labels],
        }
    ]


def questions_from_elicitation_schema(
    message: str,
    schema: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], dict[str, str]] | None:
    """Convert an MCP elicitation JSON Schema into MCQ questions when possible.

    Returns ``(questions, field_by_question)`` when every property is an enum
    (or boolean). Returns ``None`` when the schema needs free-form input that
    the MCQ UI cannot collect.
    """
    if not isinstance(schema, dict):
        return None
    properties = schema.get("properties")
    if not isinstance(properties, dict) or not properties:
        return None

    questions: list[dict[str, Any]] = []
    field_by_question: dict[str, str] = {}
    used_labels: set[str] = set()

    for field_name, raw_field in properties.items():
        if not isinstance(raw_field, dict):
            return None
        field = raw_field
        field_type = field.get("type")
        enum_vals = field.get("enum")
        multi = False

        if field_type == "array":
            items = field.get("items")
            if not isinstance(items, dict) or not items.get("enum"):
                return None
            enum_vals = items.get("enum")
            multi = True
        elif field_type == "boolean" and not enum_vals:
            enum_vals = [True, False]
        elif not enum_vals:
            return None

        labels = []
        for value in enum_vals:
            if isinstance(value, bool):
                labels.append("Yes" if value else "No")
            else:
                labels.append(str(value))

        q_text = str(
            field.get("title")
            or field.get("description")
            or message
            or field_name
        ).strip()
        if not q_text:
            q_text = str(field_name)
        if q_text in used_labels:
            q_text = f"{q_text} ({field_name})"
        used_labels.add(q_text)

        item: dict[str, Any] = {
            "question": q_text,
            "options": [{"label": label} for label in labels],
        }
        if multi:
            item["multiSelect"] = True
        if q_text != field_name:
            item["header"] = str(field_name)
        questions.append(item)
        field_by_question[q_text] = str(field_name)

    if not questions:
        return None
    return questions, field_by_question


def elicitation_content_from_answers(
    field_by_question: dict[str, str],
    answers: dict[str, Any] | None,
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Map UI answers (keyed by question text) back to elicitation field content."""
    answers = answers if isinstance(answers, dict) else {}
    properties = (
        schema.get("properties")
        if isinstance(schema, dict) and isinstance(schema.get("properties"), dict)
        else {}
    )
    content: dict[str, Any] = {}
    for question, field_name in field_by_question.items():
        if question not in answers:
            continue
        value = answers[question]
        field = properties.get(field_name) if isinstance(properties, dict) else None
        field_type = field.get("type") if isinstance(field, dict) else None
        if field_type == "boolean":
            if isinstance(value, list):
                value = value[0] if value else ""
            text = str(value).strip().lower()
            content[field_name] = text in {"yes", "true", "1"}
        elif field_type == "array":
            if isinstance(value, list):
                content[field_name] = [str(v) for v in value]
            elif value is None or value == "":
                content[field_name] = []
            else:
                content[field_name] = [str(value)]
        else:
            if isinstance(value, list):
                content[field_name] = str(value[0]) if value else ""
            else:
                content[field_name] = str(value)
    return content


def first_answer_text(answers: dict[str, Any] | None, question: str) -> str:
    """Pick the first selected label for a single-question Copilot ask_user."""
    if not isinstance(answers, dict):
        return ""
    value = answers.get(question)
    if isinstance(value, list):
        return str(value[0]) if value else ""
    if value is None:
        return ""
    return str(value)
