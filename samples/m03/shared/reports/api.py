from .query import build


def create(views, user: str, payload: dict) -> int:
    return views.create(user, payload)


def update(views, user: str, view_id: int, payload: dict) -> None:
    views.update(user, view_id, payload)


def run(conn, views, user: str, view_id: int) -> list[dict]:
    view = views.get(user, view_id)
    sql, params = build(view)
    rows = conn.execute(sql, params).fetchall()
    return [dict(zip(view["columns"], row)) for row in rows]
