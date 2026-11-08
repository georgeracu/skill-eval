import json

import pytest

from skill_eval import evalpack


def minimal_case(**overrides):
    case = {"id": 1, "prompt": "do the thing", "expected_output": "it did the thing"}
    case.update(overrides)
    return case


def pack(*cases, skill_name="example"):
    return {"skill_name": skill_name, "evals": list(cases)}


def test_a_minimal_pack_validates():
    evalpack.validate(pack(minimal_case()))


def test_load_reads_and_validates(tmp_path):
    path = tmp_path / "evals.json"
    path.write_text(json.dumps(pack(minimal_case())), encoding="utf-8")
    assert len(evalpack.load(path)["evals"]) == 1


def test_missing_pack_is_named(tmp_path):
    with pytest.raises(evalpack.EvalPackError, match="not found"):
        evalpack.load(tmp_path / "evals.json")


def test_unparseable_pack_is_named(tmp_path):
    path = tmp_path / "evals.json"
    path.write_text("{ nope", encoding="utf-8")
    with pytest.raises(evalpack.EvalPackError, match="not valid JSON"):
        evalpack.load(path)


def test_empty_pack_is_refused():
    with pytest.raises(evalpack.EvalPackError, match="non-empty list"):
        evalpack.validate(pack())


def test_missing_skill_name_is_refused():
    with pytest.raises(evalpack.EvalPackError, match="skill_name"):
        evalpack.validate({"evals": [minimal_case()]})


@pytest.mark.parametrize("field", ["prompt", "expected_output"])
def test_a_case_without_prompt_or_expected_output_names_the_case(field):
    case = minimal_case(id=7)
    del case[field]
    with pytest.raises(evalpack.EvalPackError, match=f"case 7: {field}"):
        evalpack.validate(pack(case))


def test_a_case_with_no_id_is_named_by_position():
    case = minimal_case()
    del case["id"]
    with pytest.raises(evalpack.EvalPackError, match="case at position 1: id"):
        evalpack.validate(pack(case))


def test_duplicate_ids_are_refused():
    with pytest.raises(evalpack.EvalPackError, match="case 1: duplicate id"):
        evalpack.validate(pack(minimal_case(), minimal_case()))


def test_scoped_assertion_form_is_accepted():
    case = minimal_case(
        assertions={"must_not_include": [{"text": "before", "scope": "outputs"}]}
    )
    evalpack.validate(pack(case))


def test_unknown_scope_is_refused():
    case = minimal_case(assertions={"must_include": [{"text": "x", "scope": "transcript"}]})
    with pytest.raises(evalpack.EvalPackError, match="unknown scope"):
        evalpack.validate(pack(case))


def test_unknown_assertion_group_is_refused():
    case = minimal_case(assertions={"should_include": ["x"]})
    with pytest.raises(evalpack.EvalPackError, match="unknown assertion group"):
        evalpack.validate(pack(case))


def test_unknown_case_key_is_refused():
    case = minimal_case(id=7, assertion={"must_include": ["x"]})
    with pytest.raises(evalpack.EvalPackError, match="case 7: unknown case key 'assertion'"):
        evalpack.validate(pack(case))


def test_every_optional_case_key_is_accepted():
    optional = {
        "slug": "a-case",
        "criteria": ["it did the thing"],
        "files": ["evals/files/input.txt"],
        "expected_files": ["out.txt"],
        "assertions": {"must_include": ["x"]},
    }
    assert set(minimal_case()) | set(optional) == set(evalpack.CASE_KEYS)
    evalpack.validate(pack(minimal_case(**optional)))


def test_unknown_assertion_entry_key_is_refused():
    case = minimal_case(id=7, assertions={"must_not_include": [{"text": "x", "scoop": "outputs"}]})
    with pytest.raises(evalpack.EvalPackError, match="entry has unknown key 'scoop'"):
        evalpack.validate(pack(case))


BAD_PATHS = ["/etc/passwd", "../../secrets", "evals/../../x", "C:/Windows/x", "~/secret/../.."]


@pytest.mark.parametrize("field", ["files", "expected_files"])
@pytest.mark.parametrize("bad", BAD_PATHS)
def test_input_paths_may_not_escape_the_skill_directory(field, bad):
    with pytest.raises(evalpack.EvalPackError, match="stay inside"):
        evalpack.validate(pack(minimal_case(**{field: [bad]})))


