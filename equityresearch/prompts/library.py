"""Composable `.md` prompt fragments.

Each file has an HTML-comment header and a body::

    <!--
    name: research_core
    scope: default
    description: optional
    variables:
      - user_request
    -->
    The task is: {user_request}

    {other_fragment}

A standalone `{token}` is a variable if declared, else an include of the
fragment with that name. Braces touching other characters stay literal.
`(name, scope)` is unique; pick a scope per include via `scopes=`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from equityresearch.config import get_settings

DEFAULT_SCOPE = "default"

_HEADER_RE = re.compile(r"\A\s*<!--(.*?)-->", re.DOTALL)
_LIST_ITEM_RE = re.compile(r"^-\s*(.+)$")
_TOKEN_RE = re.compile(r"(?<![^\n ])\{([A-Za-z_][A-Za-z0-9_]*)\}(?=[\n ]|$)")

_Key = tuple[str, str]


class PromptFormatError(ValueError):
    """Malformed header/layout, or two fragments share a key."""


class PromptResolutionError(ValueError):
    """Unknown include, unresolved scope, or include cycle."""


class PromptVariableError(ValueError):
    """Variables passed to `render()` don't match what the tree declares."""


@dataclass(frozen=True)
class PromptHeader:
    """Parsed fragment header."""

    name: str
    scope: str
    description: str
    variables: frozenset[str]


@dataclass(frozen=True)
class _Entry:
    path: Path
    header: PromptHeader
    include_names: frozenset[str]


def _dequote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _unique_tokens(body: str) -> list[str]:
    return list(dict.fromkeys(m.group(1) for m in _TOKEN_RE.finditer(body)))


def _fmt_key(key: _Key) -> str:
    name, scope = key
    return repr(name) if scope == DEFAULT_SCOPE else f"{name!r} (scope {scope!r})"


def _split_header(text: str, path: Path) -> tuple[str, str]:
    match = _HEADER_RE.match(text)
    if not match:
        raise PromptFormatError(f"{path}: missing '<!-- ... -->' header at top")
    return match.group(1), text[match.end() :].strip()


def _parse_header(text: str, path: Path) -> PromptHeader:
    section, _ = _split_header(text, path)
    fields: dict[str, str] = {}
    variables: list[str] = []
    lines = section.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line:
            continue
        if ":" not in line:
            raise PromptFormatError(f"{path}: bad header line {line!r}")
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "variables":
            if value:
                raise PromptFormatError(
                    f"{path}: 'variables:' expects a '- item' list, got {value!r}"
                )
            while i < len(lines):
                item = lines[i].strip()
                if not item:
                    i += 1
                    continue
                m = _LIST_ITEM_RE.match(item)
                if not m:
                    break
                i += 1
                variables.append(_dequote(m.group(1).strip()))
            continue
        fields[key] = _dequote(value)

    name = fields.get("name", "").strip()
    if not name:
        raise PromptFormatError(f"{path}: header needs a non-empty 'name'")
    for var in variables:
        if not var.isidentifier():
            raise PromptFormatError(f"{path}: {var!r} is not a valid identifier")
    if len(set(variables)) != len(variables):
        raise PromptFormatError(f"{path}: duplicate entry in 'variables:'")
    return PromptHeader(
        name=name,
        scope=fields.get("scope", "").strip() or DEFAULT_SCOPE,
        description=fields.get("description", ""),
        variables=frozenset(variables),
    )


