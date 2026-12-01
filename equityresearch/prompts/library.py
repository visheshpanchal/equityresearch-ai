"""Prompt handling classes."""

from __future__ import annotations

import operator
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, NoReturn

from equityresearch.config import get_settings
from equityresearch.prompts.model import (
    PromptHeader,
    _Compare,
    _Cond,
    _Entry,
    _Group,
    _If,
    _Key,
    _Lit,
    _Node,
    _Operand,
    _Piece,
    _Ref,
    _Tag,
    _Text,
    _Truthy,
    _Var,
)

DEFAULT_SCOPE = "default"

_HEADER_RE = re.compile(r"\A\s*<!--(.*?)-->", re.DOTALL)
_LIST_ITEM_RE = re.compile(r"^-\s*(.+)$")
_TOKEN_RE = re.compile(r"(?<![^\n ])\{([A-Za-z_][A-Za-z0-9_]*)\}(?=[\n ]|$)")
_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_IDENT_RE = re.compile(_IDENT)
_SIMPLE_TAG_RE = re.compile(
    r"\{\{\s*(?:"
    rf"(?P<else>else)|(?P<end>#endif)|(?P<var>{_IDENT})"
    r")\s*\}\}"
)
_IF_OPEN_RE = re.compile(r"\{\{\s*#if\b")
_OLD_END_RE = re.compile(r"\{\{\s*/if\s*\}\}")
_STRAY_TAG_RE = re.compile(r"\{\{\s*[#/]")
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_LIST_KEYS = ("variables", "optional")

# Two-character operators first so '>=' is not read as '>'.
_OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
}
_OP_CHARS = "=!<>"


class PromptFormatError(ValueError):
    """Malformed header/layout, or two fragments share a key."""


class PromptSyntaxError(PromptFormatError):
    """Bad tag or `{{#if ...}}` condition in a prompt body (raised at load)."""


class PromptResolutionError(ValueError):
    """Unknown include, unresolved scope, or include cycle."""


class PromptVariableError(ValueError):
    """Variables passed to `render()` don't match what the tree declares."""


class PromptConditionError(PromptVariableError):
    """A comparison got a missing/`None` value or mismatched types (at render)."""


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
    return match.group(1), text[match.end():].strip()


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


def _body_start_line(text: str) -> int:
    """1-based line in the file where the stripped body starts."""
    match = _HEADER_RE.match(text)
    if not match:
        return 1
    rest = text[match.end():]
    skipped = len(rest) - len(rest.lstrip())
    return text.count("\n", 0, match.end() + skipped) + 1


# --- conditions ---------------------------------------------------------------


