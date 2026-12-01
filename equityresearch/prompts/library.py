"""Prompt handling classes."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from equityresearch.config import get_settings

DEFAULT_SCOPE = "default"

_HEADER_RE = re.compile(r"\A\s*<!--(.*?)-->", re.DOTALL)
_LIST_ITEM_RE = re.compile(r"^-\s*(.+)$")
_TOKEN_RE = re.compile(r"(?<![^\n ])\{([A-Za-z_][A-Za-z0-9_]*)\}(?=[\n ]|$)")
_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_TAG_RE = re.compile(
    r"\{\{\s*(?:"
    rf"#if\s+(?P<if>{_IDENT})|(?P<else>else)|(?P<end>/if)|(?P<var>{_IDENT})"
    r")\s*\}\}"
)
_STRAY_TAG_RE = re.compile(r"\{\{\s*[#/]")
_LIST_KEYS = ("variables", "optional")

_Key = tuple[str, str]
_Piece = str | tuple[str, str]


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
    optional: frozenset[str] = frozenset()

    @property
    def declared(self) -> frozenset[str]:
        """Required and optional variables together."""
        return self.variables | self.optional


@dataclass(frozen=True)
class _Text:
    text: str


@dataclass(frozen=True)
class _Var:
    name: str


@dataclass(frozen=True)
class _If:
    name: str
    then: tuple[_Node, ...]
    otherwise: tuple[_Node, ...]
    # Text that follows the block on its line ("\n" or ""), kept only if the
    # block renders non-blank. Set when the block spans a whole line.
    newline: str | None


_Node = _Text | _Var | _If


@dataclass(frozen=True)
class _Entry:
    path: Path
    header: PromptHeader
    include_names: frozenset[str]
    has_blocks: bool


def _dequote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _fmt_key(key: _Key) -> str:
    name, scope = key
    return repr(name) if scope == DEFAULT_SCOPE else f"{name!r} (scope {scope!r})"


def _truthy(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return bool(value)


def _fmt_value(value: object) -> str:
    return "" if value is None else str(value)


def _split_header(text: str, path: Path) -> tuple[str, str]:
    match = _HEADER_RE.match(text)
    if not match:
        raise PromptFormatError(f"{path}: missing '<!-- ... -->' header at top")
    return match.group(1), text[match.end() :].strip()


def _parse_header(text: str, path: Path) -> PromptHeader:
    """Convert prompt header string to PromptHeader data class and validate headers if it won't follow then it will
    raise PromptFormatError exception.

    Arg:
        text - header text
        path - prompt path
    Return:
        PromptHeader
    """
    section, _ = _split_header(text, path)
    fields: dict[str, str] = {}
    lists: dict[str, list[str]] = {k: [] for k in _LIST_KEYS}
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
        if key in lists:
            if value:
                raise PromptFormatError(
                    f"{path}: '{key}:' expects a '- item' list, got {value!r}"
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
                lists[key].append(_dequote(m.group(1).strip()))
            continue
        fields[key] = _dequote(value)

    name = fields.get("name", "").strip()
    if not name:
        raise PromptFormatError(f"{path}: header needs a non-empty 'name'")
    for key, items in lists.items():
        for var in items:
            if not re.fullmatch(_IDENT, var):
                raise PromptFormatError(
                    f"{path}: {var!r} is not a valid name (use A-Z, a-z, 0-9, _; "
                    f"not starting with a digit)"
                )
        if len(set(items)) != len(items):
            raise PromptFormatError(f"{path}: duplicate entry in '{key}:'")
    both = set(lists["variables"]) & set(lists["optional"])
    if both:
        raise PromptFormatError(
            f"{path}: {sorted(both)} listed in both 'variables:' and 'optional:'"
        )
    return PromptHeader(
        name=name,
        scope=fields.get("scope", "").strip() or DEFAULT_SCOPE,
        description=fields.get("description", ""),
        variables=frozenset(lists["variables"]),
        optional=frozenset(lists["optional"]),
    )


def _lex(body: str) -> list[_Piece]:
    pieces: list[_Piece] = []
    pos = 0
    for m in _TAG_RE.finditer(body):
        if m.start() > pos:
            pieces.append(body[pos : m.start()])
        kind = next(k for k in ("if", "else", "end", "var") if m.group(k))
        pieces.append((kind, m.group(kind) if kind in ("if", "var") else ""))
        pos = m.end()
    if pos < len(body):
        pieces.append(body[pos:])
    return pieces


def _is_block_tag(piece: _Piece) -> bool:
    return isinstance(piece, tuple) and piece[0] != "var"


def _starts_line(pieces: Sequence[_Piece], i: int) -> bool:
    if i == 0:
        return True
    prev = pieces[i - 1]
    if not isinstance(prev, str):
        return False
    tail = prev.rsplit("\n", 1)
    return (len(tail) == 2 or i - 1 == 0) and not tail[-1].strip()


def _ends_line(pieces: Sequence[_Piece], i: int) -> bool:
    if i == len(pieces) - 1:
        return True
    nxt = pieces[i + 1]
    if not isinstance(nxt, str):
        return False
    head = nxt.split("\n", 1)
    return (len(head) == 2 or i + 1 == len(pieces) - 1) and not head[0].strip()


def _parse_body(body: str, path: Path) -> tuple[_Node, ...]:
    pieces = _lex(body)

    # Lines holding nothing but one block tag disappear entirely.
    standalone = {
        i
        for i, p in enumerate(pieces)
        if _is_block_tag(p) and _starts_line(pieces, i) and _ends_line(pieces, i)
    }
    starts = {i for i in range(len(pieces)) if _starts_line(pieces, i)}
    ends = {i for i in range(len(pieces)) if _ends_line(pieces, i)}
    text: list[_Piece] = list(pieces)
    for i in standalone:
        if i > 0:
            prev = text[i - 1]
            assert isinstance(prev, str)
            text[i - 1] = prev[: prev.rfind("\n") + 1]
        if i < len(text) - 1:
            nxt = text[i + 1]
            assert isinstance(nxt, str)
            text[i + 1] = nxt[nxt.find("\n") + 1 :] if "\n" in nxt else ""

    root: list[_Node] = []
    # Each frame: (if-name, opener index, then-nodes, else-nodes or None).
    stack: list[tuple[str, int, list[_Node], list[_Node] | None]] = []

    def sink() -> list[_Node]:
        if not stack:
            return root
        _, _, then, other = stack[-1]
        return then if other is None else other

    skip_newline = False
    for i, piece in enumerate(text):
        if isinstance(piece, str):
            if skip_newline and piece.startswith("\n"):
                piece = piece[1:]
            skip_newline = False
            if piece:
                if _STRAY_TAG_RE.search(piece):
                    raise PromptFormatError(
                        f"{path}: unsupported '{{{{#...}}}}' or '{{{{/...}}}}' tag in "
                        f"{piece.strip()[:60]!r}; only {{{{#if x}}}}, {{{{else}}}} "
                        f"and {{{{/if}}}} exist"
                    )
                sink().append(_Text(piece))
            continue
        skip_newline = False
        kind, name = piece
        if kind == "var":
            sink().append(_Var(name))
        elif kind == "if":
            stack.append((name, i, [], None))
        elif kind == "else":
            if not stack:
                raise PromptFormatError(f"{path}: '{{{{else}}}}' outside an if-block")
            if stack[-1][3] is not None:
                raise PromptFormatError(
                    f"{path}: second '{{{{else}}}}' in '{{{{#if {stack[-1][0]}}}}}'"
                )
            n, at, then, _ = stack.pop()
            stack.append((n, at, then, []))
        else:  # end
            if not stack:
                raise PromptFormatError(f"{path}: '{{{{/if}}}}' without '{{{{#if}}}}'")
            n, at, then, other = stack.pop()
            newline = None
            whole_line = at in starts and i in ends
            if whole_line and at not in standalone and i not in standalone:
                nxt = text[i + 1] if i + 1 < len(text) else ""
                newline = "\n" if isinstance(nxt, str) and nxt.startswith("\n") else ""
                skip_newline = True
            sink().append(_If(n, tuple(then), tuple(other or ()), newline))
    if stack:
        raise PromptFormatError(
            f"{path}: unclosed '{{{{#if {stack[-1][0]}}}}}' (missing '{{{{/if}}}}')"
        )
    return tuple(root)


def _iter_nodes(nodes: Sequence[_Node]) -> Iterator[_Node]:
    for node in nodes:
        yield node
        if isinstance(node, _If):
            yield from _iter_nodes(node.then)
            yield from _iter_nodes(node.otherwise)


def _scan(nodes: Sequence[_Node]) -> tuple[list[str], set[str], bool]:
    """Returns (`{token}`s in order, `{{var}}`/`#if` names, has-blocks)."""
    tokens: dict[str, None] = {}
    names: set[str] = set()
    has_blocks = False
    for node in _iter_nodes(nodes):
        if isinstance(node, _Text):
            tokens.update(
                dict.fromkeys(m.group(1) for m in _TOKEN_RE.finditer(node.text))
            )
        else:
            names.add(node.name)
            has_blocks = has_blocks or isinstance(node, _If)
    return list(tokens), names, has_blocks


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

        trees: dict[_Key, tuple[_Node, ...]] = {}
        for path in sorted(self._root.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            header = _parse_header(text, path)
            key = (header.name, header.scope)
            if key in self._entries:
                raise PromptFormatError(
                    f"duplicate (name={header.name!r}, scope={header.scope!r}): "
                    f"{self._entries[key].path} and {path}"
                )
            trees[key] = _parse_body(_split_header(text, path)[1], path)
            self._entries[key] = _Entry(path, header, frozenset(), False)
            self._scopes_by_name.setdefault(header.name, []).append(header.scope)
        for scope_list in self._scopes_by_name.values():
            scope_list.sort()

        for key, tree in trees.items():
            entry = self._entries[key]
            declared = entry.header.declared
            tokens, names, has_blocks = _scan(tree)
            undeclared = names - declared
            if undeclared:
                raise PromptFormatError(
                    f"{_fmt_key(key)} ({entry.path}): {sorted(undeclared)} used in "
                    f"'{{{{...}}}}' but not listed under 'variables:' or 'optional:'"
                )
            includes = []
            for token in tokens:
                if token in declared:
                    continue
                if token not in self._scopes_by_name:
                    raise PromptFormatError(
                        f"{_fmt_key(key)} ({entry.path}): {{{token}}} is neither a "
                        f"declared variable nor a fragment name"
                    )
                includes.append(token)
            self._entries[key] = _Entry(
                entry.path, entry.header, frozenset(includes), has_blocks
            )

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
        key = self._resolve_target(name, scope)
        return self._walk(key, dict(scopes or {}), ())[0]

    def optional_variables(
        self,
        name: str,
        scope: str | None = None,
        *,
        scopes: Mapping[str, str] | None = None,
    ) -> set[str]:
        """Returns every variable `render(name, ...)` accepts but can do without."""
        key = self._resolve_target(name, scope)
        required, optional = self._walk(key, dict(scopes or {}), ())
        return optional - required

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
            variables: Every required variable in the tree, plus any optional
                ones you have. Optional ones may be omitted or `None`.
            scopes: Scope to use per included name when it is ambiguous so basically using this you can extract
                conditional scope include which help we can reuse prompt.

        Returns:
            The rendered prompt.

        Raises:
            PromptVariableError: Missing or unexpected variables.
            PromptResolutionError: Unresolvable include or cycle.
        """
        scope_map = dict(scopes or {})
        values = dict(variables or {})
        key = self._resolve_target(name, scope)

        required, optional = self._walk(key, scope_map, ())
        missing = required - set(values)
        unexpected = set(values) - required - optional
        if missing or unexpected:
            detail = []
            if missing:
                detail.append(f"missing {sorted(missing)}")
            if unexpected:
                detail.append(f"unexpected {sorted(unexpected)}")
            raise PromptVariableError(
                f"{_fmt_key(key)}: {', '.join(detail)} (needs {sorted(required)}"
                f", accepts {sorted(optional - required)})"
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

    def _read_tree(self, key: _Key) -> tuple[_Node, ...]:
        path = self._entries[key].path
        return _parse_body(
            _split_header(path.read_text(encoding="utf-8"), path)[1], path
        )

    def _walk(
        self, key: _Key, scope_map: Mapping[str, str], stack: tuple[_Key, ...]
    ) -> tuple[set[str], set[str]]:
        """Returns (required, optional) variables across the include tree."""
        if key in stack:
            trail = " -> ".join(_fmt_key(k) for k in (*stack, key))
            raise PromptResolutionError(f"include cycle: {trail}")
        entry = self._entries[key]
        required = set(entry.header.variables)
        optional = set(entry.header.optional)
        for token in entry.include_names:
            child = self._resolve_include(token, scope_map, key)
            child_req, child_opt = self._walk(child, scope_map, (*stack, key))
            required |= child_req
            optional |= child_opt
        return required, optional

    def _render(
        self,
        key: _Key,
        values: Mapping[str, object],
        scope_map: Mapping[str, str],
        memo: dict[_Key, str],
    ) -> str:
        if key in memo:
            return memo[key]
        entry = self._entries[key]
        declared = entry.header.declared

        def substitute(match: re.Match[str]) -> str:
            token = match.group(1)
            if token in declared:
                return _fmt_value(values.get(token))
            child = self._resolve_include(token, scope_map, key)
            return self._render(child, values, scope_map, memo)

        def render_nodes(nodes: Sequence[_Node]) -> str:
            parts: list[str] = []
            for node in nodes:
                if isinstance(node, _Text):
                    parts.append(_TOKEN_RE.sub(substitute, node.text))
                elif isinstance(node, _Var):
                    parts.append(_fmt_value(values.get(node.name)))
                else:
                    branch = (
                        node.then if _truthy(values.get(node.name)) else node.otherwise
                    )
                    out = render_nodes(branch)
                    if node.newline is None:
                        parts.append(out)
                    elif out.strip():
                        parts.append(out + node.newline)
            return "".join(parts)

        out = render_nodes(self._read_tree(key))
        if entry.has_blocks:
            # Removed sections can leave stacked or edge blank lines.
            out = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", out).strip("\n")
        memo[key] = out
        return out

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
