class Workspace:
    def __init__(self, documents: dict, memberships: list[dict]):
        self.documents = documents
        self.memberships = memberships

    def _is_admin(self, user_id: int, team_id: int) -> bool:
        return any(
            m["user_id"] == user_id
            and m["team_id"] == team_id
            and m["role"] == "admin"
            for m in self.memberships
        )

    def delete_document(self, user_id: int, doc_id: int) -> None:
        doc = self.documents.get(doc_id)
        if doc is None:
            raise KeyError("document not found")
        if not self._is_admin(user_id, doc["team_id"]):
            raise PermissionError("admin role required")
        del self.documents[doc_id]
