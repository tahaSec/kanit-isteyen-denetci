import os


def resolve_shared(base_dir: str, filename: str) -> str:
    base = os.path.realpath(base_dir)
    target = os.path.realpath(os.path.join(base, filename))
    if not target.startswith(base + os.sep):
        raise PermissionError("outside of the shared directory")
    return target


def read_shared(base_dir: str, filename: str) -> bytes:
    path = resolve_shared(base_dir, filename)
    if not os.path.isfile(path):
        raise FileNotFoundError("no such file")
    with open(path, "rb") as handle:
        return handle.read()
