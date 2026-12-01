"""Spec tests for the prompt library.

Test names carry the rule ID from `docs/prompts.md` (F*, H*, B*, V*, I*, S*,
C*, A*, E*). Change a rule there and its test here together.
"""

from pathlib import Path

import pytest

from equityresearch.prompts import (
    DEFAULT_SCOPE,
    PromptConditionError,
    PromptFormatError,
    PromptLibrary,
    PromptResolutionError,
    PromptSyntaxError,
    PromptVariableError,
    load_prompt,
    prompt_library,
)


def _write_raw(root: Path, fname: str, text: str) -> None:
    path = root / fname
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write(root: Path, fname: str, header: str, body: str) -> None:
    _write_raw(root, fname, f"<!--\n{header}\n-->\n{body}\n")


def _lib(tmp_path: Path, **fragments: tuple[str, str]) -> PromptLibrary:
    """Builds a library from `file=(header, body)` pairs, one file each."""
    for fname, (header, body) in fragments.items():
        _write(tmp_path, f"{fname}.md", header, body)
    return PromptLibrary(tmp_path)


def _opt(*names: str) -> str:
    return "optional:\n" + "\n".join(f"  - {n}" for n in names)


def _req(*names: str) -> str:
    return "variables:\n" + "\n".join(f"  - {n}" for n in names)


# === 1. Files and loading ====================================================


