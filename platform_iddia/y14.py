import ast


def read_note(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_filter(text):
    value = ast.literal_eval(text)
    return {"filter": value}
