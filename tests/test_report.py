import json

import pytest

from skill_eval import SkillEvalError, report

BENCHMARK = {
    "run_summary": {
        "with_skill": {
            "pass_rate": {"mean": 0.8, "stddev": 0.2, "n": 2},
            "time_seconds": {"mean": 45.0, "stddev": 5.0, "n": 2},
            "tokens": {"mean": 4500, "stddev": 500, "n": 2},
        },
        "without_skill": {
            "pass_rate": {"mean": 0.4, "stddev": 0.0, "n": 2},
            "time_seconds": None,
            "tokens": {"mean": 2500, "stddev": 500, "n": 2},
        },
        "delta": {"pass_rate": 0.4, "tokens": 2000},
    },
    "cases": {
        "happy-path": {"with_skill": {"passed": 5, "failed": 0}},
        "edge-case": {"without_skill": {"passed": 2, "failed": 2}},
    },
    "baseline": "without_skill",
    "cases_incomplete": [],
}

PROVENANCE = {
    "harness_version": "0.1.0",
    "adapter": "claude_code",
    "runner_model": "claude-sonnet-5",
    "network_isolated": False,
    "cases_degraded": [],
}


def test_provenance_precedes_the_numbers():
    text = report.render({**BENCHMARK, "provenance": PROVENANCE}, "iteration-1")
    assert text.index("## Provenance") < text.index("## Summary")
    assert "| runner_model | claude-sonnet-5 |" in text
    assert "| network_isolated | false |" in text
    assert "| cases_degraded | none |" in text


def test_old_skill_gets_a_legend_line():
    benchmark = {**BENCHMARK, "run_summary": {**BENCHMARK["run_summary"], "old_skill": {
        "pass_rate": {"mean": 0.5, "stddev": 0.0, "n": 2},
        "time_seconds": None, "tokens": None,
    }}}
    assert "old_skill is the snapshot taken before the last accepted diff" in report.render(
        benchmark, "iteration-1"
    )


def test_no_old_skill_legend_when_the_config_is_absent():
    assert "snapshot taken before" not in report.render(BENCHMARK, "iteration-1")


def test_hypothesis_note_renders_near_the_top_when_given():
    text = report.render({**BENCHMARK, "note": "tighten the missing-preflight step"}, "iteration-1")
    assert "**What this iteration tests:** tighten the missing-preflight step" in text
    assert text.index("What this iteration tests") < text.index("## Provenance")


def test_no_hypothesis_line_when_no_note_was_given():
    assert "What this iteration tests" not in report.render(BENCHMARK, "iteration-1")


def test_per_case_configs_render_in_a_stable_order_across_cases():
    """Two cases whose manifests happened to name the arms in opposite orders must
    still list with_skill above the baseline in both rows."""
    benchmark = {
        "run_summary": {},
        "baseline": "without_skill",
        "cases_incomplete": [],
        "cases": {
            "first": {
                "without_skill": {"passed": 1, "failed": 1},
                "with_skill": {"passed": 2, "failed": 0},
            },
            "second": {
                "with_skill": {"passed": 2, "failed": 0},
                "without_skill": {"passed": 0, "failed": 2},
            },
        },
    }

    lines = report._per_case(benchmark)
    order = [line for line in lines if line.startswith("| first") or line.startswith("| second")]

    assert order == [
        "| first | with_skill | 2 | 0 | - |",
        "| first | without_skill | 1 | 1 | - |",
        "| second | with_skill | 2 | 0 | - |",
        "| second | without_skill | 0 | 2 | - |",
    ]


def test_started_at_is_excluded_from_the_rendered_provenance_table():
    text = report.render(
        {**BENCHMARK, "provenance": {**PROVENANCE, "started_at": "2026-01-01T00:00:00+00:00"}},
        "iteration-1",
    )
    assert "started_at" not in text


def test_a_missing_provenance_block_is_stated_not_omitted():
    text = report.render(BENCHMARK, "iteration-1")
    assert "No provenance was recorded" in text


def test_summary_and_delta_render():
    text = report.render(BENCHMARK, "iteration-1")
    assert "# Eval results — iteration-1" in text
    assert "| with_skill | 0.8 (±0.2, n=2) | 45.0 (±5.0, n=2) | 4,500 (±500, n=2) |" in text
    assert "| without_skill | 0.4 (±0.0, n=2) | — | 2,500 (±500, n=2) |" in text
    assert "**Delta (with_skill − without_skill):** pass_rate +0.4000, tokens +2,000" in text