def test_f1_every_md_file_at_any_depth_is_loaded(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", "name: a", "A")
    _write(tmp_path, "nested/deep/b.md", "name: b", "B")
    _write_raw(tmp_path, "notes.txt", "ignored")
    assert PromptLibrary(tmp_path).names() == ["a", "b"]


def test_f1_root_must_be_a_directory(tmp_path: Path) -> None:
    with pytest.raises(NotADirectoryError):
        PromptLibrary(tmp_path / "missing")


def test_f2_files_read_as_utf8(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a", "₹ 100 crore — café"))
    assert lib.render("a") == "₹ 100 crore — café"


def test_f3_identity_is_header_name_not_file_name(tmp_path: Path) -> None:
    lib = _lib(tmp_path, some_file=("name: real_name", "X"))
    assert lib.names() == ["real_name"]
    assert lib.render("real_name") == "X"


def test_f4_names_are_global_across_folders(tmp_path: Path) -> None:
    _write(tmp_path, "research/a.md", "name: a", "1")
    _write(tmp_path, "common/a.md", "name: a", "2")
    with pytest.raises(PromptFormatError, match="duplicate"):
        PromptLibrary(tmp_path)


def test_f5_whole_library_validated_on_load(tmp_path: Path) -> None:
    _write(tmp_path, "good.md", "name: good", "fine")
    _write(tmp_path, "unused.md", "name: unused", "{{#if x}}never closed")
    with pytest.raises(PromptFormatError):
        PromptLibrary(tmp_path)


def test_f6_library_only_sees_its_directory(tmp_path: Path) -> None:
    _write(tmp_path, "research/a.md", "name: a", "{shared}")
    _write(tmp_path, "common/shared.md", "name: shared", "S")
    assert PromptLibrary(tmp_path).render("a") == "S"
    with pytest.raises(PromptFormatError, match="neither"):
        PromptLibrary(tmp_path / "research")


# === 2. Header ===============================================================


def test_h1_header_must_be_at_top(tmp_path: Path) -> None:
    _write_raw(tmp_path, "a.md", "\n\n   <!--\nname: a\n-->\nX")
    assert PromptLibrary(tmp_path).render("a") == "X"
    _write_raw(tmp_path, "a.md", "intro\n<!--\nname: a\n-->\nX")
    with pytest.raises(PromptFormatError, match="header"):
        PromptLibrary(tmp_path)


def test_h1_missing_header(tmp_path: Path) -> None:
    _write_raw(tmp_path, "a.md", "no header here")
    with pytest.raises(PromptFormatError, match="missing"):
        PromptLibrary(tmp_path)


def test_h2_header_ends_at_first_closing_marker(tmp_path: Path) -> None:
    # The documented trap: '-->' in a value leaks the rest into the body.
    _write_raw(tmp_path, "a.md", "<!--\nname: a\ndescription: x --> y\n-->\nX")
    assert PromptLibrary(tmp_path).render("a") == "y\n-->\nX"


def test_h2_one_line_header(tmp_path: Path) -> None:
    _write_raw(tmp_path, "a.md", "<!-- name: a -->\nX")
    assert PromptLibrary(tmp_path).render("a") == "X"


def test_h3_key_value_parsing(tmp_path: Path) -> None:
    header = "NAME: a\n\n  Description :  Note: keep this  \nVariables:\n  - x"
    h = _lib(tmp_path, a=(header, "{x}")).header("a")
    assert h.name == "a"
    assert h.description == "Note: keep this"
    assert h.variables == {"x"}


@pytest.mark.parametrize(
    "header",
    ["name: a\n# a comment", "name: a\ndescription: first line\n  second line"],
)
def test_h4_no_comments_or_multiline_values(tmp_path: Path, header: str) -> None:
    with pytest.raises(PromptFormatError, match="bad header line"):
        _lib(tmp_path, a=(header, "X"))


def test_h4_wrapped_line_with_colon_becomes_ignored_key(tmp_path: Path) -> None:
    h = _lib(tmp_path, a=("name: a\ndescription: one\nnote: two", "X")).header("a")
    assert h.description == "one"


def test_h5_known_and_unknown_keys(tmp_path: Path) -> None:
    header = "name: a\nscope: s\ndescription: d\nowner: team\nversion: 3"
    h = _lib(tmp_path, a=(header, "X")).header("a", "s")
    assert (h.name, h.scope, h.description) == ("a", "s", "d")


def test_h5_name_is_required(tmp_path: Path) -> None:
    with pytest.raises(PromptFormatError, match="name"):
        _lib(tmp_path, a=("description: x", "X"))
    with pytest.raises(PromptFormatError, match="name"):
        _lib(tmp_path, a=("name:   ", "X"))


def test_h5_description_is_not_rendered(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\ndescription: secret note", "Body"))
    assert lib.render("a") == "Body"


def test_h6_repeated_key_last_wins(tmp_path: Path) -> None:
    assert _lib(tmp_path, a=("name: first\nname: second", "X")).names() == ["second"]


def test_h7_quotes_are_removed(tmp_path: Path) -> None:
    header = 'name: \'a\'\nscope: "s"\nvariables:\n  - "x"'
    h = _lib(tmp_path, a=(header, "{x}")).header("a")
    assert (h.name, h.scope, h.variables) == ("a", "s", frozenset({"x"}))


def test_h8_list_layout(tmp_path: Path) -> None:
    header = "name: a\nvariables:\n- x\n\n      -y\nscope: s\nvariables:\n  - z"
    h = _lib(tmp_path, a=(header, "{x} {y} {z}")).header("a")
    assert h.variables == {"x", "y", "z"}
    assert h.scope == "s"  # list ended at the first non-item line


def test_h8_empty_lists_allowed(tmp_path: Path) -> None:
    h = _lib(tmp_path, a=("name: a\nvariables:\noptional:", "X")).header("a")
    assert h.variables == frozenset() and h.optional == frozenset()


def test_h8_list_key_with_inline_value_rejected(tmp_path: Path) -> None:
    with pytest.raises(PromptFormatError, match="list"):
        _lib(tmp_path, a=("name: a\nvariables: x", "X"))


@pytest.mark.parametrize(
    ("header", "match"),
    [
        ("name: a\nvariables:\n  - 1bad", "not a valid name"),
        ("name: a\nvariables:\n  - has-dash", "not a valid name"),
        ("name: a\nvariables:\n  - café", "not a valid name"),
        ("name: a\nvariables:\n  - x\n  - x", "duplicate"),
        ("name: a\noptional:\n  - x\n  - x", "duplicate"),
        ("name: a\nvariables:\n  - x\noptional:\n  - x", "both"),
    ],
)
def test_h9_bad_list_items(tmp_path: Path, header: str, match: str) -> None:
    with pytest.raises(PromptFormatError, match=match):
        _lib(tmp_path, a=(header, "X"))


def test_h10_non_identifier_name_renders_but_cannot_be_included(
    tmp_path: Path,
) -> None:
    lib = _lib(tmp_path, a=("name: a", "{my-frag}"), b=("name: my-frag", "X"))
    assert lib.render("my-frag") == "X"
    assert lib.render("a") == "{my-frag}"


def test_h11_name_scope_unique_and_default_scope(tmp_path: Path) -> None:
    assert _lib(tmp_path, a=("name: a", "")).header("a").scope == DEFAULT_SCOPE
    _write(tmp_path, "b.md", "name: a\nscope: default", "")
    with pytest.raises(PromptFormatError, match="duplicate"):
        PromptLibrary(tmp_path)


# === 3. Body =================================================================


def test_b1_body_stripped_and_may_be_empty(tmp_path: Path) -> None:
    _write_raw(tmp_path, "a.md", "<!--\nname: a\n-->\n\n\n  Hello  \n\n")
    _write_raw(tmp_path, "b.md", "<!--\nname: b\n-->")
    lib = PromptLibrary(tmp_path)
    assert lib.render("a") == "Hello"
    assert lib.render("b") == ""


def test_b2_body_sent_as_written(tmp_path: Path) -> None:
    body = '# Title\n<!-- reaches the LLM -->\n```json\n{"a": 1}\n```\n* `{x}`'
    assert _lib(tmp_path, a=("name: a", body)).render("a") == body


# === 4. Variables ============================================================


def test_v1_undeclared_double_brace_rejected(tmp_path: Path) -> None:
    with pytest.raises(PromptFormatError, match="not listed"):
        _lib(tmp_path, a=("name: a", "{{who}}"))


def test_v2_standalone_token_substitutes(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("who"), "{who} hi {who}\n{who}"))
    assert lib.render("a", variables={"who": "Ana"}) == "Ana hi Ana\nAna"


def test_v2_braces_touching_other_chars_stay_literal(tmp_path: Path) -> None:
    body = 'Hi {who}. ({who}) x{who} {"json": 1}\t{who} {who}'
    lib = _lib(tmp_path, a=("name: a\n" + _req("who"), body))
    out = lib.render("a", variables={"who": "Ana"})
    assert out == 'Hi {who}. ({who}) x{who} {"json": 1}\t{who} Ana'


def test_v3_double_brace_works_anywhere(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("d"), "Date: {{d}}. ({{ d }})x{{d}}"))
    assert lib.render("a", variables={"d": "Mon"}) == "Date: Mon. (Mon)xMon"


def test_v3_double_brace_is_never_an_include(tmp_path: Path) -> None:
    with pytest.raises(PromptFormatError, match="not listed"):
        _lib(tmp_path, a=("name: a", "{{b}}"), b=("name: b", "x"))


def test_v3_non_name_double_braces_stay_literal(tmp_path: Path) -> None:
    body = '{{"a": 1}} {{ two words }}'
    assert _lib(tmp_path, a=("name: a", body)).render("a") == body


def test_v4_meaning_depends_on_the_file(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _req("b"), "{b}\n{c}"),
        b=("name: b", "FRAGMENT"),
        c=("name: c", "{b}"),
    )
    assert lib.render("a", variables={"b": "VAR"}) == "VAR\nFRAGMENT"


