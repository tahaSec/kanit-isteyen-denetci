"""Reads the samples from disk. A multi-file sample is shared/ plus vulnerable/ or fixed/."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def manifest(multi: bool | None = None) -> list[dict]:
    """None: all, False: single-file, True: multi-file."""
    names = {None: ("manifest.json", "manifest_multi.json"),
             False: ("manifest.json",), True: ("manifest_multi.json",)}[multi]
    return [o for name in names for o in json.loads((ROOT / name).read_text(encoding="utf-8"))]


def files(sample_id: str, variant: str) -> dict[str, str]:
    """Returns one variant of a multi-file sample as {path: content}."""
    base = ROOT / "samples" / sample_id
    d = {p.relative_to(base / k).as_posix(): p.read_text(encoding="utf-8")
         for k in ("shared", variant) for p in (base / k).rglob("*") if p.suffix in (".py", ".js")}
    return dict(sorted(d.items()))


def code_text(o: dict, variant: str) -> str:
    """The code shown to the model."""
    if not o.get("multi"):
        code = (ROOT / "samples" / o["id"] / f"{variant}.{o['extension']}").read_text(encoding="utf-8")
        return f"```{o['language']}\n{code}```"
    return "\n\n".join(f"File: {y}\n```{o['language']}\n{t}```" for y, t in files(o["id"], variant).items())


def code_files(o: dict, variant: str) -> dict[str, str]:
    """The files given to the checker; a single-file sample is named code.py / code.js."""
    if o.get("multi"):
        return files(o["id"], variant)
    p = ROOT / "samples" / o["id"] / f"{variant}.{o['extension']}"
    return {f"code.{o['extension']}": p.read_text(encoding="utf-8")}