@pytest.mark.parametrize("bad", ["..\\..\\etc\\passwd", "sub\\note.md"])
def test_backslash_separated_paths_are_refused(bad):
    with pytest.raises(evalpack.EvalPackError, match="must use / as the separator"):
        evalpack.validate(pack(minimal_case(files=[bad])))


def test_multi_line_assertions_are_refused():
    case = minimal_case(assertions={"must_include": ["line one\nline two"]})
    with pytest.raises(evalpack.EvalPackError, match="spans lines"):
        evalpack.validate(pack(case))


@pytest.mark.parametrize("bad", ["evals/evals.json", "evals", "evals/results/iteration-1.md"])
def test_files_may_not_name_the_pack(bad):
    with pytest.raises(evalpack.EvalPackError, match="inside the pack"):
        evalpack.validate(pack(minimal_case(files=[bad])))


def test_the_conventional_fixture_location_is_still_allowed():
    evalpack.validate(pack(minimal_case(files=["evals/files/example-formatter"])))


@pytest.mark.parametrize("bad", [".", "./."])
def test_a_path_naming_nothing_is_refused(bad):
    with pytest.raises(evalpack.EvalPackError, match="names nothing"):
        evalpack.validate(pack(minimal_case(files=[bad])))


def test_a_null_byte_is_refused_before_it_reaches_the_filesystem():
    with pytest.raises(evalpack.EvalPackError, match="null byte"):
        evalpack.validate(pack(minimal_case(files=["a\x00b"])))


def test_a_case_may_name_itself(tmp_path):
    pack = {"skill_name": "s", "evals": [
        {"id": 1, "slug": "release-note", "prompt": "p", "expected_output": "e"}
    ]}
    evalpack.validate(pack)


def test_a_padded_slug_is_stored_trimmed():
    case = minimal_case(slug="  release-note  ")
    evalpack.validate(pack(case))
    assert case["slug"] == "release-note"


def test_a_slug_that_would_break_the_manifest_or_the_table_is_refused(tmp_path):
    for slug in ("", "   ", "two\nlines", "a|b"):
        pack = {"skill_name": "s", "evals": [
            {"id": 1, "slug": slug, "prompt": "p", "expected_output": "e"}
        ]}
        with pytest.raises(evalpack.EvalPackError, match="slug"):
            evalpack.validate(pack)


def test_a_case_may_name_the_criteria_it_is_graded_on():
    evalpack.validate(pack(minimal_case(criteria=["it names the file", "it says why"])))


def test_an_empty_criteria_list_is_refused():
    """A case that declares the field and names nothing would be graded on nothing at
    all, since the criteria replace the paragraph verdict rather than joining it."""
    with pytest.raises(evalpack.EvalPackError, match="non-empty list"):
        evalpack.validate(pack(minimal_case(criteria=[])))


def test_a_blank_criterion_is_refused():
    with pytest.raises(evalpack.EvalPackError, match="criteria entries"):
        evalpack.validate(pack(minimal_case(criteria=["it names the file", "  "])))


def settings_pack(tmp_path, value, content='{"permissions": {"allow": ["Bash(git *)"]}}'):
    path = tmp_path / "evals.json"
    path.write_text(json.dumps({**pack(minimal_case()), "runner_settings": value}))
    if content is not None:
        (tmp_path / "runner-settings.json").write_text(content, encoding="utf-8")
    return path


def test_runner_settings_resolve_inside_the_pack(tmp_path):
    loaded = evalpack.load(settings_pack(tmp_path, "runner-settings.json"))
    resolved = evalpack.runner_settings(loaded, tmp_path)
    assert resolved == (tmp_path / "runner-settings.json").resolve()


def test_a_pack_without_runner_settings_has_none(tmp_path):
    assert evalpack.runner_settings(pack(minimal_case()), tmp_path) is None


@pytest.mark.parametrize(
    ("value", "content", "message"),
    [
        (7, None, "non-empty string"),
        ("  ", None, "non-empty string"),
        ("../outside.json", None, "inside the pack"),
        ("missing.json", None, "not found"),
        ("runner-settings.json", "{ nope", "not valid JSON"),
        ("runner-settings.json", "[]", "JSON object"),
    ],
)
def test_bad_runner_settings_are_refused(tmp_path, value, content, message):
    (tmp_path.parent / "outside.json").write_text("{}", encoding="utf-8")
    with pytest.raises(evalpack.EvalPackError, match=message):
        evalpack.load(settings_pack(tmp_path, value, content))
