"""Backend interface for role-aware embeddings."""

from enum import StrEnum
from typing import Literal, Protocol

type EmbeddingRole = Literal["query", "document"]
type Vector = list[float]


class Embedder(Protocol):
    def embed(self, texts: list[str], role: EmbeddingRole) -> list[Vector]:
        """Return one vector per input, in input order."""
        ...


class EmbeddingErrorCategory(StrEnum):
    MISSING_CONFIGURATION = "missing_configuration"
    AUTHORIZATION_FAILURE = "authorization_failure"
    ENDPOINT_MISMATCH = "endpoint_mismatch"
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    MALFORMED_RESPONSE = "malformed_response"
    CONNECTION_FAILURE = "connection_failure"
    PROVIDER_ERROR = "provider_error"
    INTERNAL_ERROR = "internal_error"


class EmbeddingError(Exception):
    def __init__(
        self,
        category: EmbeddingErrorCategory,
        *,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(category.value)
        self.category = category
        self.retry_after_seconds = retry_after_seconds
