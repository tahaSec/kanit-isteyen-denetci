from dataclasses import dataclass, field, replace

OVERRIDABLE = {"PUT", "DELETE"}


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    user: str | None = None
    headers: dict = field(default_factory=dict)
    body: dict = field(default_factory=dict)

    def header(self, name: str) -> str:
        wanted = name.lower()
        for key, value in self.headers.items():
            if key.lower() == wanted:
                return value
        return ""


@dataclass(frozen=True)
class Response:
    status: int
    body: object = None


def apply_method_override(request: Request) -> Request:
    """Some corporate proxies only let GET and POST through."""
    wanted = request.header("X-HTTP-Method-Override").upper()
    if request.method == "POST" and wanted in OVERRIDABLE:
        return replace(request, method=wanted)
    return request