class PromptLibrary:
    """Directory of headed `.md` fragments composed via `{include}`.

    The whole directory is validated on construction; only headers are kept
    in memory. `render()` re-reads the files it needs.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)
        if not self._root.is_dir():
            raise NotADirectoryError(f"prompt root is not a directory: {self._root}")

        self._entries: dict[_Key, _Entry] = {}
        self._scopes_by_name: dict[str, list[str]] = {}

        bodies: dict[_Key, str] = {}
        for path in sorted(self._root.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            header = _parse_header(text, path)
            key = (header.name, header.scope)
            if key in self._entries:
                raise PromptFormatError(
                    f"duplicate (name={header.name!r}, scope={header.scope!r}): "
                    f"{self._entries[key].path} and {path}"
                )
            _, bodies[key] = _split_header(text, path)
            self._entries[key] = _Entry(path, header, frozenset())
            self._scopes_by_name.setdefault(header.name, []).append(header.scope)
        for scope_list in self._scopes_by_name.values():
            scope_list.sort()

        for key, body in bodies.items():
            entry = self._entries[key]
            includes = []
            for token in _unique_tokens(body):
                if token in entry.header.variables:
                    continue
                if token not in self._scopes_by_name:
                    raise PromptFormatError(
                        f"{_fmt_key(key)} ({entry.path}): {{{token}}} is neither a "
                        f"declared variable nor a fragment name"
                    )
                includes.append(token)
            self._entries[key] = _Entry(entry.path, entry.header, frozenset(includes))

        self._check_unambiguous_cycles()

    def names(self) -> list[str]:
        """Returns every fragment name, sorted."""
        return sorted(self._scopes_by_name)

    def scopes(self, name: str) -> list[str]:
        """Returns the scopes registered for `name` (empty if unknown)."""
        return list(self._scopes_by_name.get(name, ()))

    def header(self, name: str, scope: str | None = None) -> PromptHeader:
        """Returns the header of `(name, scope)`."""
        return self._entries[self._resolve_target(name, scope)].header

    def required_variables(
        self,
        name: str,
        scope: str | None = None,
        *,
        scopes: Mapping[str, str] | None = None,
    ) -> set[str]:
        """Returns every variable `render(name, ...)` will require."""
        return self._walk(self._resolve_target(name, scope), dict(scopes or {}), ())

    def render(
        self,
        name: str,
        *,
        scope: str | None = None,
        variables: Mapping[str, object] | None = None,
        scopes: Mapping[str, str] | None = None,
    ) -> str:
        """Renders a fragment and its includes, leaves first.

        Args:
            name: Fragment name.
            scope: Fragment scope; required if `name` has several.
            variables: Exactly the union of variables declared across the tree.
            scopes: Scope to use per included name when it is ambiguous.

        Returns:
            The rendered prompt.

        Raises:
            PromptVariableError: Missing or unexpected variables.
            PromptResolutionError: Unresolvable include or cycle.
        """
        scope_map = dict(scopes or {})
        values = dict(variables or {})
        key = self._resolve_target(name, scope)

        required = self._walk(key, scope_map, ())
        missing, unexpected = required - set(values), set(values) - required
        if missing or unexpected:
            detail = []
            if missing:
                detail.append(f"missing {sorted(missing)}")
            if unexpected:
                detail.append(f"unexpected {sorted(unexpected)}")
            raise PromptVariableError(
                f"{_fmt_key(key)}: {', '.join(detail)} (needs {sorted(required)})"
            )
        return self._render(key, values, scope_map, {})

    def _resolve_target(self, name: str, scope: str | None) -> _Key:
        known = self._scopes_by_name.get(name)
        if not known:
            raise PromptResolutionError(f"no fragment {name!r} (have {self.names()})")
        if scope is not None:
            if scope not in known:
                raise PromptResolutionError(
                    f"no fragment {name!r} with scope {scope!r} (have {known})"
                )
            return (name, scope)
        if len(known) > 1:
            raise PromptResolutionError(f"{name!r} has scopes {known}; pass scope=...")
        return (name, known[0])

    def _resolve_include(
        self, token: str, scope_map: Mapping[str, str], referrer: _Key
    ) -> _Key:
        known = self._scopes_by_name.get(token)
        if not known:
            raise PromptResolutionError(
                f"{_fmt_key(referrer)} includes unknown {{{token}}}"
            )
        if len(known) == 1:
            return (token, known[0])
        chosen = scope_map.get(token)
        if chosen is None:
            raise PromptResolutionError(
                f"{_fmt_key(referrer)} includes {{{token}}}, ambiguous across "
                f"{known}; pass scopes={{{token!r}: <scope>}}"
            )
        if chosen not in known:
            raise PromptResolutionError(
                f"{_fmt_key(referrer)}: {token!r} has no scope {chosen!r} ({known})"
            )
        return (token, chosen)

    def _read_body(self, key: _Key) -> str:
        path = self._entries[key].path
        return _split_header(path.read_text(encoding="utf-8"), path)[1]

    def _walk(
        self, key: _Key, scope_map: Mapping[str, str], stack: tuple[_Key, ...]
    ) -> set[str]:
        if key in stack:
            trail = " -> ".join(_fmt_key(k) for k in (*stack, key))
            raise PromptResolutionError(f"include cycle: {trail}")
        entry = self._entries[key]
        required = set(entry.header.variables)
        for token in entry.include_names:
            child = self._resolve_include(token, scope_map, key)
            required |= self._walk(child, scope_map, (*stack, key))
        return required

    def _render(
        self,
        key: _Key,
        values: Mapping[str, object],
        scope_map: Mapping[str, str],
        memo: dict[_Key, str],
    ) -> str:
        if key in memo:
            return memo[key]
        declared = self._entries[key].header.variables

        def substitute(match: re.Match[str]) -> str:
            token = match.group(1)
            if token in declared:
                return str(values[token])
            child = self._resolve_include(token, scope_map, key)
            return self._render(child, values, scope_map, memo)

        memo[key] = _TOKEN_RE.sub(substitute, self._read_body(key))
        return memo[key]

    def _check_unambiguous_cycles(self) -> None:
        # Cycles through single-scope includes are always real; ambiguous ones
        # are caught by `_walk` once a scope is chosen.
        white, grey, black = 0, 1, 2
        color = dict.fromkeys(self._entries, white)
        stack: list[_Key] = []

        def visit(key: _Key) -> None:
            color[key] = grey
            stack.append(key)
            for token in self._entries[key].include_names:
                scope_list = self._scopes_by_name[token]
                if len(scope_list) != 1:
                    continue
                child = (token, scope_list[0])
                if color[child] == grey:
                    at = stack.index(child)
                    trail = " -> ".join(_fmt_key(k) for k in (*stack[at:], child))
                    raise PromptResolutionError(f"include cycle: {trail}")
                if color[child] == white:
                    visit(child)
            stack.pop()
            color[key] = black

        for key in self._entries:
            if color[key] == white:
                visit(key)


@cache
def load_prompt(group: str, name: str) -> str:
    """Returns the raw text of `<prompts_dir>/<group>/<name>.md`."""
    path = get_settings().prompts_dir / group / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"No prompt file at {path}")
    return path.read_text(encoding="utf-8").strip()


@cache
def prompt_library(*subdirs: str) -> PromptLibrary:
    """Returns a cached, validated `PromptLibrary` under `prompts_dir`."""
    return PromptLibrary(get_settings().prompts_dir.joinpath(*subdirs))
