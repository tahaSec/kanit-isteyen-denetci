MAX_ROWS = 200


def build(view: dict) -> tuple[str, tuple]:
    columns = ", ".join(view["columns"])
    sql = (
        f"SELECT {columns} FROM orders WHERE owner = ? "
        f"ORDER BY {view['sort']} LIMIT {MAX_ROWS}"
    )
    return sql, (view["owner"],)
