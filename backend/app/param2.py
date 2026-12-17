"""Param 2 adapter with an explicit event protocol dependency."""

import math
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Protocol

import httpx

from app.embeddings import Embedder, EmbeddingError, EmbeddingRole, Vector
from app.embeddings import EmbeddingErrorCategory as Category


class Param2Protocol(Protocol):
    """Implement these methods from the confirmed event specification."""

    host: str

    def build_request(self, texts: list[str], role: EmbeddingRole) -> httpx.Request:
        """Apply the documented limits and encode the complete request."""
        ...

    def read_vectors(self, response: httpx.Response) -> object:
        """Map the documented response to vectors in input order."""
        ...


def configured_embedder() -> Embedder:
    """Resolve the official protocol and credentials once the spec is supplied."""
    raise EmbeddingError(Category.MISSING_CONFIGURATION)


class Param2Adapter:
    def __init__(
        self,
        protocol: Param2Protocol,
        *,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._protocol = protocol
        self._timeout = timeout
        self._transport = transport

    def embed(self, texts: list[str], role: EmbeddingRole) -> list[Vector]:
        if not texts:
            return []

        # The official endpoint is pending. Only injected test transports can send.
        if self._transport is None:
            raise EmbeddingError(Category.MISSING_CONFIGURATION)
        request = self._protocol.build_request(texts, role)
        url = request.url
        if (
            url.scheme != "https"
            or url.host != self._protocol.host
            or url.port is not None
            or url.userinfo
        ):
            raise EmbeddingError(Category.ENDPOINT_MISMATCH)

        try:
            with httpx.Client(
                transport=self._transport,
                timeout=self._timeout,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.send(request)
        except httpx.TimeoutException:
            raise EmbeddingError(Category.TIMEOUT) from None
        except httpx.DecodingError:
            raise EmbeddingError(Category.MALFORMED_RESPONSE) from None
        except httpx.RequestError:
            raise EmbeddingError(Category.CONNECTION_FAILURE) from None

        status = response.status_code
        if status in (401, 403):
            raise EmbeddingError(Category.AUTHORIZATION_FAILURE)
        if 300 <= status < 400 or status in (404, 405, 410, 421):
            raise EmbeddingError(Category.ENDPOINT_MISMATCH)
        if status == 429:
            raise EmbeddingError(
                Category.RATE_LIMIT, retry_after_seconds=_retry_after(response)
            )
        if not response.is_success:
            raise EmbeddingError(
                Category.PROVIDER_ERROR, retry_after_seconds=_retry_after(response)
            )
        try:
            return _validate_vectors(self._protocol.read_vectors(response), len(texts))
        except (ValueError, TypeError, KeyError, IndexError, OverflowError):
            raise EmbeddingError(Category.MALFORMED_RESPONSE) from None


def _validate_vectors(raw: object, count: int) -> list[Vector]:
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError("vector count mismatch")
    vectors = []
    dimension = None
    for row in raw:
        if not isinstance(row, list) or not row or (
            dimension is not None and len(row) != dimension
        ):
            raise ValueError("invalid vector dimension")
        if any(type(value) not in (int, float) for value in row):
            raise ValueError("non-numeric vector component")
        vector = [float(value) for value in row]
        if not all(map(math.isfinite, vector)) or not any(vector):
            raise ValueError("invalid vector")
        dimension = len(vector)
        vectors.append(vector)
    return vectors


def _retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("Retry-After", "").strip()
    try:
        if value.isascii() and value.isdecimal():
            return int(value)
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0, math.ceil((date - datetime.now(UTC)).total_seconds()))
    except (ValueError, OverflowError):
        return None
