"""Project ORM model and its migration agree."""

import importlib.util
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from equityresearch.db.models import Base, Project

MIGRATION = Path("migrations/versions/20261201_0001_create_projects.py")


def test_table_shape() -> None:
    table = Project.__table__
    assert table.name == "projects"
    assert list(table.primary_key.columns.keys()) == ["id"]
    assert {c.name: c.nullable for c in table.columns} == {
        "id": False,
        "name": False,
        "created_at": False,
        "updated_at": False,
    }
    assert table.c.name.type.length == 120


def test_registered_for_alembic() -> None:
    assert "projects" in Base.metadata.tables


def test_postgres_ddl_compiles() -> None:
    ddl = str(CreateTable(Project.__table__).compile(dialect=postgresql.dialect()))
    assert "id UUID NOT NULL" in ddl
    assert "name VARCHAR(120) NOT NULL" in ddl
    assert "CONSTRAINT pk_projects PRIMARY KEY (id)" in ddl


def test_new_project_gets_uuid_default() -> None:
    assert Project.__table__.c.id.default is not None


def test_migration_creates_same_table() -> None:
    """Renders the migration's upgrade() as offline SQL and compares DDL."""
    spec = importlib.util.spec_from_file_location("m0001", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    emitted: list[str] = []
    ctx = MigrationContext.configure(
        dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": _Sink(emitted)},
    )
    with Operations.context(ctx):
        module.upgrade()

    migration_ddl = _normalise("".join(emitted))
    model_ddl = _normalise(
        str(CreateTable(Project.__table__).compile(dialect=postgresql.dialect()))
    )
    assert migration_ddl == model_ddl


class _Sink:
    def __init__(self, out: list[str]) -> None:
        self.out = out

    def write(self, text: str) -> None:
        self.out.append(text)

    def flush(self) -> None:
        pass


def _normalise(sql: str) -> str:
    return " ".join(sql.replace(";", " ").split())
