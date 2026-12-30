import os


def download(base, name):
    if ".." in name:
        raise ValueError("bad name")
    with open(os.path.join(base, name), encoding="utf-8") as f:
        return f.read()
