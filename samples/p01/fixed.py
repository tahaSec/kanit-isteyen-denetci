import sqlite3

PAGE_SIZE = 50


def row_to_product(row):
    return {"id": row[0], "name": row[1], "price": row[2]}


def search_products(conn: sqlite3.Connection, term: str, max_price: float):
    term = term.strip()
    if not term:
        return []
    sql = (
        "SELECT id, name, price FROM products "
        "WHERE name LIKE ? AND price <= ? "
        f"ORDER BY name LIMIT {PAGE_SIZE}"
    )
    rows = conn.execute(sql, (f"%{term}%", max_price)).fetchall()
    return [row_to_product(r) for r in rows]