def test_token_means_do_not_carry_false_decimal_precision():
    benchmark = {**BENCHMARK, "run_summary": {**BENCHMARK["run_summary"], "with_skill": {
        "pass_rate": {"mean": 0.8, "stddev": 0.2, "n": 3},
        "time_seconds": {"mean": 45.0, "stddev": 5.0, "n": 3},
        "tokens": {"mean": 4666.6667, "stddev": 333.3333, "n": 3},
    }}}
    text = report.render(benchmark, "iteration-1")
    assert "4,667" in text
    assert "4666.6667" not in text


def test_per_case_rows_render():
    text = report.render(BENCHMARK, "iteration-1")
    assert "| happy-path | with_skill | 5 | 0 |" in text
    assert "| edge-case | without_skill | 2 | 2 |" in text


def test_incomplete_cases_are_named_rather_than_dropped():
    text = report.render({**BENCHMARK, "cases_incomplete": ["eval-3"]}, "iteration-1")
    assert "## Excluded from the aggregate" in text
    assert "- `eval-3`" in text


def test_activation_renders_per_arm_per_case():
    activation = {"eval-1-happy-path": {
        "without_skill": [False, False, None], "with_skill": [True, False, None],
    }}
    text = report.render({**BENCHMARK, "activation": activation}, "iteration-1")

    assert "## Skill activation" in text
    assert "| eval-1-happy-path | with_skill | 1 | 1 | 1 |" in text
    assert text.index("| eval-1-happy-path | with_skill") < text.index(
        "| eval-1-happy-path | without_skill"
    )


def test_no_activation_section_for_an_iteration_that_recorded_none():
    assert "Skill activation" not in report.render(BENCHMARK, "iteration-1")


def test_an_inconclusive_case_is_excluded_with_its_reason():
    text = report.render({
        **BENCHMARK,
        "cases_incomplete": ["eval-2", "eval-3"],
        "cases_inconclusive": ["eval-3"],
    }, "iteration-1")

    assert "- `eval-2`\n" in text
    assert "- `eval-3`: no with-skill run loaded the skill." in text


def test_no_excluded_section_when_every_case_completed():
    assert "Excluded from the aggregate" not in report.render(BENCHMARK, "iteration-1")


def test_summary_slice_carries_run_summary_and_the_per_check_numbers():
    benchmark = {
        **BENCHMARK,
        "provenance": {"pack_hash": "abc123"},
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 3, "failed": 0, "total": 3, "pass_rate": 1.0,
                    "duration_ms": 900, "total_tokens": 100, "runs": 1,
                    "per_run": [{"passed": 3, "total": 3, "pass_rate": 1.0}],
                    "checks": [{"text": "x", "occurrence": 0, "passed": 3, "total": 3}],
                },
            },
        },
    }

    slice_ = report.summary_slice(benchmark, "iteration-2")

    assert slice_["iteration"] == "iteration-2"
    assert slice_["pack_hash"] == "abc123"
    assert slice_["baseline"] == "without_skill"
    assert slice_["run_summary"] == benchmark["run_summary"]
    assert slice_["cases"]["happy-path"]["with_skill"] == {
        "passed": 3, "failed": 0, "total": 3, "pass_rate": 1.0,
        "checks": [{"text": "x", "occurrence": 0, "passed": 3, "total": 3}],
    }
    assert "duration_ms" not in slice_["cases"]["happy-path"]["with_skill"]
    assert "per_run" not in slice_["cases"]["happy-path"]["with_skill"]


def test_summary_slice_has_no_pack_hash_when_provenance_carries_none():
    assert report.summary_slice(BENCHMARK, "iteration-1")["pack_hash"] is None


def test_write_summary_lands_beside_the_results_file(tmp_path):
    skill = tmp_path / "example-formatter"
    skill.mkdir()

    path = report.write_summary(skill, "iteration-2", BENCHMARK)

    assert path == skill / "evals" / "results" / "iteration-2.json"
    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["iteration"] == "iteration-2"


def test_write_summary_refuses_a_results_directory_that_leaves_the_skill(tmp_path):
    skill = tmp_path / "example-formatter"
    (skill / "evals").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (skill / "evals" / "results").symlink_to(elsewhere)

    with pytest.raises(SkillEvalError, match="does not stay inside"):
        report.write_summary(skill, "iteration-1", BENCHMARK)
    assert list(elsewhere.iterdir()) == []


