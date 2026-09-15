"""Atomic Reasoning: a sequential, anti-hallucination analysis harness.

The methodology is four ordered steps. Downstream prompts and the Reason tool
must keep this order and must not invent fields that were not observed in the
supplied input.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import parse_qsl, urlparse

ATOMIC_STEPS: Tuple[str, ...] = (
    "deconstruct",
    "contextualize",
    "hypothesize",
    "formulate",
)

REPORT_HEADINGS: Mapping[str, str] = {
    "deconstruct": "Deconstruct",
    "contextualize": "Contextualize",
    "hypothesize": "Hypothesize",
    "formulate": "Formulate",
}

HTTP_METHODS = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"}
)
_REQUEST_LINE = re.compile(
    r"^(?P<method>[A-Za-z]+)\s+(?P<target>\S+)(?:\s+(?P<version>HTTP/\d(?:\.\d)?))?\s*$"
)
_HEADER_LINE = re.compile(r"^(?P<name>[!#$%&'*+\-.^_`|~0-9A-Za-z]+):\s*(?P<value>.*)$")
_SECRET_HEADER_NAMES = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "api-key",
        "x-auth-token",
    }
)
_SECRET_JSON_KEYS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "apikey",
        "authorization",
        "private_key",
        "client_secret",
    }
)


@dataclass(frozen=True)
class AtomicComponents:
    """Inventory of facts extracted from user-supplied input.

    Unknown backend behavior is left unset. Callers must not fill gaps with
    guessed frameworks, routes, or keys.
    """

    kind: str
    method: Optional[str] = None
    path: Optional[str] = None
    query_keys: Tuple[str, ...] = ()
    query_params: Mapping[str, str] = field(default_factory=dict)
    header_names: Tuple[str, ...] = ()
    headers: Mapping[str, str] = field(default_factory=dict)
    json_keys: Tuple[str, ...] = ()
    json_types: Mapping[str, str] = field(default_factory=dict)
    body_present: bool = False
    notes: Tuple[str, ...] = ()
    raw_excerpt: str = ""

    def to_prompt_block(self) -> str:
        """Render observed facts for an LLM prompt without inventing fields."""
        lines = [
            "## Observed input",
            f"Kind: {self.kind}",
            "Use only this inventory. If a field is absent, treat it as unknown.",
            "Do not invent parameters, endpoints, headers, keys, or frameworks.",
        ]
        if self.method:
            lines.append(f"Method: {self.method}")
        if self.path:
            lines.append(f"Path: {self.path}")
        if self.query_keys:
            lines.append("Query keys: " + ", ".join(self.query_keys))
        if self.header_names:
            lines.append("Header names: " + ", ".join(self.header_names))
        if self.json_keys:
            lines.append("JSON keys: " + ", ".join(self.json_keys))
            type_bits = [
                f"{key}={self.json_types[key]}"
                for key in self.json_keys
                if key in self.json_types
            ]
            if type_bits:
                lines.append("JSON value types: " + ", ".join(type_bits))
        lines.append(f"Body present: {'yes' if self.body_present else 'no'}")
        if self.notes:
            lines.extend(self.notes)
        if self.kind == "text" and self.raw_excerpt:
            excerpt = self.raw_excerpt
            if len(excerpt) > 4000:
                excerpt = excerpt[:4000] + "\n[truncated]"
            lines.append("Text:")
            lines.append(excerpt)
        return "\n".join(lines)


def deconstruct_input(raw: Optional[str]) -> AtomicComponents:
    """Break input into atomic components. Never invent missing pieces."""
    if raw is None:
        return AtomicComponents(kind="empty", notes=("No input was provided.",))

    text = _normalize_newlines(raw).strip()
    if not text:
        return AtomicComponents(kind="empty", notes=("No input was provided.",))

    http = _try_parse_http(text)
    if http is not None:
        return http

    json_components = _try_parse_json(text)
    if json_components is not None:
        return json_components

    return AtomicComponents(kind="text", raw_excerpt=text)


def has_required_report_sections(report: str) -> bool:
    """Return True when a markdown report contains all four Atomic steps."""
    found = {step: False for step in ATOMIC_STEPS}
    for line in _normalize_newlines(report).split("\n"):
        heading = line.strip().lstrip("#").strip().lower()
        for step, title in REPORT_HEADINGS.items():
            if heading == title.lower() or heading.startswith(f"{step}:"):
                found[step] = True
    return all(found.values())


def _normalize_newlines(raw: str) -> str:
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def _try_parse_http(text: str) -> Optional[AtomicComponents]:
    lines = text.split("\n")
    if not lines:
        return None

    match = _REQUEST_LINE.match(lines[0].strip())
    if not match:
        return None

    method = match.group("method").upper()
    if method not in HTTP_METHODS:
        return None

    target = match.group("target")
    parsed = urlparse(target)
    path = parsed.path or target.split("?", 1)[0]
    query_pairs = tuple(parse_qsl(parsed.query, keep_blank_values=True))
    query_params = {key: value for key, value in query_pairs}
    query_keys = tuple(dict.fromkeys(key for key, _ in query_pairs))

    header_end = len(lines)
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "":
            header_end = index
            break

    headers: Dict[str, str] = {}
    header_names: List[str] = []
    notes: List[str] = []
    for line in lines[1:header_end]:
        if not line.strip():
            continue
        header_match = _HEADER_LINE.match(line)
        if not header_match:
            notes.append("A malformed header line was ignored; it was not guessed.")
            continue
        name = header_match.group("name")
        value = header_match.group("value").strip()
        header_names.append(name)
        headers[name] = (
            "[redacted]" if name.lower() in _SECRET_HEADER_NAMES else value
        )

    body_lines = lines[header_end + 1 :] if header_end < len(lines) else []
    body = "\n".join(body_lines).strip()
    json_keys: Tuple[str, ...] = ()
    json_types: Dict[str, str] = {}
    if body:
        parsed_json = _parse_json_object(body)
        if parsed_json is not None:
            json_keys, json_types = parsed_json
            notes.extend(_secret_json_notes(json_keys))
        else:
            notes.append("Request body was present but was not valid JSON.")

    return AtomicComponents(
        kind="http",
        method=method,
        path=path,
        query_keys=query_keys,
        query_params=query_params,
        header_names=tuple(header_names),
        headers=headers,
        json_keys=json_keys,
        json_types=json_types,
        body_present=bool(body),
        notes=tuple(notes),
    )


def _try_parse_json(text: str) -> Optional[AtomicComponents]:
    stripped = text.lstrip()
    if not stripped or stripped[0] not in "{[":
        return None
    parsed = _parse_json_object(text)
    if parsed is None:
        return None
    json_keys, json_types = parsed
    return AtomicComponents(
        kind="json",
        json_keys=json_keys,
        json_types=json_types,
        body_present=True,
        notes=_secret_json_notes(json_keys),
    )


def _secret_json_notes(json_keys: Sequence[str]) -> Tuple[str, ...]:
    secret_names = [
        key
        for key in json_keys
        if key.split(".")[-1].split("[]")[0].lower() in _SECRET_JSON_KEYS
    ]
    if not secret_names:
        return ()
    return (
        "Secret-looking JSON keys observed by name only: "
        + ", ".join(secret_names)
        + ". Do not repeat their values in the report.",
    )


def _parse_json_object(text: str) -> Optional[Tuple[Tuple[str, ...], Dict[str, str]]]:
    try:
        data = json.loads(text)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, (dict, list)):
        return None
    keys, types = _json_key_inventory(data)
    return keys, types


def _json_key_inventory(
    data: Any, prefix: str = "", depth: int = 0, max_depth: int = 3
) -> Tuple[Tuple[str, ...], Dict[str, str]]:
    keys: List[str] = []
    types: Dict[str, str] = {}

    if isinstance(data, dict):
        for key, value in data.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            keys.append(path)
            types[path] = _json_type_name(value)
            if depth < max_depth:
                nested_keys, nested_types = _json_key_inventory(
                    value, path, depth + 1, max_depth
                )
                keys.extend(nested_keys)
                types.update(nested_types)
    elif isinstance(data, list) and data and depth < max_depth:
        path = f"{prefix}[]" if prefix else "[]"
        types[path] = _json_type_name(data[0])
        nested_keys, nested_types = _json_key_inventory(
            data[0], path, depth + 1, max_depth
        )
        keys.extend(nested_keys)
        types.update(nested_types)

    return tuple(dict.fromkeys(keys)), types


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def observed_input_for_task(task: str, input_str: str) -> str:
    """Deconstruct task plus tool argument into a single observed-input block."""
    sources: Sequence[Tuple[str, str]] = (
        ("task", task or ""),
        ("argument", input_str or ""),
    )
    blocks: List[str] = []
    seen: set[str] = set()
    for label, raw in sources:
        text = (raw or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        components = deconstruct_input(text)
        blocks.append(f"### Source: {label}\n{components.to_prompt_block()}")
    if not blocks:
        return AtomicComponents(
            kind="empty", notes=("No input was provided.",)
        ).to_prompt_block()
    return "\n\n".join(blocks)
