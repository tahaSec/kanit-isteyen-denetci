ORDER_COLUMNS = ("id", "customer", "total", "created_at")


class InvalidView(ValueError):
    pass


def validate_columns(columns) -> None:
    if not isinstance(columns, list) or not columns:
        raise InvalidView("at least one column is required")
    if any(column not in ORDER_COLUMNS for column in columns):
        raise InvalidView("unknown column")


def validate(view: dict) -> None:
    if not isinstance(view["name"], str) or not 0 < len(view["name"]) <= 80:
        raise InvalidView("invalid name")
    validate_columns(view["columns"])
    if view["sort"] not in ORDER_COLUMNS:
        raise InvalidView("unknown sort column")
