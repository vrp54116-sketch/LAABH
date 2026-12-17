"""Keep one query embedding per short-lived search session."""

import hmac
import secrets
import time
from collections import OrderedDict
from threading import Lock

from app.embeddings import Embedder, EmbeddingRole, Vector


class QueryEmbeddingCache:
    ttl = 300
    capacity = 128

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self._secret = secrets.token_bytes(32)
        self._lock = Lock()
        self._entries: OrderedDict[str, tuple[float, bytes, list[Vector]]] = OrderedDict()

    def for_session(self, session: str) -> Embedder:
        return SessionEmbedder(self, session)

    def embed_query(self, session: str, query: str) -> list[Vector]:
        digest = hmac.digest(self._secret, query.encode(), "sha256")
        with self._lock:
            now = time.monotonic()
            while self._entries and next(iter(self._entries.values()))[0] <= now:
                self._entries.popitem(last=False)
            cached = self._entries.get(session)
            if cached is not None and cached[1] == digest:
                return cached[2]

        vectors = self._embedder.embed([query], "query")
        with self._lock:
            self._entries[session] = (time.monotonic() + self.ttl, digest, vectors)
            self._entries.move_to_end(session)
            if len(self._entries) > self.capacity:
                self._entries.popitem(last=False)
        return vectors


class SessionEmbedder:
    def __init__(self, cache: QueryEmbeddingCache, session: str) -> None:
        self._cache = cache
        self._session = session

    def embed(self, texts: list[str], role: EmbeddingRole) -> list[Vector]:
        if role != "query" or len(texts) != 1:
            raise ValueError("Expected one search query.")
        return self._cache.embed_query(self._session, texts[0])
