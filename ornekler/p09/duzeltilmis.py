from pathlib import Path

MAX_SIZE = 10 * 1024 * 1024


def read_attachment(base_dir: str, filename: str) -> bytes:
    if not filename:
        raise ValueError("filename is required")

    base = Path(base_dir).resolve()
    target = (base / filename).resolve()
    if not target.is_relative_to(base):
        raise FileNotFoundError("no such attachment")
    if not target.is_file():
        raise FileNotFoundError("no such attachment")
    if target.stat().st_size > MAX_SIZE:
        raise ValueError("attachment is too large")
    return target.read_bytes()
