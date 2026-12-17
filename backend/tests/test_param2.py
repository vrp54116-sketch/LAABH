import json

import httpx
import pytest

from app import check_embedding
from app.embeddings import EmbeddingError, EmbeddingRole
from app.embeddings import EmbeddingErrorCategory as Category
from app.param2 import Param2Adapter


class SyntheticProtocol:
    """Wire format for these tests only."""

    host = "synthetic.invalid"
    url = "https://synthetic.invalid/mock"

    def build_request(self, texts: list[str], role: EmbeddingRole) -> httpx.Request:
        return httpx.Request(
            "POST", self.url, json={"mock_texts": texts, "mock_role": role}
        )

    def read_vectors(self, response: httpx.Response) -> object:
        return response.json()["mock_vectors"]


def adapter_with_response(
    response: httpx.Response,
) -> tuple[Param2Adapter, list[httpx.Request]]:
    requests = []

    def send(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response

    adapter = Param2Adapter(SyntheticProtocol(), transport=httpx.MockTransport(send))
    return adapter, requests


@pytest.mark.parametrize("role", ["query", "document"])
def test_role_and_input_order(role: EmbeddingRole) -> None:
    adapter, requests = adapter_with_response(
        httpx.Response(200, json={"mock_vectors": [[2, 0], [0, -1]]})
    )

    assert adapter.embed(["first", "second"], role) == [[2.0, 0.0], [0.0, -1.0]]
    (request,) = requests
    assert request.url.host == SyntheticProtocol.host
    assert json.loads(request.content) == {
        "mock_texts": ["first", "second"],
        "mock_role": role,
    }


def test_empty_input_sends_nothing() -> None:
    adapter, requests = adapter_with_response(httpx.Response(500))
    assert adapter.embed([], "document") == []
    assert requests == []


@pytest.mark.parametrize(
    "url",
    [
        "http://synthetic.invalid/mock",
        "https://elsewhere.invalid/mock",
        "https://synthetic.invalid:444/mock",
        "https://user:secret@synthetic.invalid/mock",
    ],
)
def test_rejects_unverified_endpoint_before_sending(url: str) -> None:
    protocol = SyntheticProtocol()
    protocol.url = url

    def send(request: httpx.Request) -> httpx.Response:
        pytest.fail("unexpected request")

    adapter = Param2Adapter(protocol, transport=httpx.MockTransport(send))
    with pytest.raises(EmbeddingError, match="^endpoint_mismatch$"):
        adapter.embed(["sample"], "query")


@pytest.mark.parametrize(
    ("status", "category"),
    [
        (401, Category.AUTHORIZATION_FAILURE),
        (403, Category.AUTHORIZATION_FAILURE),
        (404, Category.ENDPOINT_MISMATCH),
        (405, Category.ENDPOINT_MISMATCH),
        (429, Category.RATE_LIMIT),
        (503, Category.PROVIDER_ERROR),
    ],
)
def test_status_errors_are_safe_and_not_retried(status: int, category: Category) -> None:
    adapter, requests = adapter_with_response(
        httpx.Response(status, headers={"Retry-After": "42"}, content=b"private body")
    )
    with pytest.raises(EmbeddingError, match=f"^{category.value}$") as raised:
        adapter.embed(["sample"], "query")

    assert raised.value.retry_after_seconds == (42 if status in (429, 503) else None)
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("header", "seconds"),
    [("Thu, 01 Jan 1970 00:00:00 GMT", 0), ("invalid", None)],
)
def test_retry_after_http_date_and_invalid_value(header: str, seconds: int | None) -> None:
    adapter, requests = adapter_with_response(
        httpx.Response(429, headers={"Retry-After": header})
    )
    with pytest.raises(EmbeddingError, match="^rate_limit$") as raised:
        adapter.embed(["sample"], "query")
    assert raised.value.retry_after_seconds == seconds
    assert len(requests) == 1


