"""Load and schema-check a target skill's eval pack.

The pack is the one file a human signs off on, so a malformed pack is refused
with the offending case named rather than half-run.
"""

import json
from pathlib import Path, PurePosixPath, PureWindowsPath

from . import SkillEvalError

SCOPES = ("all", "outputs")
ASSERTION_GROUPS = ("must_include", "must_not_include")


class EvalPackError(SkillEvalError):
    """The pack is missing, unparseable, or does not match the schema."""


def pack_path(skill_path: Path) -> Path:
    return skill_path / "evals" / "evals.json"


def load(path: Path) -> dict:
    if not path.is_file():
        raise EvalPackError(f"eval pack not found: {path}")
    try:
        pack = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvalPackError(f"{path} is not valid JSON: {exc}") from exc
    validate(pack)
    return pack


def case_by_id(pack: dict, case_id: int) -> dict:
    for case in pack["evals"]:
        if case["id"] == case_id:
            return case
    raise EvalPackError(f"case id {case_id} is not in the pack")


def validate(pack: object) -> None:
    if not isinstance(pack, dict):
        raise EvalPackError("pack must be a JSON object")
    name = pack.get("skill_name")
    if not isinstance(name, str) or not name.strip():
        raise EvalPackError("skill_name must be a non-empty string")
    cases = pack.get("evals")
    if not isinstance(cases, list) or not cases:
        raise EvalPackError("evals must be a non-empty list of cases")
    seen: set[int] = set()
    for position, case in enumerate(cases, start=1):
        _validate_case(case, position, seen)


def _validate_case(case: object, position: int, seen: set[int]) -> None:
    where = f"case at position {position}"
    if not isinstance(case, dict):
        raise EvalPackError(f"{where}: must be a JSON object")

    case_id = case.get("id")
    if not isinstance(case_id, int) or isinstance(case_id, bool):
        raise EvalPackError(f"{where}: id must be an integer")
    where = f"case {case_id}"
    if case_id in seen:
        raise EvalPackError(f"{where}: duplicate id")
    seen.add(case_id)

    for field in ("prompt", "expected_output"):
        value = case.get(field)
        if not isinstance(value, str) or not value.strip():
            raise EvalPackError(f"{where}: {field} must be a non-empty string")

    _validate_paths(case.get("files", []), where, "files")
    _validate_paths(case.get("expected_files", []), where, "expected_files")

    assertions = case.get("assertions", {})
    if not isinstance(assertions, dict):
        raise EvalPackError(f"{where}: assertions must be a JSON object")
    for group in assertions:
        if group not in ASSERTION_GROUPS:
            raise EvalPackError(f"{where}: unknown assertion group {group!r}")
    for group in ASSERTION_GROUPS:
        entries = assertions.get(group, [])
        if not isinstance(entries, list):
            raise EvalPackError(f"{where}: {group} must be a list")
        for entry in entries:
            _validate_assertion(entry, where, group)


def _validate_assertion(entry: object, where: str, group: str) -> None:
    if isinstance(entry, str):
        if not entry.strip():
            raise EvalPackError(f"{where}: {group} contains an empty string")
        return
    if not isinstance(entry, dict):
        raise EvalPackError(f"{where}: {group} entries must be a string or an object")
    text = entry.get("text")
    if not isinstance(text, str) or not text.strip():
        raise EvalPackError(f"{where}: {group} entry has no text")
    scope = entry.get("scope", "all")
    if scope not in SCOPES:
        raise EvalPackError(f"{where}: {group} entry has unknown scope {scope!r}")


def _validate_paths(values: object, where: str, field: str) -> None:
    if not isinstance(values, list):
        raise EvalPackError(f"{where}: {field} must be a list")
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise EvalPackError(f"{where}: {field} entries must be non-empty strings")
        parts = PurePosixPath(value)
        windows = PureWindowsPath(value)
        if parts.is_absolute() or ".." in parts.parts or windows.is_absolute() or windows.drive:
            raise EvalPackError(
                f"{where}: {field} entry {value!r} must stay inside the skill directory"
            )
        if "\\" in value:
            raise EvalPackError(f"{where}: {field} entry {value!r} must use / as the separator")
