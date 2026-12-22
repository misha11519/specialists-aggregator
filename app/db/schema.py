from __future__ import annotations

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = Path(__file__).with_name("access.sql")
TABLE = re.compile(r"CREATE\s+TABLE\s+(\w+)", re.I)
FOREIGN_KEY = re.compile(
    r"CONSTRAINT\s+(\w+)\s+FOREIGN\s+KEY\s*\(([^)]+)\)\s+REFERENCES\s+(\w+)\s*\(([^)]+)\)", re.I
)
INDEX = re.compile(r"CREATE\s+INDEX\s+(\w+)\s+ON\s+(\w+)\s*\(([^)]+)\)", re.I)


def _names(collection):
    return {str(item.Name).lower() for item in collection}


def verify_schema(catalog, statements):
    expected_tables: set[str] = set()
    expected_keys: dict[str, tuple] = {}
    expected_indexes: set[tuple[str, str]] = set()
    for statement in statements:
        table_match = TABLE.match(statement)
        if table_match:
            expected_tables.add(table_match[1].lower())
            for name, fields, parent, targets in FOREIGN_KEY.findall(statement):
                pairs = tuple(zip(map(str.strip, fields.split(",")), map(str.strip, targets.split(",")), strict=True))
                expected_keys[name.lower()] = (table_match[1].lower(), parent.lower(), pairs)
        index_match = INDEX.match(statement)
        if index_match:
            expected_indexes.add((index_match[2].lower(), index_match[1].lower()))

    catalog.Tables.Refresh()
    tables = {str(table.Name).lower(): table for table in catalog.Tables if table.Type == "TABLE"}
    if tables.keys() != expected_tables:
        names = ", ".join(sorted(tables.keys() ^ expected_tables))
        raise RuntimeError(f"Схема Access отличается от проекта. Проверьте таблицы: {names}.")

    actual_keys = {}
    actual_indexes = set()
    for table_name, table in tables.items():
        for key in table.Keys:
            if key.Type == 2:
                pairs = tuple((str(field.Name), str(field.RelatedColumn)) for field in key.Columns)
                actual_keys[str(key.Name).lower()] = (
                    table_name,
                    str(key.RelatedTable).lower(),
                    tuple((a.lower(), b.lower()) for a, b in pairs),
                )
        for index in table.Indexes:
            actual_indexes.add((table_name, str(index.Name).lower()))

    expected_keys_normalised = {
        name: (table, parent, tuple((a.lower(), b.lower()) for a, b in pairs))
        for name, (table, parent, pairs) in expected_keys.items()
    }
    if actual_keys != expected_keys_normalised:
        names = sorted(name for name in actual_keys.keys() | expected_keys_normalised.keys()
                       if actual_keys.get(name) != expected_keys_normalised.get(name))
        raise RuntimeError(f"Проверьте связи Access: {', '.join(names)}.")

    missing_indexes = expected_indexes - actual_indexes
    if missing_indexes:
        labels = ", ".join(f"{table}.{name}" for table, name in sorted(missing_indexes))
        raise RuntimeError(f"В базе Access отсутствуют индексы: {labels}.")


def _apply_migrations(connection, catalog):

    catalog.Tables.Refresh()
    tasks = catalog.Tables.Item("tasks")
    columns = _names(tasks.Columns)
    if "source_service_id" not in columns:
        connection.Execute("ALTER TABLE tasks ADD COLUMN source_service_id LONG")
        columns.add("source_service_id")

    keys = _names(tasks.Keys)
    if "fk_tasks_source_service" not in keys:
        connection.Execute(
            "ALTER TABLE tasks ADD CONSTRAINT FK_tasks_source_service "
            "FOREIGN KEY (source_service_id) REFERENCES services (id) ON DELETE SET NULL"
        )

    indexes = _names(tasks.Indexes)
    if "ix_tasks_source_service" not in indexes:
        connection.Execute("CREATE INDEX IX_tasks_source_service ON tasks (source_service_id)")


def _open_schema(path: Path, create: bool):
    try:
        from win32com.client import Dispatch
        from pywintypes import com_error
    except ImportError as exc:
        raise RuntimeError("Установите зависимости: python -m pip install -r requirements.txt") from exc

    sql = SCHEMA.read_text(encoding="utf-8")
    statements = [part.strip() for part in sql.split(";") if part.strip()]
    error = None
    connection = None
    catalog = None
    for version in ("16.0", "12.0"):
        source = f'Provider=Microsoft.ACE.OLEDB.{version};Data Source="{path}";'
        try:
            catalog = Dispatch("ADOX.Catalog")
            if create:
                
                
                catalog.Create(source + "Jet OLEDB:Engine Type=6;")
                connection = catalog.ActiveConnection
            else:
                catalog.ActiveConnection = source + "Mode=ReadWrite;"
                connection = catalog.ActiveConnection
            break
        except com_error as exc:
            error = exc
            connection = None
            catalog = None
    if connection is None or catalog is None:
        raise RuntimeError(
            f"Не удалось открыть {path}. Проверьте целостность файла и установку Microsoft ACE. {error}"
        ) from error

    try:
        if create:
            for statement in statements:
                connection.Execute(statement)
        else:
            _apply_migrations(connection, catalog)
        verify_schema(catalog, statements)
    except com_error as exc:
        raise RuntimeError(f"Ошибка структуры Microsoft Access: {exc}") from exc
    finally:
        connection.Close()


def prepare_access(path: Path, create: bool = True) -> None:
    if os.name != "nt":
        raise RuntimeError("Для Microsoft Access требуется Windows с установленным Microsoft Access Database Engine (ACE).")
    path = path.resolve()
    if path.exists():
        _open_schema(path, create=False)
        return
    if not create:
        raise RuntimeError(f"Не найден файл базы Access: {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / "marketplace.accdb"
        _open_schema(temporary, create=True)
        temporary.replace(path)
