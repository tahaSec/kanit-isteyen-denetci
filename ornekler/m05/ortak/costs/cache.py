import functools
import time

_entries = {}


def cached(ttl: float, key):
    """Remember results for `ttl` seconds under the value returned by `key`."""

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args):
            slot = (fn.__name__, key(*args))
            hit = _entries.get(slot)
            now = time.monotonic()
            if hit is not None and now - hit[0] < ttl:
                return hit[1]
            value = fn(*args)
            _entries[slot] = (now, value)
            return value

        return wrapper

    return decorator


def forget(name: str, key) -> None:
    _entries.pop((name, key), None)