def test_write_creates_parent_directories(tmp_path):
    out = tmp_path / "evals" / "results" / "iteration-1.md"
    report.write(BENCHMARK, "iteration-1", out)
    assert out.read_text(encoding="utf-8").startswith("# Eval results — iteration-1")


def test_a_large_token_delta_stays_readable():
    benchmark = {**BENCHMARK, "run_summary": {
        **BENCHMARK["run_summary"], "delta": {"tokens": 1234567.0}}}
    assert "tokens +1,234,567" in report.render(benchmark, "iteration-1")


def test_an_unknown_delta_metric_still_renders():
    benchmark = {**BENCHMARK, "run_summary": {
        **BENCHMARK["run_summary"], "delta": {"cost_usd": 0.25}}}
    assert "cost_usd +0.2500" in report.render(benchmark, "iteration-1")


def test_every_metric_has_a_delta_format():
    assert set(benchmark_metrics()) <= set(report.DELTA_FORMAT)


def benchmark_metrics():
    from skill_eval.benchmark import METRICS
    return METRICS


def test_results_go_to_the_one_path_the_harness_may_write_in_the_target(tmp_path):
    skill = tmp_path / "example-formatter"
    skill.mkdir()

    path = report.write_results(skill, "iteration-2", BENCHMARK)

    assert path == skill / "evals" / "results" / "iteration-2.md"
    assert path.read_text(encoding="utf-8").startswith("# Eval results")


def test_the_writer_refuses_a_results_directory_that_leaves_the_skill(tmp_path):
    """The target is someone's source tree; a link out of it makes the harness the
    thing that wrote to wherever it points."""
    skill = tmp_path / "example-formatter"
    (skill / "evals").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (skill / "evals" / "results").symlink_to(elsewhere)

    with pytest.raises(SkillEvalError, match="does not stay inside"):
        report.write_results(skill, "iteration-1", BENCHMARK)
    assert list(elsewhere.iterdir()) == []


def test_the_writer_refuses_an_iteration_name_that_climbs_out(tmp_path):
    skill = tmp_path / "example-formatter"
    skill.mkdir()

    with pytest.raises(SkillEvalError, match="not an iteration name"):
        report.write_results(skill, "../../escaped", BENCHMARK)


def test_the_writer_refuses_a_results_path_occupied_by_a_file(tmp_path):
    """It used to reach mkdir and raise FileExistsError past the CLI's handler, so
    the operator got a traceback after the whole iteration had been paid for."""
    skill = tmp_path / "example-formatter"
    (skill / "evals").mkdir(parents=True)
    (skill / "evals" / "results").write_text("not a directory\n", encoding="utf-8")

    with pytest.raises(SkillEvalError, match="not a directory"):
        report.write_results(skill, "iteration-1", BENCHMARK)


def test_a_label_pass_rate_block_renders_readably(tmp_path):
    benchmark = dict(BENCHMARK, provenance={
        "label_pass_rates": {
            "A": {"passed": 5, "total": 9, "pass_rate": 0.5556},
            "B": {"passed": 3, "total": 9, "pass_rate": 0.3333},
        },
    })
    text = report.render(benchmark, "iteration-1")

    row = next(line for line in text.splitlines() if "label_pass_rates" in line)
    assert "A: 0.5556 (5/9)" in row
    assert "B: 0.3333 (3/9)" in row


def test_a_pipe_in_a_provenance_value_does_not_split_the_row(tmp_path):
    benchmark = dict(BENCHMARK, provenance={"judge_failures": ["one-change: exit 1 | broken"]})
    rendered = report.render(benchmark, "iteration-1")
    row = next(line for line in rendered.splitlines() if "judge_failures" in line)

    assert row.replace("\\|", "").count("|") == 3
    assert "exit 1" in row and "broken" in row


def test_the_per_case_table_shows_each_run_s_own_rate():
    """A pooled 0.4444 is two ordinary runs and one that never started, or three runs
    that each half-succeeded, and the table has to say which."""
    benchmark = {
        "cases": {
            "first-pack": {
                "old_skill": {
                    "passed": 8, "failed": 10, "total": 18, "pass_rate": 0.4444,
                    "duration_ms": 1000, "total_tokens": 100, "runs": 3,
                    "per_run": [
                        {"passed": 0, "total": 6, "pass_rate": 0.0},
                        {"passed": 3, "total": 6, "pass_rate": 0.5},
                        {"passed": 5, "total": 6, "pass_rate": 0.8333},
                    ],
                }
            }
        },
        "run_summary": {},
    }

    table = "\n".join(report._per_case(benchmark))

    assert "| Runs |" in table
    assert "0/6, 3/6, 5/6" in table


