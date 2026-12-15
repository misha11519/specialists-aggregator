import re
from datetime import date, datetime
from pathlib import Path


class AccessRow:
    def __init__(self, names, values):
        self._values = tuple(self._normalise(value) for value in values)
        self._data = dict(zip(names, self._values))

    @staticmethod
    def _normalise(value):
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(value, date):
            return value.isoformat()
        return value

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._data[key.lower()]

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def keys(self):
        return self._data.keys()


class AccessCursor:
    def __init__(self, cursor, lastrowid=None):
        self.cursor = cursor
        self.lastrowid = lastrowid

    @property
    def rowcount(self):
        return self.cursor.rowcount

    @property
    def description(self):
        return self.cursor.description

    def _names(self):
        return [column[0].lower() for column in self.description]

    def fetchone(self):
        row = self.cursor.fetchone()
        return AccessRow(self._names(), row) if row is not None else None

    def fetchall(self):
        names = self._names()
        return [AccessRow(names, row) for row in self.cursor.fetchall()]

    def close(self):
        self.cursor.close()


def prepare_sql(sql: str) -> str:
    statement = re.sub(r"\bCURRENT_TIMESTAMP\b", "Now()", sql.strip(), flags=re.I)
    limit = re.search(r"\s+LIMIT\s+(\d+)\s*;?$", statement, re.I)
    if limit:
        statement = re.sub(r"^SELECT\s+", f"SELECT TOP {limit[1]} ", statement[:limit.start()], count=1, flags=re.I)
    return statement


class AccessConnection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params=()):
        cursor = self.raw.cursor()
        statement = prepare_sql(sql)
        if statement.upper() == "BEGIN IMMEDIATE":
            return AccessCursor(cursor)
        cursor.execute(statement, tuple(params))
        lastrowid = None
        if statement.upper().startswith("INSERT "):
            identity = self.raw.execute("SELECT @@IDENTITY").fetchone()
            if identity and identity[0] is not None:
                lastrowid = int(identity[0])
        return AccessCursor(cursor, lastrowid)

    def executemany(self, sql: str, params):
        cursor = self.raw.cursor()
        cursor.executemany(prepare_sql(sql), params)
        return AccessCursor(cursor)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()


def connect_access(path: Path) -> AccessConnection:
    try:
        import pyodbc
    except ImportError as exc:
        raise RuntimeError("Установите зависимости командой python -m pip install -r requirements.txt") from exc

    driver = "Microsoft Access Driver (*.mdb, *.accdb)"
    if driver not in pyodbc.drivers():
        raise RuntimeError("Установите Microsoft Access Database Engine той же разрядности, что и Python.")
    if not path.is_file():
        raise RuntimeError(f"Не найден файл базы Access {path}")
    try:
        raw = pyodbc.connect(f"DRIVER={{{driver}}};DBQ={path};", autocommit=False, timeout=8)
    except pyodbc.Error as exc:
        raise RuntimeError(f"Не удалось открыть {path}. {exc}") from exc
    return AccessConnection(raw)
