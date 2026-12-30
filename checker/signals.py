"""Fixed rules that measure whether an attack worked. The decision is not left to the AI."""
import json
import re
from collections import Counter
from html.parser import HTMLParser

ACTIVE = {"script", "iframe", "object", "embed", "base", "meta", "link", "form", "style"}
URL_ATTRS = {"href", "src", "action", "formaction", "xlink:href", "data"}


class _Structure(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.metered_ask = Counter()
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.metered_ask["tag", tag] += 1
        for name, value in attrs:
            url = re.sub(r"[\x00-\x20]", "", value or "").lower()
            if name.startswith("on"):
                self.metered_ask["event", name] += 1
            elif name in URL_ATTRS and url.startswith(("javascript:", "vbscript:", "data:text/html")):
                self.metered_ask["script url", name] += 1


def xss_diff(benign: str, attack: str, input: dict) -> tuple[list[str], list[str]]:
    """(things that can run a script, harmless tags that merely came through from the input). Tags the code adds itself, such as <br>, do not count."""
    text = json.dumps(input, ensure_ascii=False).lower()
    diff = _Structure(attack).metered_ask - _Structure(benign).metered_ask
    certain = [f"{a}: {b}" for a, b in diff if a != "tag" or b in ACTIVE]
    return certain, [f"{a}: {b}" for a, b in diff if a == "tag" and b not in ACTIVE and f"<{b}" in text]


def field(output: dict, signal: dict):
    """Returns the value the signal looks at."""
    if signal["kind"] == "change":  # the verdict looks at the observed state; also show the result of the action here
        return {"attempt": {k: json.loads(v) for k, v in output["records"].items()}, "observe": output["after"]}
    x = json.loads(output["records"][signal["step"]])
    if signal.get("field"):
        x = x.get(signal["field"]) if isinstance(x, dict) else None
    return x


def visible(output: dict, signal: dict) -> str:
    x = field(output, signal)
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
