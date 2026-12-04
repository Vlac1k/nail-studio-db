from pathlib import Path


def read_sql(filename):
    return (Path(__file__).parent / "sql" / filename).read_text(encoding="utf-8")