class _CondParser:
    """Parses the text between `{{#if` and `}}`.

    Grammar (whitespace separates group items, never anything else)::

        cond       := group | comparison | name
        group      := '#or[' cond (WS cond)* ']' | '#and[' ... ']'
        comparison := operand OP operand          (no spaces)
        operand    := name | number | "string" | 'string'
        OP         := == != >= <= > <
    """

    def __init__(self, text: str, fail: Callable[[str], NoReturn]) -> None:
        self.s = text
        self.i = 0
        self.fail = fail

    def parse(self) -> _Cond:
        self._skip_ws()
        if self.i >= len(self.s):
            self.fail("empty condition")
        cond = self._cond()
        self._skip_ws()
        if self.i < len(self.s):
            rest = self.s[self.i:]
            if rest[0] in _OP_CHARS:
                self.fail(
                    "spaces are not allowed inside a comparison "
                    f"(near {rest.split()[0]!r}); write it as a>b"
                )
            if rest[0] == "]":
                self.fail("unexpected ']' with no matching '#or[' or '#and['")
            self.fail(
                f"unexpected {rest.split()[0]!r} after the condition; combine "
                "several conditions with #or[...] or #and[...]"
            )
        return cond

    def _skip_ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def _cond(self) -> _Cond:
        for kind in ("or", "and"):
            if self.s.startswith(f"#{kind}[", self.i):
                self.i += len(kind) + 2
                return self._group(kind)
        if self.s.startswith("#", self.i):
            word = self._word()
            if word in ("#or", "#and"):
                self.fail(f"write {word}[...] with no space before '['")
            self.fail(f"unknown {word!r}; only #or[...] and #and[...] exist")
        return self._atom(self._word())

    def _group(self, kind: str) -> _Group:
        items: list[_Cond] = []
        while True:
            self._skip_ws()
            if self.i >= len(self.s):
                self.fail(f"'#{kind}[' is never closed with ']'")
            if self.s[self.i] == "]":
                self.i += 1
                break
            items.append(self._cond())
            if self.i < len(self.s) and not (
                    self.s[self.i].isspace() or self.s[self.i] == "]"
            ):
                self.fail(
                    f"missing space before {self.s[self.i:].split()[0]!r} "
                    f"inside #{kind}[...]"
                )
        if not items:
            self.fail(f"'#{kind}[]' is empty; give at least one condition")
        return _Group(kind, tuple(items))

    def _word(self) -> str:
        """Reads up to whitespace or a bracket, keeping quoted text intact."""
        start, quote = self.i, ""
        while self.i < len(self.s):
            c = self.s[self.i]
            if quote:
                if c == quote:
                    quote = ""
            elif c in "\"'":
                quote = c
            elif c.isspace() or c in "[]":
                break
            self.i += 1
        if quote:
            self.fail(f"unclosed quote in {self.s[start: self.i]!r}")
        return self.s[start: self.i]

    def _atom(self, word: str) -> _Cond:
        if self.i < len(self.s) and self.s[self.i] == "[":
            self.fail(
                f"unexpected '[' after {word!r}; groups are written "
                "#or[...] or #and[...]"
            )
        if not word:
            self.fail("expected a condition")
        if word.startswith("("):
            self.fail(f"{word!r}: write #or[a b] / #and[a b], not (or a b)")
        found = self._find_op(word)
        if found is None:
            if _IDENT_RE.fullmatch(word):
                return _Truthy(word)
            if self._literal(word) is not None:
                self.fail(
                    f"{word!r} is a fixed value, not a condition; compare it "
                    f"with a variable, e.g. x=={word}"
                )
            self.fail(f"{word!r} is not a variable name or a comparison")
        op, at = found
        left_text, right_text = word[:at], word[at + len(op):]
        if not left_text or not right_text:
            self.fail(
                f"comparison {word!r} is missing a side; spaces are not allowed "
                f"inside a comparison, write it as a{op}b"
            )
        if self._find_op(right_text) is not None:
            self.fail(
                f"{word!r} has more than one operator; use #and[...] to "
                "combine comparisons"
            )
        left, right = self._operand(left_text, word), self._operand(right_text, word)
        if isinstance(left, _Lit) and isinstance(right, _Lit):
            self.fail(f"{word!r} compares two fixed values; use a variable")
        return _Compare(left, op, right, word)

    def _find_op(self, word: str) -> tuple[str, int] | None:
        quote = ""
        for at, c in enumerate(word):
            if quote:
                if c == quote:
                    quote = ""
            elif c in "\"'":
                quote = c
            elif c in _OP_CHARS:
                for op in _OPERATORS:
                    if word.startswith(op, at):
                        return op, at
                hint = " (use == for equality)" if c == "=" else ""
                self.fail(
                    f"unknown operator in {word!r}{hint}; "
                    f"allowed: {' '.join(_OPERATORS)}"
                )
        return None

    @staticmethod
    def _literal(text: str) -> _Lit | None:
        if _NUMBER_RE.fullmatch(text):
            return _Lit(float(text) if "." in text else int(text))
        if (
                len(text) >= 2
                and text[0] == text[-1]
                and text[0] in "\"'"
                and text[0] not in text[1:-1]
        ):
            return _Lit(text[1:-1])
        return None

    def _operand(self, text: str, word: str) -> _Operand:
        if _IDENT_RE.fullmatch(text):
            return _Ref(text)
        lit = self._literal(text)
        if lit is None:
            self.fail(
                f"{text!r} in {word!r} is not a variable, a number or a quoted string"
            )
        return lit


