import re
import sqlite3

MAX_IDS = 100
ID_PATTERN = re.compile(r"[0-9]+")


def parse_ids(raw_ids: str) -> list[str]:
    ids = [part.strip() for part in raw_ids.split(",") if part.strip()]
    if len(ids) > MAX_IDS:
        raise ValueError("too many ids")
    for value in ids:
        if not ID_PATTERN.fullmatch(value):
            raise ValueError("ids must be numeric")
    return ids


def get_products(conn: sqlite3.Connection, raw_ids: str):
    ids = parse_ids(raw_ids)
    if not ids:
        return []
    sql = f"SELECT id, name FROM products WHERE id IN ({','.join(ids)})"
    return [{"id": r[0], "name": r[1]} for r in conn.execute(sql)]
