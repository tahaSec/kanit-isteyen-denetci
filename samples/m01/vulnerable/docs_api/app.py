import re

from .handlers import HANDLERS
from .http import Request, Response, apply_method_override
from .policies import allowed

TEMPLATES = [
    ("/health", re.compile(r"/health")),
    ("/documents", re.compile(r"/documents")),
    ("/documents/{id}", re.compile(r"/documents/(?P<id>[0-9]+)")),
]


def match_template(path: str):
    for template, pattern in TEMPLATES:
        found = pattern.fullmatch(path)
        if found:
            return template, found.groupdict()
    return None


def handle(request: Request, store) -> Response:
    match = match_template(request.path)
    if match is None:
        return Response(404)
    template, params = match

    if not allowed(request, template, params, store):
        return Response(403)
    request = apply_method_override(request)

    handler = HANDLERS.get((request.method, template))
    if handler is None:
        return Response(405)
    return handler(request, params, store)