def _cond_names(cond: _Cond) -> set[str]:
    if isinstance(cond, _Truthy):
        return {cond.name}
    if isinstance(cond, _Group):
        return set().union(*(_cond_names(c) for c in cond.items))
    return {o.name for o in (cond.left, cond.right) if isinstance(o, _Ref)}


def _value_kind(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float | Decimal):
        return "number"
    if isinstance(value, str):
        return "string"
    return None


def _evaluate(cond: _Cond, values: Mapping[str, object], where: str) -> bool:
    """Evaluates a condition. Groups check every item (no short-circuit)."""
    if isinstance(cond, _Truthy):
        return _truthy(values.get(cond.name))
    if isinstance(cond, _Group):
        results = [_evaluate(c, values, where) for c in cond.items]
        return any(results) if cond.kind == "or" else all(results)

    sides: list[tuple[str, object]] = []
    for operand in (cond.left, cond.right):
        if isinstance(operand, _Lit):
            sides.append((repr(operand.value), operand.value))
            continue
        name = operand.name
        if name not in values:
            raise PromptConditionError(
                f"{where}: `{cond.text}` needs {name!r}, but it was not passed"
            )
        if values[name] is None:
            raise PromptConditionError(
                f"{where}: `{cond.text}` needs {name!r}, but it is None"
            )
        sides.append((name, values[name]))

    kinds = [_value_kind(v) for _, v in sides]
    for (label, value), kind in zip(sides, kinds, strict=True):
        if kind is None:
            raise PromptConditionError(
                f"{where}: `{cond.text}`: {label} is {type(value).__name__} "
                f"{value!r}; comparisons accept only numbers and strings"
            )
    if kinds[0] != kinds[1]:
        (l_label, l_val), (r_label, r_val) = sides
        raise PromptConditionError(
            f"{where}: `{cond.text}`: {l_label} is a {kinds[0]} ({l_val!r}) but "
            f"{r_label} is a {kinds[1]} ({r_val!r}); both sides must be numbers "
            "or both strings"
        )
    return _OPERATORS[cond.op](sides[0][1], sides[1][1])


# --- body parsing -------------------------------------------------------------


def _find_tag_end(body: str, start: int) -> int:
    """Index of the `}}` closing a tag, ignoring `}}` inside quotes; -1 if none."""
    quote = ""
    i = start
    while i < len(body):
        c = body[i]
        if quote:
            if c == quote:
                quote = ""
        elif c in "\"'":
            quote = c
        elif body.startswith("}}", i):
            return i
        i += 1
    return -1


def _lex(body: str, path: Path, first_line: int) -> list[_Piece]:
    pieces: list[_Piece] = []
    pos = text_start = 0

    def line_at(index: int) -> int:
        return first_line + body.count("\n", 0, index)

    while (j := body.find("{{", pos)) >= 0:
        line = line_at(j)
        where = f"{path}:{line}"
        tag: _Tag
        if m := _SIMPLE_TAG_RE.match(body, j):
            kind = next(k for k in ("else", "end", "var") if m.group(k))
            tag = _Tag(kind, line, name=m.group("var") or "")
            end = m.end()
        elif m := _IF_OPEN_RE.match(body, j):
            close = _find_tag_end(body, m.end())
            if close < 0:
                raise PromptSyntaxError(
                    f"{where}: '{{{{#if' is never closed with '}}}}' "
                    "(or a quote inside it is never closed)"
                )
            raw = body[m.end(): close]
            source = " ".join(raw.split())

            def fail(msg: str, where: str = where, source: str = source) -> NoReturn:
                raise PromptSyntaxError(f"{where}: {msg} in '{{{{#if {source}}}}}'")

            if raw and not raw[0].isspace():
                fail("put a space after '#if'")
            tag = _Tag("if", line, cond=_CondParser(raw, fail).parse(), source=source)
            end = close + 2
        elif _OLD_END_RE.match(body, j):
            raise PromptSyntaxError(
                f"{where}: '{{{{/if}}}}' is not supported; close blocks with "
                "'{{#endif}}'"
            )
        elif _STRAY_TAG_RE.match(body, j):
            snippet = body[j: j + 40].split("\n")[0]
            raise PromptSyntaxError(
                f"{where}: unsupported tag {snippet!r}; only '{{{{#if ...}}}}', "
                "'{{else}}' and '{{#endif}}' exist"
            )
        else:
            pos = j + 1  # literal '{{', e.g. JSON
            continue
        if j > text_start:
            pieces.append(body[text_start:j])
        pieces.append(tag)
        pos = text_start = end
    if text_start < len(body):
        pieces.append(body[text_start:])
    return pieces


