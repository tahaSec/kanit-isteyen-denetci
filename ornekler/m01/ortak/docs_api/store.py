import itertools


class DocumentStore:
    def __init__(self):
        self._docs = {}
        self._ids = itertools.count(1)

    def add(self, owner: str, text: str) -> dict:
        doc = {"id": str(next(self._ids)), "owner": owner, "text": text, "shared_with": set()}
        self._docs[doc["id"]] = doc
        return doc

    def get(self, doc_id: str):
        return self._docs.get(doc_id)

    def all(self):
        return list(self._docs.values())

    def remove(self, doc_id: str) -> None:
        self._docs.pop(doc_id, None)