def test_v5_one_value_for_the_whole_tree(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _req("who"), "A {who}\n{b}"),
        b=("name: b\n" + _req("who"), "B {{who}}"),
    )
    assert lib.render("a", variables={"who": "x"}) == "A x\nB x"


def test_v6_required_and_optional_sets(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _req("who") + "\n" + _opt("o"), "{b}"),  # 'who' unused
        b=("name: b\n" + _opt("who", "extra"), "{{who}}{{extra}}"),
    )
    assert lib.required_variables("a") == {"who"}
    assert lib.optional_variables("a") == {"o", "extra"}  # required wins


def test_v7_missing_required(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("who"), "Hi {who}"))
    with pytest.raises(PromptVariableError, match="missing"):
        lib.render("a")


def test_v7_unused_required_still_required(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("x"), "no use of x"))
    with pytest.raises(PromptVariableError, match="missing"):
        lib.render("a")


def test_v7_unexpected_variable(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("who"), "Hi {who}"))
    with pytest.raises(PromptVariableError, match="unexpected"):
        lib.render("a", variables={"who": 1, "extra": 2})


def test_v8_optional_missing_or_none_is_empty(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), "[{{x}}] [ {x} ]"))
    assert lib.render("a") == "[] [  ]"
    assert lib.render("a", variables={"x": None}) == "[] [  ]"
    assert lib.render("a", variables={"x": 5}) == "[5] [ 5 ]"


def test_v8_values_are_str_converted(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("n", "l"), "{{n}} {{l}}"))
    assert lib.render("a", variables={"n": 3.5, "l": ["a"]}) == "3.5 ['a']"


def test_v9_values_are_not_rescanned(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _req("v"), "{{v}}\n{b}"),
        b=("name: b", "B"),
    )
    out = lib.render("a", variables={"v": "{{v}} {b} {{#if v}}"})
    assert out == "{{v}} {b} {{#if v}}\nB"


# === 5. Includes =============================================================


def test_i1_undeclared_token_is_an_include(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _req("who"), "Hi {who}\n\n{b}"),
        b=("name: b", 'Bye {"literal": 1}'),
    )
    assert lib.render("a", variables={"who": "you"}) == 'Hi you\n\nBye {"literal": 1}'


def test_i2_any_prompt_can_include_any_other(tmp_path: Path) -> None:
    _write(tmp_path, "x/a.md", "name: a", "{b}")
    _write(tmp_path, "y/b.md", "name: b", "{c}")
    _write(tmp_path, "c.md", "name: c", "C")
    lib = PromptLibrary(tmp_path)
    assert lib.render("a") == lib.render("b") == lib.render("c") == "C"


