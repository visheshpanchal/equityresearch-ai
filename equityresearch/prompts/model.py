"""Data classes for the prompt library: headers, parsed bodies and conditions.

`library.py` builds and uses these; nothing here has behavior beyond small
helpers. Several types are recursive (a group holds conditions, an if-block
holds nodes), which is why annotations are postponed below.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

_Key = tuple[str, str]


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
class _Ref:
    """Variable used as a comparison operand."""

    name: str


@dataclass(frozen=True)
class _Lit:
    """Fixed number or string used as a comparison operand."""

    value: str | int | float


_Operand = _Ref | _Lit


@dataclass(frozen=True)
class _Truthy:
    """`{{#if name}}`: the variable's truthiness."""

    name: str


@dataclass(frozen=True)
class _Compare:
    """`a>b`, `price>=100`, `market=="NSE"`."""

    left: _Operand
    op: str
    right: _Operand
    text: str


@dataclass(frozen=True)
class _Group:
    """`#or[...]` / `#and[...]`."""

    kind: str
    items: tuple[_Cond, ...]


# Runtime alias: must stay below the classes it lists.
_Cond = _Truthy | _Compare | _Group


@dataclass(frozen=True)
class _Text:
    text: str


@dataclass(frozen=True)
class _Var:
    name: str


@dataclass(frozen=True)
class _If:
    cond: _Cond
    source: str
    line: int
    then: tuple[_Node, ...]
    otherwise: tuple[_Node, ...]
    # Text that follows the block on its line ("\n" or ""), kept only if the
    # block renders non-blank. Set when the block spans a whole line.
    newline: str | None


# Runtime alias: must stay below the classes it lists.
_Node = _Text | _Var | _If


@dataclass(frozen=True)
class _Tag:
    """A lexed `{{...}}` tag: kind is "if", "else", "end" or "var"."""

    kind: str
    line: int
    name: str = ""
    cond: _Cond | None = None
    source: str = ""


_Piece = str | _Tag


@dataclass(frozen=True)
class _Entry:
    path: Path
    header: PromptHeader
    include_names: frozenset[str]
    has_blocks: bool
