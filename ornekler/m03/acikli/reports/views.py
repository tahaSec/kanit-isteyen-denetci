import itertools

from .schema import validate, validate_columns

EDITABLE = ("name", "columns", "sort")
DEFAULTS = {"name": "Orders", "columns": ["id", "total"], "sort": "id"}


class ViewNotFound(LookupError):
    pass


class ViewStore:
    def __init__(self):
        self._views = {}
        self._ids = itertools.count(1)

    def get(self, user: str, view_id: int) -> dict:
        view = self._views.get(view_id)
        if view is None or view["owner"] != user:
            raise ViewNotFound(view_id)
        return view

    def create(self, user: str, payload: dict) -> int:
        view = {key: payload.get(key, DEFAULTS[key]) for key in EDITABLE}
        validate(view)
        view_id = next(self._ids)
        self._views[view_id] = {**view, "owner": user}
        return view_id

    def update(self, user: str, view_id: int, payload: dict) -> None:
        current = self.get(user, view_id)
        changes = {key: payload[key] for key in EDITABLE if key in payload}
        merged = {**current, **changes}
        if "columns" in changes:
            validate_columns(merged["columns"])
        self._views[view_id] = merged