def test_i3_standalone_rule_for_includes(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a", "See: {b}\n- {b} -\n{b}.\n({nope})"),
        b=("name: b", "B"),
    )
    # '{nope}' touches ')' so it is literal and never checked.
    assert lib.render("a") == "See: B\n- B -\n{b}.\n({nope})"


def test_i4_unknown_include_fails_at_load(tmp_path: Path) -> None:
    with pytest.raises(PromptFormatError, match="neither"):
        _lib(tmp_path, a=("name: a", "{nope}"))


def test_i5_inserted_text_is_stripped(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a", "[\n{b}\n]"), b=("name: b", "\n\n  B  \n\n"))
    assert lib.render("a") == "[\nB\n]"


def test_i6_included_prompt_applies_own_cleanup(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _opt("v"), "start\n{b}\nend"),
        b=("name: b\n" + _opt("v"), "{{#if v}}\nV\n\n\n{{#endif}}\ntail"),
    )
    assert lib.render("a", variables={"v": 1}) == "start\nV\n\ntail\nend"
    assert lib.render("a") == "start\ntail\nend"


def test_i7_nested_and_repeated_includes(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a", "{b} {b}"),
        b=("name: b", "< {c} >"),
        c=("name: c", "C"),
    )
    assert lib.render("a") == "< C > < C >"


def test_i8_cycle_detected_at_load(tmp_path: Path) -> None:
    with pytest.raises(PromptResolutionError, match="cycle"):
        _lib(tmp_path, a=("name: a", "{b}"), b=("name: b", "{a}"))


def test_i8_self_include_is_a_cycle(tmp_path: Path) -> None:
    with pytest.raises(PromptResolutionError, match="cycle"):
        _lib(tmp_path, a=("name: a", "{a}"))


def test_i9_variants_via_variables_not_arguments(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _opt("brief"), "{b}"),
        b=("name: b\n" + _opt("brief"), "{{#if brief}}Short.{{else}}Long.{{#endif}}"),
    )
    assert lib.render("a", variables={"brief": True}) == "Short."
    assert lib.render("a") == "Long."


