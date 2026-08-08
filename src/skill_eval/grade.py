"""Grade the mechanical assertions of one eval run.

Checks must_include / must_not_include strings and expected_files against the
files a run produced, and writes grading.json with file:line evidence. Matching
is case-insensitive and within one line: assertions describe content, and runs
legitimately vary capitalisation. An assertion entry is either a bare string,
searched in the transcript and outputs, or {"text": ..., "scope": "outputs"},
searched in produced files only -- use the scoped form when a transcript would
naturally quote the forbidden "before" state in prose. Anything the script cannot
verify (expected_output, subjective assertions) is listed under "unverified" for
the blind judge.

A prohibition is never passed over a corpus that holds nothing: not a file the
grader could not read, and not a run that produced no text at all. Absence has to be
established, not assumed, or a run that died before writing a word would clear every
must_not_include for free -- and score higher the more prohibitions the case author
wrote.
"""

import json
from pathlib import Path

from .workspace import GRADING


def searchable_files(run_dir: Path, scope: str = "all") -> list[Path]:
    candidates = []
    transcript = run_dir / "transcript.md"
    if scope == "all" and transcript.is_file():
        candidates.append(transcript)
    outputs = run_dir / "outputs"
    if outputs.is_dir():
        candidates.extend(sorted(p for p in outputs.rglob("*") if p.is_file()))
    return candidates


def find_string(needle: str, files: list[Path], run_dir: Path) -> dict | None:
    return search(needle, files, run_dir)[0]


def has_content(files: list[Path]) -> bool:
    """Whether there is anything at all to search. An empty transcript is a file."""
    for path in files:
        try:
            if path.stat().st_size:
                return True
        except OSError:
            continue
    return False


def search(needle: str, files: list[Path], run_dir: Path) -> tuple[dict | None, list[str]]:
    """Return the first hit and the files that could not be read."""
    lowered = needle.lower()
    unreadable = []
    for path in files:
        try:
            text = path.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            unreadable.append(str(path.relative_to(run_dir)))
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if lowered in line.lower():
                rel = path.relative_to(run_dir)
                return {"file": str(rel), "line": lineno, "text": line.strip()[:200]}, unreadable
    return None, unreadable


def assertion_entry(entry) -> tuple[str, str]:
    if isinstance(entry, dict):
        return entry["text"], entry.get("scope", "all")
    return entry, "all"


def grade_case(case: dict, run_dir: Path) -> dict:
    files_by_scope = {
        "all": searchable_files(run_dir),
        "outputs": searchable_files(run_dir, scope="outputs"),
    }
    assertions = case.get("assertions") or {}
    results = []

    for entry in assertions.get("must_include", []):
        needle, scope = assertion_entry(entry)
        files = files_by_scope[scope]
        hit, unreadable = search(needle, files, run_dir)
        results.append({
            "text": f"Output includes: {needle}",
            "passed": hit is not None,
            "evidence": (
                f"{hit['file']}:{hit['line']}: {hit['text']}" if hit
                else _miss(files, unreadable)
            ),
        })

    content_by_scope = {scope: has_content(files) for scope, files in files_by_scope.items()}

    for entry in assertions.get("must_not_include", []):
        needle, scope = assertion_entry(entry)
        files = files_by_scope[scope]
        hit, unreadable = search(needle, files, run_dir)
        empty = not content_by_scope[scope]
        results.append({
            "text": f"Output does not include: {needle}",
            "passed": hit is None and not unreadable and not empty,
            "evidence": (
                f"{hit['file']}:{hit['line']}: {hit['text']}" if hit
                else "cannot establish absence, the run produced nothing to search" if empty
                else f"absent from {len(files)} searched file(s)" if not unreadable
                else f"cannot establish absence, unreadable: {', '.join(unreadable)}"
            ),
        })

    for expected in case.get("expected_files", []):
        path = run_dir / "outputs" / expected
        results.append({
            "text": f"Run produced file: {expected}",
            "passed": path.is_file(),
            "evidence": (
                f"outputs/{expected} exists ({path.stat().st_size} bytes)" if path.is_file()
                else f"outputs/{expected} missing"
            ),
        })

    passed = sum(1 for r in results if r["passed"])
    total = len(results)
    return {
        "assertion_results": results,
        "unverified": ["expected_output"],
        "summary": {
            "passed": passed,
            "failed": total - passed,
            "total": total,
            "pass_rate": round(passed / total, 4) if total else None,
        },
    }


def _miss(files: list[Path], unreadable: list[str]) -> str:
    found = f"not found in {len(files)} searched file(s)"
    return f"{found}; unreadable: {', '.join(unreadable)}" if unreadable else found


def write_grading(run_dir: Path, grading: dict) -> Path:
    path = run_dir / GRADING
    path.write_text(json.dumps(grading, indent=2) + "\n", encoding="utf-8")
    return path
