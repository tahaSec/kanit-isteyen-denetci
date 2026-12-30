PROTECTED_FIELDS = {"id", "role", "password_hash"}
MAX_LENGTH = 500


def normalize(key: str) -> str:
    return key.strip().lower()


def update_profile(user: dict, payload: dict) -> dict:
    updated = dict(user)
    for raw_key, value in payload.items():
        if raw_key in PROTECTED_FIELDS:
            raise PermissionError(f"{raw_key} cannot be changed")
        key = normalize(raw_key)
        if key not in user:
            continue
        if len(value) > MAX_LENGTH:
            raise ValueError(f"{key} is too long")
        updated[key] = value
    return updated
