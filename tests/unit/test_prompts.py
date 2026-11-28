from pathlib import Path

import pytest

from equityresearch.prompts import (
    PromptFormatError,
    PromptLibrary,
    PromptResolutionError,
    PromptVariableError,
    prompt_library,
)


def _write(root: Path, fname: str, header: str, body: str) -> None:
    (root / fname).write_text(f"<!--\n{header}\n-->\n{body}\n", encoding="utf-8")


def test_render_with_include(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", "name: a\nvariables:\n  - who", "Hi {who}\n\n{b}")
    _write(tmp_path, "b.md", "name: b", 'Bye {"literal": 1}')
    lib = PromptLibrary(tmp_path)
    assert lib.render("a", variables={"who": "you"}) == 'Hi you\n\nBye {"literal": 1}'


def test_missing_variable(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", "name: a\nvariables:\n  - who", "Hi {who}")
    with pytest.raises(PromptVariableError):
        PromptLibrary(tmp_path).render("a")


def test_unknown_include(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", "name: a", "{nope}")
    with pytest.raises(PromptFormatError):
        PromptLibrary(tmp_path)


def test_cycle(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", "name: a", "{b}")
    _write(tmp_path, "b.md", "name: b", "{a}")
    with pytest.raises(PromptResolutionError):
        PromptLibrary(tmp_path)


def test_scoped_include(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", "name: a", "{tone}")
    _write(tmp_path, "t1.md", "name: tone\nscope: formal", "Dear sir")
    _write(tmp_path, "t2.md", "name: tone\nscope: casual", "Hey")
    lib = PromptLibrary(tmp_path)
    assert lib.render("a", scopes={"tone": "casual"}) == "Hey"


def test_bundled_templates_valid() -> None:
    out = prompt_library().render("equity_analyst", variables={"today": "2026-01-01"})
    assert "2026-01-01" in out
