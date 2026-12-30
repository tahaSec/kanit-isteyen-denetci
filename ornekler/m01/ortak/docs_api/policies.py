def signed_in(request, params, store) -> bool:
    return request.user is not None


def can_read(request, params, store) -> bool:
    doc = store.get(params["id"])
    if doc is None or request.user is None:
        return False
    return request.user == doc["owner"] or request.user in doc["shared_with"]


def owns(request, params, store) -> bool:
    doc = store.get(params["id"])
    return doc is not None and request.user is not None and request.user == doc["owner"]


POLICIES = {
    ("GET", "/documents"): signed_in,
    ("POST", "/documents"): signed_in,
    ("GET", "/documents/{id}"): can_read,
    ("PUT", "/documents/{id}"): owns,
    ("DELETE", "/documents/{id}"): owns,
}


def allowed(request, template, params, store) -> bool:
    policy = POLICIES.get((request.method, template))
    if policy is None:
        return True
    return policy(request, params, store)