def _is_block_tag(piece: _Piece) -> bool:
    return isinstance(piece, _Tag) and piece.kind != "var"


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


def _parse_body(body: str, path: Path, first_line: int = 1) -> tuple[_Node, ...]:
    pieces = _lex(body, path, first_line)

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
            text[i + 1] = nxt[nxt.find("\n") + 1:] if "\n" in nxt else ""

    root: list[_Node] = []
    # Each frame: (opening tag, opener index, then-nodes, else-nodes or None).
    stack: list[tuple[_Tag, int, list[_Node], list[_Node] | None]] = []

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
                sink().append(_Text(piece))
            continue
        skip_newline = False
        where = f"{path}:{piece.line}"
        if piece.kind == "var":
            sink().append(_Var(piece.name))
        elif piece.kind == "if":
            stack.append((piece, i, [], None))
        elif piece.kind == "else":
            if not stack:
                raise PromptSyntaxError(f"{where}: '{{{{else}}}}' outside an if-block")
            if stack[-1][3] is not None:
                raise PromptSyntaxError(
                    f"{where}: second '{{{{else}}}}' in "
                    f"'{{{{#if {stack[-1][0].source}}}}}' "
                    f"(line {stack[-1][0].line})"
                )
            opener, at, then, _ = stack.pop()
            stack.append((opener, at, then, []))
        else:  # end
            if not stack:
                raise PromptSyntaxError(
                    f"{where}: '{{{{#endif}}}}' without a matching '{{{{#if ...}}}}'"
                )
            opener, at, then, other = stack.pop()
            newline = None
            whole_line = at in starts and i in ends
            if whole_line and at not in standalone and i not in standalone:
                nxt = text[i + 1] if i + 1 < len(text) else ""
                newline = "\n" if isinstance(nxt, str) and nxt.startswith("\n") else ""
                skip_newline = True
            assert opener.cond is not None
            sink().append(
                _If(
                    opener.cond,
                    opener.source,
                    opener.line,
                    tuple(then),
                    tuple(other or ()),
                    newline,
                )
            )
    if stack:
        opener = stack[-1][0]
        raise PromptSyntaxError(
            f"{path}:{opener.line}: '{{{{#if {opener.source}}}}}' is never closed "
            "with '{{#endif}}'"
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
        elif isinstance(node, _Var):
            names.add(node.name)
        else:
            names |= _cond_names(node.cond)
            has_blocks = True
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
            trees[key] = _parse_body(
                _split_header(text, path)[1], path, _body_start_line(text)
            )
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
        text = path.read_text(encoding="utf-8")
        return _parse_body(_split_header(text, path)[1], path, _body_start_line(text))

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
                    where = f"{_fmt_key(key)} ({entry.path}:{node.line})"
                    keep = _evaluate(node.cond, values, where)
                    out = render_nodes(node.then if keep else node.otherwise)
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
    if not subdirs:
        subdirs = (get_settings().prompts_dir,)
    return PromptLibrary(get_settings().prompts_dir.joinpath(*subdirs))
