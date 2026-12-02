"""Chat ORM model and its migration agree."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from equityresearch.db.models import Base, Chat

MIGRATION = Path("migrations/versions/20261202_0002_create_chats.py")


def test_table_shape() -> None:
    table = Chat.__table__
    assert table.name == "chats"
    assert list(table.primary_key.columns.keys()) == ["id"]
    assert {c.name: c.nullable for c in table.columns} == {
        "id": False,
        "project_id": False,
        "thread_id": False,
        "title": False,
        "created_at": False,
        "updated_at": False,
    }
    assert table.c.title.type.length == 200
    assert table.c.thread_id.unique
    (fk,) = table.c.project_id.foreign_keys
    assert fk.target_fullname == "projects.id"
    assert fk.ondelete == "CASCADE"


def test_registered_for_alembic() -> None:
    assert "chats" in Base.metadata.tables


def test_migration_follows_projects() -> None:
    module = _load()
    assert module.revision == "0002"
    assert module.down_revision == "0001"


def test_migration_creates_same_table_and_index() -> None:
    emitted: list[str] = []
    ctx = MigrationContext.configure(
        dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": _Sink(emitted)},
    )
    with Operations.context(ctx):
        _load().upgrade()

    dialect = postgresql.dialect()
    model_sql = str(CreateTable(Chat.__table__).compile(dialect=dialect))
    for index in Chat.__table__.indexes:
        model_sql += ";" + str(CreateIndex(index).compile(dialect=dialect))
    assert _normalise("".join(emitted)) == _normalise(model_sql)


def _load() -> object:
    spec = importlib.util.spec_from_file_location("m0002", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Sink:
    def __init__(self, out: list[str]) -> None:
        self.out = out

    def write(self, text: str) -> None:
        self.out.append(text)

    def flush(self) -> None:
        pass


def _normalise(sql: str) -> str:
    return " ".join(sql.replace(";", " ").split())
