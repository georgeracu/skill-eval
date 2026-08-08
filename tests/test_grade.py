"""Ported from the mechanical grader this harness grew out of."""

import pytest

from skill_eval import grade


@pytest.fixture
def run_dir(tmp_path):
    directory = tmp_path / "run-1"
    (directory / "outputs").mkdir(parents=True)
    (directory / "transcript.md").write_text(
        "Rewrote the heading as Release notes\ncreated drafts/release-notes.md\n",
        encoding="utf-8",
    )
    return directory


def test_must_include_hit_reports_file_and_line(run_dir):
    grading = grade.grade_case({"assertions": {"must_include": ["Release notes"]}}, run_dir)
    result = grading["assertion_results"][0]
    assert result["passed"]
    assert "transcript.md:1" in result["evidence"]


def test_must_include_miss_fails(run_dir):
    grading = grade.grade_case({"assertions": {"must_include": ["Changelog"]}}, run_dir)
    assert not grading["assertion_results"][0]["passed"]
    assert grading["summary"]["failed"] == 1


def test_must_not_include_hit_fails_with_location(run_dir):
    grading = grade.grade_case({"assertions": {"must_not_include": ["drafts/"]}}, run_dir)
    result = grading["assertion_results"][0]
    assert not result["passed"]
    assert "transcript.md:2" in result["evidence"]


def test_must_not_include_absent_passes(run_dir):
    case = {"assertions": {"must_not_include": ["deleted the source"]}}
    grading = grade.grade_case(case, run_dir)
    assert grading["assertion_results"][0]["passed"]


def test_searches_output_files(run_dir):
    (run_dir / "outputs" / "report.md").write_text("Summary: 3 entries\n", encoding="utf-8")
    grading = grade.grade_case({"assertions": {"must_include": ["Summary: 3 entries"]}}, run_dir)
    result = grading["assertion_results"][0]
    assert result["passed"]
    assert "outputs/report.md:1" in result["evidence"]


def test_expected_files(run_dir):
    (run_dir / "outputs" / "chart.png").write_bytes(b"\x89PNG")
    grading = grade.grade_case({"expected_files": ["chart.png", "missing.csv"]}, run_dir)
    by_text = {r["text"]: r for r in grading["assertion_results"]}
    assert by_text["Run produced file: chart.png"]["passed"]
    assert not by_text["Run produced file: missing.csv"]["passed"]


def test_no_assertions_yields_empty_summary_and_unverified_expected_output(run_dir):
    grading = grade.grade_case({}, run_dir)
    assert grading["summary"]["total"] == 0
    assert grading["summary"]["pass_rate"] is None
    assert grading["unverified"] == ["expected_output"]


def test_matching_is_case_insensitive(run_dir):
    grading = grade.grade_case({"assertions": {"must_include": ["release notes"]}}, run_dir)
    result = grading["assertion_results"][0]
    assert result["passed"]
    assert "transcript.md:1" in result["evidence"]


def test_scoped_must_not_include_ignores_transcript(run_dir):
    (run_dir / "outputs" / "note.md").write_text("tags:\n- release\n", encoding="utf-8")
    case = {"assertions": {"must_not_include": [{"text": "drafts/", "scope": "outputs"}]}}
    assert grade.grade_case(case, run_dir)["assertion_results"][0]["passed"]


def test_scoped_must_include_requires_hit_in_outputs(run_dir):
    case = {"assertions": {"must_include": [{"text": "Release notes", "scope": "outputs"}]}}
    assert not grade.grade_case(case, run_dir)["assertion_results"][0]["passed"]


def test_binary_output_files_are_skipped(run_dir):
    (run_dir / "outputs" / "blob.bin").write_bytes(b"\xff\xfe\x00Release notes")
    grading = grade.grade_case({"assertions": {"must_not_include": ["nowhere"]}}, run_dir)
    assert grading["assertion_results"][0]["passed"]


def test_write_grading_lands_beside_the_run(run_dir):
    grading = grade.grade_case({"assertions": {"must_include": ["Release notes"]}}, run_dir)
    path = grade.write_grading(run_dir, grading)
    assert path == run_dir / "grading.json"
    assert '"passed": 1' in path.read_text(encoding="utf-8")