def test_a_case_with_no_per_run_still_fills_its_cell():
    """Re-rendering a benchmark recorded before the column existed has to leave a row
    a reader can tell from a broken one."""
    table = "\n".join(report._per_case(BENCHMARK))

    assert "| happy-path | with_skill | 5 | 0 | - |" in table


def test_delta_caption_states_the_sample_framing():
    text = report.render(BENCHMARK, "iteration-1")
    assert "*measured over 2 cases × 1 run.*" in text


def test_delta_caption_names_the_pairs_left_out_for_failed_judging():
    text = report.render({**BENCHMARK, "pairs_unjudged": 2}, "iteration-1")
    assert (
        "*measured over 2 cases × 1 run; 2 pairs are left out because judging failed.*"
    ) in text


def test_delta_caption_states_the_observed_spread_when_runs_repeat():
    benchmark = {
        **BENCHMARK,
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 3, "failed": 1,
                    "per_run": [
                        {"passed": 1, "total": 2, "pass_rate": 0.5},
                        {"passed": 2, "total": 2, "pass_rate": 1.0},
                    ],
                },
                "without_skill": {
                    "passed": 0, "failed": 4,
                    "per_run": [
                        {"passed": 0, "total": 2, "pass_rate": 0.0},
                        {"passed": 0, "total": 2, "pass_rate": 0.0},
                    ],
                },
            },
        },
    }
    text = report.render(benchmark, "iteration-1")
    assert "measured over 1 case × 2 runs" in text
    assert "Run-to-run spread observed this iteration" in text
    assert "pass_rate ±0.2500" in text


def test_delta_caption_does_not_pool_run_to_run_noise_across_cases():
    """Two perfectly reproducible cases -- one always 1.0, one always 0.0 -- must
    not pool to a spread of 0.5. That number is case-to-case difficulty
    variance, not run-to-run noise, and reporting it as the floor would let an
    operator dismiss a real delta as noise the pack cannot actually produce."""
    benchmark = {
        **BENCHMARK,
        "cases": {
            "case-one": {
                "with_skill": {
                    "passed": 4, "failed": 0,
                    "per_run": [
                        {"passed": 2, "total": 2, "pass_rate": 1.0},
                        {"passed": 2, "total": 2, "pass_rate": 1.0},
                    ],
                },
            },
            "case-two": {
                "with_skill": {
                    "passed": 0, "failed": 4,
                    "per_run": [
                        {"passed": 0, "total": 2, "pass_rate": 0.0},
                        {"passed": 0, "total": 2, "pass_rate": 0.0},
                    ],
                },
            },
        },
    }

    text = report.render(benchmark, "iteration-1")

    assert "±0.5000" not in text
    assert "pass_rate ±0.0000" in text


def test_delta_caption_omits_spread_with_only_one_run_an_arm():
    text = report.render(BENCHMARK, "iteration-1")
    assert "Run-to-run spread" not in text


def test_the_per_check_table_tracks_each_clause_across_arms():
    with_checks = {
        **BENCHMARK,
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 5, "failed": 0,
                    "checks": [
                        {"text": "Meets criterion: asks first", "occurrence": 0,
                         "passed": 3, "total": 3},
                        {"text": "Meets criterion: two | three cases", "occurrence": 0,
                         "passed": 2, "total": 3},
                    ],
                },
                "without_skill": {
                    "passed": 1, "failed": 4,
                    "checks": [
                        {"text": "Meets criterion: asks first", "occurrence": 0,
                         "passed": 1, "total": 3},
                    ],
                },
            },
        },
    }

    text = report.render(with_checks, "iteration-1")

    assert "| Case | Check | with_skill | without_skill |" in text
    assert "| happy-path | Meets criterion: asks first | 3/3 | 1/3 |" in text
    assert "| happy-path | Meets criterion: two \\| three cases | 2/3 | - |" in text


def test_a_benchmark_recorded_before_checks_gets_no_per_check_section():
    assert "## Per check" not in report.render(BENCHMARK, "iteration-1")


