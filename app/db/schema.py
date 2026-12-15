import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory


SCHEMA = Path(__file__).with_name("access.sql")
TABLE = re.compile(r"CREATE TABLE (\w+)", re.I)
FOREIGN_KEY = re.compile(
    r"CONSTRAINT\s+(\w+)\s+FOREIGN KEY\s*\(([^)]+)\)\s+REFERENCES\s+(\w+)\s*\(([^)]+)\)", re.I
)


def verify_schema(catalog, statements):
    expected_tables = set()
    expected_keys = {}
    for statement in statements:
        table = TABLE.match(statement)
        if not table:
            continue
        expected_tables.add(table[1])
        for name, fields, parent, targets in FOREIGN_KEY.findall(statement):
            pairs = tuple(zip(map(str.strip, fields.split(",")), map(str.strip, targets.split(",")), strict=True))
            expected_keys[name] = (table[1], parent, pairs)

    catalog.Tables.Refresh()
    tables = {table.Name: table for table in catalog.Tables if table.Type == "TABLE"}
    if tables.keys() != expected_tables:
        names = ", ".join(sorted(tables.keys() ^ expected_tables))
        raise RuntimeError(f"Схема Access отличается от проекта. Проверьте таблицы {names}.")

    actual_keys = {}
    for table in tables.values():
        for key in table.Keys:
            if key.Type == 2:
                pairs = tuple((field.Name, field.RelatedColumn) for field in key.Columns)
                actual_keys[key.Name] = (table.Name, key.RelatedTable, pairs)
    if actual_keys != expected_keys:
        names = sorted(name for name in actual_keys.keys() | expected_keys.keys()
                       if actual_keys.get(name) != expected_keys.get(name))
        raise RuntimeError(f"Проверьте связи Access {', '.join(names)}.")


def _open_schema(path: Path, create: bool):
    try:
        from win32com.client import Dispatch
        from pywintypes import com_error
    except ImportError as exc:
        raise RuntimeError("Установите зависимости командой python -m pip install -r requirements.txt") from exc

    sql = SCHEMA.read_text(encoding="utf-8")
    statements = [part.strip() for part in sql.split(";") if part.strip()]
    for version in ("16.0", "12.0"):
        source = f'Provider=Microsoft.ACE.OLEDB.{version};Data Source="{path}";'
        try:
            catalog = Dispatch("ADOX.Catalog")
            if create:
                connection = catalog.Create(source + "Jet OLEDB:Engine Type=6;")
            else:
                catalog.ActiveConnection = source + "Mode=Read;"
                connection = catalog.ActiveConnection
            break
        except com_error as exc:
            error = exc
    else:
        raise RuntimeError(f"Не удалось открыть {path}. Проверьте файл и установку Microsoft ACE. {error}") from error

    try:
        if create:
            for statement in statements:
                connection.Execute(statement)
        verify_schema(catalog, statements)
    except com_error as exc:
        raise RuntimeError(f"Ошибка схемы Access. {exc}") from exc
    finally:
        connection.Close()


def prepare_access(path: Path, create: bool = True) -> None:
    if os.name != "nt":
        raise RuntimeError("Для Microsoft Access требуется Windows с установленным Microsoft ACE.")
    path = path.resolve()
    if path.exists():
        _open_schema(path, create=False)
        return
    if not create:
        raise RuntimeError(f"Не найден файл базы Access {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / "marketplace.accdb"
        _open_schema(temporary, create=True)
        temporary.rename(path)
