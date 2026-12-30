import sqlite3

SORTABLE = {"name", "price", "created_at"}
DEFAULT_SORT = "name"


def list_products(conn: sqlite3.Connection, sort: str, direction: str):
    sort = sort.strip().lower() or DEFAULT_SORT
    if sort.split()[0] not in SORTABLE:
        raise ValueError("unsupported sort column")

    order = "DESC" if direction.lower() == "desc" else "ASC"
    sql = f"SELECT id, name, price FROM products ORDER BY {sort} {order}"
    return [
        {"id": r[0], "name": r[1], "price": r[2]}
        for r in conn.execute(sql).fetchall()
    ]
