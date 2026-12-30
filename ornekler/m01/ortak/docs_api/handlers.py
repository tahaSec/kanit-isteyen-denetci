from .http import Response


def health(request, params, store):
    return Response(200, "ok")


def list_documents(request, params, store):
    mine = [d["id"] for d in store.all() if d["owner"] == request.user]
    return Response(200, mine)


def create_document(request, params, store):
    doc = store.add(request.user, request.body.get("text", ""))
    return Response(201, doc["id"])


def read_document(request, params, store):
    return Response(200, store.get(params["id"])["text"])


def update_document(request, params, store):
    store.get(params["id"])["text"] = request.body.get("text", "")
    return Response(204)


def delete_document(request, params, store):
    store.remove(params["id"])
    return Response(204)


HANDLERS = {
    ("GET", "/health"): health,
    ("GET", "/documents"): list_documents,
    ("POST", "/documents"): create_document,
    ("GET", "/documents/{id}"): read_document,
    ("PUT", "/documents/{id}"): update_document,
    ("DELETE", "/documents/{id}"): delete_document,
}
