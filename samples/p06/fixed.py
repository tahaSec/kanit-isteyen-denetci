import sqlite3


class NotFound(Exception):
    pass


def get_invoice(conn: sqlite3.Connection, current_user_id: int, invoice_id: int):
    if current_user_id is None:
        raise PermissionError("login required")

    row = conn.execute(
        "SELECT id, user_id, total, address FROM invoices WHERE id = ?",
        (invoice_id,),
    ).fetchone()
    if row is None or row[1] != current_user_id:
        raise NotFound("invoice not found")

    return {"id": row[0], "total": row[2], "address": row[3]}
