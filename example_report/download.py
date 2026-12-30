"""Downloads mistune 0.8 and 0.8.1 from PyPI, verifies the hashes and puts mistune.py into the code/ folders. Does not install the package."""
import hashlib
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
VERSIONS = {
    "vulnerable": ("0.8", "78f5d7f4850c0df94aeec64f994bb8390ca0bc717034bff8d63452815695f02f"),
    "fixed": ("0.8.1", "511f11b307b061136b2aaa99854fa078d688c79426ee9c5857ba784f7a2fad40"),
}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for folder, (version, digest) in VERSIONS.items():
        name = f"mistune-{version}-py2.py3-none-any.whl"
        with urllib.request.urlopen(f"https://pypi.org/pypi/mistune/{version}/json", timeout=30) as r:
            url = next(d["url"] for d in json.load(r)["urls"] if d["filename"] == name)
        with urllib.request.urlopen(url, timeout=30) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"{name}: hash mismatch, not used")
        code = zipfile.ZipFile(io.BytesIO(data)).read("mistune.py").decode("utf-8").replace("\r\n", "\n")
        code = re.sub(r"(?m)^__version__ = .*$", "__version__ = '0.8.x'", code, count=1)
        code = re.sub(r"(?m)^(__author__ = '[^<']*?) <[^>]*>'$", r"\1'", code, count=1)
        target = HERE / folder / "code" / "mistune.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8", newline="\n")
        print(f"{folder}: mistune {version} ready")


if __name__ == "__main__":
    main()