def test_i10_hidden_include_still_needs_required_vars(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a\n" + _opt("show"), "{{#if show}}\n{b}\n{{#endif}}"),
        b=("name: b\n" + _req("v"), "{v}"),
    )
    with pytest.raises(PromptVariableError, match="missing"):
        lib.render("a")
    assert lib.render("a", variables={"v": 1}) == ""


# === 6. Scopes ===============================================================


def _tone_lib(tmp_path: Path, root_body: str = "{tone}") -> PromptLibrary:
    return _lib(
        tmp_path,
        a=("name: a", root_body),
        t1=("name: tone\nscope: formal", "Dear sir"),
        t2=("name: tone\nscope: casual", "Hey"),
    )


def test_s1_scope_defaults(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\nscope:", "X"), b=("name: b\nscope: x y", "Y"))
    assert lib.scopes("a") == [DEFAULT_SCOPE]
    assert lib.scopes("b") == ["x y"]


def test_s2_single_scope_needs_no_arguments(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a", "{b}"), b=("name: b\nscope: only", "B"))
    assert lib.render("a") == "B"
    assert lib.render("b") == "B"


def test_s3_ambiguous_include_needs_scopes(tmp_path: Path) -> None:
    lib = _tone_lib(tmp_path)
    assert lib.scopes("tone") == ["casual", "formal"]
    assert lib.render("a", scopes={"tone": "casual"}) == "Hey"
    with pytest.raises(PromptResolutionError, match="ambiguous"):
        lib.render("a")
    with pytest.raises(PromptResolutionError, match="ambiguous"):
        lib.required_variables("a")


def test_s4_one_choice_per_name_per_render(tmp_path: Path) -> None:
    _write(tmp_path, "c.md", "name: c", "{tone}")
    lib = _tone_lib(tmp_path, "{tone} {c}")
    assert lib.render("a", scopes={"tone": "formal"}) == "Dear sir Dear sir"


def test_s5_render_multi_scope_name_directly(tmp_path: Path) -> None:
    lib = _tone_lib(tmp_path)
    assert lib.render("tone", scope="formal") == "Dear sir"
    with pytest.raises(PromptResolutionError, match="pass scope"):
        lib.render("tone")


def test_s5_scope_affects_root_only(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        t1=("name: t\nscope: outer", "[ {t} ]"),
        t2=("name: t\nscope: inner", "inner"),
    )
    assert lib.render("t", scope="outer", scopes={"t": "inner"}) == "[ inner ]"
    with pytest.raises(PromptResolutionError, match="cycle"):
        lib.render("t", scope="outer", scopes={"t": "outer"})


def test_s6_unknown_scope_errors_unused_entries_ignored(tmp_path: Path) -> None:
    lib = _tone_lib(tmp_path)
    with pytest.raises(PromptResolutionError, match="no scope"):
        lib.render("a", scopes={"tone": "pirate"})
    with pytest.raises(PromptResolutionError):
        lib.render("tone", scope="pirate")
    assert lib.render("a", scopes={"tone": "casual", "unused": "x"}) == "Hey"


def test_s7_adding_a_scope_makes_includes_ambiguous(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a", "{tone}"), t1=("name: tone", "Hi"))
    assert lib.render("a") == "Hi"
    _write(tmp_path, "t2.md", "name: tone\nscope: casual", "Hey")
    with pytest.raises(PromptResolutionError, match="ambiguous"):
        PromptLibrary(tmp_path).render("a")


# === 7. Conditionals =========================================================


def test_c1_if_else(tmp_path: Path) -> None:
    body = "{{#if who}}Hi {{who}}{{else}}Hi there{{#endif}}"
    lib = _lib(tmp_path, a=("name: a\n" + _opt("who"), body))
    assert lib.render("a") == "Hi there"
    assert lib.render("a", variables={"who": "Ana"}) == "Hi Ana"


def test_c1_nested_blocks_and_tag_spacing(tmp_path: Path) -> None:
    body = "{{ #if a }}A{{#if b}}B{{ else }}-{{ #endif }}{{#endif}}"
    lib = _lib(tmp_path, a=("name: a\n" + _opt("a", "b"), body))
    assert lib.render("a", variables={"a": 1, "b": 1}) == "AB"
    assert lib.render("a", variables={"a": 1}) == "A-"
    assert lib.render("a", variables={"b": 1}) == ""


def test_c1_if_on_required_variable(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path, a=("name: a\n" + _req("n"), "{{#if n}}yes{{else}}no{{#endif}}")
    )
    assert lib.render("a", variables={"n": 0}) == "no"


@pytest.mark.parametrize(
    ("value", "kept"),
    [
        (None, False),
        (False, False),
        (0, False),
        ("", False),
        ("   ", False),
        ([], False),
        ({}, False),
        (set(), False),
        ("0", True),
        ("text", True),
        (1, True),
        ([0], True),
        (True, True),
    ],
)
def test_c2_truthiness(tmp_path: Path, value: object, kept: bool) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), "{{#if x}}y{{#endif}}"))
    assert lib.render("a", variables={"x": value}) == ("y" if kept else "")


def test_c3_false_whole_line_block_removes_line(tmp_path: Path) -> None:
    body = (
        "{{#if x}}first{{#endif}}\nA\n{{#if x}}X: {{x}}{{#endif}}\nB\n"
        "{{#if x}}last{{#endif}}"
    )
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), body))
    assert lib.render("a") == "A\nB"
    assert lib.render("a", variables={"x": 1}) == "first\nA\nX: 1\nB\nlast"


def test_c3_mid_line_block_keeps_surrounding_text(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), "A {{#if x}}B{{#endif}} C"))
    assert lib.render("a") == "A  C"


def test_c4_standalone_tag_lines_vanish(tmp_path: Path) -> None:
    body = "start\n  {{#if x}}\n  yes\n  {{else}}\n  no\n  {{#endif}}\nend"
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), body))
    assert lib.render("a", variables={"x": 1}) == "start\n  yes\nend"
    assert lib.render("a") == "start\n  no\nend"


def test_c5_blank_runs_collapse_with_blocks(tmp_path: Path) -> None:
    body = "A\n\n{{#if x}}B{{#endif}}\n\nC"
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), body))
    assert lib.render("a") == "A\n\nC"
    assert lib.render("a", variables={"x": 1}) == "A\n\nB\n\nC"