@pytest.mark.parametrize("host", ["elsewhere.invalid", SyntheticProtocol.host])
def test_redirect_is_never_followed(host: str) -> None:
    adapter, requests = adapter_with_response(
        httpx.Response(307, headers={"Location": f"https://{host}/new"})
    )
    with pytest.raises(EmbeddingError, match="^endpoint_mismatch$"):
        adapter.embed(["sample"], "query")
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("exception", "category"),
    [(httpx.ReadTimeout, Category.TIMEOUT), (httpx.ConnectError, Category.CONNECTION_FAILURE)],
)
def test_transport_errors_are_safe_and_not_retried(exception, category: Category) -> None:
    requests = []

    def send(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise exception("private transport detail", request=request)

    adapter = Param2Adapter(SyntheticProtocol(), transport=httpx.MockTransport(send))
    with pytest.raises(EmbeddingError, match=f"^{category.value}$"):
        adapter.embed(["sample"], "query")
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("content", "count"),
    [
        (b"not JSON", 1),
        (b"{}", 1),
        (b'{"mock_vectors": []}', 1),
        (b'{"mock_vectors": [[1], [2]]}', 1),
        (b'{"mock_vectors": [[]]}', 1),
        (b'{"mock_vectors": [[0, -0.0]]}', 1),
        (b'{"mock_vectors": [[NaN, 1]]}', 1),
        (b'{"mock_vectors": [[1e999, 1]]}', 1),
        (b'{"mock_vectors": [[true, 1]]}', 1),
        (b'{"mock_vectors": [["1", 1]]}', 1),
        (b'{"mock_vectors": [[1], [1, 0]]}', 2),
    ],
)
def test_malformed_vectors(content: bytes, count: int) -> None:
    adapter, _ = adapter_with_response(httpx.Response(200, content=content))
    with pytest.raises(EmbeddingError, match="^malformed_response$"):
        adapter.embed(["sample"] * count, "query")


def test_check_is_blocked_without_confirmed_configuration(monkeypatch, capsys) -> None:
    monkeypatch.setenv("BHARATGEN_API_KEY", "synthetic-key")
    monkeypatch.setenv("BHARATGEN_EMBEDDING_URL", "https://synthetic.invalid/mock")
    monkeypatch.setenv("BHARATGEN_MODEL_ID", "synthetic-model")

    assert check_embedding.main() == 1
    captured = capsys.readouterr()
    assert captured.out.split()[0] == "untested"
    assert captured.out.split()[2:] == ["dimension=0", "category=missing_configuration"]
    assert captured.err == ""


@pytest.mark.parametrize(
    ("status", "body", "expected_code", "expected_summary"),
    [
        (200, b'{"mock_vectors": [[1, -87.9]]}', 0, "dimension=2 category=none"),
        (200, b'{"mock_vectors": [[0, 0]]}', 1, "dimension=0 category=malformed_response"),
        (401, b"private body", 1, "dimension=0 category=authorization_failure"),
    ],
)
def test_check_sends_only_one_fixed_phrase(
    monkeypatch, capsys, tmp_path, status, body, expected_code, expected_summary
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LAABH_DATA_MODE", "real")
    monkeypatch.setenv("LAABH_SEARCH_MODE", "local")
    adapter, requests = adapter_with_response(httpx.Response(status, content=body))
    monkeypatch.setattr(check_embedding, "configured_embedder", lambda: adapter)

    assert check_embedding.main() == expected_code
    captured = capsys.readouterr()
    result, elapsed, summary = captured.out.strip().split(" ", 2)
    assert result == ("pass" if expected_code == 0 else "fail")
    assert float(elapsed.removeprefix("elapsed_ms=")) >= 0
    assert summary == expected_summary
    assert captured.err == ""
    (request,) = requests
    assert json.loads(request.content) == {
        "mock_texts": ["A blue square."],
        "mock_role": "query",
    }