def test_a_regression_is_listed_with_raw_fractions():
    benchmark = {
        **BENCHMARK,
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 0, "failed": 3,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 0, "total": 3},
                    ],
                },
                "without_skill": {
                    "passed": 1, "failed": 2,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 1, "total": 3},
                    ],
                },
            },
        },
    }

    text = report.render(benchmark, "iteration-1")

    assert "## Regressions and gains" in text
    assert "with_skill scored below baseline:" in text
    assert "- `happy-path` — Output includes: foo: 0/3 vs 1/3" in text


def test_a_gain_is_listed_under_its_own_heading():
    benchmark = {
        **BENCHMARK,
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 3, "failed": 0,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 3, "total": 3},
                    ],
                },
                "without_skill": {
                    "passed": 1, "failed": 2,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 1, "total": 3},
                    ],
                },
            },
        },
    }

    text = report.render(benchmark, "iteration-1")

    assert "with_skill scored above baseline:" in text
    assert "- `happy-path` — Output includes: foo: 3/3 vs 1/3" in text
    assert "scored below baseline" not in text


def test_equal_fractions_are_not_a_regression_or_a_gain():
    benchmark = {
        **BENCHMARK,
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 2, "failed": 1,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 2, "total": 3},
                    ],
                },
                "without_skill": {
                    "passed": 2, "failed": 1,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 2, "total": 3},
                    ],
                },
            },
        },
    }

    assert "## Regressions and gains" not in report.render(benchmark, "iteration-1")


def test_no_regressions_section_without_a_baseline():
    benchmark = {**BENCHMARK, "baseline": None}
    assert "## Regressions and gains" not in report.render(benchmark, "iteration-1")


def test_no_regressions_section_when_neither_arm_has_checks():
    assert "## Regressions and gains" not in report.render(BENCHMARK, "iteration-1")


def test_two_checks_sharing_a_text_get_their_own_rows():
    with_checks = {
        **BENCHMARK,
        "cases": {
            "happy-path": {
                "with_skill": {
                    "passed": 3, "failed": 3,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 3, "total": 3},
                        {"text": "Output includes: foo", "occurrence": 1, "passed": 0, "total": 3},
                    ],
                },
                "without_skill": {
                    "passed": 2, "failed": 1,
                    "checks": [
                        {"text": "Output includes: foo", "occurrence": 0, "passed": 2, "total": 3},
                    ],
                },
            },
        },
    }

    text = report.render(with_checks, "iteration-1")

    assert "| happy-path | Output includes: foo | 3/3 | 2/3 |" in text
    assert "| happy-path | Output includes: foo | 0/3 | - |" in text



def test_latest_summary_is_none_with_no_results_directory(tmp_path):
    assert report.latest_summary(tmp_path / "skill") is None


def test_latest_summary_finds_the_highest_committed_number_below_the_cutoff(tmp_path):
    results = tmp_path / "evals" / "results"
    results.mkdir(parents=True)
    for number in (1, 2, 3):
        (results / f"iteration-{number}.json").write_text(
            json.dumps({"iteration": f"iteration-{number}"}), encoding="utf-8"
        )

    assert report.latest_summary(tmp_path)["iteration"] == "iteration-3"
    assert report.latest_summary(tmp_path, before=3)["iteration"] == "iteration-2"
    assert report.latest_summary(tmp_path, before=1) is None


def test_latest_summary_ignores_an_unreadable_file(tmp_path):
    results = tmp_path / "evals" / "results"
    results.mkdir(parents=True)
    (results / "iteration-1.json").write_text("{ not json", encoding="utf-8")

    assert report.latest_summary(tmp_path) is None


def test_mean_runner_tokens_averages_across_the_arms_present(tmp_path):
    summary = {
        "run_summary": {
            "with_skill": {"tokens": {"mean": 200.0, "stddev": 0.0, "n": 2}},
            "without_skill": {"tokens": {"mean": 100.0, "stddev": 0.0, "n": 2}},
            "delta": {"tokens": 100.0},
        }
    }

    assert report.mean_runner_tokens(summary) == 150.0


def test_mean_runner_tokens_is_none_when_no_arm_carries_a_token_mean(tmp_path):
    summary = {"run_summary": {"with_skill": {"tokens": None}, "without_skill": {"tokens": None}}}

    assert report.mean_runner_tokens(summary) is None
    assert report.mean_runner_tokens({}) is None