def test_c5_prompts_without_blocks_untouched(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a\n" + _req("v"), "A\n{v}\nC"))
    assert lib.render("a", variables={"v": "\n\n"}) == "A\n\n\n\nC"


def test_c6_include_inside_block(tmp_path: Path) -> None:
    body = "{{#if x}}\n{b}\n{{#endif}}\n{{#if x}}{b}{{#endif}}"
    lib = _lib(tmp_path, a=("name: a\n" + _opt("x"), body), b=("name: b", "B"))
    assert lib.render("a", variables={"x": 1}) == "B\nB"
    assert lib.render("a") == ""


@pytest.mark.parametrize(
    ("body", "match"),
    [
        ("{{#if x}}open", "never closed"),
        ("{{#if x}}a{{/if}}", "use|#endif"),
        ("close{{#endif}}", "without"),
        ("{{else}}", "outside"),
        ("{{#if x}}a{{else}}b{{else}}c{{#endif}}", "second"),
        ("{{#if undeclared}}a{{#endif}}", "not listed"),
        ("{{#each x}}a{{/each}}", "unsupported"),
        ("{{#unless x}}a{{#endif}}", "unsupported"),
    ],
)
def test_c7_block_mistakes_fail_at_load(tmp_path: Path, body: str, match: str) -> None:
    with pytest.raises(PromptFormatError, match=match):
        _lib(tmp_path, a=("name: a\n" + _opt("x"), body))


_DATE_LINE = (
    "{{#if date}}Current date: {{date}}{{#if weekday}} ({{weekday}}){{#endif}}"
    "{{#if time}}, {{time}}{{#endif}}{{#if timezone}} {{timezone}}{{#endif}}{{#endif}}"
)
_CONTEXT_BODY = (
    _DATE_LINE
    + """
{{#if location}}User's approximate location: {{location}}{{#endif}}
{{#if user_name}}User's name: {{user_name}}{{#endif}}
{{#if tools}}Tools available to you: {{tools}}.{{#endif}}
{{#if custom_instructions}}
Custom instructions:
{{custom_instructions}}
{{#endif}}
Be helpful."""
)
_CONTEXT_HEADER = "name: ctx\n" + _opt(
    "date",
    "weekday",
    "time",
    "timezone",
    "location",
    "user_name",
    "tools",
    "custom_instructions",
)


def test_c8_context_block_nothing_given(tmp_path: Path) -> None:
    lib = _lib(tmp_path, ctx=(_CONTEXT_HEADER, _CONTEXT_BODY))
    assert lib.render("ctx") == "Be helpful."


def test_c8_context_block_partial(tmp_path: Path) -> None:
    lib = _lib(tmp_path, ctx=(_CONTEXT_HEADER, _CONTEXT_BODY))
    out = lib.render(
        "ctx",
        variables={"date": "2026-12-01", "weekday": "Tuesday", "location": None},
    )
    assert out == "Current date: 2026-12-01 (Tuesday)\nBe helpful."


def test_c8_context_block_full(tmp_path: Path) -> None:
    lib = _lib(tmp_path, ctx=(_CONTEXT_HEADER, _CONTEXT_BODY))
    out = lib.render(
        "ctx",
        variables={
            "date": "2026-12-01",
            "time": "10:00",
            "timezone": "IST",
            "location": "Mumbai",
            "user_name": "",
            "tools": "search",
            "custom_instructions": "Be brief.",
        },
    )
    assert out == (
        "Current date: 2026-12-01, 10:00 IST\n"
        "User's approximate location: Mumbai\n"
        "Tools available to you: search.\n"
        "Custom instructions:\nBe brief.\n"
        "Be helpful."
    )


# === 8. Condition expressions ===============================================

_VARS = _opt("a", "b", "c", "price", "market", "name")


def _cond(tmp_path: Path, cond: str) -> PromptLibrary:
    """Library with one prompt 'p' rendering Y/N for `cond`."""
    return _lib(
        tmp_path,
        p=("name: p\n" + _VARS, f"{{{{#if {cond}}}}}Y{{{{else}}}}N{{{{#endif}}}}"),
    )


def _yn(tmp_path: Path, cond: str, **values: object) -> str:
    return _cond(tmp_path, cond).render("p", variables=values)


def test_x1_tag_may_span_lines(tmp_path: Path) -> None:
    body = "{{#if #or[\n    a\n    b\n]}}\nY\n{{#endif}}"
    lib = _lib(tmp_path, p=("name: p\n" + _VARS, body))
    assert lib.render("p", variables={"b": 1}) == "Y"
    assert lib.render("p") == ""


def test_x1_closing_braces_inside_quotes_are_text(tmp_path: Path) -> None:
    assert _yn(tmp_path, 'name=="}}"', name="}}") == "Y"


def test_x1_space_after_if_required(tmp_path: Path) -> None:
    with pytest.raises(PromptSyntaxError, match="space after '#if'"):
        _lib(tmp_path, p=("name: p\n" + _VARS, "{{#if#or[a]}}x{{#endif}}"))


def test_x2_one_condition_per_if(tmp_path: Path) -> None:
    with pytest.raises(PromptSyntaxError, match="combine several conditions"):
        _cond(tmp_path, "a b")
    assert _yn(tmp_path, "#or[a b]", b=1) == "Y"


@pytest.mark.parametrize(
    ("cond", "values", "expected"),
    [
        ("price==100", {"price": 100}, "Y"),
        ("price!=100", {"price": 100}, "N"),
        ("price>100", {"price": 100.5}, "Y"),
        ("price<100", {"price": 100}, "N"),
        ("price>=100", {"price": 100}, "Y"),
        ("price<=100", {"price": 99}, "Y"),
        ("price>-2.5", {"price": 0}, "Y"),
        ("100<price", {"price": 101}, "Y"),
        ("a>=b", {"a": 2, "b": 2.0}, "Y"),
        ('market=="NSE"', {"market": "NSE"}, "Y"),
        ("market=='NSE'", {"market": "BSE"}, "N"),
        ('name=="Ana Lee"', {"name": "Ana Lee"}, "Y"),
        ('market>"A"', {"market": "B"}, "Y"),
    ],
)
def test_x3_x4_comparisons(
    tmp_path: Path, cond: str, values: dict[str, object], expected: str
) -> None:
    assert _yn(tmp_path, cond, **values) == expected


@pytest.mark.parametrize(
    ("cond", "values", "expected"),
    [
        ("#or[a b c]", {"b": "x"}, "Y"),
        ("#or[a b c]", {}, "N"),
        ("#and[a b]", {"a": 1, "b": 1}, "Y"),
        ("#and[a b]", {"a": 1}, "N"),
        ("#or[a]", {"a": 1}, "Y"),
        ("#and[a price>100]", {"a": 1, "price": 150}, "Y"),
        ('#or[#and[a b] market=="NSE"]', {"market": "NSE"}, "Y"),
        ("#and[#or[a b] #or[c price>1]]", {"b": 1, "price": 2}, "Y"),
        ("#and[#or[a b] #or[c price>1]]", {"b": 1, "price": 0}, "N"),
        ("#or[ a   b ]", {"b": 1}, "Y"),
    ],
)
def test_x5_x11_groups_and_nesting(
    tmp_path: Path, cond: str, values: dict[str, object], expected: str
) -> None:
    assert _yn(tmp_path, cond, **values) == expected


@pytest.mark.parametrize(
    ("cond", "match"),
    [
        ("a > b", "spaces are not allowed"),
        ("a> b", "missing a side"),
        ("#or[a > b c]", "spaces are not allowed"),
        ("a=b", "use == for equality"),
        ("a=>b", "unknown operator"),
        ("a<b<c", "more than one operator"),
        ("a b", "combine several conditions"),
        ("a]", "unexpected ']'"),
        ("#or[a b", "never closed with ']'"),
        ("#or[]", "empty"),
        ("#or [a]", "no space before"),
        ("#xor[a]", "unknown '#xor'"),
        ("#or[a]b", "unexpected"),
        ("a[b]", "unexpected '\\['"),
        ("5", "fixed value"),
        ('"NSE"', "fixed value"),
        ("1<2", "two fixed values"),
        ("a>b-c", "not a variable, a number or a quoted string"),
        ("a>1.", "not a variable, a number or a quoted string"),
        ("(or a b)", "not \\(or a b\\)"),
        ("", "empty condition"),
    ],
)
def test_x6_syntax_errors_at_load(tmp_path: Path, cond: str, match: str) -> None:
    with pytest.raises(PromptSyntaxError, match=match):
        _cond(tmp_path, cond)


def test_x6_unclosed_quote_or_tag(tmp_path: Path) -> None:
    with pytest.raises(PromptSyntaxError, match="never closed"):
        _lib(tmp_path, p=("name: p\n" + _VARS, '{{#if name=="x}}y{{#endif}}'))


def test_x6_error_shows_file_line_and_tag(tmp_path: Path) -> None:
    body = "line one\nline two\n{{#if a > b}}x{{#endif}}"
    _write(tmp_path, "p.md", "name: p\n" + _VARS, body)
    # header is 10 lines and the tag is the 3rd body line: line 13 of the file
    with pytest.raises(PromptSyntaxError, match=r"p\.md:13: .*'\{\{#if a > b\}\}'"):
        PromptLibrary(tmp_path)


def test_x6_syntax_error_is_a_format_error() -> None:
    assert issubclass(PromptSyntaxError, PromptFormatError)


def test_x7_condition_variables_must_be_declared(tmp_path: Path) -> None:
    with pytest.raises(PromptFormatError, match="not listed"):
        _cond(tmp_path, "#or[a undeclared>1]")


@pytest.mark.parametrize(
    ("values", "match"),
    [
        ({}, "'price', but it was not passed"),
        ({"price": None}, "'price', but it is None"),
    ],
)
def test_x8_missing_or_none_in_comparison_raises(
    tmp_path: Path, values: dict[str, object], match: str
) -> None:
    lib = _cond(tmp_path, "price>100")
    with pytest.raises(PromptConditionError, match=match):
        lib.render("p", variables=values)


def test_x8_bare_name_still_uses_truthiness(tmp_path: Path) -> None:
    assert _yn(tmp_path, "price") == "N"
    assert _yn(tmp_path, "price", price=None) == "N"


@pytest.mark.parametrize(
    ("cond", "values", "match"),
    [
        ("price>100", {"price": "120"}, "both sides must be numbers or both strings"),
        ('market=="NSE"', {"market": 5}, "both sides must be"),
        ("a==b", {"a": 1, "b": "1"}, "both sides must be"),
        ("a==1", {"a": True}, "only numbers and strings"),
        ("a==b", {"a": [1], "b": [1]}, "only numbers and strings"),
    ],
)
def test_x9_type_mismatch_raises(
    tmp_path: Path, cond: str, values: dict[str, object], match: str
) -> None:
    lib = _cond(tmp_path, cond)
    with pytest.raises(PromptConditionError, match=match):
        lib.render("p", variables=values)


def test_x9_strings_compare_as_text(tmp_path: Path) -> None:
    assert _yn(tmp_path, "a<b", a="10", b="9") == "Y"


def test_x9_condition_error_is_a_variable_error() -> None:
    assert issubclass(PromptConditionError, PromptVariableError)


def test_x10_no_short_circuit_in_groups(tmp_path: Path) -> None:
    lib = _cond(tmp_path, "#or[a price>1]")
    with pytest.raises(PromptConditionError, match="price"):
        lib.render("p", variables={"a": 1})
    lib = _cond(tmp_path, "#and[price price>1]")
    with pytest.raises(PromptConditionError, match="price"):
        lib.render("p")


def test_x10_guard_with_nesting(tmp_path: Path) -> None:
    body = "{{#if price}}{{#if price>1}}big{{else}}small{{#endif}}{{#endif}}"
    lib = _lib(tmp_path, p=("name: p\n" + _VARS, body))
    assert lib.render("p") == ""
    assert lib.render("p", variables={"price": 5}) == "big"


def test_x10_unrendered_branch_not_evaluated(tmp_path: Path) -> None:
    body = "{{#if a}}{{#if price>1}}x{{#endif}}{{else}}no{{#endif}}"
    lib = _lib(tmp_path, p=("name: p\n" + _VARS, body))
    assert lib.render("p") == "no"


def test_x12_line_rules_apply_to_expressions(tmp_path: Path) -> None:
    body = "A\n{{#if price>5}}P{{#endif}}\n{{#if #or[a b]}}\nAB\n{{#endif}}\nB"
    lib = _lib(tmp_path, p=("name: p\n" + _VARS, body))
    assert lib.render("p", variables={"price": 1}) == "A\nB"
    assert lib.render("p", variables={"price": 9, "a": 1}) == "A\nP\nAB\nB"


# === 9. Retrieval API ========================================================


def test_a1_prompt_library_cached_per_subdir() -> None:
    assert prompt_library() is prompt_library()
    assert prompt_library("research") is not prompt_library()
    assert "equity_analyst" in prompt_library("research").names()


def test_a3_introspection(tmp_path: Path) -> None:
    lib = _tone_lib(tmp_path)
    assert lib.names() == ["a", "tone"]
    assert lib.scopes("missing") == []
    h = lib.header("tone", "casual")
    assert (h.name, h.scope, h.declared) == ("tone", "casual", frozenset())
    with pytest.raises(PromptResolutionError):
        lib.header("missing")


def test_a4_variable_introspection_follows_scopes(tmp_path: Path) -> None:
    lib = _lib(
        tmp_path,
        a=("name: a", "{t}"),
        t1=("name: t\nscope: p\n" + _req("pv"), "{pv}"),
        t2=("name: t\nscope: q\n" + _opt("qv"), "{{qv}}"),
    )
    assert lib.required_variables("a", scopes={"t": "p"}) == {"pv"}
    assert lib.optional_variables("a", scopes={"t": "q"}) == {"qv"}
    assert lib.required_variables("t", "q") == set()


def test_a5_render_rereads_bodies(tmp_path: Path) -> None:
    lib = _lib(tmp_path, a=("name: a", "v1"))
    _write(tmp_path, "a.md", "name: a", "v2")
    assert lib.render("a") == "v2"


def test_a6_load_prompt_returns_raw_file() -> None:
    raw = load_prompt("research", "research_guidelines")
    assert raw.startswith("<!--") and "name: research_guidelines" in raw
    with pytest.raises(FileNotFoundError):
        load_prompt("research", "does_not_exist")


def test_a7_bundled_templates_valid() -> None:
    out = prompt_library().render("equity_analyst", variables={"today": "2026-01-01"})
    assert "2026-01-01" in out
    assert "Cite the source" in out


# === 10. Errors ===============================================================


def test_e2_to_e4_are_value_errors() -> None:
    for exc in (PromptFormatError, PromptResolutionError, PromptVariableError):
        assert issubclass(exc, ValueError)


def test_e_messages_name_the_file(tmp_path: Path) -> None:
    _write(tmp_path, "broken.md", "name: a", "{{#if x}}")
    with pytest.raises(PromptFormatError, match=r"broken\.md"):
        PromptLibrary(tmp_path)
